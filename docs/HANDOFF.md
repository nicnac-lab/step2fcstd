# step2fcstd — handoff (2026-11-28, paused at the owner's request)

Work is **paused** until Nic authorizes it to resume. Don't restart agents or push to `main` without his go-ahead.

## Where things are
- Repo `nicnac-lab/step2fcstd`, branch **`develop`** (all work). `main` still only has the proof of concept. No PR is open yet.
- Last commits on `develop`:
  - `f3e102e`: Phase 3, verified by the harness.
  - The commit after it: Phase 3b WIP, review-2 fixes, **not yet harness-verified**.
- Environment: FreeCAD 1.1.3 conda env at `/opt/fc` (pytest installed). Run with `PYTHONPATH=src /opt/fc/bin/python -m step2fcstd IN.stp -o OUT.FCStd`.
- Read first: `docs/SPEC.md` (contract, gotchas), `docs/notes-builder.md` (design decisions), `docs/review-1.md` and `docs/review-2.md` (findings, with a status column on review 1), `tests/harness/README.md`.

## Done
| Phase | Result |
|---|---|
| 1 Core | Package `src/step2fcstd/`: load/fuse, per-axis band stock, prism decomposition (pockets, holes, slots on X/Y/Z), line/arc profiles, greedy dimensioning to zero DoF with every value in `Dims`, a volume check after each feature, freeform flagging, bidirectional deviation verify, JSON report, CLI with a crash guard. |
| 2 Features | Fillets and chamfers (defeature, then PartDesign Fillet/Chamfer), revolved parts (half-profile Revolution), freeform bend approximation as a torus Groove (≤ 0.5 mm, otherwise rolled back). |
| 3 Hardening | `coords.py`: in-plane coordinates as Dims expressions, Overcut on open sides, no chained totals. PCD aliases for polar patterns. Disjoint inputs build the largest solid and flag the rest. KindleStand 56 s (was 84–107 s). |
| Corpus | 68 parts, T1–T7 (T7 = seeded fuzz plus the reviewer's probes). The harness grades independently: volume, deviation, constraints, Dims key dimensions, and a ±10 % edit of every alias. |
| Harness at f3e102e | T1–T4 27/27 pass and 100 % edit-robust; T5 6/6; T6 6 pass + 2 honest partial; T7 25 pass + 2 honest partial; 0 fails. |
| Phase 3b (uncommitted until this handoff) | Review-2 N-H1 (hash-keyed caches: identity check plus a per-conversion clear), N-H2 (self-touching section, so a tangent slot doesn't kill the Base), N-H3 (off-centre 0.382 section level). 26 unit tests pass. KindleStand: partial, 0.468 mm, all sketches fully constrained, 9 features, 53 s. |

## Needs work (in order)
1. **Verify Phase 3b:** run the full harness T1–T7 in batches (`tests/harness/run_corpus.py --tier T1,T2` and so on; keep each command under about 8 minutes), and confirm no regressions against the f3e102e numbers. Add the review-2 probe parts (`slot_one_end_tangent`, `three_bands_two_axis_holes`) to the corpus. They're described in review-2 §3; the probe scripts were in `/tmp/probes2/` and may be gone.
2. **Remaining review-2 items:** the 12 Medium and 8 Low items, plus the partly-fixed round-1 items H3/M5 (KindleStand SkPocket4 has 0.0099 mm lines between arcs and fails to solve under ±10 %; Pocket3 edits seal a void), M15 (`faces_touching` computed twice, `slice` uncached), and N-M5 (crash-guard gap). Add a Status column to `review-2.md`.
3. **Regenerate `tests/harness/results/SUMMARY.md`** at the final commit. The committed copy is from 8eed34a and is out of date.
4. **Phase 4 polish:**
   - `pyproject.toml` with a `step2fcstd` console entry point. Don't commit the `egg-info`.
   - README: install on Linux and on Windows with Miniforge (`conda create -n fc -c conda-forge freecad=1.1.3`; Nic has a portable dev SSD with Miniforge), usage, the report format, exit codes, limitations, and a link to the corpus results.
   - A final light code review.
   - Open a PR from `develop` to `main`. **Nic merges.**
5. **Known limits:** non-axis-aligned features beyond the rotated-30° case, unequal-distance chamfers, true freeform (flagged and kept as reference), and feature trees that differ from how a designer would build them.

## Process notes
- Three-agent setup: builder (owns `src/`, `tests/unit/`), test engineer (owns `tests/corpus/`, `tests/harness/`), code reviewer (read-only, writes `docs/review-N.md`). The orchestrator commits and pushes; agents don't.
- An account usage limit stopped the agents once. The orchestrator must keep its own session active while agents run, because an idle session caused a 3½-hour stall.
- After each change, update Notion: "STEP → Parametric FreeCAD Converter" and its row on "Active Work — Status".
