"""Dims registry: readable unique aliases, optional snapping, spreadsheet writing."""
import math
import re

_CELL_RE = re.compile(r"^[A-Za-z]{1,3}[0-9]+$")
_RESERVED = {"pi", "e", "mm", "cm", "m", "km", "in", "ft", "deg", "rad", "um", "nm", "mil", "yd", "mi",
             "g", "kg", "s", "min", "h", "N", "Pa", "J", "W", "V", "A", "K", "cd", "mol", "Dims"}

AXIS_EXTENT = {"X": "Width", "Y": "Length", "Z": "Height"}


def snap_value(v, snap, max_change=None):
    """Snap v to the coarsest 'round' grid among 1, 0.5, 0.25, 0.1, 0.05, 0.01... (down to `snap`)
    if the change is at most max_change (default snap/2). Returns (new_value, snapped?)."""
    if not snap or snap <= 0:
        return v, False
    lim = snap / 2 if max_change is None else max_change
    grids = [1.0, 0.5, 0.25, 0.1, 0.05, 0.025, 0.01, 0.005, 0.001]
    grids = [g for g in grids if g >= snap - 1e-12] or [snap]
    for g in grids:
        r = round(v / g) * g
        if abs(r - v) <= lim + 1e-12:
            r = float(f"{r:.10g}")
            return r, abs(r - v) > 1e-12
    return v, False


class Dim:
    __slots__ = ("alias", "value", "unit", "desc", "formula", "orig")

    def __init__(self, alias, value, unit, desc, formula=None, orig=None):
        self.alias, self.value, self.unit, self.desc, self.formula, self.orig = alias, value, unit, desc, formula, orig


class Dims:
    def __init__(self, snap=None, max_change=None):
        self.snap = snap
        self.max_change = max_change
        self.items = []
        self.by_alias = {}
        self.snapped = {}

    def _unique(self, base):
        base = re.sub(r"[^A-Za-z0-9_]", "", base) or "Dim"
        if not base[0].isalpha():
            base = "D" + base
        if _CELL_RE.match(base) or base in _RESERVED:
            base = base + "_"
        name = base
        k = 2
        while name in self.by_alias or _CELL_RE.match(name) or name in _RESERVED:
            name = f"{base}_{k}"
            k += 1
        return name

    def add(self, base, value, desc="", unit="mm", formula=None):
        """Register a dimension; returns the alias. `formula` (aliases, no 'Dims.' prefix) drives it."""
        alias = self._unique(base)
        value = float(round(value, 9)) + 0.0
        orig = value
        if formula is None and unit == "mm":
            value, did = snap_value(value, self.snap, self.max_change)
            if did:
                self.snapped[alias] = {"from": orig, "to": value}
        d = Dim(alias, value, unit, desc, formula, orig)
        self.items.append(d)
        self.by_alias[alias] = d
        return alias

    def value(self, alias):
        return self.by_alias[alias].value

    def as_dict(self):
        return {d.alias: d.value for d in self.items}

    def write_sheet(self, ss, start=0):
        """Write rows for items[start:] (header written when start == 0). Returns rows written."""
        if start == 0:
            ss.set("A1", "Parameter")
            ss.set("B1", "Value")
            ss.set("C1", "Description")
        for i, d in enumerate(self.items[start:], start=2 + start):
            ss.set(f"A{i}", d.alias)
            if d.formula:
                ss.set(f"B{i}", f"={d.formula}")
            else:
                ss.set(f"B{i}", f"={fmt_num(d.value)}{d.unit}")
            ss.set(f"C{i}", d.desc)
            ss.setAlias(f"B{i}", d.alias)
        return len(self.items)


def fmt_num(v):
    if v == 0:
        return "0"
    s = repr(float(v))
    if "e" in s or "E" in s:
        s = f"{v:.15f}".rstrip("0").rstrip(".")
    if s.endswith(".0"):
        s = s[:-2]
    return s


def deg(v):
    return v * 180.0 / math.pi
