#!/usr/bin/env python3
"""Reclassify every minor-planet name by the language the name comes from.

Proper names are included.  The classifier keeps direct linguistic evidence
separate from cultural/national inference and always records the method and a
confidence score.  Unknown cases are explicit instead of being left blank.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CATALOG = ROOT / "site" / "data" / "catalog.json"

# English cues are intentionally last: the citations themselves are English,
# so only explicit phrases such as "English word/name" may trigger English.
LANGUAGE_TERMS = (
    ("苏格兰盖尔语", ("scottish gaelic",)),
    ("古诺尔斯语", ("old norse",)),
    ("古埃及语", ("ancient egyptian",)),
    ("古希腊语", ("ancient greek",)),
    ("波瓦坦语", ("powhatan",)),
    ("纳瓦霍语", ("navajo",)),
    ("夏威夷语", ("hawaiian",)),
    ("毛利语", ("māori", "maori")),
    ("爱尔兰语", ("irish gaelic", "irish language")),
    ("威尔士语", ("welsh",)),
    ("巴斯克语", ("basque",)),
    ("加泰罗尼亚语", ("catalan",)),
    ("梵语", ("sanskrit",)),
    ("拉丁语", ("latin",)),
    ("希腊语", ("greek",)),
    ("日语", ("japanese",)),
    ("汉语", ("chinese",)),
    ("韩语", ("korean",)),
    ("俄语", ("russian",)),
    ("乌克兰语", ("ukrainian",)),
    ("德语", ("german",)),
    ("法语", ("french",)),
    ("意大利语", ("italian",)),
    ("西班牙语", ("spanish",)),
    ("葡萄牙语", ("portuguese",)),
    ("荷兰语", ("dutch",)),
    ("捷克语", ("czech",)),
    ("斯洛伐克语", ("slovak",)),
    ("波兰语", ("polish",)),
    ("匈牙利语", ("hungarian",)),
    ("罗马尼亚语", ("romanian",)),
    ("保加利亚语", ("bulgarian",)),
    ("克罗地亚语", ("croatian",)),
    ("塞尔维亚语", ("serbian",)),
    ("斯洛文尼亚语", ("slovenian",)),
    ("瑞典语", ("swedish",)),
    ("挪威语", ("norwegian",)),
    ("丹麦语", ("danish",)),
    ("芬兰语", ("finnish",)),
    ("冰岛语", ("icelandic",)),
    ("爱沙尼亚语", ("estonian",)),
    ("拉脱维亚语", ("latvian",)),
    ("立陶宛语", ("lithuanian",)),
    ("土耳其语", ("turkish",)),
    ("波斯语", ("persian", "farsi")),
    ("希伯来语", ("hebrew",)),
    ("阿拉伯语", ("arabic",)),
    ("越南语", ("vietnamese",)),
    ("泰语", ("thai",)),
    ("印度尼西亚语", ("indonesian",)),
    ("马来语", ("malay",)),
    ("霍皮语", ("hopi",)),
    ("爱尔兰语", ("irish",)),
    ("英语", ("english",)),
)

NATIONALITY_LANGUAGE = (
    ("日语", ("japanese", "japan")), ("汉语", ("chinese", "taiwanese", "china", "taiwan")),
    ("韩语", ("korean", "korea")), ("俄语", ("russian", "russia")),
    ("乌克兰语", ("ukrainian", "ukraine")), ("德语", ("german", "germany", "austrian", "austria")),
    ("法语", ("french", "france")), ("意大利语", ("italian", "italy")),
    ("西班牙语", ("spanish", "spain", "mexican", "mexico", "argentine", "argentinian", "argentina", "chilean", "chile", "colombian", "colombia", "peruvian", "peru")),
    ("葡萄牙语", ("portuguese", "portugal", "brazilian", "brazil")), ("荷兰语", ("dutch", "netherlands")),
    ("捷克语", ("czech", "czechia", "czech republic")), ("斯洛伐克语", ("slovak", "slovakia")),
    ("波兰语", ("polish", "poland")), ("匈牙利语", ("hungarian", "hungary")),
    ("罗马尼亚语", ("romanian", "romania")), ("保加利亚语", ("bulgarian", "bulgaria")),
    ("克罗地亚语", ("croatian", "croatia")), ("塞尔维亚语", ("serbian", "serbia")),
    ("斯洛文尼亚语", ("slovenian", "slovenia")), ("瑞典语", ("swedish", "sweden")),
    ("挪威语", ("norwegian", "norway")), ("丹麦语", ("danish", "denmark")),
    ("芬兰语", ("finnish", "finland")), ("冰岛语", ("icelandic", "iceland")),
    ("爱沙尼亚语", ("estonian", "estonia")), ("拉脱维亚语", ("latvian", "latvia")),
    ("立陶宛语", ("lithuanian", "lithuania")), ("希腊语", ("greek", "greece")),
    ("土耳其语", ("turkish", "turkey")), ("波斯语", ("persian", "iranian", "iran")),
    ("希伯来语", ("hebrew", "israeli", "israel")), ("越南语", ("vietnamese", "vietnam")),
    ("泰语", ("thai", "thailand")), ("印度尼西亚语", ("indonesian", "indonesia")),
    ("爱尔兰语", ("irish", "ireland")),
    ("英语", ("english", "england", "american", "united states", "u.s.", "british", "united kingdom", "canadian", "canada", "australian", "australia", "new zealander", "new zealand")),
)

TRADITION_LANGUAGE = (
    ("古希腊语", ("greek mythology", "greek myth", "希腊神话")),
    ("拉丁语", ("roman mythology", "roman myth", "罗马神话")),
    ("古诺尔斯语", ("norse mythology", "norse myth", "北欧神话")),
    ("梵语", ("hindu mythology", "indian mythology", "印度神话", "印度教")),
    ("古埃及语", ("egyptian mythology", "egyptian myth", "埃及神话")),
    ("日语", ("japanese mythology", "japanese legend", "日本神话", "日本传说")),
    ("汉语", ("chinese mythology", "chinese legend", "中国神话", "中国传说")),
    ("夏威夷语", ("hawaiian mythology", "hawaiian legend", "夏威夷神话")),
    ("毛利语", ("māori mythology", "maori mythology", "毛利神话")),
    ("威尔士语", ("welsh mythology", "威尔士神话")),
    ("爱尔兰语", ("irish mythology", "celtic mythology", "凯尔特神话")),
)

EXACT_NAME_LANGUAGE = {
    "china": "英语", "zhongguo": "汉语", "nippon": "日语", "nihon": "日语",
    "deutschland": "德语", "italia": "意大利语", "españa": "西班牙语",
    "espana": "西班牙语", "bharat": "梵语", "kamoʻoalewa": "夏威夷语",
}

# Early names often lack an MPC citation even though their classical forms are
# well established.  Keep this register small and number-specific so modern
# location or discovery metadata cannot leak into the etymology decision.
CURATED_NUMBER_LANGUAGE = {
    1: "拉丁语", 2: "古希腊语", 3: "拉丁语", 4: "拉丁语", 5: "古希腊语",
    6: "古希腊语", 7: "古希腊语", 8: "拉丁语", 9: "古希腊语", 10: "古希腊语",
    11: "古希腊语", 12: "拉丁语", 13: "拉丁语", 14: "古希腊语", 15: "古希腊语",
    16: "古希腊语", 17: "古希腊语", 18: "古希腊语", 19: "拉丁语", 20: "古希腊语",
    21: "拉丁语", 22: "古希腊语", 23: "古希腊语", 24: "古希腊语", 25: "古希腊语",
    26: "拉丁语", 27: "古希腊语", 28: "拉丁语", 29: "古希腊语", 30: "古希腊语",
    31: "古希腊语", 32: "拉丁语", 33: "古希腊语", 34: "古希腊语", 35: "古希腊语",
    36: "古希腊语", 37: "拉丁语", 38: "古希腊语", 39: "拉丁语", 40: "古希腊语",
    41: "古希腊语", 42: "古埃及语", 43: "古希腊语", 44: "古希腊语", 46: "古希腊语",
    47: "古希腊语", 48: "古希腊语", 49: "拉丁语",
}

def corpus(item: dict) -> str:
    # Exclude generated Chinese summaries (fr/os): they paraphrase earlier
    # judgements and must not become circular linguistic evidence.
    return " ".join(str(item.get(key) or "") for key in ("c", "jc", "oe", "origin", "tradition", "ot"))


def find_explicit_language(text: str) -> tuple[str, str] | None:
    low = text.casefold()
    matches: list[tuple[int, str, str]] = []
    for language, terms in LANGUAGE_TERMS:
        for term in terms:
            if term not in low:
                continue
            escaped = re.escape(term)
            patterns = (
                rf"\b(?:the |a |an )?{escaped}\s+(?:word|term|phrase|expression|name\s+(?:meaning|for))\b",
                rf"\b(?:word|term|phrase|expression|name)\s+(?:in|from)\s+(?:the\s+)?{escaped}\b",
                rf"\b(?:derived|derives|borrowed|translated|translation)\b.{{0,55}}\b{escaped}\b",
                rf"\bin\s+(?:the\s+)?{escaped}\s+(?:language|dialect)\b",
                rf"\b{escaped}\s+for\b",
                rf"\bmeans?\b.{{0,80}}\bin\s+{escaped}\b",
                rf"\bof\s+{escaped}\s+origin\b",
            )
            found = None
            for pattern in patterns:
                match = re.search(pattern, low, re.I)
                if match and (found is None or match.start() < found.start()):
                    found = match
            if found:
                matches.append((found.start(), language, text[max(0, found.start() - 70):found.end() + 100].strip()))
    if not matches:
        return None
    matches.sort()
    _, language, evidence = matches[0]
    return language, evidence


def find_tradition_language(item: dict, text: str) -> tuple[str, str] | None:
    if item.get("reason") not in {"神话人物", "神话与宗教"}:
        return None
    low = text.casefold()
    for language, terms in TRADITION_LANGUAGE:
        for term in terms:
            if term.casefold() in low:
                return language, f"神话或传统证据：{term}"
    return None


def find_cultural_language(item: dict, text: str) -> tuple[str, str] | None:
    if item.get("reason") not in {"人物纪念", "机构与团体"}:
        return None
    low = text.casefold()
    # These are deliberately labelled as cultural-language inferences rather
    # than direct etymologies.  This includes people: the user's revised rule
    # explicitly asks that personal names be classified too.
    for language, terms in NATIONALITY_LANGUAGE:
        for term in terms:
            for match in re.finditer(rf"\b{re.escape(term)}\b", low):
                window_start = max(0, match.start() - 90)
                window_end = match.end() + 110
                window = low[window_start:window_end]
                citation_language_only = re.search(
                    rf"\b(?:citation|text|description|entry|source)\b.{{0,35}}\b(?:written\s+)?in\s+(?:the\s+)?{re.escape(term)}\b|"
                    rf"\bwritten\s+in\s+(?:the\s+)?{re.escape(term)}\b",
                    window,
                    re.I,
                )
                if citation_language_only:
                    continue
                return language, text[window_start:window_end].strip()
    return None


def classify(item: dict) -> dict:
    text = corpus(item)
    explicit = find_explicit_language(text)
    if explicit:
        language, evidence = explicit
        return {"language": language, "confidence": 0.98, "method": "citation-explicit-language", "evidence": evidence}

    curated_number = CURATED_NUMBER_LANGUAGE.get(item.get("n"))
    if curated_number:
        return {
            "language": curated_number, "confidence": 0.95, "method": "curated-early-name-etymology",
            "evidence": f"早期名称人工校订：({item['n']}) {item.get('name')}",
        }

    tradition = find_tradition_language(item, text)
    if tradition:
        language, evidence = tradition
        return {"language": language, "confidence": 0.9, "method": "myth-tradition", "evidence": evidence}

    exact = EXACT_NAME_LANGUAGE.get(str(item.get("name") or "").casefold())
    if exact:
        return {"language": exact, "confidence": 0.9, "method": "curated-name-form", "evidence": f"名称形式：{item['name']}"}

    cultural = find_cultural_language(item, text)
    if cultural:
        language, evidence = cultural
        return {"language": language, "confidence": 0.72, "method": "namesake-cultural-language", "evidence": evidence}

    return {
        "language": "无法确定", "confidence": 0.0, "method": "insufficient-name-language-evidence",
        "evidence": "现有命名引文与名称形式不足以可靠确定名称来源语言。",
    }


def reclassify(payload: dict) -> dict:
    language_counts: Counter[str] = Counter()
    method_counts: Counter[str] = Counter()
    for item in payload["items"]:
        result = classify(item)
        item["lang"] = result["language"]
        item["lc"] = result["confidence"]
        item["le"] = result["evidence"]
        item["language_method"] = result["method"]
        item["language_review_status"] = "未确定" if result["language"] == "无法确定" else (
            "直接证据" if result["method"] == "citation-explicit-language" else "推定"
        )
        if item.get("reason") == "人物纪念":
            item["lex"] = "人名或姓氏（按名称来源语言归类）"
        elif result["language"] == "无法确定":
            item["lex"] = "专名或词源待考证"
        else:
            item["lex"] = "名称来源语言已归类"
        language_counts[result["language"]] += 1
        method_counts[result["method"]] += 1

    payload["schema"] = max(int(payload.get("schema") or 0), 6)
    payload["language_review"] = {
        "scope": "全部已命名小行星，包含人名、姓氏、地名、机构名及普通词",
        "standard": "名称本身源自哪种语言；不得把引文语言直接当作名称来源语言",
        "method_counts": dict(method_counts),
        "language_counts": dict(language_counts),
        "confidence_kind": "rule-based evidence score, not statistical probability",
    }
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    payload = json.loads(args.catalog.read_text(encoding="utf-8"))
    result = reclassify(payload)
    destination = args.output or args.catalog
    destination.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(json.dumps(result["language_review"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
