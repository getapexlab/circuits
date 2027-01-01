#!/usr/bin/env python3
"""Verify ApexLab circuit JSON files for schema integrity, WGS84 bounds,
driving direction, arc-length accuracy, and optional SVG preview rendering.

Usage:
  python3 tools/verify_circuits.py
  python3 tools/verify_circuits.py --svg preview.svg
  python3 tools/verify_circuits.py --only kr_inje_speedium
"""

from __future__ import annotations

import argparse
import html
import json
import math
import pathlib
import re
import sys
from typing import Any

WGS84_A = 6378137.0
WGS84_F = 1.0 / 298.257223563
WGS84_E2 = WGS84_F * (2.0 - WGS84_F)

SAFE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_]{1,63}$")
ISO2_RE = re.compile(r"^[A-Z]{2}$")

EXPECTED_DIR: dict[tuple[str, str], str] = {
    ("kr_inje_speedium", "full"): "CW",
    ("kr_inje_speedium", "course_a"): "CW",
    ("kr_inje_speedium", "course_b"): "CW",
    ("kr_yeongam_kic", "f1"): "CCW",
    ("kr_yeongam_kic", "permanent"): "CCW",
    ("kr_yongin_amg_speedway", "full"): "CW",
    ("kr_bmw_driving_center", "main"): "CW",
    ("kr_taebaek_speedway", "full"): "CW",
    ("jp_suzuka", "gp"): "CW",
    ("jp_fuji_speedway", "full"): "CW",
    ("jp_tsukuba", "tc2000"): "CW",
    ("jp_motegi", "road"): "CW",
    ("de_nurburgring", "gp"): "CW",
    ("de_nurburgring", "nordschleife"): "CW",
    ("de_hockenheimring", "gp"): "CW",
    ("be_spa_francorchamps", "gp"): "CW",
    ("it_monza", "gp"): "CW",
    ("it_imola", "gp"): "CCW",
    ("it_mugello", "full"): "CW",
    ("gb_silverstone", "gp"): "CW",
    ("gb_brands_hatch", "gp"): "CW",
    ("gb_brands_hatch", "indy"): "CW",
    ("at_red_bull_ring", "gp"): "CW",
    ("nl_zandvoort", "gp"): "CW",
    ("es_barcelona_catalunya", "gp"): "CW",
    ("fr_le_mans_bugatti", "bugatti"): "CW",
    ("hu_hungaroring", "gp"): "CW",
    ("us_laguna_seca", "full"): "CCW",
    ("us_cota", "gp"): "CCW",
    ("us_watkins_glen", "long"): "CW",
    ("us_road_america", "full"): "CW",
    ("us_sebring", "full"): "CW",
    ("ca_montreal", "gp"): "CW",
    ("br_interlagos", "gp"): "CCW",
    ("my_sepang", "gp"): "CW",
    ("cn_shanghai", "gp"): "CW",
    ("au_mount_panorama", "full"): "CCW",
    ("au_phillip_island", "gp"): "CCW",
    ("ae_yas_marina", "gp"): "CCW",
    ("bh_bahrain", "gp"): "CW",
}


def geo_to_ecef(lat_deg: float, lon_deg: float) -> tuple[float, float, float]:
    lat = math.radians(lat_deg)
    lon = math.radians(lon_deg)
    sin_lat = math.sin(lat)
    cos_lat = math.cos(lat)
    n = WGS84_A / math.sqrt(1.0 - WGS84_E2 * sin_lat * sin_lat)
    return (
        n * cos_lat * math.cos(lon),
        n * cos_lat * math.sin(lon),
        n * (1.0 - WGS84_E2) * sin_lat,
    )


def to_enu_points(
    origin: dict[str, Any], pts: list[dict[str, Any]]
) -> list[tuple[float, float]]:
    ox, oy, oz = geo_to_ecef(origin["lat"], origin["lon"])
    lat = math.radians(origin["lat"])
    lon = math.radians(origin["lon"])
    sin_lat, cos_lat = math.sin(lat), math.cos(lat)
    sin_lon, cos_lon = math.sin(lon), math.cos(lon)
    out: list[tuple[float, float]] = []
    for p in pts:
        x, y, z = geo_to_ecef(p["lat"], p["lon"])
        dx, dy, dz = x - ox, y - oy, z - oz
        e = -sin_lon * dx + cos_lon * dy
        n = -sin_lat * cos_lon * dx - sin_lat * sin_lon * dy + cos_lat * dz
        out.append((e, n))
    return out


