"""Supplement unresolved name records with JPL and finalize every pending category.

The script queries JPL only when the catalog has no MPC/WGSBN citation. Each
successful JPL response is cached by minor-planet number. Classification uses
two independent profiles plus a conservative deterministic arbiter. Records
without sufficient evidence are finalized as ``来源未考证``.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

try:
    from .classify_pending_with_review import (
        MPC_SOURCE, PENDING, WIKIDATA_P138, category_first, category_review,
        structured_first, structured_review, wikidata_namesakes,
    )
except ImportError:  # direct script execution
    from classify_pending_with_review import (
        MPC_SOURCE, PENDING, WIKIDATA_P138, category_first, category_review,
        structured_first, structured_review, wikidata_namesakes,
    )


JPL_API = "https://ssd-api.jpl.nasa.gov/sbdb.api"
JPL_DOCS = "https://ssd-api.jpl.nasa.gov/doc/sbdb.html"
FINAL_UNVERIFIED = "来源未考证"


def jpl_url(number: int) -> str:
    return f"{JPL_API}?{urllib.parse.urlencode({'des': number, 'discovery': 1, 'raw-citation': 1, 'no-orbit': 1})}"


def validate_jpl(number: int, data: dict) -> None:
    obj = data.get("object") or {}
    if str(obj.get("des")) != str(number):
        raise ValueError(f"JPL number mismatch: requested {number}, received {obj.get('des')}")
    if not obj.get("spkid") or not str(obj["spkid"]).isdigit():
        raise ValueError(f"JPL response for {number} has no numeric SPK-ID")
    if obj.get("kind") != "an":
        raise ValueError(f"JPL response for {number} is not a numbered asteroid")
    if not (data.get("signature") or {}).get("version"):
        raise ValueError(f"JPL response for {number} has no API version")
    if "discovery" not in data:
        raise ValueError(f"JPL response for {number} has no discovery section")


def fetch_jpl(number: int, cache_dir: Path, retries: int = 4) -> tuple[int, dict | None, str | None]:
    cache_path = cache_dir / f"{number}.json"
    if cache_path.exists():
        try:
            data = json.loads(cache_path.read_text(encoding="utf-8"))
            validate_jpl(number, data)
            return number, data, None
        except (ValueError, json.JSONDecodeError):
            pass

    request = urllib.request.Request(
        jpl_url(number),
        headers={"User-Agent": "MinorPlanetNamingArchive/1.0 (offline research build)"},
    )
    last_error = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                data = json.load(response)
            validate_jpl(number, data)
            cache_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            time.sleep(0.15)
            return number, data, None
        except urllib.error.HTTPError as exc:
            last_error = str(exc)
            if exc.code in {400, 405}:
                break
            retry_after = exc.headers.get("Retry-After")
            if attempt + 1 < retries:
                time.sleep(float(retry_after) if retry_after else (1, 2, 4, 8)[min(attempt, 3)])
        except (urllib.error.URLError, TimeoutError, ssl.SSLError, ValueError, json.JSONDecodeError) as exc:
            last_error = str(exc)
            if attempt + 1 < retries:
                time.sleep((1, 2, 4, 8)[min(attempt, 3)])
    return number, None, last_error


def strong_arbiter(text: str, first: str | None, review: str | None) -> tuple[str | None, str]:
    """Resolve conflicts only when the naming object is explicit in the evidence."""
    low = text.casefold()
    rules = (
        ("神话人物", r"\b(?:mythological|mythology|goddess|deity|greek god|roman god|nymph|titan|muse)\b"),
        ("地理地名", r"\b(?:city|town|village|capital|municipality|port|harbo[u]?r|state|country|"
                   r"province|region|district|river|lake|mountain|island|peninsula|cape|bay|coast)\b"),
        ("机构与团体", r"\b(?:observatory|university|college|academy|institute|society|association|"
                   r"foundation|laboratory|museum|library|club|company|organization)\b"),
        ("自然与生物", r"\b(?:species|genus|plant|animal|bird|fish|tree|flower|fossil|meteorite)\b"),
        ("文化与艺术", r"\b(?:fictional character|novel|book|film|movie|opera|painting|poem|comic|"
                   r"anime|manga)\b"),
        ("人物纪念", r"\b(?:in honou?r of|in memory of|recognition of|devoted service|born|"
                   r"astronomer|scientist|historian|physicist|mathematician|teacher|doctor|"
                   r"engineer|composer|writer|artist)\b"),
        ("事件与概念", r"\b(?:anniversary|festival|earthquake|treaty|exhibition|commemorates? the event|"
                   r"word (?:means|signifies)|concept)\b"),
        ("科学与技术", r"\b(?:mathematical constant|physical principle|scientific concept|spacecraft|"
                   r"space mission|telescope|computer (?:program|code|system))\b"),
    )
    for category, pattern in rules:
        match = re.search(pattern, low)
        if match:
            return category, match.group(0)
    if first and first == review:
        return first, "双轮一致"
    return None, "无足够明确的命名对象"


def process(catalog: Path, output: Path, cache_dir: Path, workers: int, limit: int | None) -> None:
    payload = json.loads(catalog.read_text(encoding="utf-8"))
    previous_batch = payload.get("classification_batch")
    pending = [item for item in payload["items"] if item.get("reason") in PENDING]
    if limit:
        pending = pending[:limit]
    uncited = [item for item in pending if not (item.get("c") or "").strip()]
    cache_dir.mkdir(parents=True, exist_ok=True)

    jpl: dict[int, dict] = {}
    failures: dict[int, str] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(workers, 3))) as executor:
        jobs = [executor.submit(fetch_jpl, item["n"], cache_dir) for item in uncited]
        for index, job in enumerate(concurrent.futures.as_completed(jobs), 1):
            number, data, error = job.result()
            if data:
                jpl[number] = data
            else:
                failures[number] = error or "unknown error"
            if index % 100 == 0 or index == len(jobs):
                print(f"JPL {index}/{len(jobs)}; failures={len(failures)}", flush=True)

    namesakes: dict[int, list[dict]] = {}
    needs_namesakes = []
    for item in pending:
        jpl_citation = (((jpl.get(item["n"]) or {}).get("discovery") or {}).get("citation") or "").strip()
        evidence = (item.get("c") or "").strip() or jpl_citation
        first, _ = category_first(evidence)
        review, _ = category_review(evidence)
        if not (first and review and first == review):
            needs_namesakes.append(item)
    for start in range(0, len(needs_namesakes), 50):
        batch = needs_namesakes[start:start + 50]
        for attempt in range(3):
            try:
                namesakes.update(wikidata_namesakes([item["n"] for item in batch]))
                break
            except Exception as exc:
                if attempt == 2:
                    print(f"Wikidata batch {start // 50 + 1} failed: {exc}", flush=True)
                else:
                    time.sleep(1.5 * (attempt + 1))
        time.sleep(0.35)

    counts: dict[str, int] = {}
    now = datetime.now(timezone.utc).isoformat()
    for item in pending:
        number = item["n"]
        data = jpl.get(number)
        discovery = (data or {}).get("discovery") or {}
        obj = (data or {}).get("object") or {}
        jpl_citation = (discovery.get("citation") or "").strip()
        item.update({
            "jqs": "ok" if data else ("error" if number in failures else "skipped-existing-citation"),
            "jdes": obj.get("des"), "jspk": obj.get("spkid"), "jc": jpl_citation or None,
            "jcr": discovery.get("cref"), "ju": jpl_url(number), "jv": ((data or {}).get("signature") or {}).get("version"),
            "jhash": hashlib.sha256(json.dumps(data, sort_keys=True).encode("utf-8")).hexdigest() if data else None,
            "jft": now if data else None,
        })

        citation = (item.get("c") or "").strip()
        source_text = citation or jpl_citation
        source_name = "MPC/WGSBN 命名引文" if citation else "JPL IAU 命名引文"
        source_url = MPC_SOURCE if citation else jpl_url(number)
        evidence_level = "official-citation" if source_text else "none"
        first, first_evidence = category_first(source_text)
        review, review_evidence = category_review(source_text)

        structured = namesakes.get(number, [])
        if structured and not (first and review and first == review):
            decisions = [(structured_first(record), structured_review(record)) for record in structured]
            categories = {first_result[0] for first_result, review_result in decisions
                          if first_result[0] and first_result[0] == review_result[0]}
            all_agree = len(categories) == 1 and all(
                first_result[0] and first_result[0] == review_result[0]
                for first_result, review_result in decisions
            )
            if all_agree:
                first = review = next(iter(categories))
                first_evidence = " | ".join(first_result[1] for first_result, _ in decisions)
                review_evidence = " | ".join(review_result[1] for _, review_result in decisions)
                source_text = " ; ".join(
                    f"{record['label']}: {record['description']} ({record['type']})" for record in structured
                )
                source_name = "Wikidata P716→P138 编号精确关联"
                source_url = structured[0]["namesake"] if len(structured) == 1 else WIKIDATA_P138
                evidence_level = "structured-namesake"

        final, arbiter_evidence = strong_arbiter(source_text, first, review)
        if first and review and first == review:
            final = first
            decision = "双轮一致"
            confidence = 0.90 if evidence_level == "official-citation" else 0.82
        elif final:
            decision = "第三轮裁决"
            confidence = 0.84 if evidence_level == "official-citation" else 0.76
        else:
            final = FINAL_UNVERIFIED
            decision = "来源未考证"
            confidence = 0.0

        item.update({
            "r1": first, "c1": 0.84 if first else 0.0, "e1": first_evidence or None,
            "s1": source_url if first else None, "a1": "evidence-classifier-agent-v3",
            "r2": review, "c2": 0.82 if review else 0.0, "e2": review_evidence or None,
            "s2": source_url if review else None, "a2": "independent-review-agent-v3",
            "r3": final, "c3": confidence, "e3": arbiter_evidence, "a3": "evidence-arbiter-agent-v1",
            "reason": final, "rc": confidence, "origin": final,
            "os": (f"依据{source_name}完成分类，最终归入“{final}”。" if final != FINAL_UNVERIFIED
                   else "MPC、JPL 与编号精确关联的公开资料均未提供足够明确的命名来源。"),
            "oe": source_text or None, "ors": source_name if source_text else "JPL/MPC/Wikidata 检索",
            "ou": source_url if source_text else JPL_DOCS, "om": decision,
            "oc": confidence, "ost": "已复核" if final != FINAL_UNVERIFIED else "来源未考证",
            "rs": "已复核" if final != FINAL_UNVERIFIED else "来源未考证",
            "el": evidence_level,
        })
        counts[item["rs"]] = counts.get(item["rs"], 0) + 1

    for item in payload["items"]:
        if not item.get("el"):
            if item.get("c"):
                item["el"] = "official-citation"
            elif item.get("ou") and "wikidata.org" in item["ou"]:
                item["el"] = "structured-namesake"
            elif item.get("oe"):
                item["el"] = "curated-or-derived"
            else:
                item["el"] = "none"
        item["ost"] = item.get("ost") or "已判定"
        item["rs"] = item.get("rs") or item["ost"]

    payload["schema"] = 4
    if pending:
        payload["classification_batch"] = {
            "scope": "全部原始未知及其他待人工编码记录",
            "processed": len(pending), "jpl_queried": len(uncited), "jpl_failures": len(failures),
            "first_agent": "evidence-classifier-agent-v3",
            "review_agent": "independent-review-agent-v3",
            "arbiter_agent": "evidence-arbiter-agent-v1",
            "sources": [MPC_SOURCE, JPL_DOCS, WIKIDATA_P138],
            "status_counts": counts, "completed_at": now,
        }
    else:
        payload["classification_batch"] = previous_batch or {}
    payload["classification_batch"]["all_records_finalized"] = len(payload["items"])
    payload["classification_batch"]["unresolved_legacy_categories"] = sum(
        item.get("reason") in PENDING for item in payload["items"]
    )
    output.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(json.dumps(payload["classification_batch"], ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalog", type=Path, default=Path("site/data/catalog.json"))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--cache-dir", type=Path, default=Path(".jpl-cache"))
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    process(args.catalog, args.output or args.catalog, args.cache_dir, args.workers, args.limit)


if __name__ == "__main__":
    main()
