"""STEP import: read, fuse touching solids, refine, validate."""
from __future__ import annotations

from typing import Callable, List, Optional, Tuple  # noqa: F401
import os

from .fc import Part


class LoadError(Exception):
    pass


def load_step(path: str, warnings: List[str]) -> "Part.Shape":
    """Read a STEP file and return one solid (or a compound of disjoint solids)."""
    if not os.path.isfile(path):
        raise LoadError(f"input not found: {path}")
    s = Part.Shape()
    try:
        s.read(path)
    except Exception as e:
        raise LoadError(f"cannot read STEP: {e}")
    return prepare_shape(s, warnings)


def prepare_shape(s, warnings):
    """Fuse solids, removeSplitter, check validity. Returns a single Solid (or compound of solids)."""
    solids = list(s.Solids)
    if not solids:
        shells = list(s.Shells)
        for sh in shells:
            if not sh.isClosed():
                continue    # review M14: an open shell is not a solid
            try:
                so = Part.Solid(sh)
                if so.Volume < 0:
                    so.reverse()
                solids.append(so)
            except Exception:
                pass
        if solids:
            warnings.append("input had no solids; built solids from shells")
    if not solids:
        raise LoadError("input contains no solids")
    n_in = len(solids)
    if n_in > 1:
        try:
            fused = solids[0].fuse(solids[1:])
        except Exception as e:
            raise LoadError(f"fusing {n_in} solids failed: {e}")
        warnings.append(f"fused {n_in} input solids")
    else:
        fused = solids[0]
    try:
        ref = fused.removeSplitter()
    except Exception:
        ref = fused
        warnings.append("removeSplitter failed; using unrefined shape")
    if not ref.isValid():
        try:
            fixed = ref.copy()
            fixed.fix(1e-7, 1e-7, 1e-4)
            if fixed.isValid():
                ref = fixed
                warnings.append("input shape was invalid; repaired with ShapeFix")
            else:
                warnings.append("input shape is not valid (ShapeFix could not repair it)")
        except Exception:
            warnings.append("input shape is not valid")
    sols = ref.Solids
    if not sols:
        raise LoadError("no solid after fusion")
    if len(sols) == 1:
        ref = sols[0]
    else:
        warnings.append(f"input has {len(sols)} disjoint solids after fusion")
        ref = Part.makeCompound(sols)
    if ref.Volume <= 0:
        raise LoadError("solid has non-positive volume")
    return ref
