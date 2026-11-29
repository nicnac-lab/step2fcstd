"""Parametric robustness sweep: edit every Dims alias by the given factors, recompute, and check
that the Body stays one valid solid and every sketch solves.

    /opt/fc/bin/python tests/unit/param_sweep.py FILE.FCStd [FILE2 ...] [--factors 0.9,1.1]
"""
import argparse
import sys

sys.path.append("/opt/fc/lib")
import FreeCAD as App  # noqa: E402


def sweep(path, factors=(0.9, 1.1)):
    fails = []
    doc = App.openDocument(path)
    ss = doc.getObject("Dims")
    aliases = []
    r = 2
    while True:
        a = ss.getContents(f"A{r}")
        if not a:
            break
        aliases.append((a, f"B{r}", ss.getContents(f"B{r}")))
        r += 1
    for alias, cell, content in aliases:
        if not content.startswith("=") or any(ch.isalpha() and ch not in "e" for ch in content[1:].replace("mm", "").replace("deg", "")):
            continue    # formula cells follow their inputs
        for fac in factors:
            ss.set(cell, f"=({content[1:]})*{fac}")
            doc.recompute()
            body = doc.getObject("Body")
            why = None
            try:
                shp = body.Shape
                if shp.isNull() or not shp.isValid():
                    why = "invalid body"
                elif len(shp.Solids) != 1:
                    why = f"{len(shp.Solids)} solids"
                elif len(shp.Shells) != 1:
                    why = f"{len(shp.Shells)} shells (sealed void)"
            except Exception as e:
                why = f"error {e}"
            for o in doc.Objects:
                if o.TypeId == "Sketcher::SketchObject" and o.solve() != 0:
                    why = (why or "") + f" {o.Name} solve!=0"
                if hasattr(o, "State") and ("Invalid" in o.State or "Error" in o.State):
                    why = (why or "") + f" {o.Name} {o.State}"
            if why:
                fails.append((alias, fac, why.strip()))
            ss.set(cell, content)
            doc.recompute()
    App.closeDocument(doc.Name)
    return len(aliases), fails


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("files", nargs="+")
    ap.add_argument("--factors", default="0.9,1.1", help="comma-separated edit factors")
    a = ap.parse_args()
    factors = tuple(float(x) for x in a.factors.split(","))
    tot = bad = 0
    for p in a.files:
        n, f = sweep(p, factors)
        tot += 1
        bad += bool(f)
        print(f"{p.split('/')[-1]}: {n} aliases, {len(f)} failures {f[:4]}")
    print(f"files {tot}, with failures {bad}")
