# step2fcstd corpus results

Run: 2026-11-29 18:47:56  |  parts: 70  |  tolerance 0.01 mm  |  wall 319 s  |  jobs 3

Converter: commit `6d0bf00` + uncommitted changes, src sha1 `de9e6c618dee`

## Per tier

| Tier | Parts | Pass | Partial | Fail | Param 100% robust | Mean robust | Gate |
|---|---|---|---|---|---|---|---|
| T1 | 4 | 4 | 0 | 0 | 4/4 | 100.0% | OK |
| T2 | 6 | 6 | 0 | 0 | 6/6 | 100.0% | OK |
| T3 | 9 | 9 | 0 | 0 | 9/9 | 100.0% | OK |
| T4 | 8 | 8 | 0 | 0 | 8/8 | 100.0% | OK |
| T5 | 6 | 6 | 0 | 0 | 6/6 | 100.0% | OK |
| T6 | 10 | 8 | 2 | 0 | 9/10 | 99.5% | OK |
| T7 | 27 | 25 | 2 | 0 | 27/27 | 100.0% | OK |

Gate: T1-T4 must all pass, including 100% parametric robustness (every constant Dims alias +-10%, one at a time, gives one valid solid); T5-T7 must have no fail (honest partial allowed; robustness reported). Overall: **MET**

## Per part

