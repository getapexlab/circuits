## Summary

- Circuit ID(s):
- Change type: `[ ] New circuit` / `[ ] New layout` / `[ ] Geometry or gate fix` / `[ ] Metadata only`

## Verification

- [ ] `python3 tools/verify_circuits.py` passes with 0 errors
- [ ] `python3 tools/build_ota.py` succeeds (and `dist/` is not committed)
- [ ] Checked silhouette SVG (`--svg preview.svg`) for shape, Start/Finish position, and CW/CCW direction
- [ ] Bumped `layout.revision` if gates or centerline geometry changed on an existing layout
- [ ] Included proper data provenance / ODbL attribution in `calibrationMeta`
