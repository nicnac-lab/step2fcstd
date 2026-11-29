import subprocess, glob, os, json, time, sys
from concurrent.futures import ThreadPoolExecutor
R = '/home/claude/step2fcstd'
os.makedirs(R + '/FCSTD', exist_ok=True)
def run(stp):
    n = os.path.basename(stp)[:-4]
    out, rep = f'{R}/FCSTD/{n}.FCStd', f'{R}/FCSTD/{n}.report.json'
    cmd = ['/opt/fc/bin/python', '-m', 'step2fcstd', stp, '-o', out, '--report', rep]
    t = time.time(); rec = dict(name=n, band=None)
    try:
        p = subprocess.run(cmd, cwd=R, env=dict(os.environ, PYTHONPATH=R + '/src'), capture_output=True, text=True, timeout=240)
        rec.update(exit=p.returncode, timeout=False, crash=(p.stderr or '')[-600:] if p.returncode not in (0, 2) or 'Traceback' in (p.stderr or '') else '')
    except subprocess.TimeoutExpired:
        rec.update(exit=None, timeout=True, crash='')
    rec['wall_s'] = round(time.time() - t, 1)
    try:
        rec['report_status'] = json.load(open(rep)).get('status')
    except Exception:
        rec['report_status'] = None
    try:
        rec['band'] = json.load(open(f'{R}/STEP/truth/{n}.json'))['band']
    except Exception: pass
    print(n, rec['exit'], rec['report_status'], rec['wall_s'], flush=True)
    return rec
files = sorted(glob.glob(R + '/STEP/*.stp'))
with ThreadPoolExecutor(2) as ex:
    recs = list(ex.map(run, files))
json.dump(recs, open(R + '/FCSTD/run_log.json', 'w'), indent=1)
