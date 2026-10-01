"""Generate an SVG world map of reliably located geographic asteroid names."""

from __future__ import annotations

import argparse
import html
import json
import math
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path


PLACE_WORDS = re.compile(
    r"\b(?:city|town|village|municipality|capital|birthplace|district|province|"
    r"locality|settlement|port|suburb|commune|county)\b",
    re.IGNORECASE,
)

HISTORIC_ALIASES = {
    "ussr": "RU", "soviet union": "RU", "czechoslovakia": "CZ",
    "yugoslavia": "RS", "burma": "MM", "zaire": "CD",
    "rhodesia": "ZW", "tanganyika": "TZ", "nyassaland": "MW",
}


def norm(value: str) -> str:
    value = unicodedata.normalize("NFKD", value or "")
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", " ", value.casefold()).strip()


def projection(lon: float, lat: float) -> tuple[float, float]:
    return 70 + (lon + 180) / 360 * 1660, 150 + (90 - lat) / 180 * 700


def geometry_paths(geometry: dict) -> list[str]:
    groups = geometry["coordinates"]
    if geometry["type"] == "Polygon":
        groups = [groups]
    paths = []
    for polygon in groups:
        commands = []
        for ring in polygon:
            if not ring:
                continue
            points = [projection(float(lon), float(lat)) for lon, lat in ring]
            commands.append("M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in points) + " Z")
        if commands:
            paths.append(" ".join(commands))
    return paths


def country_aliases(features: list[dict]) -> tuple[dict[str, str], dict[str, dict]]:
    aliases: dict[str, str] = {}
    by_code: dict[str, dict] = {}
    keys = ("ADMIN", "NAME", "NAME_LONG", "FORMAL_EN", "NAME_EN", "SOVEREIGNT")
    for feature in features:
        props = feature["properties"]
        code = props.get("ISO_A2")
        if not code or code == "-99":
            code = props.get("WB_A2") or props.get("POSTAL")
        if not code or code == "-99":
            continue
        by_code[code] = feature
        for key in keys:
            value = props.get(key)
            if value:
                aliases[norm(str(value))] = code
    aliases.update(HISTORIC_ALIASES)
    aliases.update({"usa": "US", "u s a": "US", "united states": "US", "uk": "GB"})
    return aliases, by_code


def find_country_hints(citation: str, aliases: dict[str, str]) -> set[str]:
    text = f" {norm(citation)} "
    found = set()
    for alias, code in aliases.items():
        if len(alias) >= 4 and f" {alias} " in text:
            found.add(code)
    return found


def load_city_matches(path: Path, target_names: set[str]) -> dict[str, list[dict]]:
    matches: dict[str, list[dict]] = defaultdict(list)
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            fields = line.rstrip("\n").split("\t")
            if len(fields) < 15:
                continue
            # Alternate names are intentionally excluded: many are ordinary
            # words or historical names and caused plausible-looking false matches.
            names = {norm(fields[1]), norm(fields[2])}
            wanted = names & target_names
            if not wanted:
                continue
            city = {
                "name": fields[1], "lat": float(fields[4]), "lon": float(fields[5]),
                "country": fields[8], "population": int(fields[14] or 0),
            }
            for name in wanted:
                matches[name].append(city)
    return matches


def choose_city(record: dict, candidates: list[dict], hints: set[str]) -> dict | None:
    citation = record.get("c") or ""
    if not PLACE_WORDS.search(citation):
        return None
    hinted = [city for city in candidates if city["country"] in hints]
    if hinted:
        return max(hinted, key=lambda city: city["population"])
    countries = {city["country"] for city in candidates}
    target = re.escape(norm(record.get("name") or ""))
    normalized_citation = norm(citation)
    explicitly_named_city = re.search(
        rf"(?:city|town|village|municipality|capital|port|suburb)(?: of)? {target}\b|"
        rf"\b{target} (?:is|was) (?:an? |the )?(?:city|town|village|municipality|capital|port|suburb)\b",
        normalized_citation,
    )
    if len(countries) == 1 and explicitly_named_city:
        return max(candidates, key=lambda city: city["population"])
    return None


def generate(catalog_path: Path, cities_path: Path, world_path: Path, output: Path) -> None:
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    world = json.loads(world_path.read_text(encoding="utf-8-sig"))
    geographic = [item for item in catalog["items"] if item.get("reason") == "地理地名"]
    targets = {norm(item["name"]) for item in geographic}
    aliases, by_code = country_aliases(world["features"])
    city_matches = load_city_matches(cities_path, targets)

    country_counts: Counter[str] = Counter()
    located = []
    for item in geographic:
        hints = find_country_hints(item.get("c") or "", aliases)
        for code in hints:
            country_counts[code] += 1
        candidates = city_matches.get(norm(item["name"]), [])
        city = choose_city(item, candidates, hints)
        if city:
            located.append({**city, "asteroid": item["name"], "number": item["n"]})
            country_counts[city["country"]] += 1

    deduped: dict[tuple[int, int], dict] = {}
    for place in located:
        key = (round(place["lat"] * 5), round(place["lon"] * 5))
        if key not in deduped:
            deduped[key] = {**place, "count": 0, "examples": []}
        deduped[key]["count"] += 1
        if len(deduped[key]["examples"]) < 3:
            deduped[key]["examples"].append(f"({place['number']}) {place['asteroid']}")

    max_country = max(country_counts.values(), default=1)
    country_shapes = []
    for feature in world["features"]:
        props = feature["properties"]
        code = props.get("ISO_A2")
        if not code or code == "-99":
            code = props.get("WB_A2") or props.get("POSTAL")
        count = country_counts.get(code, 0)
        strength = math.sqrt(count / max_country) if count else 0
        fill = f"rgba(64,207,187,{0.12 + strength * 0.55:.3f})" if count else "#172b39"
        title = f"{props.get('NAME_ZH') or props.get('NAME_EN')}: {count} 条可定位记录"
        for path in geometry_paths(feature["geometry"]):
            country_shapes.append(
                f'<path d="{path}" fill="{fill}" stroke="#294756" stroke-width="0.7">'
                f'<title>{html.escape(title)}</title></path>'
            )

    dots = []
    for place in deduped.values():
        x, y = projection(place["lon"], place["lat"])
        radius = 2.2 + min(5.5, math.log2(place["count"] + 1) * 1.6)
        title = f"{place['name']} · " + "、".join(place["examples"])
        dots.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius:.1f}" class="place-dot">'
            f'<title>{html.escape(title)}</title></circle>'
        )

    grid = []
    for lon in range(-150, 180, 30):
        x, _ = projection(lon, 0)
        grid.append(f'<line x1="{x:.1f}" y1="150" x2="{x:.1f}" y2="850"/>')
    for lat in range(-60, 90, 30):
        _, y = projection(0, lat)
        grid.append(f'<line x1="70" y1="{y:.1f}" x2="1730" y2="{y:.1f}"/>')

    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1800 1000" style="width:100%;height:auto;display:block;background:#07131f">
