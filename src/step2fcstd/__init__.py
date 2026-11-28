"""step2fcstd: convert dumb STEP solids into fully constrained FreeCAD 1.1 PartDesign models.

Public entry points: :func:`step2fcstd.convert.convert_file` (path in, path out, report dict)
and :func:`step2fcstd.convert.convert_shape` (a prepared ``Part.Shape``). FreeCAD is located
lazily by :mod:`step2fcstd.fc`, so ``step2fcstd --help`` / ``--version`` work without it.
"""
__version__ = "1.0.0"
