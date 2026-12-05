"""Build geoterm's data from the website's Geo Guesser bundle.

The web game (quarto_website/games/geo-guesser) is the source of truth for the
levels, places and coastlines. This script reads its built Vite bundle and writes:

  src/geoterm/data/places.json   the 10 levels and their place pools
  src/geoterm/data/land.bin      the world land mask, MASK_W × MASK_H bits, zlib

Run it again whenever the web game's data changes:

    uv run tools/extract.py [path/to/geo-guesser/assets]
"""

from __future__ import annotations

import json
import re
import sys
import zlib
from math import ceil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from geoterm.grid import LAT_BOTTOM, LAT_TOP, MASK_H, MASK_W  # noqa: E402

DEFAULT_ASSETS = Path.home() / "Repos/quarto_website/games/geo-guesser/assets"
OUT = ROOT / "src/geoterm/data"


def template_json(src: str, name: str):
    """The value of `name=JSON.parse(`...`)` in the bundle."""
    m = re.search(rf"\b{re.escape(name)}=JSON\.parse\(`", src)
    if not m:
        raise SystemExit(f"{name}=JSON.parse(`…`) not found in the bundle")
    end = src.index("`)", m.end())
    body = src[m.end():end]
    # Undo template-literal escaping before handing the text to the JSON parser.
    body = body.replace("\\`", "`").replace("\\${", "${").replace("\\\\", "\\")
    return json.loads(body)


def string_list(src: str, name: str) -> list[str]:
    m = re.search(rf"\b{re.escape(name)}=\[([^\]]*)\]", src)
    if not m:
        raise SystemExit(f"{name}=[…] not found in the bundle")
    return re.findall(r'"([^"]*)"', m.group(1))


def split(items: list, n: int) -> list[list]:
    """Same chunking as the web game: sizes differ by at most one, larger chunks first."""
    size, extra = divmod(len(items), n)
    out, i = [], 0
    for k in range(n):
        step = size + (k < extra)
        out.append(items[i:i + step])
        i += step
    return out


def levels(src: str) -> list[dict]:
    countries_raw = template_json(src, "Ev")
    capitals = {cca2: (lat, lon, pop) for _, cca2, lat, lon, pop in template_json(src, "Cv")}
    cities_raw = template_json(src, "Kv")
    mapped = set(string_list(src, "jv"))  # ccn3 codes that have a shape on the map
    icons = string_list(src, "Tg")
    meta = re.findall(r'\{title:"([^"]+)",description:"([^"]+)"\}', src)
    if len(meta) != 10:
        raise SystemExit(f"expected 10 level titles, found {len(meta)}")

    countries = [
        {"name": c["name"]["common"], "cca2": c["cca2"], "capital": c["capital"][0],
         "flag": c.get("flag", ""), "area": c["area"], "pop": capitals[c["cca2"]][2],
         "lat": capitals[c["cca2"]][0], "lon": capitals[c["cca2"]][1]}
        for c in countries_raw if c["ccn3"] in mapped and c["cca2"] in capitals
    ]
    by_cca2 = {c["cca2"]: c["name"] for c in countries}

    def country_place(c):
        return {"name": c["name"], "subtitle": c["capital"], "flag": c["flag"],
                "lat": c["lat"], "lon": c["lon"]}

    icon_pool = [c for c in countries if c["cca2"] in icons]
    rest = sorted((c for c in countries if c["cca2"] not in icons), key=lambda c: -c["area"])
    country_pools = [icon_pool, *split(rest, 4)]

    cities = [{"name": c["capital"], "subtitle": c["name"], "lat": c["lat"], "lon": c["lon"],
               "pop": c["pop"]} for c in countries]
    cities += [{"name": name, "subtitle": by_cca2.get(cca2, cca2), "lat": lat, "lon": lon,
                "pop": pop} for name, cca2, lat, lon, pop in cities_raw]
    cities.sort(key=lambda c: -c["pop"])
    city_pools = split(cities, 5)

    out = []
    for i, (title, description) in enumerate(meta):
        kind = "country" if i < 5 else "city"
        pool = ([country_place(c) for c in country_pools[i]] if kind == "country" else
                [{k: c[k] for k in ("name", "subtitle", "lat", "lon")} for c in city_pools[i - 5]])
        out.append({"level": i + 1, "title": title, "description": description,
                    "pass_avg": 500 + i * 20, "kind": kind, "places": pool})

    # Small island nations get a dot of their own, as on the web map.
    islands = [(capitals[c["cca2"]][0], capitals[c["cca2"]][1]) for c in countries_raw
               if c["ccn3"] in mapped and c["cca2"] in capitals
               and not c.get("borders") and c["area"] < 1e5]
    return out, islands


