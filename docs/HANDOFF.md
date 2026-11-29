# step2fcstd: handoff (2026-11-29)

## State
Version 1.0.0 is complete against the "Definition of done" in `docs/SPEC.md`.

- Unit tests: 32 pass.
- Corpus: 70 parts, 66 pass, 4 honest partials, 0 fail; every tier gate is met. See `tests/harness/results/SUMMARY.md`.
- The four partials are expected: `t6_freeform_bump` and `t6_kindlestand` (freeform), `t7_two_disjoint` and `t7_edge_touch` (more than one solid).
- Verified on Windows 11 with FreeCAD 1.1.4. The earlier Linux runs used 1.1.3; the final changes have not been run on Linux.
- `scripts/install_windows.ps1` (Miniforge route) is still untested.

## Possible next work
Open findings are marked in the Status column of `docs/review-2.md`. In rough order of value:

1. KindleStand edit robustness (N-M9): merge near-equal arcs in the cable-channel sketch.
2. Bind the `Overcut` alias only to sides the planner extended (N-M1).
3. Blend ordering relative to later cuts (N-M12) and a test that blends survive edits (N-M11).
4. Drop zero-volume helper pockets (N-M3).
5. Speed (N-M7, N-M10): the KindleStand takes about a minute.

## Process notes
- Read `docs/SPEC.md` (contract, gotchas) and `docs/notes-builder.md` (design decisions) first.
- After each change, update Notion: "STEP → Parametric FreeCAD Converter" and its row on "Active Work — Status".

## 2026-11-29 update: independent evaluation loop (run it locally)
Phase 4 is merged to `main` (PR #1). An independent round was added on top:
- `STEP/`: 52 parts in five bands (A basic … E Plasticity-like messiness), made by a black-box test author, with ground truth in `STEP/truth/*.json` and generator `STEP/generate_parts.py`.
- `FCSTD/`: converter outputs for those parts (round 1, converter at 73390ae).
- `eval/checker/`: an independent checker (its own code, self-tested 9/9). Grade with `python eval/checker/run_all.py` (use `--force` to re-grade everything). Results go to `eval/results/REPORT.md` and `verdicts.json`.
- Round 1, re-graded after the checker fixes: 21 PASS, 9 ACCEPTABLE-PARTIAL, 22 FAIL. The main gaps:
  1. design-intent dims missing: diameters exposed as radii, pattern pitch, slot width/angle, hex across-flats, ramp run/rise, band heights, floor thickness;
  2. multi-solid bodies in 30_wall_hook and 38_tilted_part (38 also has an unsolvable SkBase);
  3. ±10 % edits break sketches or split the body in 20, 27, 28, 29, 39, 40 and 46;
  4. the README overstates edit robustness.
- The partial, **untested** builder work on these is on branch `wip/eval-round1-fixes` (diameter exposure, `frame.py`). Review it, or redo the work; don't merge it blind.

### Loop (on the laptop, from the repo folder)
1. Fix `src/` for the top REPORT.md issues. Make general fixes, not special cases for the eval parts.
2. Run the unit tests: `python -m pytest -q tests/unit`.
3. Re-convert every part: `python STEP/run_conversions.py`, or per part `python -m step2fcstd STEP\NN.stp -o FCSTD\NN.FCStd --report FCSTD\NN.report.json`.
4. Re-grade: `python eval/checker/run_all.py --force`.
5. Check the internal corpus for regressions (`tests/harness/run_corpus.py`, by tier).
6. Commit to `main` and repeat until the remaining failures are only things needing design-intent judgement (true freeform, ambiguous intent).

Keep the checker independent: the builder shouldn't edit `eval/checker/`. Keep the checker's code from reading `src/` or `tests/`.