| Part | Tier | Grade | Exit/status | Dev meas (rep) mm | Vol err | Sketches | Param | Robust | Conv s | Reason |
|---|---|---|---|---|---|---|---|---|---|---|
| t1_box | T1 | pass | 0/ok | 2.665e-15 (0) | 0 | ok/1 | ok | 6/6 | 2.66 | ok |
| t1_box_offset | T1 | pass | 0/ok | 1.776e-15 (0) | 0 | ok/1 | ok | 12/12 | 2.42 | ok |
| t1_disc | T1 | pass | 0/ok | 1.759e-14 (7.105e-14) | 0 | ok/1 | ok | 4/4 | 2.4 | ok |
| t1_plate_unrounded | T1 | pass | 0/ok | 0.003278 (0.003278) | 4.8e-05 | ok/1 | ok | 10/10 | 2.28 | ok |
| t2_blind_hole | T2 | pass | 0/ok | 3.972e-15 (1.776e-14) | 0 | ok/2 | ok | 16/16 | 2.67 | ok |
| t2_counterbore | T2 | pass | 0/ok | 5.024e-15 (1.776e-14) | 0 | ok/3 | ok | 18/18 | 3.12 | ok |
| t2_open_slot | T2 | pass | 0/ok | 7.55e-15 (1.812e-14) | 0 | ok/1 | ok | 14/14 | 2.68 | ok |
| t2_rect_pocket | T2 | pass | 0/ok | 3.553e-15 (0) | 0 | ok/2 | ok | 18/18 | 3.11 | ok |
| t2_through_hole | T2 | pass | 0/ok | 3.553e-15 (1.421e-14) | 0 | ok/2 | ok | 14/14 | 2.75 | ok |
| t2_through_slot | T2 | pass | 0/ok | 3.553e-15 (3.553e-15) | 0 | ok/2 | ok | 16/16 | 2.98 | ok |
| t3_l_bracket | T3 | pass | 0/ok | 3.553e-15 (0) | 0 | ok/1 | ok | 10/10 | 2.29 | ok |
| t3_link | T3 | pass | 0/ok | 1.933e-12 (1.921e-12) | 5.4e-14 | ok/1 | ok | 8/8 | 2.52 | ok |
| t3_polygon_notch | T3 | pass | 0/ok | 0.006405 (0.006405) | 2.2e-05 | ok/1 | ok | 36/36 | 2.68 | ok |
| t3_rounded_plate | T3 | pass | 0/ok | 7.161e-15 (1.465e-14) | 0 | ok/1 | ok | 8/8 | 2.59 | ok |
| t3_rounded_plate_mixed | T3 | pass | 0/ok | 1.281e-14 (1.465e-14) | 0 | ok/1 | ok | 12/12 | 2.63 | ok |
| t3_stepped_block_2 | T3 | pass | 0/ok | 1.421e-14 (2.132e-14) | 0 | ok/1 | ok | 10/10 | 2.52 | ok |
| t3_stepped_block_3 | T3 | pass | 0/ok | 7.944e-15 (2.01e-14) | 0 | ok/1 | ok | 14/14 | 2.65 | ok |
| t3_t_section | T3 | pass | 0/ok | 3.553e-15 (0) | 0 | ok/1 | ok | 10/10 | 2.46 | ok |
| t3_u_channel | T3 | pass | 0/ok | 1.776e-15 (0) | 2.2e-16 | ok/1 | ok | 14/14 | 2.53 | ok |
| t4_boss_holes_circle | T4 | pass | 0/ok | 4.55e-14 (1.776e-13) | 3.6e-16 | ok/4 | ok | 20/20 | 4.12 | ok |
| t4_boss_holes_rect | T4 | pass | 0/ok | 1.356e-14 (5.329e-14) | 0 | ok/3 | ok | 18/18 | 3.34 | ok |
| t4_chamfered_box | T4 | pass | 0/ok | 1.005e-14 (3.615e-15) | 0 | ok/1 | ok | 8/8 | 2.44 | ok |
| t4_extrude_x | T4 | pass | 0/ok | 6.661e-15 (7.105e-15) | 2.1e-16 | ok/3 | ok | 20/20 | 3.22 | ok |
| t4_extrude_y | T4 | pass | 0/ok | 1.589e-14 (2.636e-14) | 2.9e-16 | ok/2 | ok | 10/10 | 3.11 | ok |
| t4_fillet_top_edges | T4 | pass | 0/ok | 1.066e-14 (1.883e-13) | 2e-16 | ok/1 | ok | 10/10 | 3.25 | ok |
| t4_pocket_fillet_floor | T4 | pass | 0/ok | 6.47e-06 (2.824e-13) | 2.8e-12 | ok/2 | ok | 20/20 | 3.32 | ok |
| t4_side_pockets | T4 | pass | 0/ok | 3.553e-15 (3.553e-15) | 2.2e-16 | ok/3 | ok | 34/34 | 3.56 | ok |
| t5_flange | T5 | pass | 0/ok | 6.476e-14 (6.741e-14) | 1.5e-15 | ok/2 | ok | 20/20 | 4.72 | ok |
| t5_mirror_pattern | T5 | pass | 0/ok | 7.324e-15 (7.944e-15) | 2.2e-16 | ok/5 | ok | 40/40 | 4.62 | ok |
| t5_rotated_30 | T5 | pass | 0/ok | 1.986e-15 (3.972e-15) | 1.3e-16 | ok/3 | ok | 26/26 | 3.29 | ok |
| t5_shaft_x | T5 | pass | 0/ok | 6.406e-13 (5.834e-13) | 2.2e-14 | ok/1 | ok | 20/20 | 3.13 | ok |
| t5_stepped_shaft | T5 | pass | 0/ok | 2.575e-14 (2.932e-14) | 1.4e-16 | ok/1 | ok | 20/20 | 3.42 | ok |
| t5_tilted_15x | T5 | pass | 0/ok | 4.07e-15 (1.776e-14) | 0 | ok/2 | ok | 14/14 | 2.87 | ok |
| t6_coplanar_cutters | T6 | pass | 0/ok | 1.986e-15 (0) | 0 | ok/2 | ok | 18/18 | 3.41 | ok |
| t6_freeform_bump | T6 | partial | 2/partial | 6 (6) | 0.049 | ok/1 | ok | 6/6 | 4.88 | deviation 6 mm > 0.01 (worst Plane at [32.2633, 18.4421, 16.0]); volume rel error 0.0492 > 0.00137 |
| t6_kindlestand | T6 | partial | 2/partial | 0.4689 (0.4675) | 3.6e-05 | ok/9 | ok | 70/74 | 68.5 | deviation 0.4689 mm > 0.01 (worst BSplineSurface at [0.0774, 2.0242, 4.0489]) |
| t6_multisolid_coplanar | T6 | pass | 0/ok | 7.105e-15 (0) | 0 | ok/1 | ok | 6/6 | 2.26 | ok |
| t6_multisolid_touching | T6 | pass | 0/ok | 3.58e-15 (0) | 1.2e-16 | ok/3 | ok | 18/18 | 3.58 | ok |
| t6_slot_one_end_tangent | T6 | pass | 0/ok | 4.07e-15 (5.024e-15) | 1.3e-16 | ok/2 | ok | 16/16 | 3.29 | ok |
| t6_tangent_boss | T6 | pass | 0/ok | 7.944e-15 (2.842e-14) | 1.7e-16 | ok/2 | ok | 14/14 | 2.7 | ok |
| t6_tangent_hole | T6 | pass | 0/ok | 2.665e-15 (5.024e-15) | 0 | ok/2 | ok | 14/14 | 3.02 | ok |
| t6_thin_wall | T6 | pass | 0/ok | 1.776e-15 (7.216e-16) | 2.7e-16 | ok/4 | ok | 28/28 | 4.71 | ok |
| t6_three_bands_two_axis_holes | T6 | pass | 0/ok | 3.972e-15 (1.421e-14) | 0 | ok/6 | ok | 36/36 | 4.26 | ok |
| t7_big_1000mm | T7 | pass | 0/ok | 2.864e-14 (5.684e-14) | 0 | ok/3 | ok | 24/24 | 2.63 | ok |
| t7_coaxial_two_dia | T7 | pass | 0/ok | 9.566e-15 (3.553e-14) | 0 | ok/3 | ok | 20/20 | 3.12 | ok |
| t7_d2_hole | T7 | pass | 0/ok | 3.58e-15 (0) | 0 | ok/2 | ok | 14/14 | 2.37 | ok |
| t7_edge_touch | T7 | partial | 2/partial | 14.14 (14.14) | 0.5 | ok/1 | ok | 6/6 | 3.23 | deviation 14.14 mm > 0.01 (worst Plane at [20.0, 20.0, 0.0]); volume rel error 0.5 > 0.003 |
| t7_inch_box | T7 | pass | 0/ok | 3.553e-15 (5.024e-15) | 1.5e-16 | ok/2 | ok | 14/14 | 2.98 | ok |
| t7_rand_00 | T7 | pass | 0/ok | 0.002427 (0.002443) | 1.1e-05 | ok/3 | ok | 34/34 | 4.14 | ok |
| t7_rand_01 | T7 | pass | 0/ok | 0.003496 (0.003496) | 6e-05 | ok/3 | ok | 34/34 | 3.93 | ok |
| t7_rand_02 | T7 | pass | 0/ok | 0.004694 (0.004694) | 0.00014 | ok/6 | ok | 68/68 | 5.97 | ok |
| t7_rand_03 | T7 | pass | 0/ok | 0.003101 (0.003099) | 1.1e-05 | ok/4 | ok | 28/28 | 4.34 | ok |
| t7_rand_04 | T7 | pass | 0/ok | 0.005819 (0.005819) | 7.6e-06 | ok/5 | ok | 56/56 | 6.15 | ok |
| t7_rand_05 | T7 | pass | 0/ok | 0.004215 (0.004236) | 1.4e-05 | ok/8 | ok | 64/64 | 7.8 | ok |
| t7_rand_06 | T7 | pass | 0/ok | 0.005847 (0.00556) | 8.3e-05 | ok/7 | ok | 70/70 | 7.81 | ok |
| t7_rand_07 | T7 | pass | 0/ok | 0.005437 (0.005437) | 3.4e-05 | ok/2 | ok | 28/28 | 4.82 | ok |
| t7_rand_08 | T7 | pass | 0/ok | 0.002844 (0.002844) | 4.1e-05 | ok/2 | ok | 26/26 | 3.47 | ok |
| t7_rand_09 | T7 | pass | 0/ok | 0.004864 (0.004864) | 4.6e-05 | ok/4 | ok | 50/50 | 5.78 | ok |
| t7_rand_10 | T7 | pass | 0/ok | 0.004413 (0.004439) | 7.5e-05 | ok/5 | ok | 48/48 | 5.18 | ok |
| t7_rand_11 | T7 | pass | 0/ok | 0.005747 (0.005747) | 8.1e-06 | ok/4 | ok | 46/46 | 5.75 | ok |
| t7_rand_12 | T7 | pass | 0/ok | 0.002361 (0.002361) | 0.0001 | ok/3 | ok | 32/32 | 4.51 | ok |
| t7_rand_13 | T7 | pass | 0/ok | 0.003186 (0.003493) | 9.8e-05 | ok/2 | ok | 36/36 | 4.16 | ok |
| t7_rand_14 | T7 | pass | 0/ok | 0.007549 (0.007549) | 5.2e-05 | ok/10 | ok | 54/54 | 17.5 | ok |
| t7_rand_15 | T7 | pass | 0/ok | 0.005225 (0.008531) | 1.7e-05 | ok/6 | ok | 68/68 | 7.71 | ok |
| t7_rand_16 | T7 | pass | 0/ok | 0.00268 (0.00268) | 5.4e-05 | ok/4 | ok | 50/50 | 4.83 | ok |
| t7_rand_17 | T7 | pass | 0/ok | 0.002082 (0.002082) | 4.5e-05 | ok/5 | ok | 46/46 | 5.52 | ok |
| t7_rand_18 | T7 | pass | 0/ok | 0.004764 (0.00474) | 1.6e-05 | ok/5 | ok | 66/66 | 7.16 | ok |
| t7_rand_19 | T7 | pass | 0/ok | 0.003839 (0.00383) | 8.6e-05 | ok/2 | ok | 30/30 | 3.91 | ok |
| t7_tiny_0p5mm | T7 | pass | 0/ok | 1.112e-16 (1.755e-16) | 1.8e-16 | ok/2 | ok | 14/14 | 2.86 | ok |
| t7_two_disjoint | T7 | partial | 2/partial | 40 (40) | 0.25 | ok/1 | ok | 6/6 | 2.93 | deviation 40 mm > 0.01 (worst Plane at [80.0, 20.0, 0.0]); volume rel error 0.25 > 0.00169 |

