---
name: verify-circuit-geometry
description: Audit and review circuit JSON files or pull requests for WGS84 accuracy, arc-length parity, driving direction, gate perpendicularity, and visual silhouette correctness.
---

# Verify Circuit Geometry

Use this skill when reviewing a pull request, debugging lap-timing anomalies, or auditing circuit JSON files in `circuits/`.

## 1. Run Automated Verification

```bash
python3 tools/verify_circuits.py
python3 tools/build_ota.py --out dist
```

To inspect a single circuit and generate a visual silhouette sheet:

```bash
python3 tools/verify_circuits.py --only <circuit_id> --svg preview.svg
```

## 2. Check Geometry & Timing Invariants

Verify every modified or added layout against these criteria:

1. **ID & path hygiene**:
   - Path is `circuits/<cc>/<circuit_id>.json` with lowercase ISO-2 `<cc>`.
   - `country.lower() == <cc>` and filename stem equals `id`.
   - `id` and every `layout.id` match `^[a-z0-9][a-z0-9_]{1,63}$`.
2. **Arc length & smoothness**:
   - ENU arc length matches `lengthM` within `±15.0 m`.
   - Maximum segment length is `≤ 60.0 m` (ideally `10–25 m`; large gaps degrade live delta interpolation).
   - No sudden 180° hairpin glitches or duplicate identical points at the seam (`centerline[-1]` vs `centerline[0]`).
3. **Driving direction**:
   - Closed circuits: positive ENU signed area = `CCW`, negative = `CW` (note: figure-8 circuits like `jp_suzuka` must be checked by segment flow from `centerline[0]` → `centerline[1]`).
   - Confirm `startFinishGate.headingDeg` agrees with the bearing from `centerline[0]` to `centerline[1]` within `±20°`.
4. **Gate width & crossing geometry**:
   - Check Euclidean distance between gate `a` and `b` in ENU — it should typically be `18–35 m` (wider than `trackWidthM` so cars running wide on exit still trigger the gate, but narrow enough not to intersect an adjacent pit lane or nearby corner).
   - For open stages (`isOpenStage: true`), verify `finishGate` sits near `centerline[-1]` with heading aligned to the final segment.
5. **Visual inspection**:
   - Open `preview.svg` (or render a local check) and verify the yellow Start/Finish dot lies on the actual main straight and the silhouette matches the venue.
6. **OTA output sanity**:
   - Confirm `dist/v1/manifest.json` contains the expected `sha256`, `bytes`, `path`, and `layouts[].revision`.
   - Confirm `dist/v1/web/circuits.json` builds cleanly without NaN/Infinity values.

## 3. Report Findings Clearly

Group issues by severity:
- **Blocking**: schema failure, wrong driving direction, length error `> 15 m`, missing `finishGate` on open stage, missing `revision` bump on geometry change, or missing ODbL attribution on OSM data.
- **Advisory**: uneven resampling, sub-optimal sector split positions, or missing Korean display name (`name.ko`).
