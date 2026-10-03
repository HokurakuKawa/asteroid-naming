"""Build a deterministic, old-label-free evaluation packet.

Sampling tags are used only to obtain a varied set.  They are not proposed
classifications, and the output deliberately excludes every existing category,
score, explanation, and review status.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CATALOG = ROOT / "site" / "data" / "catalog.json"
DEFAULT_OUTPUT = ROOT / "data" / "evaluation" / "blind_eval_60.json"
SEED = 20261003

STRATA = (
    ("institution-person-confusion", r"university|college|academy|institute|observatory|society|association|museum"),
    ("myth-concept-confusion", r"mytholog|goddess|\bgod\b|nymph|legendary"),
    ("fiction-work-character", r"fictional character|novel|opera|film|comic|manga|anime"),
    ("multiple-or-constructed-name", r"named (?:for|after).{0,180}\band\b|first names|combination|concatenation|acronym"),
    ("language-or-etymology", r"word means|word for|means .{0,50} in |language|dialect"),
    ("place-background-confusion", r"city|town|village|river|mountain|island|province|country"),
    ("person-biography", r"astronomer|scientist|physicist|mathematician|teacher|composer|writer|born \d{4}|\(\d{4}[\u2013-]"),
    ("event-or-concept", r"concept|festival|anniversary|peace|freedom|event"),
)


def normalized_raw_record(item: dict, stratum: str, split: str) -> dict:
    citation = (item.get("c") or "").strip()
    source_url = item.get("ou") if citation and str(item.get("ou") or "").startswith("http") else None
    evidence_hash = hashlib.sha256(citation.encode("utf-8")).hexdigest() if citation else None
    return {
        "n": int(item["n"]),
        "name": item["name"],
        "raw_evidence": {
            "official_naming_citation": citation or None,
            "discovery_date": item.get("dd"),
            "discovery_site": item.get("site"),
            "discoverer": item.get("disc"),
            "catalog_source_url": source_url,
            "citation_sha256": evidence_hash,
        },
        "sampling_stratum": stratum,
        "split": split,
    }


def build(catalog: dict) -> dict:
    rng = random.Random(SEED)
    items = list(catalog["items"])
    selected: list[tuple[str, dict]] = []
    used: set[int] = set()

    for stratum, expression in STRATA:
        pattern = re.compile(expression, re.IGNORECASE | re.DOTALL)
        candidates = [
            item for item in items
            if item.get("c") and int(item["n"]) not in used and pattern.search(item["c"])
        ]
        rng.shuffle(candidates)
        if len(candidates) < 7:
            raise ValueError(f"not enough records for {stratum}: {len(candidates)}")
        for item in candidates[:7]:
            used.add(int(item["n"]))
            selected.append((stratum, item))

    no_citation = [item for item in items if not (item.get("c") or "").strip() and int(item["n"]) not in used]
    no_citation.sort(key=lambda item: int(item["n"]))
    for item in no_citation[:4]:
        selected.append(("no-formal-citation", item))

    if len(selected) != 60:
        raise AssertionError(f"expected 60 records, got {len(selected)}")

    records = []
    for index, (stratum, item) in enumerate(selected):
        split = "holdout" if index % 3 == 2 else "development"
        records.append(normalized_raw_record(item, stratum, split))

    return {
        "schema_version": 1,
        "purpose": "blind semantic evaluation of asteroid namesake, category, and language judgements",
        "selection_seed": SEED,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "blindness_guarantee": "No legacy category, score, explanation, or status is included.",
        "development_count": sum(r["split"] == "development" for r in records),
        "holdout_count": sum(r["split"] == "holdout" for r in records),
        "records": records,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    payload = build(json.loads(args.catalog.read_text(encoding="utf-8")))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {len(payload['records'])} blind records to {args.output}")


if __name__ == "__main__":
    main()
