# step2fcstd

Convert a "dumb" STEP solid (mostly Plasticity exports, in mm) into a parametric FreeCAD 1.1 `.FCStd`:

- one PartDesign `Body` built from pads, pockets, revolutions, grooves, fillets and chamfers
- sketches that are all **Fully Constrained**
- a `Dims` spreadsheet whose aliases drive the sketch dimensions and feature lengths
- a JSON report comparing the rebuild with the original STEP
- anything it can't recognise kept as reference geometry and listed in the report, never silently dropped

It works best on 2.5D prismatic parts aligned to X/Y/Z and on turned parts. See [Limitations](#limitations).

## Requirements

FreeCAD **1.1**. It isn't on PyPI, so it has to come from a FreeCAD install or from conda-forge. Developed on 1.1.3 (Linux) and tested on 1.1.4 (Windows 11).

## Install

### Windows, using an installed FreeCAD

Run these in PowerShell from the repository folder. They create a virtual environment on top of FreeCAD's own Python, so nothing is written into `Program Files`. The install step needs internet access to fetch the build tools.

```powershell
& "C:\Program Files\FreeCAD 1.1\bin\python.exe" -m venv --system-site-packages "$env:USERPROFILE\step2fcstd-venv"
& "$env:USERPROFILE\step2fcstd-venv\Scripts\python.exe" -m pip install .
& "$env:USERPROFILE\step2fcstd-venv\Scripts\step2fcstd.exe" --version
```

### Without installing anything

```powershell
$env:PYTHONPATH = "$PWD\src"
& "C:\Program Files\FreeCAD 1.1\bin\python.exe" -m step2fcstd part.stp -o part.FCStd
```

### Windows with Miniforge

`scripts\install_windows.ps1` creates a conda environment with FreeCAD 1.1.3 and installs the tool into it (this script hasn't been tested on Windows):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install_windows.ps1
```

### Linux (and macOS, untested)

```bash
conda create -n fc -c conda-forge freecad=1.1.3 pip
conda activate fc
pip install .
```

The tool looks for FreeCAD in the current environment and in the usual install locations. If it can't find it, set `FREECAD_LIB` to the folder that contains `FreeCAD.pyd` (Windows) or `FreeCAD.so`.

## Usage

```
step2fcstd INPUT.stp -o OUTPUT.FCStd [options]
```

| Option | Meaning |
|---|---|
| `--report PATH` | Report location (default: `OUTPUT.report.json`) |
| `--dims-csv PATH` | Also write the `Dims` table as CSV |
| `--tolerance MM` | Fitting and verification tolerance (default 0.01) |
| `--snap S` | Round dimensions that are very close to round values; changes are listed in the report |
| `--axis X\|Y\|Z` | Force the main extrusion axis |
| `--no-blends` | Don't recognise 3D fillets and chamfers |
| `--no-approx` | Flag freeform regions instead of approximating them |
| `--max-approx-dev MM` | Largest deviation accepted for a freeform approximation (default 0.5) |
| `--plan-budget S` | Time allowed for trying extra axes (default 25) |
| `--time-limit S` | Overall recognition limit; whatever is left is flagged (default 150) |
| `--no-guard` | Don't run the conversion in a child process |
| `-q` / `-v` | Less / more output |

Simple parts take a few seconds. The KindleStand example takes about a minute.

### Exit codes

| Code | Status | Meaning |
|---|---|---|
| 0 | `ok` | Converted and verified within tolerance |
| 2 | `partial` | A model was written, but something is flagged or deviates beyond tolerance. Read the report. |
| 1 | `failed` | No usable output |

## Output

The `.FCStd` contains:

- `Body`: the parametric model.
- `Dims`: the spreadsheet. Edit a value and recompute. Cells holding formulas follow their inputs.
- `OriginalSTEP`: the input shape, hidden, for comparison.
- `Unrecognised…` and `ExtraSolid…`: reference objects for whatever isn't in the Body, when there is any.

### Report

| Field | Content |
|---|---|
| `status`, `warnings` | Outcome and anything worth knowing about it |
| `volume_ref`, `volume_out`, `volume_rel_error` | Input and output volumes |
| `max_deviation_mm`, `verification` | Point-sampled surface distance in both directions, and the worst spots |
| `body_valid`, `all_sketches_fully_constrained` | Model health |
| `features`, `sketches`, `blends` | What was built |
| `dims`, `dims_table`, `snapped` | The driving dimensions |
| `flagged` | Regions that weren't recognised or don't match: `kind`, `bbox`, `area`, `note` |
| `timings_s` | Time per stage |

Flag kinds: `freeform`, `unsupported`, `boolean_failure` (a feature couldn't be built) and `deviation` (surfaces differ and no other record explains it).

Deviation is measured by sampling points, so a very small defect between samples can be missed.

## Limitations

- **Geometry:** features that aren't aligned to a main axis are only handled in simple cases (such as a whole part rotated about one axis). Freeform surfaces are flagged, except for simple bends approximated by a swept circle. Chamfers with unequal distances aren't recognised.
- **One body:** if the input has several separate solids, only the largest is built.
- **Design intent:** the feature tree reproduces the shape, not necessarily the way a designer would have modelled it.
- **Editing dimensions:** every corpus part except the KindleStand survives a ±10 % edit of each driving dimension. On the KindleStand 70 of 74 edits work; the rest seal a pocket into an internal void or leave the cable-channel sketch unsolvable. Larger edits can break other models, so check the model after editing.
- **Overrun alias:** a real wall exactly 1 mm thick (the default `Overcut`) can be tied to the `Overcut` alias, so changing `Overcut` moves that wall.
- **Fillets:** a hole drilled through a 3D floor fillet can stop the fillet being rebuilt (flagged). A fillet that runs into a chamfer can be rebuilt in the wrong order (flagged as a deviation).
- **Helper features:** nested pockets can produce extra pockets that cut nothing and only position other features.

The full list of open review findings is in [docs/review-2.md](docs/review-2.md).

## Testing

Run from the repository folder with a Python that has FreeCAD and `pytest`:

```
python -m pytest tests/unit -q
python tests/harness/run_corpus.py --jobs 4
```

On Windows, the unit tests run with the virtual environment above (`pip install pytest` into it). Run the corpus harness with FreeCAD's own `python.exe`.

The harness converts 70 test parts and grades each output independently of the tool's own report. Latest results: [tests/harness/results/SUMMARY.md](tests/harness/results/SUMMARY.md). Details: [tests/harness/README.md](tests/harness/README.md).

## Proof of concept: `proof_of_concept/kindlestand/`

The hand-written rebuild of one Plasticity part (a Kindle stand) that came before the converter. **It doesn't convert anything:** the build script has the dimensions typed in and never reads the STEP file. It is kept as a reference.

| File | What it does |
| --- | --- |
| `import_reference.py` | Reads `KindleStand.stp`, fuses its solids, writes `ref.brep` |
| `build_kindlestand.py` | Builds the parametric model, checks every sketch is fully constrained, saves `KindleStand.FCStd` and `new.brep` |
| `devcheck.py` | Point-sampled surface distance between `ref.brep` and `new.brep`, both directions |
| `compare.py` | Volume comparison with booleans. Gives wrong results on coincident faces; kept for reference |
| `KindleStand.stp` | The original Plasticity export, used as the test input |
| `KindleStand.FCStd` | The finished model |

Run from that folder (or set `WORKDIR` to a folder containing `KindleStand.stp`) with `freecadcmd`: `import_reference.py`, then `build_kindlestand.py`, then `devcheck.py`. Differences are limited to the cable path, up to 0.47 mm.

## FreeCAD gotchas

- FreeCAD 1.1: `Pocket.Midplane` is deprecated. Use `SideType` (`One side` / `Two sides` / `Symmetric`) with `Type` and `Type2`.
- Reference a sketch construction line as a revolution axis with `(sketch, ["Axis0"])`.
- Cutters that are exactly tangent or coincident can fail silently in OpenCascade: the feature reports valid but removes nothing. Check that each feature's volume changed.
- Boolean comparison of the original against the rebuild breaks on coincident faces, so verify with sampled surface distance instead.
