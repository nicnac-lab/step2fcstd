# step2fcstd corpus results

Run: 2026-11-28 06:19:14  |  parts: 41  |  tolerance 0.01 mm  |  wall 374 s  |  jobs 2

Merged from 3 batch runs (wall time is the sum)

## Per tier

| Tier | Parts | Pass | Partial | Fail | Gate |
|---|---|---|---|---|---|
| T1 | 4 | 4 | 0 | 0 | OK |
| T2 | 6 | 6 | 0 | 0 | OK |
| T3 | 9 | 9 | 0 | 0 | OK |
| T4 | 8 | 6 | 2 | 0 | NOT MET |
| T5 | 6 | 4 | 2 | 0 | OK |
| T6 | 8 | 5 | 2 | 1 | NOT MET |

Gate: T1-T4 must all pass; T5-T6 must have no fail (honest partial allowed). Overall: **NOT MET**

## Per part

| Part | Tier | Grade | Exit/status | Dev meas (rep) mm | Vol err | Sketches | Param | Conv s | Reason |
|---|---|---|---|---|---|---|---|---|---|
| t1_box | T1 | pass | 0/ok | 2.665e-15 (0) | 0 | ok/1 | ok | 1.07 | ok |
| t1_box_offset | T1 | pass | 0/ok | 1.776e-15 (0) | 0 | ok/1 | ok | 0.97 | ok |
| t1_disc | T1 | pass | 0/ok | 1.921e-14 (7.105e-14) | 0 | ok/1 | ok | 0.67 | ok |
| t1_plate_unrounded | T1 | pass | 0/ok | 0.003278 (0.003278) | 4.8e-05 | ok/1 | ok | 1.02 | ok |
| t2_blind_hole | T2 | pass | 0/ok | 3.972e-15 (1.776e-14) | 0 | ok/2 | ok | 1.93 | ok |
| t2_counterbore | T2 | pass | 0/ok | 5.024e-15 (1.776e-14) | 0 | ok/3 | ok | 4.46 | ok |
| t2_open_slot | T2 | pass | 0/ok | 7.55e-15 (1.812e-14) | 0 | ok/1 | ok | 2.03 | ok |
| t2_rect_pocket | T2 | pass | 0/ok | 7.324e-15 (7.944e-15) | 0 | ok/2 | ok | 2.27 | ok |
| t2_through_hole | T2 | pass | 0/ok | 4.07e-15 (1.421e-14) | 0 | ok/2 | ok | 1.88 | ok |
| t2_through_slot | T2 | pass | 0/ok | 3.553e-15 (3.553e-15) | 0 | ok/2 | ok | 3.28 | ok |
| t3_l_bracket | T3 | pass | 0/ok | 3.553e-15 (0) | 0 | ok/1 | ok | 2.13 | ok |
| t3_link | T3 | pass | 0/ok | 1.933e-12 (1.923e-12) | 5.4e-14 | ok/1 | ok | 2.07 | ok |
| t3_polygon_notch | T3 | pass | 0/ok | 0.003782 (0.003782) | 3.8e-05 | ok/1 | ok | 1.33 | ok |
| t3_rounded_plate | T3 | pass | 0/ok | 7.161e-15 (7.324e-15) | 0 | ok/1 | ok | 1.32 | ok |
| t3_rounded_plate_mixed | T3 | pass | 0/ok | 1.281e-14 (1.465e-14) | 0 | ok/1 | ok | 2.63 | ok |
| t3_stepped_block_2 | T3 | pass | 0/ok | 1.421e-14 (2.132e-14) | 0 | ok/1 | ok | 2.62 | ok |
| t3_stepped_block_3 | T3 | pass | 0/ok | 7.944e-15 (2.01e-14) | 0 | ok/1 | ok | 3.23 | ok |
| t3_t_section | T3 | pass | 0/ok | 3.553e-15 (0) | 0 | ok/1 | ok | 2.53 | ok |
| t3_u_channel | T3 | pass | 0/ok | 1.776e-15 (0) | 2.2e-16 | ok/1 | ok | 1.37 | ok |
| t4_boss_holes_circle | T4 | pass | 0/ok | 0.0008891 (0.0008891) | 3.6e-16 | ok/4 | ok | 27.5 | ok |
| t4_boss_holes_rect | T4 | pass | 0/ok | 1.272e-14 (5.329e-14) | 0 | ok/3 | ok | 8.27 | ok |
| t4_chamfered_box | T4 | pass | 0/ok | 0.001572 (0.001572) | 5.3e-06 | ok/3 | ok | 3.14 | ok |
| t4_extrude_x | T4 | pass | 0/ok | 1.736e-13 (7.429e-14) | 3e-15 | ok/2 | ok | 2.73 | ok |
| t4_extrude_y | T4 | pass | 0/ok | 1.465e-14 (2.711e-14) | 2.9e-16 | ok/2 | ok | 3.58 | ok |
| t4_fillet_top_edges | T4 | partial | 2/partial | 0.7773 (0.7773) | 0.00034 | ok/5 | ok | 41.8 | deviation 0.7773 mm > 0.01 (worst edge at [58.5355, 1.4645, 14.927]) |
| t4_pocket_fillet_floor | T4 | partial | 2/partial | 3 (3) | 0.0012 | ok/4 | ok | 18.4 | deviation 3 mm > 0.01 (worst Plane at [18.0, 15.0, 13.0]); volume rel error 0.0012 > 0.00108 |
| t4_side_pockets | T4 | pass | 0/ok | 7.105e-15 (1.421e-14) | 2.2e-16 | ok/3 | ok | 4.08 | ok |
| t5_flange | T5 | pass | 0/ok | 0.000991 (0.0009947) | 1.3e-16 | ok/4 | ok | 15.7 | ok |
| t5_mirror_pattern | T5 | partial | 2/partial | 4 (4) | 0.036 | ok/4 | ok | 14.5 | deviation 4 mm > 0.01 (worst Plane at [25.0, -25.0, 6.0]); volume rel error 0.0355 > 0.00147 |
| t5_rotated_30 | T5 | pass | 0/ok | 2.809e-15 (3.972e-15) | 1.3e-16 | ok/3 | ok | 4.58 | ok |
| t5_shaft_x | T5 | partial | 2/partial | 6.422 (6.422) | 0.0062 | ok/9 | ok | 41.7 | deviation 6.422 mm > 0.01 (worst Plane at [69.0, 8.0, -12.0]); volume rel error 0.00619 > 0.00121 |
| t5_stepped_shaft | T5 | pass | 0/ok | 7.161e-15 (3.553e-14) | 2.8e-16 | ok/4 | ok | 22 | ok |
| t5_tilted_15x | T5 | pass | 0/ok | 4.07e-15 (1.776e-14) | 0 | ok/2 | ok | 5.15 | ok |
| t6_coplanar_cutters | T6 | pass | 0/ok | 1.986e-15 (0) | 0 | ok/2 | ok | 4.59 | ok |
| t6_freeform_bump | T6 | fail | 1/failed | - (-) | - | - | - | 1.7 | tool reported failure: stock profile Z[10.000,16.000] not representable: edge of type BSplineCurve could not be fitted with a line or arc; no usable feature plan |
| t6_kindlestand | T6 | partial | 2/partial | 2.037 (2.033) | 0.00039 | ok/8 | ok | 108 | deviation 2.037 mm > 0.01 (worst BSplineSurface at [0.0, 12.9569, 4.5094]); dims: missing key dims ['BaseHeight', 'FootWidth'] |
| t6_multisolid_coplanar | T6 | pass | 0/ok | 7.105e-15 (0) | 0 | ok/1 | ok | 2.19 | ok |
| t6_multisolid_touching | T6 | pass | 0/ok | 3.58e-15 (0) | 1.2e-16 | ok/3 | ok | 3.88 | ok |
| t6_tangent_boss | T6 | pass | 0/ok | 7.944e-15 (2.842e-14) | 1.7e-16 | ok/2 | ok | 2.12 | ok |
| t6_tangent_hole | T6 | pass | 0/ok | 5.024e-15 (6.04e-14) | 1.6e-16 | ok/1 | ok | 1.52 | ok |
| t6_thin_wall | T6 | partial | 2/partial | 5.778 (5.65) | 0.33 | ok/3 | ok | 9.79 | deviation 5.778 mm > 0.01 (worst Plane at [7.7778, 8.1481, 10.0]); volume rel error 0.334 > 0.00471 |

