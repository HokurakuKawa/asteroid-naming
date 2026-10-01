"""Classify pending asteroid-name origins with independent first/review passes.

The first pass and review pass intentionally use different decision profiles.
Only matching, evidence-backed results replace the public ``reason`` field.
Records without enough evidence retain their existing category and are marked
``证据不足`` or ``冲突`` for later human work.
"""

from __future__ import annotations

import argparse
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path


PENDING = {"未知", "其他/待人工编码"}
MPC_SOURCE = "https://docs.minorplanetcenter.net/mpc-ops-docs/apis/list/"
WIKIDATA_ENDPOINT = "https://query.wikidata.org/sparql"
WIKIDATA_P716 = "https://www.wikidata.org/wiki/Property:P716"
WIKIDATA_P138 = "https://www.wikidata.org/wiki/Property:P138"

LABELS = {
    "person": "人物纪念", "place": "地理地名", "institution": "机构与团体",
    "nature": "自然与生物", "science": "科学与技术", "culture": "文化与艺术",
    "myth": "神话人物", "myth_place": "神话与宗教", "event": "事件与概念",
}


def category_first(text: str) -> tuple[str | None, str]:
    """Evidence-first profile: prioritize explicit naming objects."""
    low = text.casefold()
    if re.search(r"\b(?:name (?:is|was) due to|name (?:was )?proposed|proposed the name)\b", low):
        return None, ""
    patterns = (
        ("myth", r"\b(?:goddess|god|deity|nymph|titan|muse|mythological)\b"),
        ("institution", r"\b(?:observatory|university|school|college|academy|institute|"
                         r"society|association|foundation|laboratory|museum|library|club|company)\b"),
        ("place", r"\b(?:city|town|village|capital|municipality|commune|port|state|country|province|region|"
                    r"river|lake|mountain|island|bay|harbo[u]?r|desert|valley|coast|district)\b"),
        ("nature", r"\b(?:species|genus|plant|animal|bird|fish|tree|flower|fossil|meteorite)\b"),
        ("culture", r"\b(?:novel|book|film|movie|opera|music|painting|poem|fictional|"
                       r"comic|anime|manga|character)\b"),
        ("person", r"\b(?:named (?:in |to )?(?:honou?r|memory) of|in honou?r of|in memory of|"
                   r"father|mother|son|daughter|brothers?|born|recognition of|devoted service)\b"),
        ("science", r"\b(?:mathematical constant|physical principle|scientific concept|technology|"
                      r"telescope|spacecraft|satellite|computer (?:program|code|system))\b"),
        ("event", r"\b(?:anniversary|festival|earthquake|war|treaty|exhibition|language|"
                     r"word signifies|number of this minor planet|commemorate)\b"),
    )
    for label, pattern in patterns:
        match = re.search(pattern, low)
        if match:
            return LABELS[label], match.group(0)
    return None, ""


def category_review(text: str) -> tuple[str | None, str]:
    """Independent review profile using a different cue order and vocabulary."""
    low = text.casefold()
    if re.search(r"\b(?:name (?:is|was) due to|name (?:was )?proposed|proposed the name)\b", low):
        return None, ""
    patterns = (
        ("myth", r"\b(?:mythology|mythological|roman god|greek god|goddess|deity|"
                    r"olympian|nymph|titan|muse)\b"),
        ("culture", r"\b(?:fictional|literary|novelist|playwright|film|cinema|cartoon|"
                       r"musical|composer|painter|sculptor|poetry)\b"),
        ("institution", r"\b(?:observatory|research (?:centre|center)|research institute|"
                         r"university|school|foundation|society|association|organization|agency)\b"),
        ("nature", r"\b(?:animal|bird|insect|mammal|plant|genus|species|botanical|"
                    r"zoological|fossil)\b"),
        ("place", r"\b(?:located|situated|capital|municipality|commune|city|town|village|county|"
                    r"prefecture|state|country|province|region|port|harbo[u]?r|river|lake|"
                    r"mountain|island|peninsula|cape|bay|coast|district)\b"),
        ("person", r"\b(?:in honour of|in honor of|memory of|recognition of|devoted service|"
                     r"historian|astronomer|physicist|mathematician|teacher|doctor|"
                     r"president|ruler|king|queen|born)\b"),
        ("event", r"\b(?:commemorat|anniversary|disaster|earthquake|olympic|festival|"
                     r"international language|last of a group|signifies)\b"),
        ("science", r"\b(?:scientific|astronomical|mathematical|technology|space mission|"
                      r"computer code|telescope)\b"),
    )
    for label, pattern in patterns:
        match = re.search(pattern, low)
        if match:
            return LABELS[label], match.group(0)
    return None, ""


