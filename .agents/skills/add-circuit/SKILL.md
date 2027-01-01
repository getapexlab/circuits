---
name: add-circuit
description: Add a new race circuit, kart track, or point-to-point open stage to circuits/<cc>/<circuit_id>.json with verified WGS84 geometry, gates, corners, and OTA validation.
---

# Add a New Circuit to ApexLab Circuits

Follow this workflow whenever a user or contributor asks to add a new venue, track layout, or point-to-point stage to `getapexlab/circuits`.

## 1. Choose Naming and File Path

- `country`: uppercase ISO 3166-1 alpha-2 code (e.g. `JP`, `KR`, `DE`, `US`).
- `id`: lowercase `^[a-z0-9][a-z0-9_]{1,63}$`, prefixed with lowercase country code (e.g. `jp_okayama_international`, `kr_pocheon_raceway`).
- File path: `circuits/<cc>/<id>.json` (e.g. `circuits/jp/jp_okayama_international.json`).
- Check that no existing file in `circuits/` already covers the same venue.

## 2. Gather and Orient Geometry

1. **Preferred source — OpenStreetMap (`highway=raceway`)**:
   - Query Overpass API or OSM way/relation for the track centerline.
   - Verify the driving direction (CW vs CCW) from official track maps or OSM `oneway=yes` tags.
   - Rotate the closed loop so `centerline[0]` sits directly on the official Start/Finish line on the main straight.
   - Resample points along the loop to roughly `10–15 m` intervals (mandatory maximum segment jump: `≤ 60.0 m`; aim for 150–500 points depending on track length).
2. **Alternative source — Point-to-Point Open Stage (`isOpenStage: true`)**:
   - Order `centerline` from start (`0`) to finish (`n - 1`) without closing back to `0`.
   - Set `"isOpenStage": true` and populate both `startFinishGate` (at index `0`) and `finishGate` (at index `n - 1`).

## 3. Compute Derived Fields Accurately

Do not hand-estimate derived geometry fields — compute them via Python using WGS84 → ENU projection (reusing `geo_to_ecef` / `to_enu_points` from `tools/verify_circuits.py`):

- `origin`: `centerline[0]` (`{"lat": ..., "lon": ...}`).
- `boundingBox`: exact `minLat`, `maxLat`, `minLon`, `maxLon` across all points in `centerline`.
- `lengthM`: total ENU polyline length rounded to 1 decimal place (closed loop wraps `n-1 → 0`; open stage stops at `n-1`).
- `startFinishGate`: segment `a` → `b` perpendicular to the tangent at `centerline[0]`, spanning `±12 m` to `±16 m` across the track, with `headingDeg` (`0–360`, 0 = North, 90 = East) matching travel direction.
- `sectorGates`: typically 2 sector gates (`s1`, `s2`) placed at roughly 1/3 and 2/3 of total arc length, perpendicular to local track tangent.
- `corners`: apex markers (`number`, `name` like `"T1"`, `lat`, `lon`) matching `turnCount`.
- `curbs`: optional array of `{"startIndex", "endIndex", "side": "left" | "right"}` with valid indices in `[0, len(centerline) - 1]`.

## 4. Fill Metadata & Licensing

- `schemaVersion`: `1`
- `sourceType`: `"remote"`
- `name`: `{"ko": "...", "en": "..."}` (`en` is required; provide natural Korean name in `ko` when known, or fall back to the English name).
- `region`: concise local region string.
- `calibrationMeta`:
  - If OSM-derived:
    ```json
    {
      "source": "osm_raceway_verified",
      "version": "1.0.0",
      "note": "Verified OpenStreetMap (ODbL) highway=raceway WGS84 geometry; oriented to official driving direction."
    }
    ```
  - If GPS-recorded or original: use `"source": "community_gps_verified"` and document how it was recorded in `note`.
- Every new layout starts at `"revision": 1`.

## 5. Validate Before Opening a PR

Run all checks and inspect the rendered SVG:

```bash
python3 tools/verify_circuits.py --only <id> --svg preview.svg
python3 tools/verify_circuits.py
python3 tools/build_ota.py --out dist
```

Confirm:
- `verify_circuits.py` exits with `0` (length diff `≤ 15.0 m`, max segment `≤ 60.0 m`, valid boundingBox, valid gates).
- `preview.svg` shows the expected silhouette, yellow Start/Finish dot on the pit straight (and red Finish dot for open stages), and no stray spikes or self-crossing artifacts.
- Remove `preview.svg` and `dist/` (never commit generated files).
- If adding a major closed circuit with a known driving direction, optionally add its `(circuit_id, layout_id): "CW" | "CCW"` entry to `EXPECTED_DIR` in `tools/verify_circuits.py`.