def signed_area(enu: list[tuple[float, float]]) -> float:
    area = 0.0
    n = len(enu)
    for i in range(n):
        j = (i + 1) % n
        area += enu[i][0] * enu[j][1] - enu[j][0] * enu[i][1]
    return area * 0.5


def _valid_geo_point(p: Any) -> bool:
    if not isinstance(p, dict):
        return False
    lat = p.get("lat")
    lon = p.get("lon")
    if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
        return False
    return (
        math.isfinite(lat)
        and math.isfinite(lon)
        and -90.0 <= lat <= 90.0
        and -180.0 <= lon <= 180.0
    )


def _valid_gate(g: Any, label: str, errors: list[str]) -> None:
    if not isinstance(g, dict):
        errors.append(f"{label}: gate must be an object")
        return
    if not isinstance(g.get("id"), str) or not g["id"]:
        errors.append(f"{label}: gate.id must be a non-empty string")
    if not isinstance(g.get("name"), str) or not g["name"]:
        errors.append(f"{label}: gate.name must be a non-empty string")
    if not _valid_geo_point(g.get("a")) or not _valid_geo_point(g.get("b")):
        errors.append(f"{label}: gate endpoints a/b must have valid WGS84 coordinates")
    hdg = g.get("headingDeg")
    if not isinstance(hdg, (int, float)) or not math.isfinite(hdg) or not (0.0 <= hdg <= 360.0):
        errors.append(f"{label}: gate.headingDeg must be in [0, 360]")


def render_svg(
    panels: list[tuple[str, str, list[tuple[float, float]], bool]],
    out_path: pathlib.Path,
) -> None:
    cols = 3
    cell_w, cell_h = 340, 260
    rows = max(1, math.ceil(len(panels) / cols))
    w, h = cols * cell_w, rows * cell_h
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
        f'<rect width="{w}" height="{h}" fill="#000000"/>',
    ]
    for idx, (title, subtitle, enu, is_open_stage) in enumerate(panels):
        r, c = divmod(idx, cols)
        ox, oy = c * cell_w, r * cell_h
        xs = [p[0] for p in enu]
        ys = [p[1] for p in enu]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        span_x = max(10.0, max_x - min_x)
        span_y = max(10.0, max_y - min_y)
        pad = 36.0
        scale = min((cell_w - pad * 2) / span_x, (cell_h - 64 - pad) / span_y)
        draw_w = span_x * scale
        draw_h = span_y * scale
        dx0 = ox + (cell_w - draw_w) * 0.5
        dy0 = oy + 48 + (cell_h - 48 - draw_h) * 0.5

        pts_str = " ".join(
            f"{dx0 + (x - min_x) * scale:.1f},{dy0 + (max_y - y) * scale:.1f}"
            for x, y in enu
        )
        sf_x = dx0 + (enu[0][0] - min_x) * scale
        sf_y = dy0 + (max_y - enu[0][1]) * scale

        parts.append(
            f'<rect x="{ox+8}" y="{oy+8}" width="{cell_w-16}" height="{cell_h-16}" '
            f'rx="10" fill="#0C0D10" stroke="#1F222A" stroke-width="1"/>'
        )
        safe_title = html.escape(title, quote=True)
        safe_subtitle = html.escape(subtitle, quote=True)
        parts.append(
            f'<text x="{ox+20}" y="{oy+30}" fill="#F5F5F7" font-family="sans-serif" '
            f'font-size="13" font-weight="700">{safe_title}</text>'
        )
        parts.append(
            f'<text x="{ox+20}" y="{oy+46}" fill="#9CA3AF" font-family="monospace" '
            f'font-size="11">{safe_subtitle}</text>'
        )
        tag = "polyline" if is_open_stage else "polygon"
        parts.append(
            f'<{tag} points="{pts_str}" fill="none" stroke="#F5F5F7" '
            f'stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>'
        )
        parts.append(f'<circle cx="{sf_x:.1f}" cy="{sf_y:.1f}" r="4.5" fill="#D4FF00"/>')
        if is_open_stage:
            fn_x = dx0 + (enu[-1][0] - min_x) * scale
            fn_y = dy0 + (max_y - enu[-1][1]) * scale
            parts.append(f'<circle cx="{fn_x:.1f}" cy="{fn_y:.1f}" r="4.5" fill="#FF2E20"/>')
    parts.append("</svg>")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(parts), encoding="utf-8")