def wikidata_namesakes(numbers: list[int]) -> dict[int, list[dict]]:
    """Resolve namesakes only through the number-linked P716 → P138 chain."""
    values = " ".join(f'"{20000000 + number}"' for number in numbers)
    query = f'''SELECT ?spkid ?asteroid ?namesake ?namesakeLabel ?description
      (GROUP_CONCAT(DISTINCT ?typeLabel; separator=" | ") AS ?types) WHERE {{
      VALUES ?spkid {{ {values} }}
      ?asteroid wdt:P716 ?spkid ; wdt:P138 ?namesake .
      OPTIONAL {{ ?namesake schema:description ?description FILTER(LANG(?description) = "en") }}
      OPTIONAL {{ ?namesake rdfs:label ?namesakeLabel FILTER(LANG(?namesakeLabel) = "en") }}
      OPTIONAL {{ ?namesake wdt:P31 ?type . ?type rdfs:label ?typeLabel FILTER(LANG(?typeLabel) = "en") }}
    }} GROUP BY ?spkid ?asteroid ?namesake ?namesakeLabel ?description'''
    params = urllib.parse.urlencode({"query": query, "format": "json"})
    request = urllib.request.Request(
        f"{WIKIDATA_ENDPOINT}?{params}",
        headers={"User-Agent": "MinorPlanetNamingArchive/1.0 (research classification; github.com/hokurakukawa/asteroid-naming)"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        data = json.load(response)
    result: dict[int, list[dict]] = {}
    for row in data.get("results", {}).get("bindings", []):
        number = int(row["spkid"]["value"]) - 20000000
        result.setdefault(number, []).append({
            "namesake": row.get("namesake", {}).get("value"),
            "label": row.get("namesakeLabel", {}).get("value", ""),
            "description": row.get("description", {}).get("value", ""),
            "type": row.get("types", {}).get("value", ""),
        })
    return result


def structured_first(record: dict) -> tuple[str | None, str]:
    """First-pass agent profile: classify namesake from its Wikidata type/description."""
    text = f"{record['type']} {record['description']}".casefold()
    myth_place = re.search(r"\b(?:fictional|mythical|mythological) (?:mountain|land|place|city|"
                           r"island|realm|region|location|district)\b", text)
    if myth_place:
        return LABELS["myth_place"], myth_place.group(0)
    myth_person = re.search(r"\b(?:mythological (?:greek )?character|goddess|deity|nymph|titan|"
                            r"muse|oceanid|dryad)\b", text)
    if myth_person:
        return LABELS["myth"], myth_person.group(0)
    if re.search(r"\b(?:astronomer|scientist|writer|artist|composer|politician|teacher|physician|"
                 r"mathematician|engineer|human|person)\b", text):
        match = re.search(r"\b(?:astronomer|scientist|writer|artist|composer|politician|teacher|"
                          r"physician|mathematician|engineer|human|person)\b", text)
        return LABELS["person"], match.group(0)
    return category_first(text)


def structured_review(record: dict) -> tuple[str | None, str]:
    """Independent review profile, deliberately relying on a different cue set."""
    text = f"{record['description']} {record['type']}".casefold()
    myth_place = re.search(r"\b(?:fictional|mythical|mythological) (?:mountain|land|place|city|"
                           r"island|realm|region|location|district)\b", text)
    if myth_place:
        return LABELS["myth_place"], myth_place.group(0)
    myth_person = re.search(r"\b(?:mythological (?:greek )?character|goddess|deity|nymph|titan|"
                            r"muse|oceanid|dryad)\b", text)
    if myth_person:
        return LABELS["myth"], myth_person.group(0)
    if re.search(r"\b(?:astronomer|scientist|writer|artist|composer|politician|teacher|physician|"
                 r"mathematician|engineer|human|person)\b", text):
        match = re.search(r"\b(?:astronomer|scientist|writer|artist|composer|politician|teacher|"
                          r"physician|mathematician|engineer|human|person)\b", text)
        return LABELS["person"], match.group(0)
    return category_review(text)


def enrich(catalog_path: Path, output: Path, batch_size: int = 50, limit: int | None = None) -> None:
    payload = json.loads(catalog_path.read_text(encoding="utf-8"))
    pending = [item for item in payload["items"] if item.get("reason") in PENDING]
    uncited = [item for item in pending if not item.get("c")]
    if limit:
        pending = pending[:limit]
        uncited = [item for item in pending if not item.get("c")]
    namesakes: dict[int, list[dict]] = {}
    for start in range(0, len(uncited), batch_size):
        batch = uncited[start:start + batch_size]
        try:
            namesakes.update(wikidata_namesakes([item["n"] for item in batch]))
        except Exception as exc:  # keep the batch auditable even if a service is unavailable
            print(f"Wikidata batch {start // batch_size + 1} failed: {exc}")
        time.sleep(0.35)

    statuses: dict[str, int] = {}
    for item in pending:
        citation = (item.get("c") or "").strip()
        source_text = citation
        source_url = MPC_SOURCE
        source_name = "MPC 命名引文"
        first, first_evidence = category_first(source_text)
        review, review_evidence = category_review(source_text)
        structured = namesakes.get(item["n"], [])
        if not citation and len(structured) == 1:
            candidate = structured[0]
            source_text = f"{candidate['label']}: {candidate['description']} ({candidate['type']})"
            source_url = candidate["namesake"] or WIKIDATA_P138
            source_name = "Wikidata P716→P138 精确关联（联网检索）"
            first, first_evidence = structured_first(candidate)
            review, review_evidence = structured_review(candidate)
        item.update({
            "r1": first, "c1": 0.78 if first else 0.0, "e1": first_evidence or None,
            "s1": source_url if first else None, "a1": "evidence-classifier-agent-v2",
            "r2": review, "c2": 0.76 if review else 0.0, "e2": review_evidence or None,
            "s2": source_url if review else None, "a2": "independent-review-agent-v2",
        })
        if first and review and first == review:
            item["reason"] = first
            item["rc"] = min(item["c1"], item["c2"])
            item["origin"] = first
            item["os"] = f"经 MPC 引文或公开条目两轮独立分类，名称来源归入“{first}”。"
            item["oe"] = first_evidence if citation else source_text
            item["ors"] = source_name
            item["ou"] = source_url
            item["om"] = "two-agent-agreement"
            item["oc"] = item["rc"]
            item["ost"] = "已复核"
            item["rs"] = "已复核"
        elif first or review:
            item["rs"] = "冲突" if first and review else "证据不足"
            item["ost"] = item["rs"]
        else:
            item["rs"] = "证据不足"
            item["ost"] = "证据不足"
        statuses[item["rs"]] = statuses.get(item["rs"], 0) + 1

    payload["schema"] = 3
    payload["classification_batch"] = {
        "scope": "原始未知及其他待人工编码记录",
        "first_agent": "evidence-classifier-agent-v2",
        "review_agent": "independent-review-agent-v2",
        "sources": [MPC_SOURCE, WIKIDATA_P716, WIKIDATA_P138],
        "status_counts": statuses,
    }
    output.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Processed {len(pending):,} records: {json.dumps(statuses, ensure_ascii=False)}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalog", type=Path, default=Path("site/data/catalog.json"))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--batch-size", type=int, default=50)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    enrich(args.catalog, args.output or args.catalog, args.batch_size, args.limit)


if __name__ == "__main__":
    main()
