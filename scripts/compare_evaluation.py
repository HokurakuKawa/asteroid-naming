"""Compare legacy catalog results with the blind semantic review set."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def norm(value: object) -> str:
    return re.sub(r"\W+", "", str(value or "").casefold())


def contains_same_entity(old: object, new: object) -> bool | None:
    if new is None:
        return None
    a, b = norm(old), norm(new)
    return bool(a and b and (a in b or b in a))


def compare(catalog: dict, references: dict) -> dict:
    old = {item["n"]: item for item in catalog["items"]}
    rows = []
    metrics = {split: Counter() for split in ("development", "holdout", "all")}
    for ref in references["records"]:
        legacy = old[ref["n"]]
        object_ok = contains_same_entity(legacy.get("origin"), ref["direct_namesake"])
        category_ok = legacy.get("reason") == ref["primary_category"]
        expected_lang = ref["language"]["direct_name_form"] or "无法确定"
        language_ok = legacy.get("lang") == expected_lang
        unsupported_confirmed = legacy.get("fs") == "已证实" and any(
            ref["evidence_status"][key] != "直接证据支持" for key in ("namesake", "category")
        )
        reasons = []
        if object_ok is False: reasons.append("直接命名对象不符或旧对象过于笼统")
        if not category_ok: reasons.append("主类别不符")
        if not language_ok: reasons.append("语言结论不符或把文化背景当成直接语言")
        if unsupported_confirmed: reasons.append("缺少直接证据却标为已证实")
        row = {
            "n": ref["n"], "name": ref["name"], "split": ref["split"],
            "legacy": {"namesake": legacy.get("origin"), "category": legacy.get("reason"),
                       "language": legacy.get("lang"), "status": legacy.get("fs"),
                       "method": legacy.get("dm") or legacy.get("om")},
            "new_semantic_review": {"namesake": ref["direct_namesake"],
                                    "category": ref["primary_category"],
                                    "language": ref["language"],
                                    "evidence_status": ref["evidence_status"],
                                    "explanation_zh": ref["explanation_zh"]},
            "checks": {"object_correct": object_ok, "category_correct": category_ok,
                       "language_correct": language_ok,
                       "unsupported_confirmed": unsupported_confirmed},
            "error_reasons": reasons,
            "key_quote": ref["key_quote"], "sources": ref["sources"],
        }
        rows.append(row)
        for split in (ref["split"], "all"):
            m = metrics[split]
            m["records"] += 1
            if object_ok is not None:
                m["object_scored"] += 1; m["object_correct"] += int(object_ok)
            m["category_correct"] += int(category_ok)
            m["language_correct"] += int(language_ok)
            m["unsupported_confirmed"] += int(unsupported_confirmed)

    summary = {}
    for split, m in metrics.items():
        summary[split] = dict(m)
        summary[split]["object_accuracy"] = round(m["object_correct"] / m["object_scored"], 4) if m["object_scored"] else None
        summary[split]["category_accuracy"] = round(m["category_correct"] / m["records"], 4)
        summary[split]["language_accuracy"] = round(m["language_correct"] / m["records"], 4)
    return {"schema_version": 1, "summary": summary,
            "warning": "The new semantic review is the provisional reference draft itself; do not report its self-score as independent accuracy.",
            "rows": rows}


def markdown_report(result: dict) -> str:
    overall = result["summary"]["all"]
    lines = [
        "# 60 条盲审样本：旧结果与语义参考稿",
        "",
        "> 新语义稿同时是本轮参考答案草案，不能把它对自身的符合率当作独立准确率。",
        "",
        "## 旧结果指标",
        "",
        f"- 命名对象：{overall['object_correct']}/{overall['object_scored']}（{overall['object_accuracy']:.1%}）",
        f"- 主类别：{overall['category_correct']}/{overall['records']}（{overall['category_accuracy']:.1%}）",
        f"- 语言：{overall['language_correct']}/{overall['records']}（{overall['language_accuracy']:.1%}）",
        f"- 缺少直接证据却标为已证实：{overall['unsupported_confirmed']} 条",
        "",
        "## 逐条对比",
        "",
        "| 编号与名称 | 旧结果 | 新语义稿 | 证据状态 | 错误原因 |",
        "|---|---|---|---|---|",
    ]
    for row in result["rows"]:
        legacy = row["legacy"]
        new = row["new_semantic_review"]
        status = new["evidence_status"]
        old_text = f"对象：{legacy['namesake']}<br>类别：{legacy['category']}<br>语言：{legacy['language']}<br>状态：{legacy['status']}"
        new_text = f"对象：{new['namesake']}<br>类别：{new['category']}<br>语言：{new['language']['direct_name_form'] or '无法确定'}"
        status_text = f"对象：{status['namesake']}<br>类别：{status['category']}<br>语言：{status['language']}"
        errors = "；".join(row["error_reasons"]) or "本轮未发现"
        lines.append(f"| ({row['n']}) {row['name']} | {old_text} | {new_text} | {status_text} | {errors} |")
    lines.extend(["", "完整关键原文、来源支持主张与结构化字段见 `legacy_vs_semantic_60.json`。", ""])
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalog", type=Path, default=ROOT / "site" / "data" / "catalog.json")
    parser.add_argument("--reference", type=Path, default=ROOT / "data" / "evaluation" / "reference_answers_60.json")
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "evaluation" / "legacy_vs_semantic_60.json")
    parser.add_argument("--report", type=Path, default=ROOT / "data" / "evaluation" / "evaluation_report_60.md")
    args = parser.parse_args()
    result = compare(json.loads(args.catalog.read_text(encoding="utf-8")),
                     json.loads(args.reference.read_text(encoding="utf-8")))
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    args.report.write_text(markdown_report(result), encoding="utf-8")
    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
