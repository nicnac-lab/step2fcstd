"""FreeCAD bootstrap. Import this before any FreeCAD module."""
import os
import sys

_FC_LIB = os.environ.get("STEP2FCSTD_FC_LIB", "/opt/fc/lib")
if _FC_LIB not in sys.path and os.path.isdir(_FC_LIB):
    sys.path.append(_FC_LIB)

import FreeCAD as App  # noqa: E402
import Part  # noqa: E402

V = App.Vector


def version_string():
    v = App.Version()
    return ".".join(v[:3])


def quiet_console():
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
