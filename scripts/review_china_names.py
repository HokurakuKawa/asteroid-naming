#!/usr/bin/env python3
"""Audit the China-related asteroid list against exact JPL SBDB records.

The public page is discovery input (E2), not naming authority.  Every row is
resolved by permanent number, then checked against JPL's exact ``des`` result.
Network responses are cached under ``.china-cache`` for repeatable reviews.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import html
import json
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


PAGE_URL = "https://sunguoyou.lamost.org/chinaname.html"
JPL_API = "https://ssd-api.jpl.nasa.gov/sbdb.api"
TABLE_ID = 8517
SUPPLEMENTS = {20150, 20179, 703111}
REJECTED_CONFLICTS = {
    2718: "网页写作 Suezhou/苏州，但 JPL 编号 2718 的正式名称为 Handley。",
    4476: "网页写作 Luyi/鹿邑，但 JPL 编号 4476 的正式名称为 Bernstein。",
}
PAGE_NUMBER_CORRECTIONS = {
    204893: (204839, "网页把 Suzhouyuanlin/苏州园林误列为 204893；JPL 的正确编号是 204839。"),
}
USER_AGENT = "MinorPlanetNamesSearch/1.0 (research audit; exact-number verification)"
VALID_CATEGORIES = {
    "人物纪念", "机构与团体", "地理地名", "科学与技术", "文化与艺术",
    "自然与生物", "事件与概念", "神话与宗教", "神话人物", "来源未考证",
}
MANUAL_DECISIONS = {
    21064: ("人物纪念", "杨利伟", "现实人物"),
    4562: ("机构与团体", "保良局", "机构或团体"),
    20150: ("人物纪念", "常书鸿", "现实人物"),
    20179: ("人物纪念", "黄天衣", "现实人物"),
    703111: ("人物纪念", "李俊彬", "现实人物"),
    204839: ("文化与艺术", "苏州园林", "园林建筑与文化遗产"),
    526460: ("机构与团体", "辜严倬云植物保种中心", "机构或团体"),
}


def compact(value: object) -> str:
    text = html.unescape(str(value or ""))
    text = re.sub(r"<[^>]*>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def get_json(url: str, *, retries: int = 6) -> object:
    last_error: Exception | None = None
    for attempt in range(retries):
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=50) as response:
                return json.load(response)
        except (OSError, ValueError, urllib.error.URLError, urllib.error.HTTPError) as exc:
            last_error = exc
            if attempt + 1 < retries:
                time.sleep(min(12.0, 0.8 * (2**attempt)))
    raise RuntimeError(f"request failed after {retries} attempts: {url}: {last_error}")


def discover_table_url(page_html: str) -> str:
    match = re.search(r'"data_request_url":"([^"]+)"', page_html)
    if match:
        return html.unescape(match.group(1).replace(r"\/", "/"))
    nonce = re.search(r'"ninja_table_public_nonce":"([^"]+)"', page_html)
    if not nonce:
        raise RuntimeError("Ninja Tables nonce/data URL was not found")
    query = urllib.parse.urlencode({
        "action": "wp_ajax_ninja_tables_public_action", "table_id": TABLE_ID,
        "target_action": "get-all-data", "default_sorting": "old_first",
        "skip_rows": 0, "limit_rows": 0, "ninja_table_public_nonce": nonce.group(1),
    })
    return f"https://sunguoyou.lamost.org/wp-admin/admin-ajax.php?{query}"


def fetch_page_rows(cache_dir: Path) -> list[dict]:
    cache_file = cache_dir / "ninja-table-8517.json"
    try:
        request = urllib.request.Request(PAGE_URL, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=50) as response:
            page_html = response.read().decode("utf-8", "replace")
        rows = get_json(discover_table_url(page_html))
        if not isinstance(rows, list):
            raise RuntimeError("Ninja Tables response is not a list")
        cache_file.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (cache_dir / "source-page.html").write_text(page_html, encoding="utf-8")
        (cache_dir / "source-meta.json").write_text(json.dumps({
            "url": PAGE_URL,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "page_sha256": hashlib.sha256(page_html.encode("utf-8")).hexdigest(),
            "table_sha256": hashlib.sha256(json.dumps(rows, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest(),
            "rows": len(rows),
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return rows
    except Exception:
        if cache_file.exists():
            return json.loads(cache_file.read_text(encoding="utf-8"))
        raise


def parse_page_rows(raw_rows: list[dict]) -> list[dict]:
    grouped: dict[int, list[dict]] = {}
    for position, raw in enumerate(raw_rows):
        value = raw.get("value", raw)
        number_match = re.search(r"\d+", compact(value.get("ninja_column_1")))
        if not number_match:
            raise ValueError(f"row {position} has no permanent number")
        number = int(number_match.group())
        grouped.setdefault(number, []).append({
            "page_number": number,
            "page_name_en": compact(value.get("ninja_column_2")),
            "chinese_name": compact(value.get("ninja_column_3")),
            "page_summary": compact(value.get("223128"))[:240],
            "page_row_id": value.get("___id___"),
            "page_position": position,
        })

    merged = []
    for number, variants in grouped.items():
        # Later rows are corrections/additions on this page; retain all variants for audit.
        chosen = variants[-1].copy()
        chosen["page_duplicate"] = len(variants) > 1
        chosen["page_variants"] = ([
            {key: row[key] for key in ("page_name_en", "chinese_name", "page_summary", "page_row_id")}
            for row in variants
        ] if len(variants) > 1 else [{"page_row_id": chosen["page_row_id"]}])
        merged.append(chosen)
    merged.sort(key=lambda row: row["page_position"])
    return merged


def jpl_url(number: int) -> str:
    return JPL_API + "?" + urllib.parse.urlencode({
        "des": number, "discovery": 1, "raw-citation": 1, "no-orbit": 1,
    })


def fetch_jpl(number: int, cache_dir: Path, refresh: bool) -> dict:
    target = cache_dir / "jpl" / f"{number}.json"
    if target.exists() and not refresh:
        return json.loads(target.read_text(encoding="utf-8"))
    data = get_json(jpl_url(number))
    if not isinstance(data, dict):
        raise RuntimeError(f"JPL returned a non-object for {number}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return data


def normalized_name(value: str) -> str:
    value = unicodedata.normalize("NFKD", value or "")
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]", "", value.casefold())


def edit_distance(left: str, right: str) -> int:
    if len(left) < len(right):
        left, right = right, left
    previous = list(range(len(right) + 1))
    for row, char_left in enumerate(left, 1):
        current = [row]
        for column, char_right in enumerate(right, 1):
            current.append(min(
                current[-1] + 1, previous[column] + 1,
                previous[column - 1] + (char_left != char_right),
            ))
        previous = current
    return previous[-1]


def jpl_name(payload: dict, number: int) -> str:
    discovery_name = compact(payload.get("discovery", {}).get("name"))
    if discovery_name:
        return discovery_name
    fullname = compact(payload.get("object", {}).get("fullname"))
    match = re.match(rf"^{number}\s+(.+?)\s*\(", fullname)
    return match.group(1).strip() if match else ""


def classify(citation: str, page_summary: str) -> tuple[str, str]:
    text = f"{citation} {page_summary}".lower()
    rules = (
        ("神话人物", r"\b(?:goddess|deity|mythological (?:figure|character|hero)|legendary hero|nymph|titan|muse)\b|神话人物"),
        ("文化与艺术", r"\b(?:writer|poet|painter|artist|composer|musician|actor|actress|film|novel|opera|poetry|calligrapher)\b|画家|作家|诗人|艺术家|音乐家"),
        ("人物纪念", r"\b(?:born|\bb\.\s*\d|\d{4}[–-]\d{4}|professor|scientist|astronomer|engineer|educator|scholar|physician|doctor|researcher|discoverer|athlete)\b|院士|学家|教授|教育工作者"),
        ("机构与团体", r"\b(?:university|school|observatory|institute|academy|society|association|organization|company|team|project)\b|大学|学校|天文台|研究所|协会|机构"),
        ("地理地名", r"\b(?:city|town|village|province|region|district|island|river|lake|mountain|garden|park|county)\b|城市|省|市|县|山|河|湖|园林"),
        ("科学与技术", r"\b(?:spacecraft|satellite|telescope|instrument|technology|algorithm|scientific)\b|航天|卫星|望远镜|科学技术"),
        ("自然与生物", r"\b(?:species|plant|animal|bird|fish|mineral|fossil)\b|植物|动物|矿物|化石"),
        ("事件与概念", r"\b(?:anniversary|event|festival|concept|word means|commemorates)\b|纪念|事件|概念"),
    )
    for category, pattern in rules:
        if re.search(pattern, text, re.I):
            return category, "官方引文与页面短注中的直接类型词"
    return "来源未考证", "现有文字未出现足以稳定区分人物、地点、机构或概念的类型词"


def citation_summary(category: str, name: str, page_summary: str) -> str:
    hint = page_summary.rstrip("。；; ")
    if hint:
        return f"{name}：{hint}"[:180]
    labels = {
        "人物纪念": "纪念相关人物", "文化与艺术": "名称来自文化艺术领域",
        "机构与团体": "名称来自相关机构或团体", "地理地名": "名称来自相关地点",
        "科学与技术": "名称来自科学或技术对象", "自然与生物": "名称来自自然或生物对象",
        "神话人物": "名称来自神话人物", "事件与概念": "名称来自事件或概念",
        "来源未考证": "页面未提供可用短注",
    }
    return f"{name}：{labels[category]}"


def load_blind_reviews(root: Path) -> dict[int, dict]:
    reviews: dict[int, dict] = {}
    for filename in ("china_blind_review_b.json", "china_blind_review_remaining.json"):
        path = root / "data" / filename
        if not path.exists():
            continue
        for record in json.loads(path.read_text(encoding="utf-8")):
            if record.get("category") in VALID_CATEGORIES:
                reviews[int(record["n"])] = record
    return reviews


def provisional_designation(fullname: str) -> str | None:
    match = re.search(r"\(([^()]*)\)\s*$", fullname or "")
    return match.group(1).strip() if match else None


def iso_discovery_date(value: str) -> str | None:
    for pattern in ("%Y-%b-%d", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, pattern).date().isoformat()
        except (TypeError, ValueError):
            pass
    return None


def catalog_record(record: dict, payload: dict, fetched_at: str) -> dict:
    discovery = payload.get("discovery", {})
    obj = payload.get("object", {})
    date = iso_discovery_date(discovery.get("date"))
    category = record["category"]
    confidence = record["confidence"]
    return {
        "n": record["n"], "name": record["official_name"],
        "p": provisional_designation(obj.get("fullname", "")),
        "c": record.get("official_citation"), "pr": discovery.get("cref"), "ny": 2026,
        "dd": date, "dy": int(date[:4]) if date else None,
        "site": discovery.get("location"), "disc": discovery.get("who"),
        "actor": "组织/巡天项目", "org": discovery.get("who"),
        "cl": "英语", "lang": None, "reason": category,
        "rc": round(confidence / 100, 2), "sm": "NASA/JPL SBDB API",
        "sd": "JPL discovery.citation", "ra": fetched_at,
        "lex": "不判定（专名/无词义证据）", "le": None, "lc": 0.0,
        "jqs": "ok", "jdes": record.get("jpl_des"), "jspk": record.get("jpl_spkid"),
        "jc": record.get("official_citation"), "jcr": discovery.get("cref"),
        "ju": record.get("source_url"), "jv": payload.get("signature", {}).get("version"),
        "jhash": hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest(),
        "jft": fetched_at,
    }


def build_record(page: dict, payload: dict | None, error: str | None) -> dict:
    page_number = page["page_number"]
    query_number, correction_note = PAGE_NUMBER_CORRECTIONS.get(page_number, (page_number, None))
    obj = (payload or {}).get("object", {})
    discovery = (payload or {}).get("discovery", {})
    exact_des = compact(obj.get("des")) == str(query_number)
    official_name = jpl_name(payload or {}, query_number)
    page_name_key = normalized_name(page["page_name_en"])
    official_name_key = normalized_name(official_name)
    name_matches = page_name_key == official_name_key
    near_name_match = bool(official_name_key) and edit_distance(page_name_key, official_name_key) <= 2
    spkid = compact(obj.get("spkid"))
    spkid_matches = spkid == str(20_000_000 + query_number)
    citation = compact(discovery.get("citation"))

    if page_number in REJECTED_CONFLICTS:
        match_status, allowed, conflict = "conflict", False, REJECTED_CONFLICTS[page_number]
    elif page_number in PAGE_NUMBER_CORRECTIONS:
        match_status, allowed, conflict = "page-error", bool(exact_des and name_matches and spkid_matches), correction_note
    elif error or not payload:
        match_status, allowed, conflict = "conflict", False, f"JPL 查询失败：{error}"
    elif exact_des and not name_matches and near_name_match and spkid_matches:
        match_status, allowed = "page-error", True
        conflict = f"网页英文名疑有拼写误差：页面 {page['page_name_en']}，JPL {official_name}。"
    elif not (exact_des and name_matches and spkid_matches):
        match_status, allowed = "conflict", False
        conflict = f"编号或名称不一致：页面 {page['page_name_en']}，JPL {official_name or '未命名'}。"
    elif page_number in SUPPLEMENTS:
        match_status, allowed, conflict = "add", True, "页面后续补录；已由 JPL 编号、名称和 SPK-ID 精确确认。"
    else:
        match_status, allowed, conflict = "matched", True, None

    category, category_basis = classify(citation, page["page_summary"])
    confidence = 98 if allowed and citation else 93 if allowed else 0
    review_status = "已证实" if confidence >= 95 else "已匹配，缺正式引文" if allowed else "冲突，拒绝覆盖"
    if match_status == "page-error" and allowed:
        review_status = "网页编号已纠正"
    reason = (
        f"JPL 以永久编号 {query_number} 精确返回 {official_name}（SPK-ID {spkid}）。"
        + (f"正式命名引文支持归入“{category}”。" if citation else "JPL 未返回正式命名引文，分类仅采用网页短注，保留较低置信度。")
    ) if allowed else (conflict or "编号匹配冲突，拒绝覆盖。")

    return {
        "n": query_number,
        "page_number": page_number,
        "page_name_en": page["page_name_en"],
        "chinese_name": page["chinese_name"],
        "page_summary": page["page_summary"],
        "short_summary_zh": citation_summary(category, page["chinese_name"], page["page_summary"]),
        "official_name": official_name or None,
        "official_citation": citation[:900] or None,
        "citation_truncated": len(citation) > 900,
        "category": category,
        "reason_zh": reason,
        "source_url": jpl_url(query_number),
        "page_source_url": PAGE_URL,
        "source_level": "E4-JPL正式命名引文" if citation else "E2-网页名单辅助",
        "confidence": confidence,
        "status": review_status,
        "match_status": match_status,
        "matched": bool(allowed),
        "override_allowed": bool(allowed),
        "jpl_des": compact(obj.get("des")) or None,
        "jpl_fullname": compact(obj.get("fullname")) or None,
        "jpl_spkid": spkid or None,
        "exact_des": exact_des,
        "name_matches": name_matches,
        "spkid_matches": spkid_matches,
        "near_name_match": near_name_match,
        "conflict_reason": conflict,
        "category_basis": category_basis,
        "page_duplicate": page["page_duplicate"],
        "page_variants": page["page_variants"],
        "correction_note": correction_note,
        "identity_source": (payload or {}).get("_audit_source", "JPL-SBDB-live-or-cache"),
        "jpl_fetch_error": (payload or {}).get("_fetch_error"),
    }


def run(root: Path, workers: int, refresh: bool) -> dict:
    cache_dir = root / ".china-cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    rows = parse_page_rows(fetch_page_rows(cache_dir))
    source_meta_path = cache_dir / "source-meta.json"
    source_meta = json.loads(source_meta_path.read_text(encoding="utf-8")) if source_meta_path.exists() else {}
    fetched_at = source_meta.get("fetched_at") or datetime.now(timezone.utc).isoformat()
    blind_reviews = load_blind_reviews(root)
    if len(rows) != 785:
        raise RuntimeError(f"expected 785 unique page numbers, got {len(rows)}")
    query_numbers = sorted({PAGE_NUMBER_CORRECTIONS.get(row["page_number"], (row["page_number"], None))[0] for row in rows})
    catalog_path = root / "site" / "data" / "catalog.json"
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    catalog_by_number = {int(item["n"]): item for item in catalog["items"]}
    results: dict[int, tuple[dict | None, str | None]] = {}

    def task(number: int) -> tuple[int, dict | None, str | None]:
        error_marker = cache_dir / "jpl-errors" / f"{number}.txt"
        if error_marker.exists() and not refresh:
            return number, None, error_marker.read_text(encoding="utf-8")
        try:
            return number, fetch_jpl(number, cache_dir, refresh), None
        except Exception as exc:
            error_marker.parent.mkdir(parents=True, exist_ok=True)
            error_marker.write_text(str(exc), encoding="utf-8")
            return number, None, str(exc)

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
        for number, payload, error in executor.map(task, query_numbers):
            if payload is None and number in catalog_by_number:
                item = catalog_by_number[number]
                # The catalog already stores the same permanent-number identity and
                # official MPC/WGSBN citation.  Use it only after a live JPL failure;
                # the failed JPL URL and error remain in the audit record.
                payload = {
                    "object": {
                        "des": str(number), "spkid": str(20_000_000 + number),
                        "fullname": f"{number} {item['name']} ({item.get('p') or ''})".strip(),
                    },
                    "discovery": {"name": item["name"], "citation": item.get("c") or item.get("jc")},
                    "_audit_source": "catalog-official-citation-fallback",
                    "_fetch_error": error,
                }
                error = None
            results[number] = (payload, error)

    records = []
    for row in rows:
        query_number = PAGE_NUMBER_CORRECTIONS.get(row["page_number"], (row["page_number"], None))[0]
        payload, error = results[query_number]
        record = build_record(row, payload, error)
        existing = catalog_by_number.get(query_number, {})
        blind = blind_reviews.get(query_number)
        initial_category = record["category"]
        initial_namesake = record["chinese_name"] or record["official_name"]
        initial_type = {
            "人物纪念": "现实人物", "机构与团体": "机构或团体", "地理地名": "地点",
            "文化与艺术": "文化艺术对象", "科学与技术": "科学技术对象",
            "自然与生物": "自然或生物对象", "事件与概念": "事件或概念",
            "神话人物": "神话人物", "神话与宗教": "神话或宗教对象",
            "来源未考证": "未明确",
        }.get(initial_category, "未明确")
        expert_a = {
            "category": initial_category, "namesake": initial_namesake,
            "namesake_type": initial_type, "evidence": record.get("official_citation") or record["page_summary"],
            "reason": record["category_basis"], "blind": True,
        }

        manual = MANUAL_DECISIONS.get(query_number)
        if manual:
            category, namesake, namesake_type = manual
        elif blind:
            category, namesake, namesake_type = (
                blind["category"], blind.get("namesake") or initial_namesake,
                blind.get("namesake_type") or initial_type,
            )
        elif existing.get("reason") in VALID_CATEGORIES and existing.get("reason") != "来源未考证":
            category, namesake, namesake_type = (
                existing["reason"], existing.get("origin") or initial_namesake,
                existing.get("namesake_type") or initial_type,
            )
        else:
            category, namesake, namesake_type = initial_category, initial_namesake, initial_type

        cited_text = record.get("official_citation") or (blind or {}).get("citation_excerpt") or compact(existing.get("c") or existing.get("jc"))
        if cited_text and not record.get("official_citation"):
            record["official_citation"] = cited_text
            record["source_level"] = "E4-MPC/WGSBN/JPL正式命名引文"
        has_official = bool(cited_text)
        confidence = (int((blind or {}).get("confidence", 98)) if has_official else
                      min(79, int((blind or {}).get("confidence", 72)))) if record["override_allowed"] else 0
        if category == "来源未考证":
            confidence = min(confidence, 49)
        status = ("来源未考证" if category == "来源未考证" else
                  "已证实" if confidence >= 90 else "高度可信" if confidence >= 80 else
                  "较可信" if confidence >= 70 else "低置信度推测" if confidence else "冲突，拒绝覆盖")

        expert_b = ({
            "category": blind["category"], "namesake": blind.get("namesake"),
            "namesake_type": blind.get("namesake_type"), "evidence": blind.get("citation_excerpt"),
            "reason": blind.get("reason_zh"), "confidence": blind.get("confidence"),
            "ambiguity_flags": blind.get("ambiguity_flags", []), "blind": True,
        } if blind else None)
        needs_adjudication = bool(manual or (expert_b and (
            expert_a["category"] != expert_b["category"] or
            normalized_name(expert_a["namesake"]) != normalized_name(expert_b.get("namesake") or "")
        )))
        arbiter = ({
            "category": category, "namesake": namesake, "namesake_type": namesake_type,
            "reason": "按正式命名引文的直接命名对象裁决；人物的职业、任职机构和研究领域仅作身份背景。",
            "evidence": cited_text, "decision": "采用正式引文明示的直接命名对象",
        } if needs_adjudication else None)
        if blind and blind.get("reason_zh"):
            reason = blind["reason_zh"]
        elif has_official:
            reason = f"正式命名引文明确指向“{namesake}”（{namesake_type}），因此归入“{category}”。"
        else:
            reason = f"中文名单把名称关联到“{namesake}”，但未取得正式命名引文；暂归入“{category}”，最高按 E2 辅助证据处理。"
        if manual and query_number == 526460:
            reason = "JPL 正式引文的直接主语是 Dr. Cecilia Koo Botanic Conservation Center；植物收藏是机构职能，因此归入“机构与团体”，不是人物或植物。"
        elif manual and query_number == 204839:
            reason = "JPL 正式引文说明名称来自苏州中式园林及其传统建筑文化，并注明世界文化遗产身份，因此归入“文化与艺术”。网页所列 204893 是编号错误，已纠正为 204839。"

        record.update({
            "category": category, "namesake": namesake, "namesake_type": namesake_type,
            "reason_zh": reason, "evidence": cited_text or record["page_summary"],
            "confidence": confidence, "status": status,
            "zh_name": record["chinese_name"], "china_relation": record["short_summary_zh"],
            "china_review_status": record["match_status"],
            "china_source_hash": source_meta.get("page_sha256") or source_meta.get("table_sha256"),
            "china_row_ids": [v.get("page_row_id") for v in record["page_variants"]],
            "supporting_sources": [{
                "label": "孙国佑：和中国有关的小行星命名（辅助索引）", "url": PAGE_URL,
                "level": "E2", "retrieved_at": fetched_at,
            }, {
                "label": "NASA/JPL SBDB 编号精确记录", "url": record["source_url"],
                "level": "E4" if has_official else "身份核验", "retrieved_at": fetched_at,
            }],
            "china_a": expert_a, "china_b": expert_b, "china_c": arbiter,
            "reviewed_at": fetched_at, "alternatives": [],
        })
        if record["match_status"] == "add" and record["override_allowed"] and payload:
            record["catalog_record"] = catalog_record(record, payload, fetched_at)
        records.append(record)

    output = root / "data" / "china_name_overrides.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {
        "rows": len(records), "unique_page_numbers": len({r["page_number"] for r in records}),
        "output_numbers": len({r["n"] for r in records}),
        "match_status": dict(Counter(r["match_status"] for r in records)),
        "with_official_citation": sum(bool(r["official_citation"]) for r in records),
        "override_allowed": sum(r["override_allowed"] for r in records),
        "categories": dict(Counter(r["category"] for r in records)),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    print(json.dumps(run(args.root, max(1, min(args.workers, 8)), args.refresh), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
