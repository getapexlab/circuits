#!/usr/bin/env python3
"""Build static GitHub Pages OTA artifacts for ApexLab circuits.

Outputs under --out (default: dist/):
  dist/.nojekyll
  dist/index.html
  dist/v1/manifest.json
  dist/v1/circuits/<cc>/<id>.json
  dist/v1/web/circuits.json

Usage:
  python3 tools/build_ota.py
  python3 tools/build_ota.py --out dist
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import json
import math
import pathlib
import shutil
import sys
from typing import Any

from verify_circuits import geo_to_ecef

# Keep canonical Korean circuit ordering first for consistent catalog display.
PRIORITY_ORDER: tuple[str, ...] = (
    "kr_inje_speedium",
    "kr_yeongam_kic",
    "kr_yongin_amg_speedway",
    "kr_bmw_driving_center",
    "kr_taebaek_speedway",
)

REGION_EN_MAP: dict[str, str] = {
    "강원도 인제군": "Inje, Gangwon",
    "전라남도 영암군": "Yeongam, Jeonnam",
    "경기도 용인시": "Yongin, Gyeonggi",
    "인천광역시 중구 (영종도)": "Yeongjongdo, Incheon",
    "강원도 태백시": "Taebaek, Gangwon",
}


def merge_bboxes(bboxes: list[dict[str, float]]) -> dict[str, float]:
    return {
        "minLat": min(b["minLat"] for b in bboxes),
        "maxLat": max(b["maxLat"] for b in bboxes),
        "minLon": min(b["minLon"] for b in bboxes),
        "maxLon": max(b["maxLon"] for b in bboxes),
    }


def _to_enu(origin: dict[str, float], lat_deg: float, lon_deg: float) -> tuple[float, float]:
    ox, oy, oz = geo_to_ecef(origin["lat"], origin["lon"])
    lat = math.radians(origin["lat"])
    lon = math.radians(origin["lon"])
    sin_lat, cos_lat = math.sin(lat), math.cos(lat)
    sin_lon, cos_lon = math.sin(lon), math.cos(lon)
    x, y, z = geo_to_ecef(lat_deg, lon_deg)
    dx, dy, dz = x - ox, y - oy, z - oz
    e = -sin_lon * dx + cos_lon * dy
    n = -sin_lat * cos_lon * dx - sin_lat * sin_lon * dy + cos_lat * dz
    return (e, n)


def _resample_enu(
    enu: list[tuple[float, float]], max_points: int, closed: bool
) -> list[tuple[float, float]]:
    n = len(enu)
    if n <= max_points:
        return enu
    seg_count = n if closed else n - 1
    cum = [0.0]
    for i in range(seg_count):
        a, b = enu[i], enu[(i + 1) % n]
        cum.append(cum[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    total = cum[-1]
    denom = max_points if closed else max(1, max_points - 1)
    step = total / denom
    out: list[tuple[float, float]] = []
    seg = 0
    for k in range(max_points):
        d = min(total, k * step)
        while seg + 1 < seg_count and cum[seg + 1] < d:
            seg += 1
        d0, d1 = cum[seg], cum[seg + 1]
        t = 0.0 if d1 <= d0 else (d - d0) / (d1 - d0)
        a, b = enu[seg], enu[(seg + 1) % n]
        out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return out


def _compute_phases(pts: list[tuple[float, float]]) -> list[str]:
    n = len(pts)
    curv: list[float] = []
    win = max(2, min(4, n // 45))
    for i in range(n):
        p0 = pts[(i - win) % n]
        p1 = pts[i]
        p2 = pts[(i + win) % n]
        v1 = (p1[0] - p0[0], p1[1] - p0[1])
        v2 = (p2[0] - p1[0], p2[1] - p1[1])
        l1 = math.hypot(*v1) or 1.0
        l2 = math.hypot(*v2) or 1.0
        dot = max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / (l1 * l2)))
        curv.append(math.acos(dot))
    phases: list[str] = []
    lookahead = max(3, min(6, n // 30))
    for i in range(n):
        if curv[i] > 0.30:
            phases.append("coast")
        elif any(curv[(i + k) % n] > 0.36 for k in range(1, lookahead + 1)):
            phases.append("brake")
        else:
            phases.append("accel")
    return phases


def project_for_web(cdef: dict[str, Any]) -> dict[str, Any]:
    view_w, view_h, pad = 400.0, 320.0, 34.0
    bboxes = [lay["boundingBox"] for lay in cdef["layouts"]]
    merged = merge_bboxes(bboxes)
    center_lat = round((merged["minLat"] + merged["maxLat"]) * 0.5, 5)
    center_lon = round((merged["minLon"] + merged["maxLon"]) * 0.5, 5)

    svg_layouts: list[dict[str, Any]] = []
    for lay in cdef["layouts"]:
        origin = lay["origin"]
        closed = not bool(lay.get("isOpenStage", False))
        enu_full = [_to_enu(origin, p["lat"], p["lon"]) for p in lay["centerline"]]
        target_pts = 240 if lay["lengthM"] > 10000 else 170
        enu = _resample_enu(enu_full, max_points=target_pts, closed=closed)

        xs = [p[0] for p in enu]
        ys = [p[1] for p in enu]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        span_x = max(10.0, max_x - min_x)
        span_y = max(10.0, max_y - min_y)
        scale = min((view_w - pad * 2) / span_x, (view_h - pad * 2) / span_y)
        off_x = (view_w - span_x * scale) * 0.5
        off_y = (view_h - span_y * scale) * 0.5

        def to_svg(e: float, n_val: float) -> tuple[float, float]:
            return (
                round(off_x + (e - min_x) * scale, 1),
                round(off_y + (max_y - n_val) * scale, 1),
            )

        svg_pts = [to_svg(e, n_val) for e, n_val in enu]
        phases = _compute_phases(svg_pts)

        p_prev, p_curr, p_next = svg_pts[-1], svg_pts[0], svg_pts[1]
        tx, ty = p_next[0] - p_prev[0], p_next[1] - p_prev[1]
        tn = math.hypot(tx, ty) or 1.0
        tx, ty = tx / tn, ty / tn
        sf_gate = {
            "ax": round(p_curr[0] - ty * 9.0, 1),
            "ay": round(p_curr[1] + tx * 9.0, 1),
            "bx": round(p_curr[0] + ty * 9.0, 1),
            "by": round(p_curr[1] - tx * 9.0, 1),
        }

        sectors = []
        for idx, sg in enumerate(lay.get("sectorGates", []), start=1):
            ae, an = _to_enu(origin, sg["a"]["lat"], sg["a"]["lon"])
            be, bn = _to_enu(origin, sg["b"]["lat"], sg["b"]["lon"])
            sx, sy = to_svg((ae + be) * 0.5, (an + bn) * 0.5)
            sectors.append({"label": f"S{idx}", "x": sx, "y": sy})

        corners = []
        for c in lay.get("corners", []):
            ce, cn = _to_enu(origin, c["lat"], c["lon"])
            cx, cy = to_svg(ce, cn)
            corners.append({"number": c["number"], "name": c["name"], "x": cx, "y": cy})

        svg_layouts.append(
            {
                "id": lay["id"],
                "name": lay["name"],
                "lengthM": lay["lengthM"],
                "turnCount": lay["turnCount"],
                "trackWidthM": lay["trackWidthM"],
                "points": [{"x": x, "y": y} for x, y in svg_pts],
                "phases": phases,
                "sfGate": sf_gate,
                "sectors": sectors,
                "corners": corners,
            }
        )

    region_ko = cdef.get("region", "")
    region_en = REGION_EN_MAP.get(region_ko, region_ko)
    return {
        "id": cdef["id"],
        "country": cdef["country"],
        "lat": center_lat,
        "lon": center_lon,
        "regionKo": region_ko,
        "regionEn": region_en,
        "name": cdef["name"],
        "layouts": svg_layouts,
    }


def _sort_key(cdef: dict[str, Any]) -> tuple[int, str, str]:
    cid = cdef["id"]
    if cid in PRIORITY_ORDER:
        return (0, f"{PRIORITY_ORDER.index(cid):03d}", cid)
    return (1, cdef["country"], cid)


def render_index_html(circuit_count: int, layout_count: int, catalog_version: str) -> str:
    safe_ver = html.escape(catalog_version)
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>ApexLab Circuits OTA</title>
  <style>
    :root {{ color-scheme: dark; }}
    body {{
      margin: 0;
      padding: 40px 20px;
      background: #000000;
      color: #F5F5F7;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      line-height: 1.55;
    }}
    main {{
      max-width: 680px;
      margin: 0 auto;
      background: #0C0D10;
      border: 1px solid #1F222A;
      border-radius: 10px;
      padding: 28px;
    }}
    h1 {{ margin: 0 0 8px; font-size: 22px; letter-spacing: 0.04em; }}
    .accent {{ color: #D4FF00; }}
    .meta {{ color: #9CA3AF; font-size: 14px; margin-bottom: 20px; }}
    code {{
      background: #16181F;
      border: 1px solid #1F222A;
      border-radius: 5px;
      padding: 2px 6px;
      font-size: 13px;
    }}
    ul {{ padding-left: 20px; }}
    li {{ margin: 8px 0; }}
    a {{ color: #D4FF00; text-decoration: none; }}
    a:hover {{ text-decoration: underline; }}
  </style>
</head>
<body>
  <main>
    <h1>APEXLAB <span class="accent">CIRCUITS</span></h1>
    <p class="meta">
      {circuit_count} circuits &middot; {layout_count} layouts &middot;
      catalog <code>{safe_ver}</code>
    </p>
    <p>
      Static Over-The-Air (OTA) circuit catalog published from
      <a href="https://github.com/getapexlab/circuits">github.com/getapexlab/circuits</a>.
    </p>
    <ul>
      <li>OTA Manifest: <a href="./v1/manifest.json"><code>./v1/manifest.json</code></a></li>
      <li>Web 2D Projection: <a href="./v1/web/circuits.json"><code>./v1/web/circuits.json</code></a></li>
      <li>ApexLab Website: <a href="https://getapexlab.com">getapexlab.com</a></li>
    </ul>
  </main>
</body>
</html>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Build ApexLab OTA circuit artifacts.")
    parser.add_argument("--out", type=pathlib.Path, default=pathlib.Path("dist"))
    args = parser.parse_args()

    repo_root = pathlib.Path(__file__).resolve().parent.parent
    circuits_dir = repo_root / "circuits"
    out_dir = args.out if args.out.is_absolute() else (repo_root / args.out)

    if out_dir.exists():
        shutil.rmtree(out_dir)
    v1_dir = out_dir / "v1"
    v1_circuits_dir = v1_dir / "circuits"
    v1_web_dir = v1_dir / "web"
    v1_circuits_dir.mkdir(parents=True, exist_ok=True)
    v1_web_dir.mkdir(parents=True, exist_ok=True)

    loaded: list[dict[str, Any]] = []
    for path in sorted(circuits_dir.rglob("*.json")):
        loaded.append(json.loads(path.read_text(encoding="utf-8")))
    loaded.sort(key=_sort_key)

    manifest_entries: list[dict[str, Any]] = []
    web_entries: list[dict[str, Any]] = []
    combined_hash = hashlib.sha256()
    total_layouts = 0

    for cdef in loaded:
        cc = cdef["country"].lower()
        cid = cdef["id"]
        rel_path = f"circuits/{cc}/{cid}.json"

        # Normalize sourceType to 'remote' in published OTA files.
        published = dict(cdef)
        published["sourceType"] = "remote"
        payload_bytes = (
            json.dumps(published, ensure_ascii=False, separators=(",", ":")) + "\n"
        ).encode("utf-8")
        digest = hashlib.sha256(payload_bytes).hexdigest()
        combined_hash.update(f"{cid}:{digest}\n".encode("utf-8"))

        dst_file = v1_dir / rel_path
        dst_file.parent.mkdir(parents=True, exist_ok=True)
        dst_file.write_bytes(payload_bytes)

        bboxes = [lay["boundingBox"] for lay in published["layouts"]]
        total_layouts += len(published["layouts"])
        manifest_entries.append(
            {
                "id": cid,
                "country": published["country"],
                "region": published["region"],
                "name": published["name"],
                "sourceType": "remote",
                "path": rel_path,
                "sha256": digest,
                "bytes": len(payload_bytes),
                "boundingBox": merge_bboxes(bboxes),
                "layouts": [
                    {
                        "id": lay["id"],
                        "revision": lay.get("revision", 1),
                        "name": lay["name"],
                        "lengthM": lay["lengthM"],
                        "turnCount": lay["turnCount"],
                        "isOpenStage": bool(lay.get("isOpenStage", False)),
                    }
                    for lay in published["layouts"]
                ],
            }
        )
        web_entries.append(project_for_web(published))

    now_utc = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    catalog_version = combined_hash.hexdigest()[:12]

    manifest = {
        "schemaVersion": 1,
        "catalogVersion": catalog_version,
        "generatedAt": now_utc,
        "circuits": manifest_entries,
    }
    (v1_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (v1_web_dir / "circuits.json").write_text(
        json.dumps(web_entries, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")
    (out_dir / "index.html").write_text(
        render_index_html(len(manifest_entries), total_layouts, catalog_version),
        encoding="utf-8",
    )

    print(
        f"Built OTA dist at {out_dir}: {len(manifest_entries)} circuits, "
        f"{total_layouts} layouts, catalogVersion={catalog_version}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
