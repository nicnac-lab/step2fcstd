# step2fcstd corpus results

Run: 2026-11-28 08:42:05  |  parts: 68  |  tolerance 0.01 mm  |  wall 1020 s  |  jobs 2

Converter: commit `8eed34a`, src sha1 `61f6d94d7eb7`
Converter: commit `8eed34a` + uncommitted changes, src sha1 `4b291608c104`
**WARNING: the converter source changed between or during batches; results mix versions.**
Batches started: 2026-11-28 08:42:05, 2026-11-28 08:43:40, 2026-11-28 08:45:22, 2026-11-28 08:48:27, 2026-11-28 08:53:31, 2026-11-28 08:57:16

Merged from 6 batch runs (wall time is the sum)

## Per tier

| Tier | Parts | Pass | Partial | Fail | Param 100% robust | Mean robust | Gate |
|---|---|---|---|---|---|---|---|
| T1 | 4 | 4 | 0 | 0 | 4/4 | 100.0% | OK |
| T2 | 6 | 6 | 0 | 0 | 6/6 | 100.0% | OK |
| T3 | 9 | 9 | 0 | 0 | 9/9 | 100.0% | OK |
| T4 | 8 | 8 | 0 | 0 | 8/8 | 100.0% | OK |
| T5 | 6 | 6 | 0 | 0 | 4/6 | 95.9% | OK |
| T6 | 8 | 6 | 2 | 0 | 6/8 | 98.4% | OK |
| T7 | 27 | 19 | 6 | 2 | 16/27 | 93.8% | NOT MET |

Gate: T1-T4 must all pass, including 100% parametric robustness (every constant Dims alias +-10%, one at a time, gives one valid solid); T5-T7 must have no fail (honest partial allowed; robustness reported). Overall: **NOT MET**

## Per part

