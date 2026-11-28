"""Named tolerances and defaults, in one place (review L4).

Lengths are in mm, angles in radians unless noted. Values that scale with the part or with the
user tolerance are derived where they are used (see the docstrings of the users).
"""

#: default verification / fitting tolerance (mm), ``--tolerance``
DEFAULT_TOL = 0.01
#: default cutter overrun past outer faces (mm), the ``Overcut`` alias
DEFAULT_OVERCUT = 1.0
#: |cos| tolerance for parallel / perpendicular tests of axis-aligned geometry
ANG_TOL = 1e-6
#: stricter angular tolerance used to classify faces against world axes
FACE_ANG_TOL = 1e-7
#: band events closer than this along an axis are merged (mm)
EVENT_TOL = 1e-6
#: exact-geometry merge tolerance for profile segments (mm)
MERGE_TOL = 1e-5
#: profile segments shorter than this are collapsed (mm)
MIN_SEG = 1e-4
#: offset used by boolean proxies so that faces never coincide (mm)
PROXY = 1e-4
#: share of the user tolerance by which containment slabs are shrunk (intrusions below it pass)
SHRINK_FRACTION = 0.4
#: greedy cover: candidates within this fraction of the best gain count as ties
GAIN_TIE = 0.98
#: max deviation accepted for a freeform approximation (mm), ``--max-approx-dev``
MAX_APPROX_DEV = 0.5
#: bend tube under-size per side relative to the hole it leaves (mm)
TUBE_UNDERSIZE = 0.05
#: bend groove lead-in into the feature it joins (degrees)
BEND_LEAD_IN_DEG = 3.0
#: default seconds for trying extra axes / overall recognition limit
PLAN_BUDGET_S = 25.0
TIME_LIMIT_S = 150.0
#: verification sample budget per direction
VERIFY_BUDGET = 2000
