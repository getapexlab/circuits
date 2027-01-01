# ApexLab Circuits — Agent Guidelines (`AGENTS.md`)

Open-source circuit geometry repository and GitHub Pages OTA publisher for **ApexLab** (`https://github.com/getapexlab/circuits`).

## 1. Role in the ApexLab Ecosystem

| Repo / Endpoint | Role |
|---|---|
| `getapexlab/circuits` (**this repo**) | Single source of truth (SSOT) for verified circuit & open-stage JSON definitions and GitHub Pages OTA publishing |
| `https://getapexlab.github.io/circuits/v1/manifest.json` | Live OTA catalog consumed by the ApexLab mobile app (`OtaCircuitRepository`) |
| `https://getapexlab.github.io/circuits/v1/web/circuits.json` | 2D SVG projection consumed by `apexlab-frontend` |
| `apexlab-app` (`kr.getsolaris.apexlab`) | Offline-first Flutter app; bundles baseline circuits and pulls OTA updates from this repo |
| `apexlab-api` (`api.getapexlab.com`) | Backend REST API; seeds official Korea reference laps keyed by `LayoutKey(circuitId, layoutId, revision)` |

## 2. Repository Structure

```text
circuits/<cc>/<circuit_id>.json   # Source circuit definitions (ISO-2 lowercase <cc>)
schema/circuit.schema.json        # JSON Schema (draft 2020-12)
tools/verify_circuits.py          # Zero-dependency geometry, bounds & schema validator
tools/build_ota.py                # Builds dist/ (manifest.json, circuit JSONs, web JSON, index.html)
.agents/skills/                   # Contributor agent skills (add-circuit, verify-circuit-geometry, update-circuit-revision)
.github/workflows/                # PR validation & GitHub Pages OTA deploy
```

## 3. Available Agent Skills

Activate the matching skill before editing circuits:

- [`.agents/skills/add-circuit/SKILL.md`](./.agents/skills/add-circuit/SKILL.md) — Add a new race circuit, kart track, or point-to-point open stage from OSM or GPS data.
- [`.agents/skills/verify-circuit-geometry/SKILL.md`](./.agents/skills/verify-circuit-geometry/SKILL.md) — Inspect and validate geometry, arc length, driving direction, gates, and SVG silhouettes.
- [`.agents/skills/update-circuit-revision/SKILL.md`](./.agents/skills/update-circuit-revision/SKILL.md) — Modify an existing circuit safely while enforcing `LayoutKey` revision rules.

## 4. Mandatory Invariants

1. **File placement & IDs**: Every circuit MUST live at `circuits/<cc>/<circuit_id>.json`, where `<cc>` is lowercase `country` (`[a-z]{2}`), filename stem equals `id`, and `id` matches `^[a-z0-9][a-z0-9_]{1,63}$`.
2. **Never break `LayoutKey` history**: Never rename or delete published `id` or `layout.id` values. Whenever `startFinishGate`, `finishGate`, `sectorGates`, or `centerline` geometry changes on an existing layout, increment `layout.revision` by `+1`.
3. **Geometry tolerances**:
   - All coordinates must be finite WGS84 (`lat ∈ [-90, 90]`, `lon ∈ [-180, 180]`).
   - Computed ENU arc length must match `lengthM` within `±15.0 m`.
   - Maximum distance between adjacent `centerline` points must be `≤ 60.0 m`.
   - Open stages (`isOpenStage: true`) MUST define `finishGate` and compute open polyline length (`0 .. n-1`).
4. **Never commit generated artifacts**: Do not commit `dist/` or temporary `.svg` previews. GitHub Actions builds and publishes `dist/` on every merge to `main`.
5. **Data provenance**: Keep ODbL 1.0 attribution in `calibrationMeta` for all OpenStreetMap-derived circuits (`source: "osm_raceway_verified"`).
6. **Korea reference-lap parity**: If updating any of the 5 official Korea circuits (`kr_inje_speedium`, `kr_yeongam_kic`, `kr_yongin_amg_speedway`, `kr_bmw_driving_center`, `kr_taebaek_speedway`), note the `revision` change clearly in the PR so `apexlab-api` seeded reference laps stay aligned.

## 5. Verification Commands

Run both commands before opening or updating any PR:

```bash
python3 tools/verify_circuits.py
python3 tools/build_ota.py
```

For visual inspection of a specific circuit:

```bash
python3 tools/verify_circuits.py --only <circuit_id> --svg preview.svg
```
