"""Convert every STEP/*.stp into FCSTD/ with the converter in src/.

Run it with a FreeCAD-capable Python from anywhere:
    python STEP/run_conversions.py [--jobs 2] [--only 03_cylinder,04_tube]
"""
import argparse, subprocess, glob, os, json, time, sys
from concurrent.futures import ThreadPoolExecutor

R = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
ap = argparse.ArgumentParser()
ap.add_argument('--jobs', type=int, default=2)
ap.add_argument('--only', default='')
ap.add_argument('--timeout', type=int, default=240)
args = ap.parse_args()
os.makedirs(os.path.join(R, 'FCSTD'), exist_ok=True)
env = dict(os.environ, PYTHONPATH=os.path.join(R, 'src') + os.pathsep + os.environ.get('PYTHONPATH', ''))


def run(stp):
    n = os.path.basename(stp)[:-4]
    out = os.path.join(R, 'FCSTD', n + '.FCStd')
    rep = os.path.join(R, 'FCSTD', n + '.report.json')
    cmd = [sys.executable, '-m', 'step2fcstd', stp, '-o', out, '--report', rep]
    t = time.time(); rec = dict(name=n, band=None)
    try:
        p = subprocess.run(cmd, cwd=R, env=env, capture_output=True, text=True, timeout=args.timeout)
        rec.update(exit=p.returncode, timeout=False, crash=(p.stderr or '')[-600:] if p.returncode not in (0, 2) or 'Traceback' in (p.stderr or '') else '')
    except subprocess.TimeoutExpired:
        rec.update(exit=None, timeout=True, crash='')
    rec['wall_s'] = round(time.time() - t, 1)
    try:
        rec['report_status'] = json.load(open(rep)).get('status')
    except Exception:
        rec['report_status'] = None
    try:
        rec['band'] = json.load(open(os.path.join(R, 'STEP', 'truth', n + '.json')))['band']
    except Exception:
        pass
    print(n, rec['exit'], rec['report_status'], rec['wall_s'], flush=True)
    return rec


only = {s for s in args.only.split(',') if s}
files = sorted(f for f in glob.glob(os.path.join(R, 'STEP', '*.stp'))
               if not only or os.path.basename(f)[:-4] in only)
with ThreadPoolExecutor(args.jobs) as ex:
    recs = list(ex.map(run, files))
if not only:
    json.dump(recs, open(os.path.join(R, 'FCSTD', 'run_log.json'), 'w'), indent=1)
