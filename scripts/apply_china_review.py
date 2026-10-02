#!/usr/bin/env python3
"""Apply the reviewed China-name overlay without reprocessing unrelated rows."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path


def apply(catalog_path: Path, overrides_path: Path, output_path: Path) -> dict:
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    records = json.loads(overrides_path.read_text(encoding="utf-8"))
    by_number = {int(item["n"]): item for item in catalog["items"]}
    applied = newly_added = 0

    for override in records:
        if not override.get("override_allowed"):
            continue
        number = int(override["n"])
        if number not in by_number:
            seed = override.get("catalog_record")
            if not isinstance(seed, dict):
                raise ValueError(f"missing catalog_record for new object {number}")
            by_number[number] = dict(seed)
            newly_added += 1
        item = by_number[number]
        category = override["category"]
        confidence = int(override["confidence"])
        status = override["status"]
        official = bool(override.get("official_citation"))
        evidence = override.get("evidence") or override.get("official_citation") or override.get("page_summary")
        item.update({
            "reason": category, "origin": override.get("namesake") or item.get("name"),
            "fr": override["reason_zh"], "fs": status, "cs": confidence,
            "rc": round(confidence / 100, 2), "oc": round(confidence / 100, 2),
            "namesake_type": override.get("namesake_type"),
            "alternatives": override.get("alternatives", []),
            "eg": "E4" if official else "E2", "dm": "china-cross-review",
            "sa": "官方来源" if official else "中文二手索引辅助来源",
            "ce": "命名对象明确" if category != "来源未考证" else "命名对象未明确",
            "review_batch": "china-name-cross-review-v1",
            "reviewed_at": override.get("reviewed_at"),
            "agent_versions": {
                "retrieval": "china-jpl-retrieval-v1", "expert_a": "china-name-expert-a-v1",
                "expert_b": "china-name-expert-b-v1", "arbiter": "china-name-arbiter-v1",
                "prompt": "china-name-cross-review-v1",
            },
            "ors": "MPC/WGSBN/JPL 正式命名引文" if official else "孙国佑中文名单辅助索引",
            "ou": override.get("source_url"), "oe": evidence,
            "evidence_hash": hashlib.sha256((evidence or "").encode("utf-8")).hexdigest() if evidence else None,
            "os": override["reason_zh"], "ost": status, "rs": status,
            "zh_name": override.get("zh_name"),
            "china_relation": override.get("china_relation"),
            "china_review_status": override.get("china_review_status"),
            "china_source_hash": override.get("china_source_hash"),
            "china_row_ids": override.get("china_row_ids"),
            "supporting_sources": override.get("supporting_sources"),
            "china_a": override.get("china_a"), "china_b": override.get("china_b"),
            "china_c": override.get("china_c"),
        })
        applied += 1

    catalog["items"] = sorted(by_number.values(), key=lambda item: int(item["n"]))
    catalog["total"] = len(catalog["items"])
    review = catalog.setdefault("expert_review", {})
    review["reviewed"] = len(catalog["items"])
    review["china_name_cross_review"] = {
        "source": "https://sunguoyou.lamost.org/chinaname.html",
        "page_unique_numbers": len({int(r["page_number"]) for r in records}),
        "applied": applied,
        "added": sum(r.get("match_status") == "add" for r in records),
        "newly_added_this_run": newly_added,
        "match_status": dict(Counter(r["match_status"] for r in records)),
        "conflicts_rejected": [int(r["page_number"]) for r in records if r["match_status"] == "conflict"],
    }
    review["status_counts"] = dict(Counter(item.get("fs") for item in catalog["items"]))
    output_path.write_text(json.dumps(catalog, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return review["china_name_cross_review"]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalog", type=Path, default=Path("site/data/catalog.json"))
    parser.add_argument("--overrides", type=Path, default=Path("data/china_name_overrides.json"))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    output = args.output or args.catalog
    print(json.dumps(apply(args.catalog, args.overrides, output), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