<defs>
  <radialGradient id="bg"><stop stop-color="#173f4b"/><stop offset="1" stop-color="#07131f"/></radialGradient>
  <filter id="glow"><feGaussianBlur stdDeviation="4" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
  <style>.place-dot{{fill:#ffd27a;stroke:#fff1bc;stroke-width:.8;filter:url(#glow);opacity:.92}}.grid line{{stroke:#8db4be;stroke-opacity:.12;stroke-width:.7}}</style>
</defs>
<rect width="1800" height="1000" fill="url(#bg)"/>
<text x="70" y="72" fill="#fffaf0" font-family="Georgia,Noto Serif SC,serif" font-size="42">以地理名称命名的小行星 · 世界分布</text>
<text x="72" y="112" fill="#a9c3ca" font-family="Inter,Noto Sans SC,sans-serif" font-size="19">点亮可由 MPC 命名引文与 GeoNames 唯一确认的位置；国家颜色表示记录密度</text>
<g class="grid">{''.join(grid)}</g>
<g>{''.join(country_shapes)}</g>
<g>{''.join(dots)}</g>
<g transform="translate(70 894)" font-family="Inter,Noto Sans SC,sans-serif">
  <circle cx="7" cy="-5" r="6" class="place-dot"/><text x="25" y="2" fill="#dbe8e9" font-size="18">确认地点 {len(located):,} 条 / {len(deduped):,} 个坐标簇</text>
  <text x="590" y="2" fill="#dbe8e9" font-size="18">涉及国家或地区 {len(country_counts):,} 个</text>
  <text x="1120" y="2" fill="#dbe8e9" font-size="18">地理地名记录总数 {len(geographic):,}</text>
  <text x="0" y="48" fill="#7896a0" font-size="14">数据：IAU Minor Planet Center 静态命名引文；坐标：GeoNames cities500；底图：Natural Earth 1:110m</text>
</g>
</svg>'''
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(svg, encoding="utf-8")
    print(f"Wrote {output}")
    print(f"Located {len(located):,}/{len(geographic):,} geographic records at {len(deduped):,} coordinate clusters")
    print(f"Lit {len(country_counts):,} countries or territories")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalog", type=Path, default=Path("site/data/catalog.json"))
    parser.add_argument("--cities", type=Path, default=Path(".map-cache/cities500/cities500.txt"))
    parser.add_argument("--world", type=Path, default=Path(".map-cache/world.geojson"))
    parser.add_argument("--output", type=Path, default=Path("site/assets/naming-places-world-map.svg"))
    args = parser.parse_args()
    generate(args.catalog, args.cities, args.world, args.output)


if __name__ == "__main__":
    main()
