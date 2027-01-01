---
name: update-circuit-revision
description: Safely update an existing circuit's gates, centerline, corners, or metadata while preserving LayoutKey lap history and cross-repo parity.
---

# Update an Existing Circuit Safely

Use this skill whenever modifying a circuit file that already exists on `main`.

## 1. Decide Whether `revision` Must Increment

ApexLab keys all saved sessions, personal bests, and reference laps by `LayoutKey(circuitId, layoutId, revision)`. Changing timing geometry without bumping `revision` causes old laps to compare against misaligned distance progress.

| Edit | Increment `layout.revision`? |
|---|---|
| Fixing `name`, `region`, or `calibrationMeta.note` | **No** |
| Adding a new layout (`layouts.append(...)`) | New layout uses `revision: 1`; keep existing layouts unchanged |
| Minor corner label typo (`T3` name) without moving gates | **No** |
| Moving `startFinishGate`, `finishGate`, or `sectorGates` | **Yes (`revision + 1`)** |
| Re-tracing `centerline`, changing `lengthM`, or flipping direction | **Yes (`revision + 1`)** |

**Never** rename or delete a published `circuit.id` or `layout.id`.

## 2. Apply the Edit

1. Edit `circuits/<cc>/<circuit_id>.json`.
2. Recompute `lengthM`, `boundingBox`, and `origin` if `centerline` changed.
3. Update `calibrationMeta.version` (e.g. `"2.0.0"` → `"2.1.0"`) and briefly explain what changed in `calibrationMeta.note` if helpful.
4. Keep `"sourceType": "remote"`.

## 3. Check Cross-Repo Impact

- **Official Korea circuits** (`kr_inje_speedium`, `kr_yeongam_kic`, `kr_yongin_amg_speedway`, `kr_bmw_driving_center`, `kr_taebaek_speedway`):
  - If `revision` changes on any of these 5 circuits, note it prominently in the PR description so `apexlab-api` seeded reference laps (`V*` Flyway migrations / `reference` domain) can be updated in sync.
- **OTA manifest diff**:
  - Run `python3 tools/build_ota.py --out dist` and confirm only the intended circuit's `sha256` and `revision` changed in `dist/v1/manifest.json`.

## 4. Verify and Clean Up

```bash
python3 tools/verify_circuits.py --only <circuit_id> --svg preview.svg
python3 tools/verify_circuits.py
python3 tools/build_ota.py --out dist
```

Delete `preview.svg` and `dist/` before committing so only clean source JSON changes appear in `git diff`.
