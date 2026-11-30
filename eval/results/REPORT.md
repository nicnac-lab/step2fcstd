# step2fcstd independent check report

Generated 2026-11-29 17:53 by eval/checker (own code; no use of src/, tests/ or docs/). 52 parts checked.

## Summary by band

| Band | PASS | ACCEPTABLE-PARTIAL | FAIL | total |
|---|---|---|---|---|
| A | 8 | 0 | 0 | 8 |
| B | 9 | 0 | 2 | 11 |
| C | 3 | 0 | 8 | 11 |
| D | 1 | 5 | 6 | 12 |
| E | 5 | 3 | 2 | 10 |
| **all** | **26** | **8** | **18** | 52 |

## Per-part results

| Part | Band | Grade | Tool status/exit | max dev mm | vol err | sketches OK | expr share (sk/feat) | truth dims missing | robust | honesty | category / reason |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 01_block | A | PASS | ok/0 | 3.553e-15 | 0 | True | 1.00/1.00 | 0 | 100% (6/6) | ok |  |
| 02_plate_4holes | A | PASS | ok/0 | 7.119e-15 | 0 | True | 1.00/1.00 | 0 | 100% (20/20) | ok |  |
| 03_cylinder | A | PASS | ok/0 | 1.432e-14 | 5.1e-16 | True | 1.00/- | 0 | 100% (4/4) | ok |  |
| 04_tube | A | PASS | ok/0 | 1.611e-14 | 7.4e-16 | True | 1.00/- | 0 | 100% (6/6) | ok |  |
| 05_block_center_hole | A | PASS | ok/0 | 2.487e-14 | 0 | True | 1.00/1.00 | 0 | 100% (14/14) | ok |  |
| 06_negative_coords_block | A | PASS | ok/0 | 3.662e-15 | 2.6e-16 | True | 1.00/1.00 | 0 | 100% (20/20) | ok |  |
| 07_hex_prism | A | PASS | ok/0 | 2.1e-10 | 1.8e-11 | True | 1.00/1.00 | 0 | 100% (8/8) | ok |  |
| 08_washer | A | PASS | ok/0 | 1.716e-13 | 9.7e-16 | True | 1.00/- | 0 | 100% (6/6) | ok |  |
| 09_pocket_block | B | PASS | ok/0 | 3.553e-15 | 2.2e-16 | True | 1.00/1.00 | 0 | 100% (18/18) | ok |  |
| 10_slot_plate | B | PASS | ok/0 | 2.309e-14 | 1.7e-16 | True | 1.00/1.00 | 0 | 100% (16/16) | ok |  |
| 11_counterbore_plate | B | PASS | ok/0 | 7.944e-15 | 1.6e-16 | True | 1.00/1.00 | 0 | 100% (30/30) | ok |  |
| 12_rounded_plate | B | PASS | ok/0 | 7.756e-15 | 1.2e-16 | True | 1.00/1.00 | 0 | 100% (18/18) | ok |  |
| 13_boss_plate | B | PASS | ok/0 | 2.487e-14 | 1.6e-16 | True | 1.00/1.00 | 0 | 100% (20/20) | ok |  |
| 14_ribbed_plate | B | FAIL | ok/0 | 1.465e-14 | 0 | True | 1.00/1.00 | 1 | 100% (30/30) | ok | dims: truth dims missing from Dims: ['rib_pitch=15'] |
| 15_stepped_block | B | FAIL | ok/0 | 7.944e-15 | 0 | True | 1.00/1.00 | 1 | 100% (14/14) | ok | dims: truth dims missing from Dims: ['h2=10'] |
| 16_chamfer_block | B | PASS | ok/0 | 1.541e-14 | 2.1e-16 | True | 1.00/1.00 | 0 | 100% (10/10) | ok |  |
| 17_fillet_top_block | B | PASS | ok/0 | 6.1e-06 | 3.4e-10 | True | 1.00/1.00 | 0 | 100% (8/8) | ok |  |
| 18_shelf_peg | B | PASS | ok/0 | 4.991e-13 | 2e-14 | True | 1.00/- | 0 | 100% (10/10) | ok |  |
| 19_spacer_stepped | B | PASS | ok/0 | 9.444e-15 | 7.2e-16 | True | 1.00/- | 0 | 100% (10/10) | ok |  |
| 20_enclosure_base | C | FAIL | ok/0 | 7.324e-15 | 0 | True | 1.00/1.00 | 0 | 93% (56/56) | ok | robustness: robust ratio 93% (52/56); failing [('BaseHeight', 0.9), ('Pocket1Depth', 1.1), ('Pocket1Length', 0.9), ('Pocket1Z', 0.9)] |
| 21_enclosure_lid | C | PASS | ok/0 | 1.465e-14 | 1.7e-16 | True | 1.00/1.00 | 0 | 100% (34/34) | ok |  |
| 22_l_bracket | C | PASS | ok/0 | 1.776e-14 | 1.7e-16 | True | 1.00/1.00 | 0 | 100% (38/38) | ok |  |
| 23_u_bracket | C | PASS | ok/0 | 1.776e-14 | 2.7e-16 | True | 1.00/1.00 | 0 | 100% (36/36) | ok |  |
| 24_phone_stand | C | FAIL | ok/0 | 2.405e-11 | 2.9e-13 | True | 1.00/1.00 | 2 | 100% (26/26) | ok | dims: truth dims missing from Dims: ['slot_w=5', 'slot_angle=20'] |
| 25_hinge_leaf | C | FAIL | ok/0 | 1.137e-14 | 1.9e-16 | True | 1.00/1.00 | 1 | 100% (34/34) | ok | dims: truth dims missing from Dims: ['knuckle_d=8'] |
| 26_hexnut_trap | C | FAIL | ok/0 | 4.626e-10 | 2e-13 | True | 1.00/1.00 | 1 | 100% (26/26) | ok | dims: truth dims missing from Dims: ['nut_af=5.6'] |
| 27_nameplate | C | FAIL | ok/0 | 7.105e-15 | 0 | True | 1.00/1.00 | 0 | 89% (36/36) | ok | robustness: robust ratio 89% (32/36); failing [('Pocket1CentreDist1', 0.9), ('Pocket1CentreDist1', 1.1), ('Pocket1CentreDist2', 0.9), ('Pocket1CentreDist2', 1.1)] |
| 28_organiser_tray | C | FAIL | ok/0 | 9.237e-14 | 1.3e-15 | True | 1.00/1.00 | 1 | 69% (32/32) | ok | dims: truth dims missing from Dims: ['floor=2']; robustness: robust ratio 69% (22/32); failing [('BaseHeight', 0.9), ('BaseLength', 0.9), ('BaseWidth', 0.9), ('Pocket1Depth', 1.1), ('Pocket1Length', 0.9), ('Pocket1Length', 1.1)] |
| 29_cable_clip | C | FAIL | ok/0 | 2.124e-09 | 2.7e-11 | True | 1.00/1.00 | 2 | 93% (28/28) | ok | dims: truth dims missing from Dims: ['ring_od=14', 'ring_id=10']; robustness: robust ratio 93% (26/28); failing [('BaseR1', 0.9), ('BaseX_2', 1.1)] |
| 30_wall_hook | C | FAIL | partial/2 | 16 | 0.36 | True | 1.00/1.00 | 0 | 0% (48/48) | ok | geometry: file/body: Body has 3 solids; geometry: volume rel err 0.357; geometry: max deviation 16.0000 mm in 3 region(s), first [-10.0, 0.0, 0.0]..[10.0, 30.941, 16.0]; geometry: bbox diff 16.0000; robustness: robust ratio 0% (0/ |
| 31_angled_hole | D | ACCEPTABLE-PARTIAL | partial/2 | 9.987 | 0.017 | True | 1.00/1.00 | 2 | 100% (14/14) | ok | geometry: volume rel err 0.017; geometry: max deviation 9.9870 mm in 3 region(s), first [9.687, 17.003, 0.071]..[27.748, 22.997, 19.952]; geometry: bbox diff 3.0205; dims: truth dims missing from Dims: ['hole_dia=6', 'hole_angle=3 |
| 32_tapered_loft | D | ACCEPTABLE-PARTIAL | partial/2 | 2.967 | 0.082 | True | 1.00/1.00 | 1 | 100% (14/14) | ok | geometry: volume rel err 0.082; geometry: max deviation 2.9668 mm in 4 region(s), first [-19.929, -14.395, 0.476]..[-17.071, 14.395, 19.524]; dims: truth dims missing from Dims: ['top_l=34'] |
| 33_knob_flats | D | ACCEPTABLE-PARTIAL | partial/2 | 2.43 | 0.054 | True | 1.00/1.00 | 3 | 100% (24/24) | ok | geometry: volume rel err 0.0535; geometry: max deviation 2.4298 mm in 2 region(s), first [-19.624, -19.611, 11.0]..[19.625, 19.611, 17.72]; geometry: bbox diff 0.1725; dims: truth dims missing from Dims: ['dia=40', 'top_dia=34', ' |
| 34_gear_polygon | D | FAIL | ok/0 | 5.376e-10 | 1.1e-12 | True | 1.00/1.00 | 1 | 100% (58/58) | ok | dims: truth dims missing from Dims: ['bore_d=8'] |
| 35_shell_wall | D | PASS | ok/0 | 1.066e-14 | 1.1e-15 | True | 1.00/1.00 | 0 | 100% (18/18) | ok |  |
| 36_chamfer_fillet_mix | D | ACCEPTABLE-PARTIAL | partial/2 | 1.036 | 0.00063 | True | 1.00/1.00 | 0 | 100% (12/12) | ok | geometry: volume rel err 0.000629; geometry: max deviation 1.0355 mm in 8 region(s), first [0.312, 25.343, 18.286]..[4.657, 29.688, 19.714] |
| 37_rot_z_plate | D | FAIL | ok/0 | 8.701e-10 | 1.4e-12 | True | 1.00/1.00 | 2 | 100% (32/32) | ok | dims: truth dims missing from Dims: ['length=60', 'pocket[0]=20'] |
| 38_tilted_part | D | FAIL | partial/2 | 25.03 | 0.79 | False | 1.00/1.00 | 6 | 0% (118/118) | ok | geometry: file/body: 1 objects in error state; Body has 3 solids; geometry: volume rel err 0.79; geometry: max deviation 25.0280 mm in 3 region(s), first [0.441, -4.759, -14.832]..[49.559, 34.759, 22.833]; geometry: bbox diff 5.00 |
| 39_ramp_slot | D | FAIL | ok/0 | 5.801e-10 | 3.4e-13 | True | 1.00/1.00 | 2 | 94% (34/34) | ok | dims: truth dims missing from Dims: ['ramp_run=30', 'ramp_rise=12']; robustness: robust ratio 94% (32/34); failing [('Pocket1OffX_2', 0.9), ('Pocket1OffX_3', 1.1)] |
| 40_dome_button | D | FAIL | ok/0 | 1.604e-13 | 4.5e-16 | True | 1.00/- | 1 | 62% (16/16) | ok | dims: truth dims missing from Dims: ['sphere_z=-11']; robustness: robust ratio 62% (10/16); failing [('Revolution1Dia1', 0.9), ('Revolution1Dia1', 1.1), ('Revolution1Dia2', 0.9), ('Revolution1Dia2', 1.1), ('Revolution1Y', 0.9), (' |
| 41_drawer_pull | D | FAIL | partial/2 | 45.58 | 0.0023 | True | 1.00/1.00 | 4 | 82% (98/98) | OVERCLAIM | geometry: volume rel err 0.00228; geometry: max deviation 45.5811 mm in 12 region(s), first [-26.382, -1.706, 0.373]..[-26.011, 1.706, 20.3]; dims: truth dims missing from Dims: ['bar_d=10', 'post_d=8', 'height=25', 'junction_r=2' |
| 42_countersink_plate | D | ACCEPTABLE-PARTIAL | partial/2 | 1.591 | 0.014 | True | 1.00/1.00 | 2 | 100% (20/20) | ok | geometry: volume rel err 0.0138; geometry: max deviation 1.5910 mm in 8 region(s), first [5.821, 5.831, 3.955]..[14.295, 14.169, 5.795]; dims: truth dims missing from Dims: ['head_d=9', 'angle=90'] |
| 43_compound_touching | E | FAIL | ok/0 | 3.972e-15 | 1.4e-16 | True | 1.00/1.00 | 1 | 100% (14/14) | ok | dims: truth dims missing from Dims: ['block[0]=30'] |
| 44_unrounded_values | E | PASS | ok/0 | 3e-10 | 0 | True | 1.00/1.00 | 0 | 100% (16/16) | ok |  |
| 45_sliver_faces | E | PASS | ok/0 | 1.341e-13 | 3.6e-15 | True | 1.00/1.00 | 0 | 100% (34/34) | ok |  |
| 46_tangent_stadium | E | FAIL | ok/0 | 1.701e-13 | 2.5e-15 | True | 1.00/1.00 | 2 | 93% (28/28) | ok | dims: truth dims missing from Dims: ['length=60', 'width=20']; robustness: robust ratio 93% (26/28); failing [('BaseCentreDist1', 0.9), ('Pocket1CentreDist2', 1.1)] |
| 47_coplanar_fuse_unrefined | E | PASS | ok/0 | 7.105e-15 | 2e-16 | True | 1.00/1.00 | 0 | 100% (14/14) | ok |  |
| 48_bspline_extrude | E | ACCEPTABLE-PARTIAL | partial/2 | 7.002 | 0.12 | True | 1.00/1.00 | 0 | 100% (16/16) | ok | geometry: volume rel err 0.125; geometry: max deviation 7.0022 mm in 2 region(s), first [0.503, 0.0, 9.999]..[59.499, 40.0, 19.011]; geometry: bbox diff 2.7213 |
| 49_bspline_loft | E | ACCEPTABLE-PARTIAL | partial/2 | 10.76 | 0.35 | True | 1.00/1.00 | 0 | 100% (14/14) | ok | geometry: volume rel err 0.347; geometry: max deviation 10.7582 mm in 2 region(s), first [0.441, 0.476, 10.125]..[49.546, 39.524, 20.992]; geometry: bbox diff 5.1266 |
| 50_far_from_origin | E | PASS | ok/0 | 1.819e-12 | 1.6e-16 | True | 1.00/1.00 | 0 | 100% (36/36) | ok |  |
| 51_separate_compound | E | ACCEPTABLE-PARTIAL | partial/2 | 70.26 | 0.41 | True | 1.00/1.00 | 0 | 100% (14/14) | ok | geometry: volume rel err 0.409; geometry: max deviation 70.2567 mm in 2 region(s), first [100.0, 5.0, 0.0]..[110.0, 15.0, 10.0]; geometry: bbox diff 70.0000 |
| 52_micro_holes | E | PASS | ok/0 | 3.553e-15 | 0 | True | 1.00/1.00 | 0 | 100% (40/40) | ok |  |

## Failure categories (ranked by number of parts)

| Category | parts affected (any failing reason) | parts where it is the first reason |
|---|---|---|
| dims | 15 | 13 |
| robustness | 10 | 2 |
| geometry | 3 | 3 |
| constraints | 1 | 0 |
| honesty | 1 | 0 |

## Overclaims (tool said ok/verified but measurement disagrees)

- **41_drawer_pull**: report max_deviation_mm=0.36348 is <90% of measured 45.58108
- **41_drawer_pull**: partial report but 4 deviating region(s) are not covered by any flag, e.g. [1.744, 20.314, -33.6]..[1.744, 20.314, -33.6] dev 45.581

## Top 10 issues for the developer

1. [honesty] **OVERCLAIM: report/exit says ok or understates deviation, my measurement disagrees** - 1 part(s): 41_drawer_pull. Evidence: 41_drawer_pull -> partial report but 4 deviating region(s) are not covered by any flag, e.g. [1.744, 20.314, -33.6]..[1.744, 20.314, -33.6] dev 45.581. Measured by: bidirectional sampled face-to-surface distance vs report fields status/exit/max_deviation_mm.
2. [geometry] **Body ends up with several solids (failed boolean features leave disjoint pieces)** - 2 part(s): 30_wall_hook, 38_tilted_part. Evidence: 30_wall_hook -> Body has 3 solids | max dev 16 mm, vol err 0.357; regions: [-10.0, 0.0, 0.0]..[10.0, 30.941, 16.0] dev 16.00 (ref_not_in_out); [-4.655, 7.353, 16.0]..[4.655, 30.647, 16.0] dev 3.36 (out_not_in_ref); 38_tilted_part -> 1 objects in error state | max dev 25.03 mm, vol err 0.79; regions: [0.441, -4.759, -14.832]..[49.559, 34.759, 22.833] dev 16.51 (ref_not_in_out); [2.613, 13.248, -14.913]..[10.086, 25.274, 22.913] dev 25.03 (out_not_in_ref). Measured by: Body.Shape.Solids count after full recompute; two-way surface sampling.
3. [robustness] **Sketch becomes unsolvable (solve<0) when a Dims alias is scaled +/-10%** - 4 part(s): 27_nameplate, 29_cable_clip, 39_ramp_slot, 40_dome_button. Evidence: 27_nameplate -> 4 of 36 edits fail (89% robust). Pocket1CentreDist1 x1.1: objects in error: SkPocket1|sketch SkPocket1 unhealthy (solve=-1 dof=0; Pocket1CentreDist1 x0.9: objects in error: SkPocket1|sketch SkPocket1 unhealthy (solve=-1 dof=0; Pocket1CentreDist2 x1.1: objects in error: SkPocket1|sketch SkPocket1 unhealthy (solve=-1 dof=0; 29_cable_clip -> 2 of 28 edits fail (93% robust). BaseR1 x0.9: objects in error: SkBase|sketch SkBase unhealthy (solve=-1 dof=0); BaseX_2 x1.1: objects in error: SkBase|sketch SkBase unhealthy (solve=-1 dof=0); 39_ramp_slot -> 2 of 34 edits fail (94% robust). Pocket1OffX_2 x0.9: objects in error: SkPocket1|sketch SkPocket1 unhealthy (solve=-1 dof=0; Pocket1OffX_3 x1.1: objects in error: SkPocket1|sketch SkPocket1 unhealthy (solve=-1 dof=0. Measured by: fresh copy per edit: set Dims cell to x1.1/x0.9, recompute, check objects/solids/shells/sketch solve.
4. [dims] **Truth value only present in Dims as half/double (diameters exposed as radii, or coincidence)** - 9 part(s): 15_stepped_block, 25_hinge_leaf, 28_organiser_tray, 29_cable_clip, 34_gear_polygon, 37_rot_z_plate, 39_ramp_slot, 43_compound_touching, 46_tangent_stadium. Evidence: 15_stepped_block -> missing ['h2=10']; Dims has [('BaseWidth', 60.0), ('BaseHeight', 15.0), ('BaseEdge1', 5.0), ('BaseEdge2', 5.0), ('BaseEdge3', 20.0)]; 25_hinge_leaf -> missing ['knuckle_d=8']; Dims has [('BaseR', 4.0), ('BaseEdge1', 3.0), ('BaseEdge2', 45.0), ('BaseX', 4.0), ('BaseLength', 30.0)]; 28_organiser_tray -> missing ['floor=2']; Dims has [('BaseR', 5.0), ('BaseWidth', 120.0), ('BaseLength', 80.0), ('BaseHeight', 25.0), ('Overcut', 1.0)]. Measured by: truth design_dims vs Dims cell values (tol 0.01 mm).
5. [geometry] **Output geometry deviates from STEP** - 1 part(s): 41_drawer_pull. Evidence: 41_drawer_pull ->  | max dev 45.58 mm, vol err 0.00228; regions: [-26.382, -1.706, 0.373]..[-26.011, 1.706, 20.3] dev 0.28 (ref_not_in_out); [26.025, -1.638, 0.373]..[26.351, 1.638, 20.255] dev 0.22 (ref_not_in_out). Measured by: Body.Shape.Solids count after full recompute; two-way surface sampling.
6. [robustness] **Edit splits Body into several solids / internal void / invalid shape (+/-10% edit)** - 2 part(s): 20_enclosure_base, 46_tangent_stadium. Evidence: 20_enclosure_base -> 4 of 56 edits fail (93% robust). BaseHeight x0.9: objects in error: Pocket3; Pocket1Depth x1.1: 5 solids|shell count 5 != 1 (internal void?); Pocket1Length x0.9: invalid shape|4 solids|shell count 10 != 1 (internal void?); 46_tangent_stadium -> 2 of 28 edits fail (93% robust). BaseCentreDist1 x0.9: 2 solids|shell count 2 != 1 (internal void?); Pocket1CentreDist2 x1.1: 2 solids|shell count 2 != 1 (internal void?). Measured by: fresh copy per edit: set Dims cell to x1.1/x0.9, recompute, check objects/solids/shells/sketch solve.
7. [dims] **Truth design dimension not exposed in Dims at all** - 5 part(s): 14_ribbed_plate, 24_phone_stand, 26_hexnut_trap, 39_ramp_slot, 40_dome_button. Evidence: 14_ribbed_plate -> missing ['rib_pitch=15']; Dims has [('BaseWidth', 60.0), ('BaseHeight', 13.0), ('BaseEdge1', 2.0), ('BaseEdge2', 2.0), ('BaseEdge3', 2.0), ('BaseEdge4', 3.0)]; 24_phone_stand -> missing ['slot_w=5', 'slot_angle=20']; Dims has [('BaseLength', 80.0), ('BaseHeight', 70.0), ('BaseEdge1', 12.0), ('BaseEdge2', 12.0), ('BaseEdge3', 45.0), ('BaseY', 18.0)]; 26_hexnut_trap -> missing ['nut_af=5.6']; Dims has [('BaseWidth', 30.0), ('BaseLength', 30.0), ('BaseHeight', 5.4), ('Pad2Edge1', 12.2), ('Pad2Edge2', 12.2), ('Pad2Edge3', 16.616581)]. Measured by: truth design_dims (selected via dims_perfect_conversion_exposes) vs Dims cell values.
8. [robustness] **Fillet/Pocket feature errors out after a +/-10% Dims edit** - 1 part(s): 28_organiser_tray. Evidence: 28_organiser_tray -> 10 of 32 edits fail (69% robust). BaseHeight x0.9: objects in error: Fillet1; BaseLength x0.9: objects in error: Fillet1; BaseWidth x0.9: objects in error: Fillet1. Measured by: fresh copy per edit: set Dims cell to x1.1/x0.9, recompute, check objects/solids/shells/sketch solve.

Remaining issues (0 more) are in verdicts.json under fail_reasons.

## Method notes

- Geometry: two-way point sampling of every face (UV grid filtered by isPartOfDomain, >=25 pts/face, ~0.3 mm spacing on small faces, <=30k face points per shape) plus edge discretisation; distance is to the other shape's *faces* (surface, not solid), nearest-face search with bbox pruning.
- Sketches: recompute (all objects touched), then solve()==0, DoF==0, no conflicting/redundant/partially-redundant/malformed constraints, non-empty, used by a feature; `FullyConstrained` property is compared but not trusted.
- Robustness: for every numeric non-formula Dims alias, x1.1 and x0.9 on a freshly opened copy; valid single solid, same shell count, no object errors, all sketches still healthy.
- Required truth dims = design_dims selected through dims_perfect_conversion_exposes (counts and orientation angles excluded), matched within 0.01 mm / 0.1 deg against Dims cell values.
