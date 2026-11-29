# step2fcstd test corpus and harness

Everything runs from the repo root under a Python that can import FreeCAD 1.1. The commands below show the original Linux path, `/opt/fc/bin/python`; on Windows use `"C:\Program Files\FreeCAD 1.1\bin\python.exe"`. The harness runs the converter with the same interpreter it was started with.

## 1. Regenerate the corpus

```
/opt/fc/bin/python tests/corpus/generate.py              # all 70 parts (T1-T7), a few seconds
/opt/fc/bin/python tests/corpus/generate.py --tier T2     # or --only t2_blind_hole,t3_link
```

- Writes `tests/corpus/step/<name>.stp`, `tests/corpus/expected/<name>.json` and `tests/corpus/index.json`.
- It is deterministic: fixed seeds, and STEP `FILE_NAME` headers are scrubbed to a fixed timestamp with no author or path. A rerun is byte-identical.
- Each STEP file is written through the `Import` module (AP214 with product structure; multi-solid parts become several products, like Plasticity output). The file is then re-imported and must reproduce the built volume to within 1e-6 relative.
- `t6_kindlestand.stp` is `proof_of_concept/kindlestand/KindleStand.stp` with its header scrubbed. The geometry is unchanged.

The ground truth for each part lives in `expected/<name>.json`:
- `tier`, `description` and `features`: the intended feature tree, as a description.
- `key_dims`: values that must appear in `Dims`. Each entry has `alt` values that are also accepted, such as a radius for a diameter or a complementary depth.
- `optional_dims`: positions and counts. Reported, but not graded.
- The fused reference geometry: `volume`, `area`, `bbox`, `faces_by_type`, `n_faces`, `n_solids_in_file`.
- Flags: `expect_flagged` (freeform) and `multi_solid`.

| Tier | Parts | Content |
|---|---|---|
| T1 | 4 | box, off-origin box, disc, unrounded Plasticity-style plate |
| T2 | 6 | through hole, blind hole, rect pocket, obround through slot, counterbore, open channel |
| T3 | 9 | L, T, U extrusions, rounded plate, mixed-radius plate, 2 and 3 step blocks, polygon with angled notch, tangent-arc link |
| T4 | 8 | boss + 4-hole rect pattern, boss + 6-hole PCD, pocket with 3D floor fillet, chamfered top, filleted top + rounded corners, extruded along X, extruded along Y, pockets from the sides |
| T5 | 6 | stepped shaft (Z) with groove, shaft along X with chamfers, revolved flange + bolt circle, plate rotated 30° about Z, block tilted 15° about X, mirror-symmetric plate with hole row |
| T6 | 10 | review probes (slot tangent to a wall, hole axis on a band mid-plane), 3 touching solids, 2 coplanar touching solids, hole tangent to a wall, boss tangent to a wall, coplanar cutters, BSpline freeform bump, 0.2 mm rib/floor, KindleStand |
| T7 | 27 | fuzz/realistic (`corpus/t7_fuzz.py`). 7 review probes: D2 hole, 0.5 mm part with a D0.1 hole, 1000 mm part, two disjoint solids, edge-touching boxes, inch-unit STEP, coaxial D20/D10 holes. Plus 20 seeded random compositions `t7_rand_NN` (seed 7700+NN) with 2-6 features: rounded corners, stepped band, perimeter fillet/chamfer, pockets (some with rounded corners), obround slots, rect/row/mixed/polar hole patterns including holes of 2 mm or less, counterbores, side pockets and windows. Values are unrounded and the stock sits at random, mostly negative, coordinates. |

## 2. Run the harness

```
/opt/fc/bin/python tests/harness/run_corpus.py                       # whole corpus, 1 job
/opt/fc/bin/python tests/harness/run_corpus.py --tier T1,T2 --jobs 2
/opt/fc/bin/python tests/harness/run_corpus.py --only t4_extrude_x
/opt/fc/bin/python tests/harness/run_corpus.py --verify-only DIR     # grade existing DIR/<name>.FCStd (+ .report.json)
```

Options:
- `--timeout 180`: converter time limit per part.
- `--verify-timeout 600`
- `--tol 0.01` / `--snap 0.01`: passed to the CLI and used for grading.
- `--src DIR`: the package root put on PYTHONPATH. The default is `src/`.
- `--out DIR`: the default is `tests/harness/results/`.

Outputs:
- `results/results.json`: everything, including the full verifier output for each part.
- `results/SUMMARY.md`: tier table, a line for each part with its reason, top causes, and the slowest parts.
- `results/work/`: the FCStd files, the tool reports, and the convert logs.

