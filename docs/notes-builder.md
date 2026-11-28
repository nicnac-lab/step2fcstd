# Builder notes (Phase 1)

## Pipeline
1. `load.py`: read the STEP, fuse the solids, `removeSplitter()`, check validity (ShapeFix if needed).
2. `plan.py`: try each axis (most extrusion-compatible first, within `--plan-budget`, default 25 s) and keep the best plan. A plan is ranked by unrecognised volume in 0.1 % of part-volume buckets, then by feature count, then by segment count.
   - `analyze.envelope`: the stock along that axis. Bands run between cap planes only. Each band is the filled mid-section, plus a column hull that fills gaps with material both below and above. Adjacent bands merge, using the union of their profiles, unless cap faces at the boundary cover at least 50 % of the difference (a real step). Bands whose profile cannot be expressed as lines and arcs are left out of the stock.
   - Residuals: `minus = E - T` becomes pockets and `plus = T - E` becomes bosses (pads). `decompose.cover` covers them with axis-aligned prisms:
     - Candidates come from the section regions of each band, along X, Y and Z. A band counts as dirty for a region only if an incompatible face's bbox overlaps that region. Coaxial cylinder groups that span at least 180° also give candidates (holes).
     - Each candidate is extended over band edges by binary search while `Checker.ok` holds. That test shrinks the slab by 0.4·tol, requires no face of T within distance 0 of it, and checks one interior point. It uses no solid booleans against T.
     - Selection is a lazy greedy set cover. Gains are computed against the simple stock or its air mask, never against T, because T's freeform booleans fail silently (the KindleStand bend region gives cut gain 0). Among gains within 2 % of the best, the smallest prism wins.
     - Selected prisms are then shrunk band by band where other prisms already cover the slab. An exterior end gets an `Overcut` (1 mm).
   - Circle-only pockets with the same axis and range are merged into one Hole feature.
3. `build.py` + `constrain.py`: one sketch per feature, attached to the origin plane with an `AttachmentOffset` expression.
   - Constraints are added in this order: Coincident or Tangent at joints, Symmetric about the H/V axes, Horizontal/Vertical, Perpendicular/Parallel, Equal radii.
   - Dimensions are then added greedily until DoF = 0: radii, then overall extents (only between real extreme vertices), centre distances, edge lengths (shortest first), angles, positions from the origin (or PointOnObject when 0), and finally `getGeometryWithDependentParameters`.
   - Each candidate is kept only if `solve()==0`, the redundant/conflicting/partial/malformed lists stay empty and DoF drops.
   - Every dimension is renamed to its Dims alias and bound by expression. Levels along each axis are shared: a pocket entering at a pad top uses the pad's expression, and depths that end on known levels become spreadsheet formulas, which are checked to evaluate correctly.
4. After each feature, the FreeCAD volume delta is compared with the delta from our own prism boolean. On a mismatch the direction is flipped. If it still fails, the feature is removed and flagged as `boolean_failure`.
5. `freeform.py`: leftover residual solids are flagged `freeform` (BSpline involved) or `unsupported`. Each one is kept as `UnrecognisedN` plus `UnrecognisedNFaces`, and `OriginalSTEP` is added as a hidden `Part::Feature` outside the Body.
6. `verify.py`: point-sampled deviation in both directions (tessellation plus a UV grid, faces above tol/2 densified to about 400 points). Also reported: max deviation outside flagged boxes (`verification.max_deviation_unflagged_mm`) and the volume error. Status `ok` needs no flags, deviation ≤ tol, the volume within `max(1e-5, 0.5·tol·A/V)`, all sketches fully constrained and a single solid.

## Decisions
- `--snap S`: a value snaps to the coarsest grid in 1, 0.5, 0.25, 0.1, 0.05, ... down to S, if that moves it by at most min(S/2, tol/4). If the snapped model's deviation then exceeds tol, it is rebuilt unsnapped and a warning is added. Values are always rounded to 1e-9 mm to remove float noise.
- Alias naming:
  - Extents: global X is `Width`, Y is `Length`, Z is `Height`.
  - Pocket cut length: `Depth`.
  - Sketch plane level: `<Feat><Axis>`.
  - Positions: `<Feat>X/Y/Z`.
  - Others: `<Feat>R`, `<Feat>Dia`, `<Feat>EdgeN`, `<Feat>CentreDistN`, `Overcut`.
  - The first stock pad is `Base`.
- Pocket direction: the default pocket cuts along -n. For the frame normals, XY gives +Z, XZ gives -Y and YZ gives +X (checked in a unit test).

## Known gaps (Phase 1)
- There are no PartDesign Fillet or Chamfer features, so 3D edge fillets, chamfers and floor fillets are flagged (t4_pocket_fillet_floor, t4_fillet_top_edges, t5_shaft_x chamfers).
- There are no Groove/Revolution features and no torus fit. The KindleStand bend is flagged as about 98 mm³ of extra material; deviation is about 2.0 mm in the cable region versus 0.47 mm for the hand-built model.
- Off-axis prisms are not supported, apart from slanted lines in a profile.
