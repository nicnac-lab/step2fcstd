# step2fcstd
Take a step file from plasticity and fully define it parametrically to a FreeCAD file.

**Status:** proof of concept only. The general converter isn't written yet. Project notes and plan live in Notion ("STEP → Parametric FreeCAD Converter").

## Goal

A command-line tool that reads a dumb STEP solid (mostly Plasticity exports) and writes a FreeCAD `.FCStd` with:

- a PartDesign body built from pads, pockets, holes and fillets
- sketches that are all **Fully Constrained**
- a `Dims` spreadsheet that drives every dimension
- a deviation report comparing the rebuild to the original STEP

v1 scope is 2.5D prismatic parts aligned to X/Y/Z. Freeform surfaces are kept as reference geometry and flagged.

## Requirements

FreeCAD **1.1.3**, run headless with `freecadcmd`. From conda-forge:

```
conda create -n fc -c conda-forge freecad=1.1.3
```

## Proof of concept: `proof_of_concept/kindlestand/`

A hand-written rebuild of one Plasticity part (a Kindle stand). It isn't produced by a recognizer, but it is the template for the tool's output stage.

| File | What it does |
| --- | --- |
| `import_reference.py` | Reads `KindleStand.stp`, fuses its solids, writes `ref.brep` |
| `build_kindlestand.py` | Builds the parametric model (8 features, 25 `Dims` aliases), checks every sketch is fully constrained, saves `KindleStand.FCStd` and `new.brep` |
| `devcheck.py` | Point-sampled surface distance between `ref.brep` and `new.brep`, both directions |
| `compare.py` | Volume comparison with booleans (unreliable on coincident faces; kept for reference) |
| `KindleStand.stp` | The original Plasticity export, used as the test input |
| `KindleStand.FCStd` | The finished model |

Run from `proof_of_concept/kindlestand/` (or set `WORKDIR` to a folder containing `KindleStand.stp`):

```
freecadcmd import_reference.py
freecadcmd build_kindlestand.py
freecadcmd devcheck.py
```

Result: every exterior and flat face matches within 0.0000 mm. Differences are limited to the cable path, up to 0.47 mm on the channel roof.

## Gotchas found so far

- FreeCAD 1.1: `Pocket.Midplane` is deprecated. Use `SideType` (`One side` / `Two sides` / `Symmetric`) with `Type` and `Type2`.
- Reference a sketch construction line as a revolution axis with `(sketch, ["Axis0"])`.
- Cutters that are exactly tangent or coincident can fail silently in OpenCascade: the feature reports valid but removes nothing. Check that each feature's volume changed. Overlap tangent cutters slightly (the bend uses 0.05 mm per side and a 3° lead-in).
- Boolean comparison of the original against the rebuild breaks on coincident faces, so verify with sampled surface distance instead.
