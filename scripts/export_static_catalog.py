"""Export the asteroid research database as a compact static web catalog."""

from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


FIELDS = (
    "number", "name", "provisional_designation", "citation",
    "publication_reference", "naming_year", "discovery_date",
    "discovery_year", "discovery_site", "discoverers",
    "discovery_actor_type", "citation_language", "name_language_origin",
    "reason_type", "classification_confidence", "source_mpc",
    "source_discovery", "retrieved_at", "discovery_organization",
    "name_lexical_status", "language_evidence", "language_confidence",
)

# Short keys keep the checked-in static asset considerably smaller.
KEYS = (
    "n", "name", "p", "c", "pr", "ny", "dd", "dy", "site", "disc",
    "actor", "cl", "lang", "reason", "rc", "sm", "sd", "ra", "org",
    "lex", "le", "lc",
)


def export_catalog(source: Path, destination: Path) -> None:
    if not source.exists():
        raise SystemExit(f"Source database not found: {source}")

    connection = sqlite3.connect(source)
    connection.row_factory = sqlite3.Row
    try:
        rows = connection.execute(
            f"SELECT {', '.join(FIELDS)} FROM asteroids ORDER BY number"
        ).fetchall()
    finally:
        connection.close()

    items = [dict(zip(KEYS, tuple(row), strict=True)) for row in rows]
    payload = {
        "schema": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "total": len(items),
        "items": items,
    }
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    print(f"Exported {len(items):,} records to {destination}")
    print(f"Size: {destination.stat().st_size / 1024 / 1024:.2f} MiB")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path, help="asteroids.sqlite3 source path")
    parser.add_argument(
        "--output", type=Path, default=Path("web/data/catalog.json"),
        help="static JSON destination",
    )
    args = parser.parse_args()
    export_catalog(args.source, args.output)


if __name__ == "__main__":
    main()