def land_mask(geo_src: str, islands: list[tuple[float, float]]) -> bytes:
    """Rasterise the country polygons by scanline fill at MASK_W × MASK_H.

    The game shrinks this mask to the window, keeping a dot if any pixel under it
    is land, so small islands survive. Returns the zlib-packed bits: a little-endian
    uint16 width and height, then each row as MASK_W / 8 bytes, column 0 in bit 0.
    """
    features = template_json(geo_src, "t")
    sw, sh = MASK_W, MASK_H
    lat_span = LAT_TOP - LAT_BOTTOM
    fine = [bytearray(sw) for _ in range(sh)]

    def fill_polygon(rings):
        crossings: dict[int, list[float]] = {}
        for ring in rings:
            pts = [((lon + 180) / 360 * sw, (LAT_TOP - lat) / lat_span * sh) for lon, lat in ring]
            for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
                if y0 == y1:
                    continue
                lo, hi = sorted((y0, y1))
                # pixel rows whose centre (r + 0.5) lies in [lo, hi)
                for r in range(max(0, ceil(lo - 0.5)), min(sh, ceil(hi - 0.5))):
                    yc = r + 0.5
                    crossings.setdefault(r, []).append(x0 + (yc - y0) * (x1 - x0) / (y1 - y0))
        for r, xs in crossings.items():
            xs.sort()
            row = fine[r]
            for a, b in zip(xs[::2], xs[1::2]):
                c0, c1 = max(0, ceil(a - 0.5)), min(sw, ceil(b - 0.5))
                if c1 > c0:
                    row[c0:c1] = b"\x01" * (c1 - c0)
                elif 0 <= int(a) < sw:
                    row[int(a)] = 1  # a sliver thinner than a pixel still shows

    for f in features:
        g = f["geometry"]
        polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        for rings in polys:
            fill_polygon(rings)
    for lat, lon in islands:
        y = int((LAT_TOP - lat) / lat_span * sh)
        x = int((lon + 180) / 360 * sw) % sw
        if 0 <= y < sh:
            fine[y][x] = 1

    packed = bytearray(sw.to_bytes(2, "little") + sh.to_bytes(2, "little"))
    for row in fine:
        packed += int("".join("1" if v else "0" for v in reversed(row)), 2).to_bytes(sw // 8, "little")
    return zlib.compress(bytes(packed), 9)


def main() -> None:
    assets = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_ASSETS
    bundle = next(assets.glob("index-*.js"))
    geo = next(assets.glob("world-geo-*.js"))
    lv, islands = levels(bundle.read_text(encoding="utf-8"))
    mask = land_mask(geo.read_text(encoding="utf-8"), islands)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "places.json").write_text(json.dumps(lv, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (OUT / "land.bin").write_bytes(mask)
    # Small island nations, drawn as one dot each whatever the map scale.
    (OUT / "islands.json").write_text(json.dumps([[round(a, 4), round(b, 4)] for a, b in islands]) + "\n")
    (OUT / "land.txt").unlink(missing_ok=True)  # the old 200×104 text mask
    for level in lv:
        print(f"level {level['level']:2}  {level['kind']:7}  {len(level['places']):3} places  {level['title']}")
    print(f"land mask {MASK_W}×{MASK_H} ({len(mask) // 1024} KiB), {len(islands)} island dots → {OUT}")


if __name__ == "__main__":
    main()
