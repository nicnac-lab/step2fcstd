# step2fcstd — working spec (shared by all agents)

## Goal
Convert a "dumb" STEP solid (mostly Plasticity exports, mm) into a FreeCAD 1.1.3 `.FCStd` that contains:
- one PartDesign `Body` built from Pad / Pocket / Hole-as-Pocket / Groove / Revolution / Fillet / Chamfer features
- sketches that are **all** `FullyConstrained == True`, with no redundant or conflicting constraints
- a Spreadsheet named `Dims` whose aliases drive every sketch dimension and feature length by expression
- regions the tool cannot recognise kept as clearly named reference geometry (a `Part::Feature` outside the Body, or a BaseFeature), and listed in the report
- a JSON report (contract below)

## Environment
- FreeCAD 1.1.3 conda env at `/opt/fc`. Run scripts with `/opt/fc/bin/python` after `sys.path.append('/opt/fc/lib')`, or with `/opt/fc/bin/freecadcmd script.py`. `freecadcmd` mangles `sys.argv`; the package must work under `/opt/fc/bin/python -m step2fcstd ...`.
- 2 CPUs, 7 GB RAM. Keep any single conversion under about 2 minutes for corpus parts.
- Repo: `/home/claude/step2fcstd`, branch `develop`. Do **not** push; the orchestrator commits and pushes.

## Directory ownership (avoid edit collisions)
- `src/step2fcstd/` — builder agent only
- `tests/unit/` — builder agent
- `tests/corpus/` (generator, STEP files, `expected/*.json`) and `tests/harness/` — test agent only
- `docs/` — orchestrator; agents may add `docs/notes-<agent>.md`
- `proof_of_concept/` — read-only reference

## CLI contract (the test harness depends on this)
```
/opt/fc/bin/python -m step2fcstd INPUT.stp -o OUTPUT.FCStd [--report REPORT.json] [--snap 0.01] [--tolerance 0.01] [--quiet]
```
Exit codes: 0 = converted and verified within tolerance; 2 = converted but with flagged/unrecognised regions or deviation above tolerance; 1 = failed (no usable output).

Report JSON (`--report`; default `OUTPUT.report.json`):
```json
{
  "input": "path", "output": "path", "freecad_version": "1.1.3",
  "status": "ok | partial | failed",
  "volume_ref": 0.0, "volume_out": 0.0, "volume_rel_error": 0.0,
  "max_deviation_mm": 0.0,
  "all_sketches_fully_constrained": true,
  "sketches": [{"name": "SkBase", "fully_constrained": true, "dof": 0, "constraints": 11}],
  "features": [{"name": "Pad001", "type": "Pad", "sketch": "SkBase", "volume_delta": 0.0}],
  "dims": {"BaseWidth": 140.0},
  "flagged": [{"kind": "freeform|unsupported|boolean_failure|deviation", "faces": 3, "area": 12.3, "bbox": [0,0,0,1,1,1], "note": "..."}],
  "timings_s": {"load": 0.0, "recognise": 0.0, "build": 0.0, "verify": 0.0, "total": 0.0},
  "warnings": ["..."]
}
```

## Known FreeCAD 1.1 / OpenCascade gotchas (from the KindleStand proof of concept)
- `Pocket.Midplane` is deprecated: use `SideType` in {`One side`, `Two sides`, `Symmetric`} with `Type`/`Type2` in {`Length`, `ThroughAll`, `UpToFirst`, `UpToFace`, `UpToShape`}. `TwoLengths` is no longer a `Type`.
- Reference a sketch construction line as a revolution axis with `(sketch, ["Axis0"])`. A revolution axis must lie in the sketch plane.
- Exactly tangent or coincident cutters can fail **silently**: the feature says valid and up to date but removes nothing, or adds material. Every feature must check that its volume changed in the expected direction; recover by reordering, a small overlap (for example 0.05 mm or a 3° lead-in), or flagging.
- Boolean comparison of reference vs output breaks on coincident faces (common volume = 0). Verify with point-sampled surface distance in both directions (see `proof_of_concept/kindlestand/devcheck.py`), plus volumes.
- Constraint bookkeeping: Symmetric about an axis implies Horizontal/Vertical, so adding both is redundant. Signed DistanceX/DistanceY from the root point (-1,1) handle negative offsets. Check `sketch.solve() == 0`, `sketch.FullyConstrained`, and that there are no redundant or conflicting constraints (`sketch.getRedundant...`/`MalformedConstraints`/solver messages; find the 1.1 API).
- Sketches on `XZ_Plane`: check the orientation empirically. Symmetric pockets avoid direction ambiguity; otherwise test and set `Reversed`.
- Plasticity STEP: several solids that touch on shared faces, so fuse and `removeSplitter()`. Values are unrounded (81.037936534). Headers contain the user's local file path; never commit such paths.

## Recognition approach (v1)
1. Load the STEP, fuse the solids, `removeSplitter()`, check validity.
2. Classify faces; find the principal axes (default world X/Y/Z, then dominant plane normals).
3. 2.5D decomposition: for each axis, slice and group into height bands where the cross-section is constant. Build stock from the first band, then add pads and pockets band by band. Holes and coaxial cylinders become circle-profile pockets that share a centre line in Dims.
4. Profile → sketch: lines and arcs (and full circles) from section edges. Merge collinear segments and fit arcs. Infer coincident/horizontal/vertical/tangent/equal/symmetric constraints, then add dimensions greedily (distances from the origin or between features, radii/diameters) until the solver reports DoF = 0. Every dimensional constraint gets a `Dims` alias and an expression.
5. Fillets and chamfers on edges between recognised faces: preferably as sketch arcs when they lie in the profile plane; otherwise as PartDesign Fillet/Chamfer features.
6. Freeform/BSpline regions: try a torus/cylinder fit within tolerance; otherwise flag them and keep them as reference.
7. Verify and write the report.

## Definition of done (final)
- KindleStand converts automatically: exterior faces ≤ 0.01 mm deviation, all sketches fully constrained, cable-bend region allowed to be flagged or approximated.
- Corpus tiers 1–4 (see the test agent's notes) pass; higher tiers either pass or produce clean `partial` reports, never crashes or silently wrong geometry.
- Unit tests pass; the code-review agent has no open high-severity findings.
- README documents installation (Linux + Windows/Miniforge), usage, limitations and the report format.
