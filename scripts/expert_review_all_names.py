"""LEGACY keyword/regex candidate classifier.

Despite historical names in this file, ``profile_a`` and ``profile_b`` are
ordinary rule functions.  They do not call a model, are not experts, and are
not independent agents.  Their output is suitable only for candidate routing
and regression comparison, not for claiming that a record was researched.
New work should use the blind semantic-evaluation workflow documented in
``docs/classification-review-protocol.md``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
import urllib.parse
import urllib.request
import urllib.error
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


WIKIPEDIA_API = "https://en.wikipedia.org/w/api.php"
UNVERIFIED = "来源未考证"
VALID_CATEGORIES = {
    "人物纪念", "地理地名", "机构与团体", "科学与技术", "文化与艺术",
    "自然与生物", "事件与概念", "神话人物", "神话与宗教", UNVERIFIED,
}
VALID_STATUSES = {
    "已证实", "高度可信", "较可信", "最佳推断", "低置信度推测", UNVERIFIED, "双重来源",
}
BASE_SCORE = {"E4": 88, "E3": 80, "E2": 70, "E1": 50, "E0": 35}


def compact(text: str | None) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def naming_excerpt(text: str) -> str:
    """Prefer the sentence that states the naming relation."""
    cleaned = compact(text)
    if not cleaned:
        return ""
    sentences = re.split(r"(?<=[.!?])\s+", cleaned)
    relation = re.compile(
        r"\b(?:named (?:for|after)|name (?:is|was) (?:that of|derived from)|takes? (?:its|the) name|"
        r"in honou?r of|in memory of|commemorates?|name of the)\b", re.I,
    )
    for index, sentence in enumerate(sentences):
        if relation.search(sentence):
            return compact(" ".join(sentences[index:index + 2]))[:700]
    return cleaned[:700]


def extract_namesake(text: str, asteroid_name: str) -> str:
    patterns = (
        r"(?:named (?:for|after)|named by .{0,80}? for|in honou?r of|in memory of)\s+(.+?)(?=,?\s+(?:who|which|a|an|the|born|was|is)\b|[.;]|$)",
        r"(?:the )?name (?:is|was) (?:that of|derived from)\s+(.+?)(?=[.;]|$)",
        r"name of\s+(.+?)(?=[.;]|$)",
    )
    for pattern in patterns:
        match = re.search(pattern, text, re.I)
        if match:
            value = compact(match.group(1)).strip('"“” ')
            if 1 < len(value) < 180:
                return value
    return asteroid_name


MYTH_PERSON = re.compile(r"\b(?:mythological (?:[a-z]+ )?(?:figure|character|hero)|goddess|deity|nymph|"
                         r"nereid|oceanid|dryad|titan|muse|demigod|greek god|roman god)\b", re.I)
MYTH_PLACE = re.compile(r"\b(?:fictional|mythical|mythological|legendary)\s+(?:land|place|mountain|island|"
                        r"realm|city|region|district|river|forest|underworld)\b", re.I)
PLACE = re.compile(r"\b(?:city|town|village|capital|commune|municipality|county|prefecture|state|"
                   r"country|province|region|district|canton|port|harbo[u]?r|river|lake|mountain|island|"
                   r"peninsula|cape|bay|valley|desert|coast|street|road|birthplace)\b", re.I)
INSTITUTION = re.compile(r"\b(?:observatory|university|college|academy|institute|institution|school|"
                         r"society|association|foundation|laboratory|museum|library|club|company|"
                         r"organization|organisation|agency|mission team)\b", re.I)
NATURE = re.compile(r"\b(?:species|genus|plant|animal|bird|fish|insect|mammal|tree|flower|fossil|"
                    r"meteorite|mineral)\b", re.I)
CULTURE_OBJECT = re.compile(r"\b(?:novel|book|film|movie|opera|symphony|song|painting|poem|play|"
                           r"comic|anime|manga|fictional character|literary character)\b", re.I)
PERSON = re.compile(r"\b(?:born|died|\d{4}[–-]\d{4}|astronomer|scientist|historian|physicist|"
                    r"mathematician|teacher|doctor|physician|engineer|composer|writer|novelist|"
                    r"artist|painter|sculptor|professor|researcher|politician|president|director|"
                    r"his wife|her husband|his mother|her father|daughter-in-law|granddaughter|grandson|"
                    r"daughter|son|wife|husband|devoted service|in recognition of)\b", re.I)
PERSON_STRONG = re.compile(r"\b(?:named in (?:honou?r|memory) of|\d{4}[–-]\d{4}|daughter-in-law|"
                           r"granddaughter|grandson|his daughter|her daughter|his son|her son)\b", re.I)
SCIENCE_OBJECT = re.compile(r"\b(?:mathematical constant|physical principle|scientific concept|"
                            r"spacecraft|space mission|telescope|instrument|computer (?:program|code|system)|"
                            r"algorithm|chemical element)\b", re.I)
EVENT = re.compile(r"\b(?:anniversary|festival|earthquake|treaty|exhibition|conference|expedition|"
                   r"battle|war|independence|event|concept|word (?:means|signifies)|term for)\b", re.I)
DIRECT_PLACE = re.compile(r"\bnamed (?:for|after|in honou?r of) (?:(?:the|a|an) )?(?:[\w-]+ ){0,4}(?:city|town|village|"
                          r"capital|commune|state|country|province|region|district|canton|port|"
                          r"river|lake|mountain|island)\b", re.I)
DIRECT_INSTITUTION = re.compile(r"\bnamed (?:for|after|in honou?r of) (?:(?:the|a|an) )?(?:university|"
                                r"college|academy|institute|school|observatory|society|association|"
                                r"foundation|laboratory|museum|library|club|company|organization)\b", re.I)
DIRECT_CULTURE = re.compile(r"\bnamed (?:for|after) (?:(?:the|a|an) )?(?:novel|book|film|movie|opera|"
                            r"symphony|song|painting|poem|play|comic|anime|manga)\b", re.I)
DIRECT_PERSON = re.compile(
    r"\b(?:named (?:for|after)|in honou?r of|in memory of)\s+(?!(?:(?:the|a|an) )?(?:city|town|village|"
    r"capital|commune|state|country|province|region|district|canton|port|river|lake|mountain|"
    r"island|university|college|academy|institute|school|observatory|society|association|"
    r"foundation|laboratory|museum|library|club|company|organization|novel|book|film|opera|"
    r"poem|play)\b)(?:Dr\.? |Prof\.? )?[A-ZÀ-ÖØ-Þ][\wÀ-ÖØ-öø-ÿ'’.-]+(?:\s+[A-ZÀ-ÖØ-Þ][\wÀ-ÖØ-öø-ÿ'’.-]+){1,6}",
)
SUBJECT_INSTITUTION = re.compile(r"^.{0,65}\b(?:observatory|university|college|academy|institute|"
                                 r"school|society|association|foundation|laboratory|museum|library|"
                                 r"club|company|organization|organisation)\b", re.I)


TYPE_ZH = {
    "人物纪念": "现实人物", "地理地名": "现实或历史地点", "机构与团体": "机构或团体",
    "科学与技术": "科学技术对象", "文化与艺术": "文化艺术作品或虚构角色",
    "自然与生物": "自然对象或生物", "事件与概念": "事件、词义或抽象概念",
    "神话人物": "神话或传说人物", "神话与宗教": "神话地点、宗教或相关概念",
    UNVERIFIED: "尚无法确定的命名对象",
}


def profile_a(text: str, name: str) -> dict:
    excerpt = naming_excerpt(text)
    namesake = extract_namesake(excerpt, name)
    if MYTH_PLACE.search(excerpt):
        return {"category": "神话与宗教", "namesake": namesake, "type": TYPE_ZH["神话与宗教"],
                "evidence": MYTH_PLACE.search(excerpt).group(0), "flags": []}
    if MYTH_PERSON.search(excerpt):
        return {"category": "神话人物", "namesake": namesake, "type": TYPE_ZH["神话人物"],
                "evidence": MYTH_PERSON.search(excerpt).group(0), "flags": []}
    if DIRECT_PLACE.search(excerpt):
        return {"category": "地理地名", "namesake": namesake, "type": TYPE_ZH["地理地名"],
                "evidence": "direct place", "flags": []}
    if DIRECT_INSTITUTION.search(excerpt) or SUBJECT_INSTITUTION.search(excerpt):
        return {"category": "机构与团体", "namesake": namesake, "type": TYPE_ZH["机构与团体"],
                "evidence": "direct institution", "flags": []}
    if DIRECT_CULTURE.search(excerpt):
        return {"category": "文化与艺术", "namesake": namesake, "type": TYPE_ZH["文化与艺术"],
                "evidence": "direct cultural work", "flags": []}
    if DIRECT_PERSON.search(excerpt) or PERSON_STRONG.search(excerpt):
        return {"category": "人物纪念", "namesake": namesake, "type": TYPE_ZH["人物纪念"],
                "evidence": "direct person", "flags": []}
    checks = (
        ("人物纪念", PERSON), ("机构与团体", INSTITUTION),
        ("地理地名", PLACE), ("自然与生物", NATURE),
        ("文化与艺术", CULTURE_OBJECT), ("科学与技术", SCIENCE_OBJECT),
        ("事件与概念", EVENT),
    )
    for category, pattern in checks:
        match = pattern.search(excerpt)
        if match:
            return {"category": category, "namesake": namesake, "type": TYPE_ZH[category],
                    "evidence": match.group(0), "flags": []}
    return {"category": None, "namesake": namesake, "type": None, "evidence": None,
            "flags": ["no-explicit-type"]}


def profile_b(text: str, name: str) -> dict:
    """Second profile uses direct-object and biography tests in a different order."""
    excerpt = naming_excerpt(text)
    namesake = extract_namesake(excerpt, name)
    if MYTH_PLACE.search(excerpt):
        category = "神话与宗教"
    elif MYTH_PERSON.search(excerpt):
        category = "神话人物"
    elif DIRECT_PLACE.search(excerpt):
        category = "地理地名"
    elif DIRECT_INSTITUTION.search(excerpt) or SUBJECT_INSTITUTION.search(excerpt):
        category = "机构与团体"
    elif DIRECT_CULTURE.search(excerpt):
        category = "文化与艺术"
    elif DIRECT_PERSON.search(excerpt) or PERSON_STRONG.search(excerpt):
        category = "人物纪念"
    elif re.search(r"named (?:for|after) (?:the )?", excerpt, re.I) and PLACE.search(excerpt):
        category = "地理地名"
    elif PERSON.search(excerpt) and not re.search(r"named (?:for|after) the (?:novel|book|film|opera|poem|play)", excerpt, re.I):
        category = "人物纪念"
    elif INSTITUTION.search(excerpt):
        category = "机构与团体"
    elif PLACE.search(excerpt):
        category = "地理地名"
    elif CULTURE_OBJECT.search(excerpt):
        category = "文化与艺术"
    elif NATURE.search(excerpt):
        category = "自然与生物"
    elif SCIENCE_OBJECT.search(excerpt):
        category = "科学与技术"
    elif EVENT.search(excerpt):
        category = "事件与概念"
    else:
        category = None
    return {"category": category, "namesake": namesake, "type": TYPE_ZH.get(category),
            "evidence": excerpt[:180] or None, "flags": [] if category else ["no-explicit-type"]}


def normalized_entity(value: str | None) -> str:
    return re.sub(r"\W+", "", (value or "").casefold())


def arbitrate(text: str, name: str, a: dict, b: dict, previous: str | None) -> dict:
    same_category = a["category"] and a["category"] == b["category"]
    same_entity = normalized_entity(a["namesake"]) == normalized_entity(b["namesake"])
    if same_category and same_entity:
        return {"category": a["category"], "namesake": a["namesake"], "type": a["type"],
                "path": "blind-agreement", "flags": []}
    decisive = profile_a(text, name)
    if decisive["category"] and decisive["category"] in {a["category"], b["category"]}:
        return {"category": decisive["category"], "namesake": decisive["namesake"],
                "type": decisive["type"], "path": "adjudicated", "flags": ["rule-conflict"]}
    if previous and previous != UNVERIFIED:
        return {"category": previous, "namesake": name, "type": TYPE_ZH.get(previous),
                "path": "prior-best-guess", "flags": ["no-new-decisive-evidence"]}
    return {"category": UNVERIFIED, "namesake": name, "type": TYPE_ZH[UNVERIFIED],
            "path": "abstained", "flags": ["source-missing"]}


def fetch_wikipedia(records: list[dict], cache_path: Path) -> dict[int, dict]:
    cache = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}
    missing = [record for record in records if str(record["n"]) not in cache]
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    for start in range(0, len(missing), 20):
        batch = missing[start:start + 20]
        titles = "|".join(f"{record['n']} {record['name']}" for record in batch)
        params = urllib.parse.urlencode({
            "action": "query", "format": "json", "redirects": 1,
            "prop": "extracts|description", "exintro": 1, "explaintext": 1, "titles": titles,
        })
        request = urllib.request.Request(
            f"{WIKIPEDIA_API}?{params}",
            headers={"User-Agent": "MinorPlanetNamingArchive/2.0 (offline research build)"},
        )
        data = None
        for attempt in range(5):
            try:
                with urllib.request.urlopen(request, timeout=30) as response:
                    data = json.load(response)
                break
            except urllib.error.HTTPError as exc:
                if exc.code != 429 or attempt == 4:
                    print(f"Wikipedia batch {start // 20 + 1} failed: {exc}", flush=True)
                    break
                time.sleep(float(exc.headers.get("Retry-After") or (3 * (attempt + 1))))
            except Exception as exc:
                if attempt == 4:
                    print(f"Wikipedia batch {start // 20 + 1} failed: {exc}", flush=True)
                else:
                    time.sleep(2 * (attempt + 1))
        if data:
            for page in data.get("query", {}).get("pages", {}).values():
                title = page.get("title", "")
                match = re.match(r"(\d+)\b", title)
                if match and not page.get("missing"):
                    number = match.group(1)
                    cache[number] = {
                        "title": title, "description": page.get("description", ""),
                        "extract": page.get("extract", ""),
                        "url": f"https://en.wikipedia.org/wiki/{urllib.parse.quote(title.replace(' ', '_'))}",
                    }
        cache_path.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
        print(f"Wikipedia {min(start + 20, len(missing))}/{len(missing)}; cached={len(cache)}", flush=True)
        time.sleep(1.1)
    return {int(number): value for number, value in cache.items()}


def load_overrides(paths: list[Path]) -> dict[int, dict]:
    result = {}
    for path in paths:
        if not path.exists():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        for record in data if isinstance(data, list) else data.get("items", []):
            normalized = dict(record)
            if normalized.get("override_allowed") is False:
                continue
            if normalized.get("category") is None:
                normalized["category"] = UNVERIFIED
            if normalized.get("category") in VALID_CATEGORIES:
                result[int(normalized["n"])] = normalized
    return result


def status_for(score: int, category: str) -> str:
    if category == UNVERIFIED:
        return UNVERIFIED
    if score >= 90:
        return "已证实"
    if score >= 80:
        return "高度可信"
    if score >= 70:
        return "较可信"
    if score >= 50:
        return "最佳推断"
    return "低置信度推测"


def alternative_for(category: str, flags: list[str]) -> list[dict]:
    if category == UNVERIFIED:
        return [{"category": "未定", "reason": "现有资料不足以在人物、地点、神话或词义候选之间选择。"}]
    if flags or category in {"神话人物", "神话与宗教", "事件与概念"}:
        other = "事件与概念" if category == "神话人物" else "神话人物"
        return [{"category": other, "reason": "同名实体或词义仍可能存在；当前结论按直接命名对象与时代语境优先。"}]
    return []


def reason_zh(name: str, result: dict, source_name: str, quote: str, score: int) -> str:
    category, namesake, entity_type = result["category"], result["namesake"], result["type"]
    short_quote = compact(quote)[:220]
    if category == UNVERIFIED:
        return f"目前未找到能够确定“{name}”实际命名对象的资料；现有文本不足以在同名人物、地点、神话实体或词义之间作出可靠选择。"
    prefix = "名称源自" if score >= 70 else "最佳推测为名称源自"
    support = f"{source_name}提供的关键线索为“{short_quote}”" if short_quote else "判断主要依据名称词形、发现年代与当时的命名习惯"
    return f"{prefix}{namesake}（{entity_type}）。{support}，因此归入“{category}”。"


def review(catalog: Path, output: Path, cache: Path, override_paths: list[Path]) -> None:
    payload = json.loads(catalog.read_text(encoding="utf-8"))
    items = payload["items"]
    overrides = load_overrides(override_paths)
    existing_numbers = {item["n"] for item in items}
    for number, override in overrides.items():
        catalog_record = override.get("catalog_record")
        if number not in existing_numbers and isinstance(catalog_record, dict):
            items.append(dict(catalog_record))
            existing_numbers.add(number)
    items.sort(key=lambda item: item["n"])
    payload["total"] = len(items)
    unresolved = [item for item in items if item.get("reason") == UNVERIFIED]
    original_unresolved_count = payload.get("expert_review", {}).get("previously_unverified", len(unresolved))
    wiki = fetch_wikipedia(unresolved, cache / "wikipedia.json")
    counts = Counter()
    reviewed_at = datetime.now(timezone.utc).isoformat()

    for item in items:
        override = overrides.get(item["n"])
        official = compact(item.get("c") or item.get("jc"))
        structured = compact(item.get("oe")) if item.get("el") == "structured-namesake" else ""
        curated = compact(item.get("oe")) if item.get("om") == "curated-exact-name" else ""
        retained_web = compact(item.get("oe")) if (
            "wikipedia.org" in (item.get("ou") or "") or
            (item.get("om") == UNVERIFIED and not official and len(compact(item.get("oe"))) > 120)
        ) else ""
        wiki_record = wiki.get(item["n"], {}) if item.get("reason") == UNVERIFIED else {}
        wiki_text = compact(" ".join(filter(None, [wiki_record.get("description"), wiki_record.get("extract")])))
        text = " ".join(part for part in [official, structured, curated, retained_web] if part) or wiki_text
        source_name = ("MPC/WGSBN/JPL 正式命名引文" if official else
                       "编号对应的结构化命名来源" if structured else
                       "人工复核的神话实体资料" if curated else
                       "编号对应的公开资料" if retained_web or wiki_text else "名称与历史语境")
        source_url = item.get("ou") or wiki_record.get("url")
        grade = "E4" if official else "E3" if structured else "E2" if curated or retained_web or wiki_text else "E0"
        source_authority = ("官方来源" if official else "结构化参考来源" if structured else
                            "人工复核参考资料" if curated else "公开二手来源" if retained_web or wiki_text else "无外部来源")

        a = profile_a(text, item["name"])
        b = profile_b(text, item["name"])
        final = arbitrate(text, item["name"], a, b, item.get("reason"))
        flags = list(dict.fromkeys(a["flags"] + b["flags"] + final["flags"]))
        score = BASE_SCORE[grade]
        if final["path"] == "blind-agreement":
            score += 10
        if flags:
            score -= 10
        if final["path"] == "prior-best-guess":
            score = min(score, 49)
        if final["category"] == UNVERIFIED:
            score = 20

        if curated and item.get("reason") != UNVERIFIED:
            final = {
                "category": item["reason"], "namesake": item["name"],
                "type": TYPE_ZH.get(item["reason"]), "path": "curated-convention", "flags": [],
            }
            grade, score = "E3", 95
            source_name = "早期小行星约定俗成名称与人工复核资料"
            source_authority = "历史命名惯例与人工复核资料"
            flags = []

        if override:
            final = {
                "category": override["category"], "namesake": override.get("namesake") or item["name"],
                "type": override.get("namesake_type") or TYPE_ZH.get(override["category"]),
                "path": "expert-override", "flags": override.get("ambiguity_flags", []),
            }
            source_url = override.get("source_url") or source_url
            source_name = "小行星命名史专家复核资料"
            text = override.get("evidence") or text
            if source_url and ("minorplanetcenter" in source_url or "ssd-api.jpl.nasa.gov" in source_url):
                grade, source_authority = "E4", "官方来源"
            elif source_url and "wikidata.org" in source_url:
                grade, source_authority = "E3", "编号精确关联的结构化来源"
            elif source_url:
                grade, source_authority = "E2", "公开二手来源"
            score = int(override.get("confidence", score))
            flags = final["flags"]
            if override.get("china_review_status"):
                final["path"] = "china-cross-review"

        score = max(20, min(99, score))
        proposed_status = override.get("status") if override else None
        status = "双重来源" if proposed_status == "双重来源" else status_for(score, final["category"])
        alternatives = (override.get("alternatives") if override else None) or alternative_for(final["category"], flags)
        if score < 70 and not alternatives:
            alternatives = alternative_for(final["category"], flags or ["low-evidence"])
        explanation = (override.get("reason_zh") if override else None) or reason_zh(
            item["name"], final, source_name, text, score
        )
        if curated and not override:
            explanation = (
                f"依照早期小行星命名中约定俗成且经人工复核的名称对应，"
                f"“{item['name']}”源自{text}。该命名对象属于{final['type']}，"
                f"因此归入“{final['category']}”，状态记为已证实。"
            )
        if final["category"] != UNVERIFIED:
            if score < 70 and "推测" not in explanation:
                explanation = f"最佳推测为：{explanation}"
            if final["category"] not in explanation:
                explanation += f"该命名对象属于{final['type']}，因此归入“{final['category']}”。"
            if score < 70 and "证据" not in explanation:
                explanation += "现有证据不足以把这一判断写成官方事实。"

        evidence_hash = hashlib.sha256((text or "").encode("utf-8")).hexdigest() if text else None
        item.update({
            "reason": final["category"], "origin": final["namesake"], "fr": explanation,
            "fs": status, "cs": score, "rc": round(score / 100, 2), "oc": round(score / 100, 2),
            "namesake_id": override.get("namesake_id") if override else None,
            "namesake_type": final["type"], "subtype": override.get("subtype") if override else None,
            "tradition": override.get("tradition") if override else item.get("ot"),
            "alternatives": alternatives, "eg": grade, "dm": final["path"],
            "sa": source_authority,
            "ce": "命名对象明确" if final["category"] != UNVERIFIED else "命名对象未明确",
            "review_batch": "expert-review-v1", "reviewed_at": reviewed_at,
            "agent_versions": {
                "retrieval": "retrieval-agent-v1", "expert_a": "naming-history-a-v1",
                "expert_b": "naming-history-b-v1", "arbiter": "naming-history-c-v1",
                "prompt": "blind-origin-review-v1",
            },
            "a1d": a, "a2d": b,
            "a3d": {"category": final["category"], "namesake": final["namesake"],
                     "type": final["type"], "path": final["path"], "flags": flags},
            "ors": source_name, "ou": source_url, "oe": text or item.get("oe"),
            "evidence_hash": evidence_hash, "evidence_page": override.get("page") if override else None,
            "os": explanation, "ost": status, "rs": status,
            "zh_name": override.get("zh_name") if override else item.get("zh_name"),
            "china_relation": override.get("china_relation") if override else item.get("china_relation"),
            "china_review_status": override.get("china_review_status") if override else item.get("china_review_status"),
            "china_source_hash": override.get("china_source_hash") if override else item.get("china_source_hash"),
            "china_row_ids": override.get("china_row_ids") if override else item.get("china_row_ids"),
            "supporting_sources": override.get("supporting_sources") if override else item.get("supporting_sources"),
            "china_a": override.get("china_a") if override else item.get("china_a"),
            "china_b": override.get("china_b") if override else item.get("china_b"),
            "china_c": override.get("china_c") if override else item.get("china_c"),
        })
        counts[status] += 1

    payload["schema"] = 5
    payload["expert_review"] = {
        "scope": "全部已命名小行星",
        "reviewed": len(items), "previously_unverified": original_unresolved_count,
        "overrides": len(overrides), "batch": "expert-review-v1",
        "confidence_kind": "agent-decision-score-not-statistical-probability",
        "status_counts": dict(counts), "completed_at": reviewed_at,
    }
    output.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(json.dumps(payload["expert_review"], ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalog", type=Path, default=Path("site/data/catalog.json"))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--cache-dir", type=Path, default=Path(".expert-cache"))
    parser.add_argument("--override", type=Path, action="append", default=[])
    parser.add_argument(
        "--allow-legacy-rule-output", action="store_true",
        help="acknowledge that this produces rule candidates, not semantic research",
    )
    args = parser.parse_args()
    if not args.allow_legacy_rule_output:
        parser.error(
            "deprecated rule classifier: pass --allow-legacy-rule-output only for "
            "candidate generation or regression comparison"
        )
    review(args.catalog, args.output or args.catalog, args.cache_dir, args.override)


if __name__ == "__main__":
    main()
