# ApexLab Circuits

Open-source circuit geometry database for [ApexLab](https://getapexlab.com).

This repository holds the source JSON files for every circuit and point-to-point stage supported by ApexLab. When changes land on `main`, GitHub Actions validates the geometry, builds a versioned manifest with SHA-256 digests, and publishes the static catalog to GitHub Pages for over-the-air (OTA) updates in the mobile app.

## Live OTA Endpoints

Published automatically from `main` via GitHub Pages:

- **Manifest**: `https://getapexlab.github.io/circuits/v1/manifest.json`
- **Circuit JSON**: `https://getapexlab.github.io/circuits/v1/circuits/<cc>/<circuit_id>.json`
- **Web 2D projection**: `https://getapexlab.github.io/circuits/v1/web/circuits.json`

Clients send `If-None-Match` (ETag) against `manifest.json` and download individual circuit files only when their SHA-256 hash changes.

## Repository Layout

```text
circuits/
  <cc>/<circuit_id>.json   # One file per venue, grouped by lowercase ISO-2 country code
schema/
  circuit.schema.json      # JSON Schema (draft 2020-12) for circuit definitions
tools/
  verify_circuits.py       # Checks WGS84 bounds, arc length, segment spacing, and direction
  build_ota.py             # Generates dist/v1/manifest.json, circuit files, and web JSON
.agents/skills/            # Skills for AI coding agents contributing to this repo
.github/workflows/         # PR validation and GitHub Pages deployment
```

## Contributing a Circuit

You can add a new race circuit, kart track, or point-to-point stage (hillclimb / touge / gymkhana), or fix an existing gate or corner marker.

### 1. Fork and create a file

Create `circuits/<cc>/<circuit_id>.json` where:
- `<cc>` is the lowercase ISO 3166-1 alpha-2 country code (`kr`, `jp`, `de`, `us`, ...).
- `<circuit_id>` matches `^[a-z0-9][a-z0-9_]{1,63}$` and starts with `<cc>_` (for example, `jp_okayama_international`).
- Each file matches [`schema/circuit.schema.json`](./schema/circuit.schema.json).

### 2. Geometry requirements

- **Coordinates**: WGS84 decimal degrees (`lat` in `[-90, 90]`, `lon` in `[-180, 180]`), ordered in the actual driving direction starting at the Start/Finish line (`centerline[0]`).
- **Spacing**: No consecutive points more than `60 m` apart (around `10–15 m` spacing works best for 25 Hz timing).
- **Length**: Computed arc length must be within `±15 m` of `lengthM`.
- **Start/Finish & sector gates**: Segments `a` → `b` crossing the track width, with `headingDeg` (`0–360`, clockwise from true north) pointing in the direction of travel.
- **Open stages**: Set `"isOpenStage": true` and include a separate `finishGate` at the end of the centerline.
- **Attribution**: If the centerline comes from OpenStreetMap, set `calibrationMeta.source` to `"osm_raceway_verified"` and note OpenStreetMap (ODbL) in `calibrationMeta.note`.

### 3. Verify locally

Requires Python 3.10+ (standard library only, no pip install needed):

```bash
python3 tools/verify_circuits.py
python3 tools/verify_circuits.py --only <circuit_id> --svg preview.svg
python3 tools/build_ota.py
```

Open `preview.svg` in a browser to check the track silhouette and the Start/Finish dot (yellow) before pushing. Do not commit `dist/` or `preview.svg`.

### 4. Revision rules when editing existing circuits

ApexLab isolates lap times, personal bests, and reference laps by `(circuitId, layoutId, revision)`.

- **Keep `revision` unchanged** for display-only edits (`name`, `region`, `calibrationMeta.note`, minor corner label fixes).
- **Increment `revision` by `+1`** whenever you move `startFinishGate`, `finishGate`, `sectorGates`, or change `centerline` geometry enough to shift lap distance or timing.
- Never rename or delete an existing `id` or `layout.id` once published.

### 5. Open a pull request

Push your branch and open a PR against `main`. CI runs `verify_circuits.py` and `build_ota.py` automatically. See [CONTRIBUTING.md](./CONTRIBUTING.md) for the full checklist and [AGENTS.md](./AGENTS.md) if you are contributing with an AI coding agent.

## License

- Code, scripts, schemas, and docs: [MIT License](./LICENSE)
- OpenStreetMap-derived circuit geometry: [ODbL 1.0](./DATA_LICENSE.md) (© OpenStreetMap contributors)
