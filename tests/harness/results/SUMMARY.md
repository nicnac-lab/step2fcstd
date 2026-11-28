# step2fcstd corpus results

Run: 2026-11-28 06:17:14  |  parts: 19  |  tolerance 0.01 mm  |  wall 40 s  |  jobs 2

## Per tier

| Tier | Parts | Pass | Partial | Fail | Gate |
|---|---|---|---|---|---|
| T1 | 4 | 4 | 0 | 0 | OK |
| T2 | 6 | 6 | 0 | 0 | OK |
| T3 | 9 | 8 | 1 | 0 | NOT MET |

Gate: T1-T4 must all pass; T5-T6 must have no fail (honest partial allowed). Overall: **NOT MET**

## Per part

| Part | Tier | Grade | Exit/status | Dev meas (rep) mm | Vol err | Sketches | Param | Conv s | Reason |
|---|---|---|---|---|---|---|---|---|---|
| t1_box | T1 | pass | 0/ok | 2.665e-15 (0) | 0 | ok/1 | ok | 0.77 | ok |
| t1_box_offset | T1 | pass | 0/ok | 1.776e-15 (0) | 0 | ok/1 | ok | 0.77 | ok |
| t1_disc | T1 | pass | 0/ok | 1.921e-14 (7.105e-14) | 0 | ok/1 | ok | 0.42 | ok |
| t1_plate_unrounded | T1 | pass | 0/ok | 0.003278 (0.003278) | 4.8e-05 | ok/1 | ok | 0.67 | ok |
| t2_blind_hole | T2 | pass | 0/ok | 3.972e-15 (1.776e-14) | 0 | ok/2 | ok | 1.42 | ok |
| t2_counterbore | T2 | pass | 0/ok | 5.024e-15 (1.776e-14) | 0 | ok/3 | ok | 3.03 | ok |
| t2_open_slot | T2 | pass | 0/ok | 7.55e-15 (1.812e-14) | 0 | ok/1 | ok | 1.22 | ok |
| t2_rect_pocket | T2 | pass | 0/ok | 7.324e-15 (7.944e-15) | 0 | ok/2 | ok | 1.67 | ok |
| t2_through_hole | T2 | pass | 0/ok | 4.07e-15 (1.421e-14) | 0 | ok/2 | ok | 1.32 | ok |
| t2_through_slot | T2 | pass | 0/ok | 3.553e-15 (3.553e-15) | 0 | ok/2 | ok | 1.92 | ok |
| t3_l_bracket | T3 | pass | 0/ok | 3.553e-15 (0) | 0 | ok/1 | ok | 0.82 | ok |
| t3_link | T3 | partial | 0/ok | 6.621e-08 (6.621e-08) | 9.9e-10 | ok/1 | ok | 2.07 | dims: missing key dims ['Centers'] |
| t3_polygon_notch | T3 | pass | 0/ok | 0.003782 (0.003782) | 3.8e-05 | ok/1 | ok | 1.02 | ok |
| t3_rounded_plate | T3 | pass | 0/ok | 7.161e-15 (7.324e-15) | 0 | ok/1 | ok | 1.02 | ok |
| t3_rounded_plate_mixed | T3 | pass | 0/ok | 1.281e-14 (1.465e-14) | 0 | ok/1 | ok | 1.12 | ok |
| t3_stepped_block_2 | T3 | pass | 0/ok | 1.421e-14 (2.132e-14) | 0 | ok/1 | ok | 1.13 | ok |
| t3_stepped_block_3 | T3 | pass | 0/ok | 7.944e-15 (2.01e-14) | 0 | ok/1 | ok | 1.82 | ok |
| t3_t_section | T3 | pass | 0/ok | 3.553e-15 (0) | 0 | ok/1 | ok | 1.81 | ok |
| t3_u_channel | T3 | pass | 0/ok | 1.776e-15 (0) | 2.2e-16 | ok/1 | ok | 0.98 | ok |

## Top failure / partial causes

- **dims** (1): t3_link

## Slowest parts

| Part | Convert s | Verify s | Tool total s |
|---|---|---|---|
| t2_counterbore | 3.03 | 2.79 | 2.88 |
| t3_link | 2.07 | 1.92 | 1.93 |
| t2_through_slot | 1.92 | 3.55 | 1.77 |
| t3_stepped_block_3 | 1.82 | 4.34 | 1.54 |
| t3_t_section | 1.81 | 3.69 | 1.53 |
| t2_rect_pocket | 1.67 | 2.46 | 1.53 |
| t2_blind_hole | 1.42 | 2.23 | 1.26 |
| t2_through_hole | 1.32 | 2.54 | 1.17 |
