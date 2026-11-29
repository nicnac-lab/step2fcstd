"""FreeCAD bootstrap: locate and import FreeCAD (1.1.x) from any reasonable install.

Import this module before any FreeCAD module. The search order is:

1. an already importable ``FreeCAD`` (running inside FreeCAD's own Python, or on ``sys.path``);
2. the ``FREECAD_LIB`` (or legacy ``STEP2FCSTD_FC_LIB``) environment variable;
3. the active / current conda env: ``<prefix>/lib`` (Linux, macOS) and
   ``<prefix>/Library/bin`` (Windows conda-forge layout);
4. common system locations (``/opt/fc/lib``, ``/usr/lib/freecad/lib``, the macOS app bundle,
   ``C:\\Program Files\\FreeCAD 1.1\\bin``).

If none works, :class:`FreeCADNotFound` explains how to point the tool at FreeCAD.
"""
from __future__ import annotations

import glob
import os
import sys
from typing import List


class FreeCADNotFound(ImportError):
    pass


def _candidates() -> List[str]:
    out: List[str] = []
    for var in ("FREECAD_LIB", "STEP2FCSTD_FC_LIB"):
        v = os.environ.get(var)
        if v:
            out.append(v)
    prefixes = [os.environ.get("CONDA_PREFIX"), sys.prefix, os.path.dirname(os.path.dirname(sys.executable))]
    for p in prefixes:
        if p:
            out += [os.path.join(p, "lib"), os.path.join(p, "Library", "bin"), os.path.join(p, "Library", "lib")]
    out += ["/opt/fc/lib", "/usr/lib/freecad/lib", "/usr/lib/freecad-python3/lib", "/usr/local/lib/freecad/lib",
            "/Applications/FreeCAD.app/Contents/Resources/lib"]
    out += sorted(glob.glob(r"C:\Program Files\FreeCAD 1.*\bin"), reverse=True)
    seen, res = set(), []
    for c in out:
        if c and c not in seen and os.path.isdir(c):
            seen.add(c)
            res.append(c)
    return res


def _import_freecad():
    try:
        import FreeCAD  # noqa: F401
        return
    except ImportError:
        pass
    tried = []
    for c in _candidates():
        if not any(os.path.exists(os.path.join(c, n)) for n in ("FreeCAD.so", "FreeCAD.pyd", "FreeCAD.dylib")):
            continue
        tried.append(c)
        if c not in sys.path:
            sys.path.append(c)
        if os.name == "nt" and hasattr(os, "add_dll_directory"):
            try:
                os.add_dll_directory(c)
            except OSError:
                pass
        try:
            import FreeCAD  # noqa: F401
            return
        except ImportError:
            sys.path.remove(c)
    raise FreeCADNotFound(
        "step2fcstd needs FreeCAD 1.1 (Python modules FreeCAD and Part), but they could not be imported.\n"
        f"  Python: {sys.executable}\n"
        f"  Tried: {', '.join(tried) if tried else 'no directory containing FreeCAD.so/.pyd was found'}\n"
        "Fix one of:\n"
        "  * run with the Python of a conda env that has FreeCAD:  conda create -n fc -c conda-forge freecad=1.1.3\n"
        "  * set FREECAD_LIB to the directory that contains FreeCAD.so (Linux/macOS: <env>/lib) or\n"
        "    FreeCAD.pyd (Windows: <env>\\Library\\bin)\n"
        "  * or add that directory to PYTHONPATH.")


_import_freecad()

import FreeCAD as App  # noqa: E402
import Part  # noqa: E402

V = App.Vector


def version_string() -> str:
    v = App.Version()
    return ".".join(v[:3])


def quiet_console() -> None:
    """Silence FreeCAD console log/warning chatter (errors still go to stderr)."""
    try:
        p = App.ParamGet("User parameter:BaseApp/Preferences/OutputWindow")
        p.SetBool("checkLogging", False)
        p.SetBool("checkWarning", False)
    except Exception:
        pass
    try:
        App.Console.SetStatus("Console", "Log", False)
        App.Console.SetStatus("Console", "Msg", False)
        App.Console.SetStatus("Console", "Wrn", False)
    except Exception:
        pass
