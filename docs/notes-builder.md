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

## Known gaps (Phase 1, superseded below)
- There are no PartDesign Fillet or Chamfer features, so 3D edge fillets, chamfers and floor fillets are flagged (t4_pocket_fillet_floor, t4_fillet_top_edges, t5_shaft_x chamfers).
- There are no Groove/Revolution features and no torus fit. The KindleStand bend is flagged as about 98 mm³ of extra material; deviation is about 2.0 mm in the cable region versus 0.47 mm for the hand-built model.
- Off-axis prisms are not supported, apart from slanted lines in a profile.


# Phase 2

## 3D fillets and chamfers (`blends.py`)
- **Fillet face:** a partial cylinder (< 180°, axis-aligned) whose two axis-parallel side edges are G1 to their neighbours. Partial tori and spheres with at least 2 tangent edges also count.
- **Chamfer face:** an oblique plane between two planes, with parallel, axis-aligned long edges and equal setbacks. The setback is measured in each neighbour plane: distance to the other plane divided by sin of the angle between them.
- **Profile corner (kept in the sketch as an arc or line):** at least one end stops on a plane perpendicular to the blend axis, and every other end stops on such a cap or on a torus/sphere blend. An example is the vertical R5 corner of t4_fillet_top_edges.
- **Removal:** the other blends are grouped by (kind, size) and removed with `Shape.defeaturing`. The defeatured solid D is planned and built instead of T. If defeaturing fails, or the result is not a single valid solid with fewer faces, the blends stay in the target and a warning is added.
- **Re-application:** each group becomes one PartDesign Fillet or Chamfer, after all other features.
  - Edge selection is geometric, not by name: a Tip edge qualifies if the points at 25/50/75 % of it are off T (distance > max(0.05·size, 2·tol)) and their nearest T face belongs to the group.
  - Expected volume comes from `Part.makeFillet`/`makeChamfer` on the same edges. On a mismatch the feature is removed and the group is flagged `unsupported`.
  - Aliases are `FilletNR` and `ChamferNSize`.

## Revolved parts (`revolve.py`)
- **Axis:** the coaxial group of cylinders, cones and tori with the largest area, needing at least 25 % of the surface and a mostly full revolution.
- **Half-profile:** the union of half-sections at 0°, 7.3°, 16.1° and 29.7° (T rotated about the axis), in each of the two origin planes containing the axis and on each side. Off-axis cuts such as bolt holes disappear because some angle misses them. The candidate with the least symmetric difference from T is used.
- **Revolution:** sketched on that origin plane with an in-plane `AttachmentOffset` that puts the axis on the sketch H/V axis, revolved about `H_Axis`/`V_Axis`. The residual cover (holes and so on) runs on top of it.
- **Turned-profile dimensioning:**
  - radius of every axis-parallel line (`RevolutionNRadiusK`);
  - axial shoulder positions (`ShoulderK`), with a groove's second shoulder given relative to the first (`GrooveWidth`);
  - the axial leg of chamfers and tapers (`ChamferK`/`TaperK`);
  - then the generic greedy dimensioning.
- **Planning:** the revolve plan is tried first. If it is clean and has at most 2 features, the prismatic axes are skipped.

## KindleStand bend (`approx.py`)
Approximation is only tried on plans that have 'cut' leftovers: up to 2 plans with the same leftover bucket.
1. **Relaxed extension:** adjacent single-region pockets are extended through the leftover region (binary search) with a relaxed Checker: lateral intrusion up to max_dev (0.5 mm), end overshoot up to 0.1 mm.
2. **Bend groove:** a tube leaves a straight cylinder of the region (the cable hole) tangentially. Its centre is C = H + t·h + R·d, with minor radius equal to the hole radius.
   - (t, R) are found by a grid search with a truncated loss on the dominant freeform face, for every touching cylinder and direction d.
   - The sweep is the 98th percentile of the inlier angles, capped where the spine meets another cylinder of the region (the channel), with a 3° lead-in.
   - The tube is 0.05 mm per side under the hole. The groove is inserted before the first pocket, so it comes before the coaxial hole.
3. **Acceptance:** the region deviation (two-way sampling inside the region bbox) must be ≤ 0.5 mm and better than before; otherwise everything is rolled back.
   - The flag stays (`kind: freeform`, status `partial`) with `approximated: true` and `approximation.deviation_mm`.
   - On KindleStand only the Z plan (where the arch is a pocket) can be extended, so it is chosen over Y.