## Top failure / partial causes

- **deviation 0.7773 mm > 0.01** (1): t4_fillet_top_edges
- **deviation 3 mm > 0.01** (1): t4_pocket_fillet_floor
- **volume rel error 0.0012 > 0.00108** (1): t4_pocket_fillet_floor
- **deviation 4 mm > 0.01** (1): t5_mirror_pattern
- **volume rel error 0.0355 > 0.00147** (1): t5_mirror_pattern
- **deviation 6.422 mm > 0.01** (1): t5_shaft_x
- **volume rel error 0.00619 > 0.00121** (1): t5_shaft_x
- **tool reported failure** (1): t6_freeform_bump
- **deviation 2.037 mm > 0.01** (1): t6_kindlestand
- **dims** (1): t6_kindlestand
- **deviation 5.778 mm > 0.01** (1): t6_thin_wall
- **volume rel error 0.334 > 0.00471** (1): t6_thin_wall

## Slowest parts

| Part | Convert s | Verify s | Tool total s |
|---|---|---|---|
| t6_kindlestand | 108 | 20.4 | 107 |
| t4_fillet_top_edges | 41.8 | 14.2 | 41.6 |
| t5_shaft_x | 41.7 | 38.1 | 41.4 |
| t4_boss_holes_circle | 27.5 | 6.43 | 27.3 |
| t5_stepped_shaft | 22 | 3.6 | 21.6 |
| t4_pocket_fillet_floor | 18.4 | 16.2 | 18.2 |
| t5_flange | 15.7 | 13.2 | 15.5 |
| t5_mirror_pattern | 14.5 | 25.7 | 14.2 |
