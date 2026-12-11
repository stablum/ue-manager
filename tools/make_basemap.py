"""Render the existing Amsterdam OpenStreetMap snapshot for the poster map."""

import json
from collections import defaultdict
from html import escape
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
SOURCE = PROJECT.parent / "poster-locations" / "basemap.geojson"
DEST = PROJECT / "campaigns" / "static" / "campaigns" / "amsterdam-map.svg"
# Shared with poster-map.js so markers align with the artwork.
WEST, EAST, SOUTH, NORTH = 4.70, 5.10, 52.290, 52.457
WIDTH, HEIGHT = 1200, 800
LABELS = {
    "Amsterdam", "Nieuw-West", "Westerpark", "Jordaan", "Centrum", "Oost", "West", "Noord", "Zuid",
    "De Pijp", "Watergraafsmeer", "IJburg", "Amstelveen", "Sloterdijk", "Bos en Lommer", "Nieuw-Sloten",
    "Zeeburg", "Slotermeer", "Buikslotermeer", "Oud-West", "Oud-Zuid",
}


def project(pair):
    lon, lat = pair[:2]
    return round(WIDTH * (lon - WEST) / (EAST - WEST)), round(HEIGHT * (NORTH - lat) / (NORTH - SOUTH))


def path(points, close=False):
    coords = []
    for pair in points:
        pixel = project(pair)
        if not coords or coords[-1] != pixel:
            coords.append(pixel)
    if len(coords) < (3 if close else 2):
        return ""
    x, y = zip(*coords)
    if max(x) < 0 or min(x) > WIDTH or max(y) < 0 or min(y) > HEIGHT:
        return ""
    if max(max(x) - min(x), max(y) - min(y)) < 3:
        return ""
    commands = " ".join(f"{px},{py}" for px, py in coords)
    return f"M{commands}{'z' if close else ''}"


def main():
    features = json.loads(SOURCE.read_text(encoding="utf-8"))["features"]
    layers = defaultdict(list)
    labels = []
    named = set()
    for feature in features:
        props, geometry = feature["properties"], feature["geometry"]
        coords = geometry["coordinates"]
        if geometry["type"] == "Polygon" and props["kind"] == "water":
            layers["water_fill"].extend(path(ring, close=True) for ring in coords)
        elif geometry["type"] == "LineString":
            name = props["class"] if props["kind"] == "road" else "water_line"
            layers[name].append(path(coords))
        elif geometry["type"] == "Point" and props["name"] in LABELS and props["name"] not in named:
            x, y = project(coords)
            if 40 <= x <= WIDTH - 40 and 12 <= y <= HEIGHT - 12:
                named.add(props["name"])
                labels.append(f'<text x="{x}" y="{y}">{escape(props["name"])}</text>')
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}">',
        '<title>Amsterdam streets and waterways</title>',
        '<desc>Map data © OpenStreetMap contributors, ODbL.</desc>',
        f'<rect width="{WIDTH}" height="{HEIGHT}" fill="#181c20"/>',
    ]
    for layer, attr in (
        ("tertiary", 'fill="none" stroke="#262c33" stroke-width="1"'),
        ("secondary", 'fill="none" stroke="#343b43" stroke-width="1.25"'),
        ("primary", 'fill="none" stroke="#4a4650" stroke-width="1.55"'),
        ("water_line", 'fill="none" stroke="#2b4a57" stroke-width="1.4"'),
        ("water_fill", 'fill="#283e49"'),
    ):
        commands = "".join(layers[layer])
        out.append(f'<path {attr} d="{commands}"/>')
    out.append('<g fill="#b9bbc4" stroke="#20252b" stroke-width="2.8" paint-order="stroke" font-family="sans-serif" font-size="12" text-anchor="middle">')
    out.extend(labels)
    out.extend(["</g>", "</svg>"])
    DEST.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"Rendered {len(labels)} labels and {DEST.stat().st_size:,} bytes of Amsterdam map data.")


if __name__ == "__main__":
    main()