For each part the harness:
1. Runs `/opt/fc/bin/python -m step2fcstd IN.stp -o OUT.FCStd --report OUT.report.json --tolerance T --snap S` with `PYTHONPATH=src`.
2. Runs `verify_part.py` in a fresh process. Nothing it checks comes from the tool's report:
   - **open**: the FCStd opens, with exactly one `PartDesign::Body`.
   - **body**: every object is touched and fully recomputed. The Body must then be valid and exactly one solid, with no object Invalid, and the stored shape must equal the recomputed one.
   - **volume**: relative error against the fused input STEP. The limit is `max(1e-5, 0.5·tol·area/volume)`, which corresponds to a uniform tol/2 surface offset.
   - **deviation**: bidirectional point-sampled surface distance (`geomcheck.surface_deviation`).
     - Samples per face come from a parameter grid inside the trimmed domain, scaled by area, plus edge discretisation.
     - Distances use bbox-pruned surface projection, with an exact `distToShape` fallback.
     - Faces above tol/2 are re-sampled densely, so the reported maximum converges on small features.
   - **sketches**: every `Sketcher::SketchObject` must meet all of these:
     - `solve()==0` and `FullyConstrained`.
     - No `Conflicting`, `Redundant`, `PartiallyRedundant` or `Malformed` constraints.
     - It is not empty.
   - **dims_drive_sketches** (note only): the share of driving dimensional constraints that carry an expression.
   - **dims**: a `Dims` spreadsheet exists, and every expected key dimension (or one of its `alt` values) matches some alias value within `snap`. Signs are ignored.
   - **param**: the alias of the first matched key dimension is scaled by 1.1 and recomputed. The Body must still be one valid solid, and its volume, bbox or centre of mass must have changed.
   - **param_sweep**: every constant Dims alias (formula cells excluded) is edited by x1.1 and x0.9, one at a time. After each edit:
     - The Body must be one valid solid with no extra shell, so a pocket that turns into a sealed void counts as a break.
     - No object may be Invalid, and every sketch must solve.
     - The original value is restored before the next edit. After a failed edit, the model must come back to its baseline, or the file is reopened.
     - The result is `param_robust_ratio` = robust edits / edits.
3. Grades the part and checks the report for consistency (below).

SUMMARY.md records the converter commit, a dirty flag and a hash of `src/` for each run. `--merge d1,d2,...` combines batch runs and warns when the source differed between or during batches.

## 3. Grading

- **pass**: all of the following hold:
  - exit 0 and `status: ok`
  - measured deviation ≤ tol (0.01 mm)
  - volume within its limit
  - all sketches healthy
  - all key dims present
  - the param edit works
- **partial**: the tool ran and its claims are honest, but something falls short of pass. Examples are exit 2 with `partial`, deviation above tol that is reported, an under-constrained sketch that is reported, missing dims, or a broken param edit.
- **fail**, always:
  - a crash: exit not in {0, 1, 2}, exit 1 without a report, or a timeout
  - exit 1 or `status: failed`
  - exit code inconsistent with the status (0↔ok, 2↔partial, 1↔failed)
  - output missing, more than one Body, or a Body that is invalid or not one solid
  - **overclaim**:
    - `status: ok` with deviation or volume over the limit (silent wrong geometry)
    - `status: ok` with flagged regions or bad sketches
    - a reported `max_deviation_mm` that is more than 0.005 mm and 25 % below what was measured, while the measurement is above tol
    - `all_sketches_fully_constrained: true` when the harness disagrees

Tier gates, shown in SUMMARY.md:
- **T1–T4: every part must pass** (deviation ≤ 0.01 mm, all sketches fully constrained, Dims, and **100 % param robustness**).
- **T5–T7: no fail.** Param robustness is reported but does not gate. `partial` is acceptable when it is flagged honestly. Examples are `t6_freeform_bump` and `t6_kindlestand`, whose freeform or bend regions are expected to be flagged.
- A crash or silent wrong geometry is a fail in every tier.

## 4. Harness self-test

```
/opt/fc/bin/python tests/harness/selftest/selftest.py      # about 45 s
```

1. Verifies the proof-of-concept `KindleStand.FCStd` against the corpus KindleStand STEP. Expected: max deviation ≈ 0.47 mm, with every face above tolerance inside the cable channel (|x| < 2), and sketches, Dims and the param edit all OK.
2. Runs a **mock converter** (honest box parts must also be 100 % robust in the sweep) (`selftest/mock_src/step2fcstd`, which models every part as its bounding box) in the modes `honest`, `liar`, `underdef`, `redundant`, `nodims` and `crash`, and asserts the grade each one gets.

The mock is used only by the self-test. It is not the real converter.