## Top failure / partial causes

- **deviation 6 mm > 0.01** (1): t6_freeform_bump
- **volume rel error 0.0492 > 0.00137** (1): t6_freeform_bump
- **deviation 0.4689 mm > 0.01** (1): t6_kindlestand
- **deviation 14.14 mm > 0.01** (1): t7_edge_touch
- **volume rel error 0.5 > 0.003** (1): t7_edge_touch
- **deviation 40 mm > 0.01** (1): t7_two_disjoint
- **volume rel error 0.25 > 0.00169** (1): t7_two_disjoint

## Parametric robustness: worst parts

| Part | Tier | Robust edits | Failing edits (alias, sign: reason) |
|---|---|---|---|
| t6_kindlestand | T6 | 70/74 | Pocket3Y+10%: 2 shells (sealed void); Pocket3Depth-10%: 2 shells (sealed void); Pocket4R-10%: errors: SkPocket4; SkPocket4 rc=-1; Pocket4X+10%: errors: SkPocket4; SkPocket4 rc=-1 |

## Notes (not graded)

- t6_kindlestand: param robustness 70/74 edits (Pocket3Y+10%, Pocket3Depth-10%, Pocket4R-10%, Pocket4X+10%)

## Slowest parts

| Part | Convert s | Verify s | Tool total s |
|---|---|---|---|
| t6_kindlestand | 68.5 | 45.8 | 67.4 |
| t7_rand_14 | 17.5 | 32.3 | 16.5 |
| t7_rand_06 | 7.81 | 28.1 | 6.82 |
| t7_rand_05 | 7.8 | 26.5 | 6.79 |
| t7_rand_15 | 7.71 | 25.4 | 6.68 |
| t7_rand_18 | 7.16 | 22.5 | 6.16 |
| t7_rand_04 | 6.15 | 14.6 | 5.18 |
| t7_rand_02 | 5.97 | 19.3 | 4.97 |
