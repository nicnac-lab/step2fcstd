# step2fcstd independent test corpus (52 parts)

Generator: `STEP/generate_parts.py` (deterministic, no randomness; run with `/opt/fc/bin/python STEP/generate_parts.py [part numbers]`).
Each `NN_name.stp` has ground truth in `truth/NN_name.json` (design dims, dims a perfect conversion exposes, volume/area/bbox, expected outcome, re-import check).
Runner: `STEP/run_conversions.py` -> `FCSTD/` (outputs, reports, `run_log.json`).

| Band | Parts | Content |
|---|---|---|
| A basic | 01-08 | blocks, plates, cylinders, tube, washer, hex prism, simple holes, negative coordinates |
| B typical printable | 09-19 | pockets, slots, counterbores, rounded corners, bosses, ribs, steps, chamfers, fillets, turned pegs/spacers |
| C multi-feature | 20-30 | enclosure base (lip, bosses), lid, L/U brackets, phone stand with angled slot, hinge leaf, hex-nut trap, nameplate, filleted tray, cable clip, wall hook |
| D hard | 31-42 | oblique hole, drafted loft, revolved knob with flats, gear polygon, uniform-wall shell, blend mix, rotated parts, ramp+inclined groove, sphere/torus, drawer pull, countersinks |
| E messy | 43-52 | touching compound, unrounded values, sliver faces, tangent obround, unrefined coplanar fuse, BSpline extrusion, BSpline loft, far from origin, disjoint compound, micro features |

Expected outcome per part is in the truth file (`expected_outcome`): `pass` means exit 0 is the right answer; `partial_acceptable` means an honest, flagged partial is fine.
