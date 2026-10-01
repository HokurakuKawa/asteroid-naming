"""Add auditable name-origin judgements to the static asteroid catalog.

The script never invents a source. Records with an MPC citation are classified
from that citation; records without one stay pending unless they appear in the
small, reviewed mythology register below.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


MPC_LIST_API = "https://docs.minorplanetcenter.net/mpc-ops-docs/apis/list/"
MPC_NAMES_LIST = "https://www.minorplanetcenter.net/iau/lists/MPNames.html"

# Early minor planets have no citation in the current MPC export. These entries
# are deliberately small and reviewed instead of being inferred from spelling.
CURATED_MYTH = {
    1: ("罗马神话中的农业与谷物女神刻瑞斯（Ceres）", "罗马神话"),
    2: ("希腊神话中的帕拉斯·雅典娜（Pallas Athena）", "希腊神话"),
    3: ("罗马神话中的朱诺女神（Juno）", "罗马神话"),
    4: ("罗马神话中的灶火女神维斯塔（Vesta）", "罗马神话"),
    5: ("希腊神话中的正义女神阿斯特赖亚（Astraea）", "希腊神话"),
    6: ("希腊神话中的青春女神赫柏（Hebe）", "希腊神话"),
    7: ("希腊神话中的彩虹女神伊里斯（Iris）", "希腊神话"),
    8: ("罗马神话中的花神芙洛拉（Flora）", "罗马神话"),
    9: ("希腊神话中的智慧女神、泰坦女神墨提斯（Metis）", "希腊神话"),
    10: ("希腊神话中的健康女神许癸厄亚（Hygiea）", "希腊神话"),
    11: ("希腊神话中的塞壬帕耳忒诺珀（Parthenope）", "希腊神话"),
    12: ("罗马神话中的胜利女神维多利亚（Victoria）", "罗马神话"),
    13: ("罗马神话中的宁芙埃杰里亚（Egeria）", "罗马神话"),
    14: ("希腊神话中的和平女神厄瑞涅（Irene）", "希腊神话"),
    15: ("希腊神话中的秩序女神欧诺弥亚（Eunomia）", "希腊神话"),
    16: ("希腊神话中的普绪克（Psyche）", "希腊神话"),
    17: ("希腊神话中的海洋女神忒提斯（Thetis）", "希腊神话"),
    18: ("希腊神话中的悲剧缪斯墨尔波墨涅（Melpomene）", "希腊神话"),
    19: ("罗马神话中的命运女神福尔图娜（Fortuna）", "罗马神话"),
    22: ("希腊神话中的史诗缪斯卡利俄佩（Kalliope）", "希腊神话"),
    23: ("希腊神话中的缪斯塔利亚（Thalia）", "希腊神话"),
    24: ("希腊神话中的正义女神、泰坦女神忒弥斯（Themis）", "希腊神话"),
    26: ("罗马神话中的冥后普罗塞耳皮娜（Proserpina）", "罗马神话"),
    27: ("希腊神话中的抒情诗缪斯欧忒耳佩（Euterpe）", "希腊神话"),
    28: ("罗马神话中的战争女神贝罗娜（Bellona）", "罗马神话"),
    29: ("希腊神话中的海后安菲特里忒（Amphitrite）", "希腊神话"),
    30: ("希腊神话中的天文学缪斯乌拉尼亚（Urania）", "希腊神话"),
    580: ("希腊神话中的月亮女神塞勒涅（Selene）", "希腊神话"),
}

MYTHIC_PERSON = re.compile(
    r"\b(?:god|goddess|deity|divine being|nymph|nereid|titan(?:ess)?|muse|"
    r"demigod|centaur|siren|mythological (?:figure|hero|heroine|king|queen)|"
    r"hero(?:ine)? in (?:greek|roman|norse|egyptian|hindu|japanese|chinese|"
    r"hawaiian|polynesian|celtic|slavic|mesopotamian) mythology)\b",
    re.IGNORECASE,
)
MYTH_CONTEXT = re.compile(
    r"\b(?:greek|roman|norse|egyptian|hindu|japanese|chinese|hawaiian|"
    r"polynesian|celtic|slavic|mesopotamian) (?:myth|mythology|legend)\b|"
    r"\bin (?:ancient )?mythology\b",
    re.IGNORECASE,
)
PLACE_SUBJECT = re.compile(
    r"^(?:\([^)]*\)\s*)?(?:(?:the )?(?:city|town|village|mountain|river|lake|"
    r"island|province|municipality|observatory|region)\b|.{0,60}\bis (?:an? |the )?"
    r"(?:city|town|village|mountain|river|lake|island|province|municipality|"
    r"observatory|region)\b)",
    re.IGNORECASE,
)


def classify(record: dict) -> dict:
    citation = (record.get("c") or "").strip()
    number = record.get("n")
    current = record.get("reason") or "未知"

    if number in CURATED_MYTH:
        description, tradition = CURATED_MYTH[number]
        return {
            "reason": "神话人物",
            "origin": "神话人物",
            "origin_summary": f"名称源自{description}。",
            "origin_evidence": description,
            "origin_source": "人工复核的神话实体表",
            "origin_url": MPC_NAMES_LIST,
            "origin_method": "curated-exact-name",
            "origin_tradition": tradition,
            "origin_confidence": 0.88,
            "origin_status": "已判定",
        }

    myth_match = MYTHIC_PERSON.search(citation)
    contextual_hero = MYTH_CONTEXT.search(citation) and re.search(
        r"\b(?:hero|heroine|king|queen|prince|princess)\b", citation, re.IGNORECASE
    )
    place_subject = PLACE_SUBJECT.search(citation[:240])
    if citation and (myth_match or contextual_hero) and not place_subject:
        evidence = (myth_match or contextual_hero).group(0)
        return {
            "reason": "神话人物",
            "origin": "神话人物",
            "origin_summary": "依据 MPC 命名引文，该名称直接来自神话或传说中的人物。",
            "origin_evidence": evidence,
            "origin_source": "MPC 命名引文",
            "origin_url": MPC_LIST_API,
            "origin_method": "citation-explicit-mythic-person",
            "origin_tradition": None,
            "origin_confidence": 0.96,
            "origin_status": "已判定",
        }

    if citation:
        return {
            "reason": current,
            "origin": current,
            "origin_summary": f"依据 MPC 命名引文，名称来源归入“{current}”。",
            "origin_evidence": "参见上方 MPC 命名引文",
            "origin_source": "MPC 命名引文",
            "origin_url": MPC_LIST_API,
            "origin_method": "mpc-citation-plus-existing-classification",
            "origin_tradition": None,
            "origin_confidence": record.get("rc") or 0.7,
            "origin_status": "已判定" if current != "未知" else "待复核",
        }

    return {
        "reason": current,
        "origin": current,
        "origin_summary": "当前 MPC 数据未提供命名引文，尚待权威来源核实。",
        "origin_evidence": None,
        "origin_source": "MPC 数据（无命名引文）",
        "origin_url": MPC_LIST_API,
        "origin_method": "no-citation",
        "origin_tradition": None,
        "origin_confidence": 0.0,
        "origin_status": "待复核",
    }


def enrich(source: Path, destination: Path) -> None:
    payload = json.loads(source.read_text(encoding="utf-8"))
    for record in payload["items"]:
        judgement = classify(record)
        record["reason"] = judgement.pop("reason")
        if record["reason"] == "神话人物":
            record["rc"] = judgement["origin_confidence"]
        record.update({
            "origin": judgement["origin"],
            "os": judgement["origin_summary"],
            "oe": judgement["origin_evidence"],
            "ors": judgement["origin_source"],
            "ou": judgement["origin_url"],
            "om": judgement["origin_method"],
            "ot": judgement["origin_tradition"],
            "oc": judgement["origin_confidence"],
            "ost": judgement["origin_status"],
        })
    payload["schema"] = 2
    destination.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )
    counts: dict[str, int] = {}
    for record in payload["items"]:
        counts[record["reason"]] = counts.get(record["reason"], 0) + 1
    print(f"Enriched {len(payload['items']):,} records")
    print(json.dumps(counts, ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    enrich(args.source, args.output or args.source)


if __name__ == "__main__":
    main()
