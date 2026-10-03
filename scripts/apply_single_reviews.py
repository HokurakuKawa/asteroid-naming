#!/usr/bin/env python3
"""Validate and apply the one-reader review batches to the static catalog.

The two batch files are treated as review decisions, not as a replacement
catalog.  Records that were confirmed at the start of this review are frozen
and verified by a stable semantic hash before and after the update.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CATALOG = ROOT / "site" / "data" / "catalog.json"
EXPECTED_TARGETS = 2149
EXPECTED_CONFIRMED = 24373
CONFIRMED_BASELINE_SHA256 = "6f5d9f80c6e61738634c665bb593153132bc7835a29d15a2cc3694fc56790726"
LANGUAGE_FIELDS = {
    "lang", "lex", "le", "lc", "language_method", "language_review_status",
}

CATEGORIES = {
    "人物纪念", "地理地名", "机构与团体", "科学与技术", "文化与艺术",
    "自然与生物", "事件与概念", "神话人物", "神话与宗教", "其他", "来源未考证",
}
GRADES = {"E0", "E1", "E2", "E3", "E4"}
GRADE_CAP = {"E0": 59, "E1": 59, "E2": 79, "E3": 89, "E4": 99}


def semantic_hash(records: list[dict]) -> str:
    # Language enrichment is an independent, replayable layer.  Freeze every
    # naming-origin field while allowing that layer to be regenerated.
    stable_records = [
        {key: value for key, value in record.items() if key not in LANGUAGE_FIELDS}
        for record in records
    ]
    raw = json.dumps(stable_records, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def load_batch(path: Path) -> list[dict]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, list):
        return payload
    for key in ("reviews", "items", "records"):
        if isinstance(payload.get(key), list):
            return payload[key]
    raise ValueError(f"{path}: batch must be a list or contain reviews/items/records")


def status_for(score: int, abstained: bool) -> str:
    if abstained:
        return "来源未考证"
    if score >= 90:
        return "已证实"
    if score >= 80:
        return "高度可信"
    if score >= 70:
        return "较可信"
    if score >= 50:
        return "最佳推断"
    return "低置信度推测"


def evidence_corpus(item: dict) -> str:
    # These are the fields supplied to the reader.  Old classifications and
    # old agent decisions are deliberately excluded.
    values = [item.get(k) for k in ("name", "p", "c", "jc", "oe", "pr", "dd", "site", "disc", "org")]
    return "\n".join(str(value) for value in values if value is not None)


def valid_http_url(value: object) -> bool:
    if not isinstance(value, str) or not value:
        return False
    parsed = urlparse(value)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def validate_review(review: dict, item: dict, source: Path) -> dict:
    review = copy.deepcopy(review)
    required = {
        "n", "namesake", "namesake_type", "category", "decisive_evidence",
        "reason_zh", "source_url", "evidence_grade", "alternatives",
        "ambiguity_flags", "confidence", "status", "abstained",
    }
    missing = sorted(required - review.keys())
    if missing:
        raise ValueError(f"{source}: ({review.get('n')}) missing fields: {', '.join(missing)}")
    number = review["n"]
    if not isinstance(number, int) or number != item["n"]:
        raise ValueError(f"{source}: invalid number {number!r}")
    if review["category"] not in CATEGORIES:
        raise ValueError(f"{source}: ({number}) invalid category {review['category']!r}")
    if review["evidence_grade"] not in GRADES:
        raise ValueError(f"{source}: ({number}) invalid evidence grade")
    if not isinstance(review["confidence"], int) or not 20 <= review["confidence"] <= 99:
        raise ValueError(f"{source}: ({number}) confidence must be an integer from 20 to 99")
    if review["confidence"] > GRADE_CAP[review["evidence_grade"]]:
        raise ValueError(f"{source}: ({number}) confidence exceeds {review['evidence_grade']} cap")
    if review["status"] != status_for(review["confidence"], review["abstained"]):
        raise ValueError(f"{source}: ({number}) status does not match confidence")
    # E0 readers may correctly report that no external source supports the
    # inference.  The numbered JPL object page remains a safe provenance link,
    # while the name itself is the actual E0 evidence in the blind packet.
    if not review["source_url"] and valid_http_url(item.get("ju")):
        review["source_url"] = item["ju"]
    if not valid_http_url(review["source_url"]):
        raise ValueError(f"{source}: ({number}) source_url must use HTTP or HTTPS")
    if not isinstance(review["alternatives"], list) or not isinstance(review["ambiguity_flags"], list):
        raise ValueError(f"{source}: ({number}) alternatives and ambiguity_flags must be lists")
    if not all(isinstance(x, dict) and x.get("category") and x.get("reason") for x in review["alternatives"]):
        raise ValueError(f"{source}: ({number}) invalid alternative")
    if not all(isinstance(x, str) for x in review["ambiguity_flags"]):
        raise ValueError(f"{source}: ({number}) invalid ambiguity flag")
    if not all(isinstance(review[k], str) and review[k].strip() for k in ("namesake", "namesake_type", "reason_zh")):
        raise ValueError(f"{source}: ({number}) namesake, namesake_type and reason_zh are required")

    if review["abstained"]:
        if review["category"] != "来源未考证" or review["confidence"] != 20:
            raise ValueError(f"{source}: ({number}) abstention must use 来源未考证 and score 20")
        excerpt = review["decisive_evidence"]
        if excerpt and excerpt not in evidence_corpus(item):
            raise ValueError(f"{source}: ({number}) abstention evidence is absent from the blind input")
    else:
        excerpt = review["decisive_evidence"]
        if not excerpt and review["evidence_grade"] in {"E0", "E1"}:
            excerpt = item["name"]
            review["decisive_evidence"] = excerpt
        if not isinstance(excerpt, str) or not excerpt.strip():
            raise ValueError(f"{source}: ({number}) decisive_evidence is required")
        if excerpt not in evidence_corpus(item):
            raise ValueError(f"{source}: ({number}) evidence excerpt is absent from the blind input")
        if not review["alternatives"]:
            raise ValueError(f"{source}: ({number}) a non-abstained review needs an alternative")
        if review["category"] == "来源未考证":
            raise ValueError(f"{source}: ({number}) non-abstained review cannot use 来源未考证")
        if review["confidence"] < 35:
            raise ValueError(f"{source}: ({number}) a non-abstained inference must score at least 35")
    return review


def apply_reviews(catalog: dict, batches: list[tuple[Path, list[dict]]]) -> dict:
    items = catalog.get("items")
    if not isinstance(items, list):
        raise ValueError("catalog.items must be a list")
    # On the first run, targets are the unconfirmed records.  After applying,
    # some targets legitimately become confirmed, so their single_review
    # marker—not their new status—defines the same replay set.
    replay = any("single_review" in item for item in items)
    confirmed = [item for item in items if item.get("fs") == "已证实" and "single_review" not in item]
    targets = ([item for item in items if "single_review" in item] if replay
               else [item for item in items if item.get("fs") != "已证实"])
    if len(confirmed) != EXPECTED_CONFIRMED or semantic_hash(confirmed) != CONFIRMED_BASELINE_SHA256:
        raise ValueError("confirmed-record baseline changed; refusing to overwrite frozen records")
    if len(targets) != EXPECTED_TARGETS:
        raise ValueError(f"expected {EXPECTED_TARGETS} unconfirmed targets, found {len(targets)}")

    by_number = {item["n"]: item for item in targets}
    reviews: dict[int, tuple[Path, dict]] = {}
    for source, records in batches:
        for record in records:
            number = record.get("n")
            if number in reviews:
                raise ValueError(f"duplicate review for ({number})")
            if number not in by_number:
                raise ValueError(f"review ({number}) is not in the frozen target set")
            reviews[number] = (source, validate_review(record, by_number[number], source))
    missing = sorted(set(by_number) - set(reviews))
    if len(reviews) != EXPECTED_TARGETS or missing:
        raise ValueError(f"review coverage is {len(reviews)}/{EXPECTED_TARGETS}; missing {missing[:10]}")

    result = copy.deepcopy(catalog)
    result_by_number = {item["n"]: item for item in result["items"]}
    for number, (_, review) in reviews.items():
        item = result_by_number[number]
        score = review["confidence"]
        abstained = review["abstained"]
        status = status_for(score, abstained)
        excerpt = review["decisive_evidence"]
        item.update({
            "reason": review["category"],
            "origin": review["namesake"],
            "namesake_type": review["namesake_type"],
            "subtype": review.get("subtype"),
            "tradition": review.get("tradition"),
            "ot": review.get("tradition"),
            "fr": review["reason_zh"],
            "os": review["reason_zh"],
            "oe": excerpt,
            "ors": review.get("source_label") or "单次人工式判读所用来源",
            "ou": review["source_url"],
            "om": "single-reader-human-style-v1",
            "el": review["evidence_grade"],
            "fs": status,
            "cs": score,
            "rc": round(score / 100, 2),
            "oc": round(score / 100, 2),
            "ost": status,
            "rs": status,
            "alternatives": review["alternatives"],
            "eg": review["evidence_grade"],
            "dm": "single-reading-abstained" if abstained else "single-reading",
            "sa": review.get("source_authority") or review["evidence_grade"],
            "ce": "无法形成候选对象" if abstained else ("存在歧义" if review["ambiguity_flags"] else "命名对象明确"),
            "review_batch": "single-reading-v1",
            "evidence_hash": hashlib.sha256((excerpt or "").encode("utf-8")).hexdigest() if excerpt else None,
            "single_review": review,
        })

    frozen_after = [result_by_number[item["n"]] for item in confirmed]
    if semantic_hash(frozen_after) != CONFIRMED_BASELINE_SHA256:
        raise AssertionError("a frozen confirmed record was modified")
    target_status_counts = Counter(result_by_number[number]["fs"] for number in reviews)
    all_status_counts = Counter(item.get("fs") for item in result["items"])
    result["single_review"] = {
        "scope": "starting fs != 已证实",
        "reviewed": EXPECTED_TARGETS,
        "frozen_confirmed": EXPECTED_CONFIRMED,
        "frozen_confirmed_sha256": CONFIRMED_BASELINE_SHA256,
        "method": "single-reader-human-style-v1",
        "confidence_kind": "agent-decision-score-not-statistical-probability",
        "status_counts": dict(target_status_counts),
    }
    if isinstance(result.get("expert_review"), dict):
        result["expert_review"]["status_counts"] = dict(all_status_counts)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--batch", type=Path, action="append", dest="batches")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    batch_paths = args.batches or sorted((ROOT / "data").glob("single_review_batch_*.json"))
    if not batch_paths:
        parser.error("no review batches found; pass --batch or create data/single_review_batch_*.json")
    catalog = json.loads(args.catalog.read_text(encoding="utf-8"))
    result = apply_reviews(catalog, [(path, load_batch(path)) for path in batch_paths])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Applied {EXPECTED_TARGETS} single-reader reviews to {args.output}")


if __name__ == "__main__":
    main()
