"""Audit classification provenance without treating coverage as correctness."""

from __future__ import annotations

import argparse
import ast
import json
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def uses_regex_rules(path: Path) -> bool:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return any(
        isinstance(node, (ast.Call, ast.Attribute))
        and (getattr(node, "attr", None) in {"search", "match", "fullmatch"}
             or getattr(getattr(node, "func", None), "attr", None) in {"compile", "search", "match"})
        for node in ast.walk(tree)
    )


def audit(catalog_path: Path) -> dict:
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    methods = Counter(item.get("dm") or item.get("om") or "unrecorded" for item in catalog["items"])
    provenance = {
        "blind-agreement": "keyword-or-regex-rule-output",
        "adjudicated": "keyword-or-regex-rule-output",
        "prior-best-guess": "legacy-result-inheritance",
        "expert-override": "curated-override-file; authoring method not proven by catalog metadata",
        "china-cross-review": "curated-override-file with external cross-reference",
        "curated-convention": "manually-maintained lookup",
        "single-reading": "stored review record; model/provider identity not independently verifiable",
        "single-reading-abstained": "stored review record; model/provider identity not independently verifiable",
        "unrecorded": "unknown",
    }
    return {
        "schema_version": 1,
        "catalog": str(catalog_path),
        "record_count": len(catalog["items"]),
        "method_counts": dict(methods),
        "method_provenance": {key: provenance.get(key, "unknown") for key in methods},
        "code_findings": [
            {"severity": "critical", "file": "scripts/expert_review_all_names.py",
             "finding": "profile_a and profile_b are regex/keyword functions, not experts or independent agents.",
             "evidence": f"regex_ast_detected={uses_regex_rules(ROOT / 'scripts' / 'expert_review_all_names.py')}"},
            {"severity": "critical", "file": "scripts/expert_review_all_names.py",
             "finding": "arbitrate() can return the previous category through prior-best-guess."},
            {"severity": "critical", "file": "scripts/expert_review_all_names.py",
             "finding": "status_for(score, category) converts a heuristic score into 已证实."},
            {"severity": "high", "file": "scripts/apply_single_reviews.py",
             "finding": "24,373 legacy 已证实 records are frozen by hash and therefore excluded from correction."},
            {"severity": "high", "file": "scripts/enrich_name_origins.py",
             "finding": "mpc-citation-plus-existing-classification copies an existing class after only detecting that a citation exists."},
            {"severity": "high", "file": "scripts/reclassify_name_languages.py",
             "finding": "rule-based language inference must not be reported as semantic verification."},
        ],
        "research_completion": "not established by this audit",
        "safe_uses_of_legacy_scripts": ["candidate retrieval", "batching", "format checks", "regression comparison"],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalog", type=Path, default=ROOT / "site" / "data" / "catalog.json")
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "evaluation" / "pipeline_audit.json")
    args = parser.parse_args()
    result = audit(args.catalog)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