def verify_file(
    cpath: pathlib.Path,
    circuits_dir: pathlib.Path,
    seen_ids: set[str],
    errors: list[str],
    svg_panels: list[tuple[str, str, list[tuple[float, float]], bool]],
) -> None:
    rel = cpath.relative_to(circuits_dir)
    if len(rel.parts) != 2:
        errors.append(f"{rel}: must live at circuits/<cc>/<circuit_id>.json")
        return

    dir_cc = rel.parts[0]
    try:
        cdef = json.loads(cpath.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        errors.append(f"{rel}: invalid JSON ({exc})")
        return

    if not isinstance(cdef, dict):
        errors.append(f"{rel}: root must be a JSON object")
        return

    cid = cdef.get("id")
    if not isinstance(cid, str) or not SAFE_ID_RE.match(cid):
        errors.append(f"{rel}: invalid id {cid!r}")
        return
    if cid in seen_ids:
        errors.append(f"{rel}: duplicate circuit id {cid!r}")
        return
    seen_ids.add(cid)

    if cpath.stem != cid:
        errors.append(f"{rel}: filename stem {cpath.stem!r} must match id {cid!r}")

    country = cdef.get("country")
    if not isinstance(country, str) or not ISO2_RE.match(country):
        errors.append(f"{cid}: country must be ISO-3166 alpha-2 uppercase, got {country!r}")
    elif country.lower() != dir_cc:
        errors.append(f"{cid}: directory {dir_cc!r} must match lowercase country {country.lower()!r}")

    if cdef.get("schemaVersion") != 1:
        errors.append(f"{cid}: schemaVersion must be 1, got {cdef.get('schemaVersion')!r}")

    name = cdef.get("name")
    if not isinstance(name, dict) or not name.get("en"):
        errors.append(f"{cid}: name.en is required")

    layouts = cdef.get("layouts")
    if not isinstance(layouts, list) or not layouts:
        errors.append(f"{cid}: layouts must be a non-empty list")
        return

    seen_layout_ids: set[str] = set()
    for layout in layouts:
        lid = layout.get("id") if isinstance(layout, dict) else None
        if not isinstance(lid, str) or not SAFE_ID_RE.match(lid):
            errors.append(f"{cid}: invalid layout id {lid!r}")
            continue
        if lid in seen_layout_ids:
            errors.append(f"{cid}/{lid}: duplicate layout id")
            continue
        seen_layout_ids.add(lid)

        rev = layout.get("revision")
        if not isinstance(rev, int) or rev < 1:
            errors.append(f"{cid}/{lid}: revision must be an integer >= 1")

        is_open_stage = bool(layout.get("isOpenStage", False))
        origin = layout.get("origin")
        if not _valid_geo_point(origin):
            errors.append(f"{cid}/{lid}: invalid origin")
            continue

        _valid_gate(layout.get("startFinishGate"), f"{cid}/{lid}.startFinishGate", errors)
        if is_open_stage:
            _valid_gate(layout.get("finishGate"), f"{cid}/{lid}.finishGate", errors)

        for idx, sg in enumerate(layout.get("sectorGates") or []):
            _valid_gate(sg, f"{cid}/{lid}.sectorGates[{idx}]", errors)

        centerline = layout.get("centerline")
        if not isinstance(centerline, list) or len(centerline) < 20:
            errors.append(f"{cid}/{lid}: centerline must contain at least 20 points")
            continue

        bad_pts = [i for i, p in enumerate(centerline) if not _valid_geo_point(p)]
        if bad_pts:
            errors.append(f"{cid}/{lid}: invalid WGS84 points at indices {bad_pts[:5]}")
            continue

        enu = to_enu_points(origin, centerline)
        n = len(enu)
        seg_count = n - 1 if is_open_stage else n
        seg_lens = [
            math.hypot(enu[(i + 1) % n][0] - enu[i][0], enu[(i + 1) % n][1] - enu[i][1])
            for i in range(seg_count)
        ]
        total_m = sum(seg_lens)
        max_seg = max(seg_lens)
        length_m = layout.get("lengthM")
        if not isinstance(length_m, (int, float)) or length_m <= 0:
            errors.append(f"{cid}/{lid}: lengthM must be positive")
            continue

        length_diff = abs(total_m - length_m)
        if length_diff > 15.0:
            errors.append(
                f"{cid}/{lid}: arc-length {total_m:.1f}m differs from lengthM {length_m}m by {length_diff:.1f}m (> 15.0m)"
            )
        if max_seg > 60.0:
            errors.append(f"{cid}/{lid}: max segment jump {max_seg:.1f}m > 60.0m")

        if is_open_stage:
            direction = "P2P"
        else:
            area = signed_area(enu)
            direction = "CCW" if area > 0 else "CW"
            exp_dir = EXPECTED_DIR.get((cid, lid))
            if exp_dir and direction != exp_dir:
                errors.append(f"{cid}/{lid}: direction {direction} != expected {exp_dir}")

        bbox = layout.get("boundingBox")
        if not isinstance(bbox, dict):
            errors.append(f"{cid}/{lid}: boundingBox is required")
        else:
            lats = [p["lat"] for p in centerline]
            lons = [p["lon"] for p in centerline]
            if (
                bbox.get("minLat", 999) > min(lats) + 1e-4
                or bbox.get("maxLat", -999) < max(lats) - 1e-4
                or bbox.get("minLon", 999) > min(lons) + 1e-4
                or bbox.get("maxLon", -999) < max(lons) - 1e-4
            ):
                errors.append(f"{cid}/{lid}: boundingBox does not enclose centerline")

        for c in layout.get("corners") or []:
            if not _valid_geo_point(c):
                errors.append(f"{cid}/{lid}: invalid corner coordinates {c!r}")
                break

        for curb in layout.get("curbs") or []:
            s_idx = curb.get("startIndex")
            e_idx = curb.get("endIndex")
            side = curb.get("side")
            if (
                not isinstance(s_idx, int)
                or not isinstance(e_idx, int)
                or s_idx < 0
                or e_idx >= n
                or s_idx > e_idx
                or side not in ("left", "right")
            ):
                errors.append(f"{cid}/{lid}: invalid curb span {curb!r}")
                break

        print(
            f"[OK] {cid}/{lid} (r{rev}): "
            f"{total_m:.1f}m (meta {length_m}m, diff {length_diff:.2f}m) | "
            f"{layout.get('turnCount', 0)}T | {direction} | {n} pts | maxSeg={max_seg:.1f}m"
        )
        svg_panels.append(
            (
                f"{name['en']} - {layout['name']['en']}",
                f"{total_m:.0f}m | {layout.get('turnCount', 0)}T | {direction} | r{rev}",
                enu,
                is_open_stage,
            )
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify ApexLab circuit definitions.")
    parser.add_argument("--svg", type=pathlib.Path, default=None, help="Render SVG preview sheet.")
    parser.add_argument("--only", type=str, default=None, help="Verify only a single circuit id.")
    args = parser.parse_args()

    repo_root = pathlib.Path(__file__).resolve().parent.parent
    circuits_dir = repo_root / "circuits"
    files = sorted(circuits_dir.rglob("*.json"))
    if args.only:
        files = [f for f in files if f.stem == args.only]
    if not files:
        print("No circuit JSON files found.", file=sys.stderr)
        return 1

    errors: list[str] = []
    seen_ids: set[str] = set()
    svg_panels: list[tuple[str, str, list[tuple[float, float]], bool]] = []

    for f in files:
        verify_file(f, circuits_dir, seen_ids, errors, svg_panels)

    if args.svg and svg_panels:
        render_svg(svg_panels, args.svg)
        print(f"Rendered SVG silhouette sheet to {args.svg}")

    if errors:
        print("\nVERIFICATION FAILED:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(f"\nVerified {len(seen_ids)} circuits ({len(svg_panels)} layouts) with 0 errors.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
