# Contributing to ApexLab Circuits

Thanks for helping expand and maintain the circuit database.

## Quick Checklist Before Opening a PR

1. File path matches `circuits/<cc>/<circuit_id>.json` (`<cc>` = lowercase `country`, filename stem = `id`).
2. `python3 tools/verify_circuits.py` exits with code `0`.
3. `python3 tools/build_ota.py` exits with code `0` (do not commit `dist/`).
4. Visual check with `python3 tools/verify_circuits.py --only <circuit_id> --svg preview.svg` confirms:
   - Track shape matches satellite imagery.
   - Start/Finish marker (yellow dot) sits on the real start/finish straight.
   - Driving direction (CW / CCW / P2P) is correct.
   - For open stages, the finish marker (red dot) sits at the end of the stage.
5. `revision` is incremented if gates or centerline geometry changed on an existing layout.
6. Data provenance is recorded in `calibrationMeta` (OpenStreetMap ODbL attribution if OSM-derived).

## Adding a Circuit From OpenStreetMap

1. Locate the `highway=raceway` way or relation on [OpenStreetMap](https://www.openstreetmap.org/).
2. Extract ordered WGS84 coordinates in the official driving direction, starting at the Start/Finish line.
3. Resample points to ~10–15 m intervals (never exceeding 60 m between adjacent points).
4. Compute:
   - `origin`: usually `centerline[0]`
   - `boundingBox`: min/max `lat` and `lon` covering the full centerline
   - `lengthM`: total ENU arc length rounded to 0.1 m
   - `startFinishGate`: line perpendicular to track heading at `centerline[0]`, ~20–24 m wide
   - `sectorGates`: typically 2 gates splitting the lap into 3 roughly equal sectors
5. Add `corners` (apex coordinates) and optional `curbs` (index spans into `centerline`).
6. Set:
   ```json
   "calibrationMeta": {
     "source": "osm_raceway_verified",
     "version": "1.0.0",
     "note": "Verified OpenStreetMap (ODbL) highway=raceway WGS84 geometry."
   }
   ```

## Adding a Point-to-Point Open Stage

For hillclimbs, touge roads, or non-loop courses:
- Set `"isOpenStage": true` on the layout.
- Place `startFinishGate` at `centerline[0]` (start line) and `finishGate` at `centerline[-1]` (finish line).
- `lengthM` is the open polyline length from point `0` to `n - 1` (do not close back to `0`).

## Revision Policy

Existing drivers have recorded sessions tied to `(circuitId, layoutId, revision)`.

| Change Type | Bump `revision`? |
|---|---|
| Fix typo in `name`, `region`, or `calibrationMeta.note` | No |
| Add a new layout to an existing circuit | New layout starts at `1` |
| Adjust `corners` or `curbs` slightly without moving gates | No |
| Move `startFinishGate`, `finishGate`, or `sectorGates` | **Yes (`+1`)** |
| Re-trace `centerline` or change `lengthM` | **Yes (`+1`)** |

## Using an AI Coding Agent

This repository includes [`AGENTS.md`](./AGENTS.md) and focused skills under `.agents/skills/`:
- `add-circuit` — step-by-step workflow to add a new venue or stage
- `verify-circuit-geometry` — audit geometry, direction, gates, and SVG output
- `update-circuit-revision` — safely revise an existing circuit without breaking timing history