## Review-1 High findings
- **H1:** single-circle faces are offset analytically. Other OCC offsets are called once and cached, never retried; if no offset is available, an unshrunk distance test is used. The CLI also runs the conversion in a child process (`--no-guard` disables this), so a native crash still writes a `failed` report and exits 1.
- **H2:** `sketch_health()` uses `solve()`'s return code, the redundant/conflicting/partially-redundant/malformed lists and the empty-sketch case. Any problem means `fully_constrained=false`.
- **H3:** greedy ties now prefer prisms that open onto the outside, so the big_1000mm pocket is a Z pocket from the top face and its plane follows `BaseHeight`. Not done: in-plane u/v levels shared between sketches (H3a) and in-plane overcut of open profile sides (H3b).
- **H4:** a `--time-limit` (default 150 s) sets a covering deadline at 60 % of the limit; candidate generation, the greedy loop and shrink stop at the deadline and the rest becomes flagged leftover.
  - M1: greedy gains and shrink cut only against selected proxies whose bbox intersects.
  - M2: Parallel is skipped for H/V pairs, and centre distances only go to sorted neighbours.
  - Axes less extrusion-compatible than a clean plan are skipped. A row of 20 holes went from 52 s to 7.7 s.
- **Mediums also done:** M3 (bbox-pruned nearest-face distances in verify), M7 (`body_valid` required for `ok`), M8 (report directory created; JSON goes to stderr if it can't be written), M9 (usage errors exit 1; tolerance and snap are validated).

## Remaining gaps
- t6_thin_wall: the `Rib` (0.2 mm gap between two pockets) is not a dimension because sketch positions are absolute. Cross-sketch relative dims (H3a) are not done. It now picks the top-entry pocket, which is more natural; before, it matched 0.2 through a side pocket's floor position by coincidence.
- t6_freeform_bump: honest partial (freeform boss missing).
- The KindleStand bend is approximated within 0.47 mm (flagged). Runtime is about 85–105 s, of which approximation is about 35 s.
- Unequal-distance chamfers, variable fillets and fillets on non-axis-aligned edges are not recognised (they stay in the target). Not done: M4–M6, M10–M15 and the Lows.

# Phase 3 (hardening)

## Parametric robustness (H3 / M5)
- **Coordinate derivation:** `coords.py` derives every point coordinate of a finished sketch as an expression of Dims aliases. It propagates through:
  - coincident and tangent joins, H/V and symmetry;
  - point-on-axis, DistanceX/Y;
  - arc–line tangency with the radius.

  The builder registers these coordinates as levels per global axis, alongside the extrusion-axis levels.
- **Relative placement:** a later sketch places each coordinate relative to the nearest known level. It is either exactly on it (expression only, no alias), on it plus or minus `Overcut` (open sides), or offset by an alias `<F>Off<axis>`. A pocket therefore moves with the stock edge (or the previous pocket, which gives t6_thin_wall's Rib) and never fights an edit. For readability, formula readouts (`<F><axis>`, `<F>Min/Max<axis>`) give the absolute values, for example KindleStand's SlotFloorZ = 38.
- **Dimensioning rules:**
  - No length for a line that ends on an arc (tangency implies it).
  - Slanted lines get end positions, except a width edge between two perpendiculars.
  - No extent or edge length whose ends both lie on earlier levels: these are tied instead, so a stacked stock pad stays on its base.
  - Turned profiles: the axis edge is kept PointOnObject on the axis; no extents; a 45° chamfer's radial leg is bound to its axial leg; groove detection tolerates chamfered neighbours.
- **Open sides:** profile sides lying on the outside boundary are pushed out by `Overcut` (`decompose.open_side_overcut`).
- **Polar patterns:** holes are put on a construction pitch circle (`<F>PCD`) when at least 3 equal holes are co-circular with equal pitch, using one start angle and one shared pitch alias.
- `tests/unit/param_sweep.py` edits every constant alias by ±10 % (the same check the harness runs).

## Other fixes
- Greedy cover stopped early on an over-estimated remainder and dropped holes (t7_rand_05). It now stops only when the gain is zero.
- Verification: the UV grid is always kept, and triangle centroids are projected onto the surface. Before, small skin faces were missed (an overclaim) and the chord error was reported as deviation (a false partial).
- Approximation dims are never snapped. The snap fallback uses the unflagged deviation, and the approximation bbox includes the extended cuts. This saves about 20 s on KindleStand with `--snap`.
- Blends next to freeform faces are not defeatured (saves 4 s on KindleStand). Cone patches join a chamfer group, and a vertical corner fillet ending on a chamfer stays a profile arc (t7_rand_09).
- The review status for every item is in docs/review-1.md.

## Remaining gaps
- KindleStand sweep 70/78: the approximated arch pocket (Pocket3Y / Depth edits seal the bend cavity) and the rounded-end slot sketch Pocket4 (R edits fail to solve).
- t6_tangent_hole: BaseHeight −10 % gives an invalid shape (the input profile has a tangent-touching loop).
- t6_freeform_bump stays partial. Disjoint and edge-touching inputs are honest partials: only the largest solid is built.