| Part | Tier | Grade | Exit/status | Dev meas (rep) mm | Vol err | Sketches | Param | Robust | Conv s | Reason |
|---|---|---|---|---|---|---|---|---|---|---|
| t1_box | T1 | pass | 0/ok | 2.665e-15 (0) | 0 | ok/1 | ok | 6/6 | 1.93 | ok |
| t1_box_offset | T1 | pass | 0/ok | 1.776e-15 (0) | 0 | ok/1 | ok | 12/12 | 2.45 | ok |
| t1_disc | T1 | pass | 0/ok | 1.921e-14 (7.105e-14) | 0 | ok/1 | ok | 4/4 | 1.35 | ok |
| t1_plate_unrounded | T1 | pass | 0/ok | 0.003278 (0.003278) | 4.8e-05 | ok/1 | ok | 10/10 | 1.62 | ok |
| t2_blind_hole | T2 | pass | 0/ok | 3.972e-15 (1.776e-14) | 0 | ok/2 | ok | 16/16 | 2.06 | ok |
| t2_counterbore | T2 | pass | 0/ok | 5.024e-15 (1.776e-14) | 0 | ok/3 | ok | 18/18 | 1.85 | ok |
| t2_open_slot | T2 | pass | 0/ok | 7.55e-15 (1.812e-14) | 0 | ok/1 | ok | 14/14 | 2.73 | ok |
| t2_rect_pocket | T2 | pass | 0/ok | 3.553e-15 (0) | 0 | ok/2 | ok | 18/18 | 3.25 | ok |
| t2_through_hole | T2 | pass | 0/ok | 4.07e-15 (1.421e-14) | 0 | ok/2 | ok | 14/14 | 2.32 | ok |
| t2_through_slot | T2 | pass | 0/ok | 3.553e-15 (3.553e-15) | 0 | ok/2 | ok | 16/16 | 2.46 | ok |
| t3_l_bracket | T3 | pass | 0/ok | 3.553e-15 (0) | 0 | ok/1 | ok | 10/10 | 1.48 | ok |
| t3_link | T3 | pass | 0/ok | 1.933e-12 (1.923e-12) | 5.4e-14 | ok/1 | ok | 8/8 | 1.98 | ok |
| t3_polygon_notch | T3 | pass | 0/ok | 0.006405 (0.006405) | 2.2e-05 | ok/1 | ok | 36/36 | 3 | ok |
| t3_rounded_plate | T3 | pass | 0/ok | 7.161e-15 (7.324e-15) | 0 | ok/1 | ok | 8/8 | 2.59 | ok |
| t3_rounded_plate_mixed | T3 | pass | 0/ok | 1.281e-14 (1.465e-14) | 0 | ok/1 | ok | 12/12 | 2.07 | ok |
| t3_stepped_block_2 | T3 | pass | 0/ok | 1.421e-14 (2.132e-14) | 0 | ok/1 | ok | 10/10 | 2.75 | ok |
| t3_stepped_block_3 | T3 | pass | 0/ok | 7.944e-15 (2.01e-14) | 0 | ok/1 | ok | 14/14 | 2.05 | ok |
| t3_t_section | T3 | pass | 0/ok | 3.553e-15 (0) | 0 | ok/1 | ok | 10/10 | 1.72 | ok |
| t3_u_channel | T3 | pass | 0/ok | 1.776e-15 (0) | 2.2e-16 | ok/1 | ok | 14/14 | 1.43 | ok |
| t4_boss_holes_circle | T4 | pass | 0/ok | 0.0008891 (0.0008891) | 3.6e-16 | ok/4 | ok | 20/20 | 5.29 | ok |
| t4_boss_holes_rect | T4 | pass | 0/ok | 1.272e-14 (5.329e-14) | 0 | ok/3 | ok | 18/18 | 3.02 | ok |
| t4_chamfered_box | T4 | pass | 0/ok | 8.379e-15 (3.615e-15) | 0 | ok/1 | ok | 8/8 | 1.52 | ok |
| t4_extrude_x | T4 | pass | 0/ok | 6.661e-15 (7.105e-15) | 2.1e-16 | ok/3 | ok | 22/22 | 3.35 | ok |
| t4_extrude_y | T4 | pass | 0/ok | 1.465e-14 (2.711e-14) | 2.9e-16 | ok/2 | ok | 10/10 | 2.91 | ok |
| t4_fillet_top_edges | T4 | pass | 0/ok | 7.378e-15 (1.865e-13) | 0 | ok/1 | ok | 10/10 | 1.64 | ok |
| t4_pocket_fillet_floor | T4 | pass | 0/ok | 6.47e-06 (2.836e-13) | 2.8e-12 | ok/2 | ok | 20/20 | 2.07 | ok |
| t4_side_pockets | T4 | pass | 0/ok | 3.553e-15 (1.421e-14) | 2.2e-16 | ok/3 | ok | 34/34 | 2.13 | ok |
| t5_flange | T5 | pass | 0/ok | 0.000991 (0.0009947) | 1.2e-15 | ok/2 | ok | 22/22 | 4.74 | ok |
| t5_mirror_pattern | T5 | pass | 0/ok | 7.944e-15 (8.882e-15) | 2.2e-16 | ok/5 | ok | 42/42 | 7.85 | ok |
| t5_rotated_30 | T5 | pass | 0/ok | 2.809e-15 (3.972e-15) | 1.3e-16 | ok/3 | ok | 26/26 | 3.59 | ok |
| t5_shaft_x | T5 | pass | 0/ok | 6.412e-13 (5.907e-13) | 2.2e-14 | ok/1 | ok | 22/26 | 4.15 | ok |
| t5_stepped_shaft | T5 | pass | 0/ok | 4.263e-14 (2.934e-14) | 1.4e-16 | ok/1 | ok | 20/22 | 4.46 | ok |
| t5_tilted_15x | T5 | pass | 0/ok | 4.07e-15 (1.776e-14) | 0 | ok/2 | ok | 14/14 | 1.88 | ok |
| t6_coplanar_cutters | T6 | pass | 0/ok | 1.986e-15 (0) | 0 | ok/2 | ok | 20/20 | 5.65 | ok |
| t6_freeform_bump | T6 | partial | 2/partial | 6 (6) | 0.049 | ok/1 | ok | 6/6 | 6.71 | deviation 6 mm > 0.01 (worst Plane at [32.2633, 18.4421, 16.0]); volume rel error 0.0492 > 0.00137 |
| t6_kindlestand | T6 | partial | 2/partial | 2.037 (2.033) | 0.00039 | ok/7 | ok | 53/56 | 117 | deviation 2.037 mm > 0.01 (worst BSplineSurface at [0.0, 12.9569, 4.5094]); dims: missing key dims ['SlotFloorZ'] |
| t6_multisolid_coplanar | T6 | pass | 0/ok | 7.105e-15 (0) | 0 | ok/1 | ok | 6/6 | 2.09 | ok |
| t6_multisolid_touching | T6 | pass | 0/ok | 3.58e-15 (0) | 1.2e-16 | ok/3 | ok | 26/26 | 7.23 | ok |
| t6_tangent_boss | T6 | pass | 0/ok | 7.944e-15 (2.842e-14) | 1.7e-16 | ok/2 | ok | 14/14 | 3.13 | ok |
| t6_tangent_hole | T6 | pass | 0/ok | 5.024e-15 (6.04e-14) | 1.6e-16 | ok/1 | ok | 13/14 | 5.68 | ok |
| t6_thin_wall | T6 | pass | 0/ok | 1.776e-15 (7.216e-16) | 2.7e-16 | ok/4 | ok | 32/32 | 8.43 | ok |
| t7_big_1000mm | T7 | pass | 0/ok | 5.684e-14 (5.684e-14) | 0 | ok/3 | ok | 24/24 | 3.67 | ok |
| t7_coaxial_two_dia | T7 | pass | 0/ok | 1.036e-14 (3.553e-14) | 0 | ok/3 | ok | 20/20 | 2.95 | ok |
| t7_d2_hole | T7 | pass | 0/ok | 3.58e-15 (3.553e-15) | 0 | ok/2 | ok | 14/14 | 2.33 | ok |
| t7_edge_touch | T7 | fail | 1/failed | - (-) | - | - | - | - | 1.18 | tool reported failure: fused 2 input solids; input has 2 disjoint solids after fusion; Base: feature volume check failed (expected delta 2000.0, got None); body has no shape |
| t7_inch_box | T7 | pass | 0/ok | 3.553e-15 (1.066e-14) | 1.5e-16 | ok/2 | ok | 14/14 | 3.43 | ok |
| t7_rand_00 | T7 | pass | 0/ok | 0.002397 (0.002397) | 1.7e-05 | ok/3 | ok | 33/36 | 3.7 | ok |
| t7_rand_01 | T7 | pass | 0/ok | 0.003496 (0.003496) | 6e-05 | ok/3 | ok | 40/40 | 5.4 | ok |
| t7_rand_02 | T7 | pass | 0/ok | 0.00403 (0.00403) | 7.4e-05 | ok/6 | ok | 79/82 | 6.75 | ok |
| t7_rand_03 | T7 | pass | 0/ok | 0.003101 (0.003099) | 1.1e-05 | ok/2 | ok | 26/26 | 4.43 | ok |
| t7_rand_04 | T7 | pass | 0/ok | 0.005434 (0.005434) | 8.1e-05 | ok/5 | ok | 57/60 | 8.17 | ok |
| t7_rand_05 | T7 | partial | 2/partial | 12.37 (12.27) | 0.011 | ok/3 | ok | 30/30 | 41 | deviation 12.37 mm > 0.01 (worst Cylinder at [-18.7484, 46.9539, -39.995]); volume rel error 0.0107 > 0.000763; dims: missing key dims ['CboreHole', 'CboreDia', 'CboreDepth', 'HoleD4.2', 'HoleD5.5', 'HolePitch', 'HoleD1. |
| t7_rand_06 | T7 | partial | 0/ok | 0.004643 (0.004643) | 3.8e-05 | ok/7 | ok | 98/106 | 12.6 | dims: missing key dims ['HolePCD'] |
| t7_rand_07 | T7 | partial | 0/ok | 0.002563 (0.002563) | 2.4e-05 | ok/2 | ok | 29/32 | 5.05 | dims: missing key dims ['StockH'] |
| t7_rand_08 | T7 | pass | 0/ok | 0.002135 (0.002135) | 3.4e-05 | ok/2 | ok | 25/28 | 4.66 | ok |
| t7_rand_09 | T7 | partial | 2/partial | 3.422 (3.422) | 0.011 | ok/6 | ok | 76/76 | 32.2 | deviation 3.422 mm > 0.01 (worst Plane at [77.0316, -172.585, 75.5435]); volume rel error 0.0112 > 0.00074; dims: missing key dims ['Chamfer'] |
| t7_rand_10 | T7 | pass | 0/ok | 0.004413 (0.004438) | 6.4e-05 | ok/5 | ok | 54/58 | 6.88 | ok |
| t7_rand_11 | T7 | pass | 0/ok | 0.005747 (0.005747) | 8.1e-06 | ok/4 | ok | 46/46 | 5.2 | ok |
| t7_rand_12 | T7 | pass | 0/ok | 1.207e-09 (1.207e-09) | 2.7e-11 | ok/3 | ok | 32/32 | 12.5 | ok |
| t7_rand_13 | T7 | partial | 0/ok | 0.003275 (0.003682) | 9.8e-05 | ok/2 | ok | 48/48 | 2.27 | dims: missing key dims ['HolePCD'] |
| t7_rand_14 | T7 | partial | 2/partial | 6.267 (5.308) | 0.019 | ok/3 | ok | 30/30 | 19.8 | deviation 6.267 mm > 0.01 (worst Cylinder at [78.1898, -32.5113, -28.644]); volume rel error 0.0189 > 0.0011; dims: missing key dims ['Pocket1L', 'Pocket1W', 'Pocket1Depth', 'SlotW', 'SlotL', 'Pocket2L', 'Pocket2W', 'Poc |
| t7_rand_15 | T7 | pass | 0/ok | 1.203e-09 (1.207e-09) | 6.9e-13 | ok/6 | ok | 68/68 | 20.5 | ok |
| t7_rand_16 | T7 | pass | 0/ok | 0.00268 (0.00268) | 5.1e-05 | ok/4 | ok | 50/52 | 6.98 | ok |
| t7_rand_17 | T7 | pass | 0/ok | 2.842e-14 (4.019e-14) | 2.2e-16 | ok/5 | ok | 46/46 | 15.3 | ok |
| t7_rand_18 | T7 | pass | 0/ok | 0.004764 (0.004775) | 1.6e-05 | ok/5 | ok | 66/66 | 10.8 | ok |
| t7_rand_19 | T7 | pass | 0/ok | 0.003069 (0.003069) | 8.7e-05 | ok/2 | ok | 30/32 | 4.39 | ok |
| t7_tiny_0p5mm | T7 | pass | 0/ok | 1.212e-16 (1.665e-16) | 1.8e-16 | ok/2 | ok | 14/14 | 2.78 | ok |
| t7_two_disjoint | T7 | fail | 2/partial | 3.972e-15 (0) | 0 | ok/1 | BAD | 0/12 | 1.32 | body not one valid solid (valid=True, solids=2); param edit (BaseEdge3 x1.1): body invalid after edit |

## Top failure / partial causes

- **dims** (7): t6_kindlestand, t7_rand_05, t7_rand_06, t7_rand_07, t7_rand_09, t7_rand_13, t7_rand_14
- **deviation 6 mm > 0.01** (1): t6_freeform_bump
- **volume rel error 0.0492 > 0.00137** (1): t6_freeform_bump
- **deviation 2.037 mm > 0.01** (1): t6_kindlestand
- **tool reported failure** (1): t7_edge_touch
- **deviation 12.37 mm > 0.01** (1): t7_rand_05
- **volume rel error 0.0107 > 0.000763** (1): t7_rand_05
- **deviation 3.422 mm > 0.01** (1): t7_rand_09
- **volume rel error 0.0112 > 0.00074** (1): t7_rand_09
- **deviation 6.267 mm > 0.01** (1): t7_rand_14
- **volume rel error 0.0189 > 0.0011** (1): t7_rand_14
- **body not one valid solid** (1): t7_two_disjoint
- **param edit** (1): t7_two_disjoint

## Parametric robustness: worst parts

| Part | Tier | Robust edits | Failing edits (alias, sign: reason) |
|---|---|---|---|
| t7_two_disjoint | T7 | 0/12 | BaseWidth+10%: 2 solids; BaseWidth-10%: 2 solids; BaseLength+10%: 2 solids; BaseLength-10%: 2 solids; BaseEdge1+10%: 2 solids |
| t5_shaft_x | T5 | 22/26 | Revolution1Radius1-10%: errors: Revolution1; Revolution1Shoulder2+10%: 2 shells (sealed void); Revolution1Shoulder3-10%: 2 shells (sealed void); Revolution1Height+10%: errors: Revolution1 |
| t7_rand_08 | T7 | 25/28 | BaseZ-10%: 2 shells (sealed void); BaseHeight+10%: 2 shells (sealed void); BaseTopZ+10%: 2 shells (sealed void) |
| t7_rand_07 | T7 | 29/32 | BaseZ+10%: 2 solids; BaseHeight-10%: 2 solids; BaseTopZ-10%: 2 solids |
| t5_stepped_shaft | T5 | 20/22 | Revolution1Radius1-10%: errors: Revolution1; Revolution1Length+10%: errors: Revolution1 |
| t7_rand_00 | T7 | 33/36 | BaseZ-10%: 2 solids; BaseHeight-10%: 2 solids; BaseTopZ+10%: 2 solids |
| t7_rand_06 | T7 | 98/106 | BaseZ-10%: 2 solids; BaseHeight-10%: 2 solids; BaseTopZ+10%: 2 solids; BaseTopZ-10%: 3 solids; Pad2Height-10%: 2 solids |
| t6_tangent_hole | T6 | 13/14 | BaseHeight-10%: invalid shape |
| t7_rand_10 | T7 | 54/58 | BaseZ-10%: 2 solids; BaseHeight-10%: 2 solids; BaseTopZ+10%: 2 solids; Pad2TopZ-10%: 3 shells (sealed void) |
| t7_rand_19 | T7 | 30/32 | BaseZ-10%: 5 shells (sealed void); BaseHeight+10%: 5 shells (sealed void) |
| t6_kindlestand | T6 | 53/56 | Pocket3R2-10%: errors: SkPocket3; SkPocket3 rc=-1; Pocket3Width+10%: errors: SkPocket3; SkPocket3 rc=-1; Pocket3Edge1+10%: errors: SkPocket3; SkPocket3 rc=-1 |
| t7_rand_04 | T7 | 57/60 | BaseZ-10%: 2 solids; BaseHeight-10%: 2 solids; BaseTopZ+10%: 2 solids |
| t7_rand_16 | T7 | 50/52 | BaseHeight+10%: 3 shells (sealed void); BaseTopZ-10%: 3 shells (sealed void) |
| t7_rand_02 | T7 | 79/82 | BaseZ+10%: 2 solids; BaseHeight-10%: 2 solids; BaseTopZ-10%: 2 solids |

## Notes (not graded)

- t5_shaft_x: param robustness 22/26 edits (Revolution1Radius1-10%, Revolution1Shoulder2+10%, Revolution1Shoulder3-10%, Revolution1Height+10%)
- t5_stepped_shaft: param robustness 20/22 edits (Revolution1Radius1-10%, Revolution1Length+10%)
- t6_kindlestand: param robustness 53/56 edits (Pocket3R2-10%, Pocket3Width+10%, Pocket3Edge1+10%)
- t6_tangent_hole: param robustness 13/14 edits (BaseHeight-10%)
- t7_rand_00: param robustness 33/36 edits (BaseZ-10%, BaseHeight-10%, BaseTopZ+10%)
- t7_rand_02: param robustness 79/82 edits (BaseZ+10%, BaseHeight-10%, BaseTopZ-10%)
- t7_rand_04: param robustness 57/60 edits (BaseZ-10%, BaseHeight-10%, BaseTopZ+10%)
- t7_rand_06: param robustness 98/106 edits (BaseZ-10%, BaseHeight-10%, BaseTopZ+10%, BaseTopZ-10%, Pad2Height-10%, Pad2TopZ+10%)
- t7_rand_07: param robustness 29/32 edits (BaseZ+10%, BaseHeight-10%, BaseTopZ-10%)
- t7_rand_08: param robustness 25/28 edits (BaseZ-10%, BaseHeight+10%, BaseTopZ+10%)
- t7_rand_10: param robustness 54/58 edits (BaseZ-10%, BaseHeight-10%, BaseTopZ+10%, Pad2TopZ-10%)
- t7_rand_16: param robustness 50/52 edits (BaseHeight+10%, BaseTopZ-10%)
- t7_rand_19: param robustness 30/32 edits (BaseZ-10%, BaseHeight+10%)
- t7_two_disjoint: param robustness 0/12 edits (BaseWidth+10%, BaseWidth-10%, BaseLength+10%, BaseLength-10%, BaseEdge1+10%, BaseEdge1-10%)

## Slowest parts

| Part | Convert s | Verify s | Tool total s |
|---|---|---|---|
| t6_kindlestand | 117 | 43.2 | 116 |
| t7_rand_05 | 41 | 35 | 40.4 |
| t7_rand_09 | 32.2 | 30.8 | 31.7 |
| t7_rand_15 | 20.5 | 49.3 | 20 |
| t7_rand_14 | 19.8 | 20.6 | 19.4 |
| t7_rand_17 | 15.3 | 39.6 | 14.7 |
| t7_rand_06 | 12.6 | 94.3 | 12 |
| t7_rand_12 | 12.5 | 21.3 | 11.9 |
