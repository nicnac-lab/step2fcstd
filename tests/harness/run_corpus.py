#!/opt/fc/bin/python
"""Run step2fcstd over the corpus and verify every output independently.

  /opt/fc/bin/python tests/harness/run_corpus.py [--tier T1,T2] [--only name1,name2]
        [--jobs 2] [--timeout 180] [--tol 0.01] [--snap 0.01] [--out DIR] [--verify-only DIR]

For each tests/corpus/step/<name>.stp:
  1. run   /opt/fc/bin/python -m step2fcstd IN.stp -o OUT.FCStd --report OUT.report.json
           (PYTHONPATH=<repo>/src, per-file timeout)
  2. run   verify_part.py in a fresh process (its own timeout)
  3. grade pass / partial / fail and check the report is consistent and does not overclaim
Writes <out>/results.json and <out>/SUMMARY.md (default tests/harness/results/).
--verify-only DIR skips conversion and verifies existing DIR/<name>.FCStd (+ .report.json).
"""
import argparse
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
CORPUS = os.path.join(REPO, 'tests', 'corpus')
PY = sys.executable  # the FreeCAD-capable interpreter running this script
TIERS = ['T1', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7']
STRICT_TIERS = {'T1', 'T2', 'T3', 'T4'}   # must pass; partial counts against the gate
REPORT_KEYS = ['status', 'volume_ref', 'volume_out', 'max_deviation_mm',
               'all_sketches_fully_constrained', 'sketches', 'features', 'dims', 'flagged']
EXIT_FOR_STATUS = {'ok': 0, 'partial': 2, 'failed': 1}


def dump_results(data, path):
    """Write results.json with repo paths made relative: the file is committed, so it must not
    carry the local checkout location (user names and folder layout)."""
    text = json.dumps(data, indent=1, default=str)
    for root in (REPO, REPO.replace(os.sep, '/')):
        text = text.replace(json.dumps(root)[1:-1], '.')
    with open(path, 'w') as fh:
        fh.write(text)


def src_fingerprint(src):
    """Commit, dirty flag and content hash of the converter source used for a run."""
    import hashlib
    h = hashlib.sha1()
    for root, _, files in sorted(os.walk(src)):
        for fn in sorted(files):
            if fn.endswith('.py'):
                fp = os.path.join(root, fn)
                h.update(fp[len(src):].encode())
                h.update(open(fp, 'rb').read())
    fpr = {'src_sha1': h.hexdigest()[:12]}
    try:
        fpr['commit'] = subprocess.run(['git', 'rev-parse', '--short', 'HEAD'], cwd=REPO, capture_output=True,
                                       text=True).stdout.strip()
        fpr['dirty'] = bool(subprocess.run(['git', 'status', '--porcelain', '--', src], cwd=REPO,
                                           capture_output=True, text=True).stdout.strip())
    except Exception:
        pass
    return fpr


def load_corpus(tiers, only):
    parts = []
    for fn in sorted(os.listdir(os.path.join(CORPUS, 'expected'))):
        if not fn.endswith('.json'):
            continue
        e = json.load(open(os.path.join(CORPUS, 'expected', fn)))
        if tiers and e['tier'] not in tiers:
            continue
        if only and e['name'] not in only:
            continue
        e['_step'] = os.path.join(CORPUS, e['step'])
        e['_expected'] = os.path.join(CORPUS, 'expected', fn)
        parts.append(e)
    parts.sort(key=lambda e: (e['tier'], e['name']))
    return parts


def convert(e, outdir, timeout, tol, snap, src):
    name = e['name']
    fc = os.path.join(outdir, name + '.FCStd')
    rep = os.path.join(outdir, name + '.report.json')
    log = os.path.join(outdir, name + '.convert.log')
    for p in (fc, rep):
        if os.path.exists(p):
            os.remove(p)
    env = dict(os.environ)
    env['PYTHONPATH'] = src + (os.pathsep + env['PYTHONPATH'] if env.get('PYTHONPATH') else '')
    cmd = [PY, '-m', 'step2fcstd', e['_step'], '-o', fc, '--report', rep,
           '--tolerance', str(tol), '--snap', str(snap)]
    t0 = time.time()
    res = {'cmd': ' '.join(cmd), 'fcstd': fc, 'report_path': rep, 'log': log}
    try:
        with open(log, 'w') as lf:
            p = subprocess.run(cmd, stdout=lf, stderr=subprocess.STDOUT, timeout=timeout, env=env, cwd=outdir)
        res['exit'] = p.returncode
        res['timeout'] = False
    except subprocess.TimeoutExpired:
        res['exit'] = None
        res['timeout'] = True
    res['seconds'] = round(time.time() - t0, 2)
    try:
        with open(log, errors='replace') as lf:
            tail = lf.read()[-1500:]
        res['log_tail'] = tail
    except Exception:
        res['log_tail'] = ''
    return res


def run_verify(e, fc, outdir, tol, snap, timeout):
    vj = os.path.join(outdir, e['name'] + '.verify.json')
    if os.path.exists(vj):
        os.remove(vj)
    cmd = [PY, os.path.join(HERE, 'verify_part.py'), '--step', e['_step'], '--fcstd', fc,
           '--expected', e['_expected'], '--tol', str(tol), '--snap', str(snap), '--json', vj]
    t0 = time.time()
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        rc, err = p.returncode, p.stderr[-1500:]
    except subprocess.TimeoutExpired:
        return {'verifier_error': 'verifier timeout after %ds' % timeout}, round(time.time() - t0, 2)
    dt = round(time.time() - t0, 2)
    if not os.path.exists(vj):
        return {'verifier_error': 'verifier exit %s: %s' % (rc, err)}, dt
    return json.load(open(vj)), dt


def grade(e, conv, rep, ver, tol):
    """Return (grade, reasons, consistency_notes)."""
    fails, partials, notes = [], [], []
    exitc = conv.get('exit')
    no_report_mode = conv.get('verify_only') and rep is None   # verifying a hand-built model
    if no_report_mode:
        exitc = None
    if conv.get('timeout'):
        return 'fail', ['converter timeout'], notes
    if exitc not in (0, 1, 2) and not no_report_mode:
        fails.append('crash: exit code %s' % exitc)
    status = rep.get('status') if rep else None
    if exitc in (0, 2) and rep is None:
        fails.append('report missing or unparsable')
    if rep is not None:
        miss = [k for k in REPORT_KEYS if k not in rep]
        if miss:
            notes.append('report lacks keys: %s' % ','.join(miss))
        if status not in EXIT_FOR_STATUS:
            fails.append('report status %r invalid' % status)
        elif exitc in (0, 1, 2) and EXIT_FOR_STATUS[status] != exitc:
            fails.append('exit code %s inconsistent with status %s' % (exitc, status))
    if exitc == 1 or status == 'failed':
        if rep is None:
            tb = [l for l in conv.get('log_tail', '').strip().splitlines() if l.strip()]
            fails.append('crash: exit 1 with no report%s' % ((' (' + tb[-1][:160] + ')') if tb else ''))
        else:
            fails.append('tool reported failure%s' % (': ' + '; '.join(map(str, rep.get('warnings', [])))[:200]
                                                      if rep.get('warnings') else ''))
        return 'fail', fails, notes
    if fails and exitc not in (0, 2):
        return 'fail', fails, notes
    if no_report_mode:
        notes.append('verify-only without report: exit/status/overclaim checks skipped')

    C = (ver or {}).get('checks', {})
    if ver is None or 'verifier_error' in ver or 'verifier_exception' in ver:
        fails.append('verifier error: %s' % ((ver or {}).get('verifier_error') or
                                              (ver or {}).get('verifier_exception', '')[-300:]))
        return 'fail', fails, notes
    if not C.get('open', {}).get('ok'):
        fails.append('output: %s' % C.get('open', {}).get('why', 'did not open'))
        return 'fail', fails, notes
    b = C.get('body', {})
    if not b.get('ok'):
        fails.append('body not one valid solid (valid=%s, solids=%s%s%s)' % (
            b.get('valid'), b.get('n_solids'),
            ', recompute errors: ' + ';'.join(b.get('recompute_errors', [])) if b.get('recompute_errors') else '',
            ', ' + b['why'] if b.get('why') else ''))
    dev = C.get('deviation', {})
    vol = C.get('volume', {})
    devmax = dev.get('max')
    geom_ok = bool(dev.get('ok')) and bool(vol.get('ok'))
    if devmax is not None and not dev.get('ok'):
        where = dev.get('ref_to_out', {}) if dev['ref_to_out']['max'] >= dev['out_to_ref']['max'] else dev.get('out_to_ref', {})
        msg = 'deviation %.4g mm > %.3g (worst %s at %s)' % (devmax, tol, where.get('worst_face_type'), where.get('worst_point'))
        partials.append(msg)
    if vol and not vol.get('ok'):
        partials.append('volume rel error %.3g > %.3g' % (vol.get('rel_error', -1), vol.get('tol', -1)))
    sk = C.get('sketches', {})
    if not sk.get('ok'):
        bad = sk.get('bad', [])
        partials.append('sketches not fully constrained: %s' % (
            sk.get('why') or ', '.join('%s(dof=%s,red=%d,conf=%d)' % (s['name'], s.get('dof'), len(s.get('redundant', [])),
                                                                     len(s.get('conflicting', []))) for s in bad[:5])))
    d = C.get('dims', {})
    if not d.get('ok'):
        partials.append('dims: %s' % (d.get('why') or 'missing key dims %s' % d.get('missing')))
    pm = C.get('param', {})
    if not pm.get('ok'):
        partials.append('param edit (%s x1.1): %s' % (pm.get('alias'), pm.get('why', 'failed')))
    sw = C.get('param_sweep')
    if sw is not None and not sw.get('ok'):
        fl = ', '.join('%s%+d%%' % (f['alias'], round((f['factor'] - 1) * 100)) for f in sw.get('failing', [])[:6])
        msg = 'param robustness %d/%d edits%s%s' % (sw.get('n_robust', 0), sw.get('n_edits', 0),
                                                   (' (' + fl + ')') if fl else '',
                                                   (' ' + sw['why']) if sw.get('why') else (' truncated' if sw.get('truncated') else ''))
        if e['tier'] in STRICT_TIERS:
            partials.append(msg)
        else:
            notes.append(msg)
    if not C.get('dims_drive_sketches', {}).get('ok', True):
        x = C['dims_drive_sketches']
        notes.append('only %d/%d sketch dimensions driven by expressions' % (x['n_expr'], x['n_dimensions']))

    # ---- consistency / overclaim
    if rep is not None:
        rdev = rep.get('max_deviation_mm')
        if devmax is not None and isinstance(rdev, (int, float)):
            if devmax > tol and devmax > rdev + max(0.005, 0.25 * rdev):
                fails.append('report overclaims deviation: reports %.4g, measured %.4g' % (rdev, devmax))
        if rep.get('all_sketches_fully_constrained') and not sk.get('ok'):
            fails.append('report claims all sketches fully constrained; harness disagrees')
        if status == 'ok':
            if not geom_ok:
                fails.append('silent wrong geometry: status ok but %s' % '; '.join(p for p in partials if p.startswith(('deviation', 'volume'))))
            if rep.get('flagged'):
                fails.append('status ok but report has flagged regions')
            if not sk.get('ok'):
                fails.append('status ok but sketches not fully constrained')
        if e.get('expect_flagged') and status == 'ok' and not geom_ok:
            fails.append('freeform region not flagged')
        rv = rep.get('volume_out')
        if isinstance(rv, (int, float)) and vol.get('out'):
            if abs(rv - vol['out']) > 1e-4 * max(1.0, vol['out']):
                notes.append('report volume_out %.4f differs from measured %.4f' % (rv, vol['out']))
    if fails:
        return 'fail', fails + partials, notes
    if no_report_mode:
        return ('partial' if partials else 'pass'), partials, notes
    if partials or status != 'ok' or exitc != 0:
        if not partials:
            partials.append('tool status %s (exit %s)%s' % (status, exitc,
                            ', flagged: ' + ','.join(str(f.get('kind')) for f in rep.get('flagged', [])) if rep and rep.get('flagged') else ''))
        return 'partial', partials, notes
    return 'pass', [], notes


def process(e, a, outdir):
    t0 = time.time()
    if a.verify_only:
        fc = os.path.join(a.verify_only, e['name'] + '.FCStd')
        repp = os.path.join(a.verify_only, e['name'] + '.report.json')
        conv = {'exit': None, 'timeout': False, 'seconds': 0.0, 'fcstd': fc, 'report_path': repp, 'verify_only': True}
    else:
        conv = convert(e, outdir, a.timeout, a.tol, a.snap, a.src)
    rep = None
    try:
        if os.path.exists(conv['report_path']):
            rep = json.load(open(conv['report_path']))
    except Exception as ex:
        conv['report_error'] = str(ex)
    if a.verify_only and rep is not None:
        conv['exit'] = EXIT_FOR_STATUS.get(rep.get('status'), 0)
    ver, vt = (None, 0.0)
    if os.path.exists(conv['fcstd']):
        ver, vt = run_verify(e, conv['fcstd'], outdir, a.tol, a.snap, a.verify_timeout)
    else:
        ver = {'checks': {'open': {'ok': False, 'why': 'no output file'}}}
    g, reasons, notes = grade(e, conv, rep, ver, a.tol)
    C = (ver or {}).get('checks', {})
    r = {'name': e['name'], 'tier': e['tier'], 'grade': g, 'reasons': reasons, 'notes': notes,
         'exit': conv.get('exit'), 'timeout': conv.get('timeout'),
         'status': rep.get('status') if rep else None,
         'reported_deviation': rep.get('max_deviation_mm') if rep else None,
         'reported_flagged': len(rep.get('flagged', [])) if rep else None,
         'measured_deviation': C.get('deviation', {}).get('max'),
         'volume_rel_error': C.get('volume', {}).get('rel_error'),
         'sketches_ok': C.get('sketches', {}).get('ok'), 'n_sketches': C.get('sketches', {}).get('n'),
         'dims_missing': C.get('dims', {}).get('missing'),
         'param_ok': C.get('param', {}).get('ok'),
         'param_robust_ratio': C.get('param_sweep', {}).get('ratio') if C.get('param_sweep') else None,
         'param_robust': ('%d/%d' % (C['param_sweep'].get('n_robust', 0), C['param_sweep'].get('n_edits', 0))
                          if C.get('param_sweep') else None),
         'param_failing': [('%s%+d%%' % (f['alias'], round((f['factor'] - 1) * 100)), f['why'])
                           for f in C.get('param_sweep', {}).get('failing', [])] if C.get('param_sweep') else [],
         'convert_s': conv.get('seconds'), 'verify_s': vt,
         'tool_total_s': (rep or {}).get('timings_s', {}).get('total') if rep else None,
         'wall_s': round(time.time() - t0, 2), 'convert': conv, 'verify': ver, 'expect_flagged': e.get('expect_flagged')}
    print('[%s] %-26s %-7s %s' % (e['tier'], e['name'], g.upper(), '; '.join(reasons)[:150]), flush=True)
    return r


def fmt(x, nd=4):
    return '-' if x is None else ('%.*g' % (nd, x) if isinstance(x, float) else str(x))


def write_summary(results, outdir, meta):
    lines = ['# step2fcstd corpus results', '',
             'Run: %s  |  parts: %d  |  tolerance %.3g mm  |  wall %.0f s  |  jobs %d' % (
                 meta['started'], len(results), meta['tol'], meta['wall_s'], meta['jobs']), '']
    fps = meta.get('src_fps') or ([meta['src_fp']] if meta.get('src_fp') else [])
    for fp in fps:
        lines += ['Converter: commit `%s`%s, src sha1 `%s`' % (fp.get('commit', '?'), ' + uncommitted changes' if fp.get('dirty') else '',
                                                              fp.get('src_sha1'))]
    if len(fps) > 1 or meta.get('src_changed_during_run'):
        lines += ['**WARNING: the converter source changed between or during batches; results mix versions.**']
    if meta.get('batch_started'):
        lines += ['Batches started: ' + ', '.join(meta['batch_started'])]
    lines += ['']
    if meta.get('verify_only'):
        lines += ['Mode: verify-only (existing outputs in `%s`)' % meta['verify_only'], '']
    if meta.get('merged_from'):
        lines += ['Merged from %d batch runs (wall time is the sum)' % len(meta['merged_from']), '']
    lines += ['## Per tier', '', '| Tier | Parts | Pass | Partial | Fail | Param 100% robust | Mean robust | Gate |',
              '|---|---|---|---|---|---|---|---|']
    gate_all = True
    for t in TIERS:
        rs = [r for r in results if r['tier'] == t]
        if not rs:
            continue
        n = {g: sum(1 for r in rs if r['grade'] == g) for g in ('pass', 'partial', 'fail')}
        rr = [r['param_robust_ratio'] for r in rs if r.get('param_robust_ratio') is not None]
        full = sum(1 for x in rr if x >= 1.0)
        gate = (n['pass'] == len(rs) and full == len(rs)) if t in STRICT_TIERS else (n['fail'] == 0)
        gate_all &= gate
        lines.append('| %s | %d | %d | %d | %d | %d/%d | %s | %s |' % (
            t, len(rs), n['pass'], n['partial'], n['fail'], full, len(rs),
            ('%.1f%%' % (100 * sum(rr) / len(rr))) if rr else '-', 'OK' if gate else 'NOT MET'))
    lines += ['', 'Gate: T1-T4 must all pass, including 100%% parametric robustness (every constant Dims alias +-10%%, one at a time, gives one valid solid); T5-T7 must have no fail (honest partial allowed; robustness reported). Overall: **%s**' %
              ('MET' if gate_all else 'NOT MET'), '']
    lines += ['## Per part', '',
              '| Part | Tier | Grade | Exit/status | Dev meas (rep) mm | Vol err | Sketches | Param | Robust | Conv s | Reason |',
              '|---|---|---|---|---|---|---|---|---|---|---|']
    for r in results:
        lines.append('| %s | %s | %s | %s/%s | %s (%s) | %s | %s | %s | %s | %s | %s |' % (
            r['name'], r['tier'], r['grade'], fmt(r['exit']), fmt(r['status']),
            fmt(r['measured_deviation']), fmt(r['reported_deviation']), fmt(r['volume_rel_error'], 2),
            '-' if r['sketches_ok'] is None else ('ok' if r['sketches_ok'] else 'BAD') + '/%s' % fmt(r['n_sketches']),
            '-' if r['param_ok'] is None else ('ok' if r['param_ok'] else 'BAD'),
            r.get('param_robust') or '-',
            fmt(r['convert_s'], 3), ('; '.join(r['reasons']) or 'ok').replace('|', '/')[:220]))
    # failure causes
    cause = {}
    for r in results:
        for why in r['reasons']:
            key = why.split(':')[0].split('(')[0].strip()
            cause.setdefault(key, []).append(r['name'])
    if cause:
        lines += ['', '## Top failure / partial causes', '']
        for k, v in sorted(cause.items(), key=lambda kv: -len(kv[1])):
            lines.append('- **%s** (%d): %s' % (k, len(v), ', '.join(v)))
    weak = sorted([r for r in results if r.get('param_robust_ratio') is not None and r['param_robust_ratio'] < 1.0],
                  key=lambda r: r['param_robust_ratio'])
    if weak:
        lines += ['', '## Parametric robustness: worst parts', '',
                  '| Part | Tier | Robust edits | Failing edits (alias, sign: reason) |', '|---|---|---|---|']
        for r in weak[:15]:
            lines.append('| %s | %s | %s | %s |' % (r['name'], r['tier'], r['param_robust'],
                         '; '.join('%s: %s' % (a, w) for a, w in r['param_failing'][:5]).replace('|', '/')[:300]))
    notes = [(r['name'], n) for r in results for n in r['notes']]
    if notes:
        lines += ['', '## Notes (not graded)', '']
        lines += ['- %s: %s' % x for x in notes[:80]]
    lines += ['', '## Slowest parts', '', '| Part | Convert s | Verify s | Tool total s |', '|---|---|---|---|']
    for r in sorted(results, key=lambda r: -(r['convert_s'] or 0))[:8]:
        lines.append('| %s | %s | %s | %s |' % (r['name'], fmt(r['convert_s'], 3), fmt(r['verify_s'], 3), fmt(r['tool_total_s'], 3)))
    with open(os.path.join(outdir, 'SUMMARY.md'), 'w') as fh:
        fh.write('\n'.join(lines) + '\n')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--tier', default='')
    ap.add_argument('--only', default='')
    ap.add_argument('--jobs', type=int, default=1)
    ap.add_argument('--timeout', type=int, default=180)
    ap.add_argument('--verify-timeout', type=int, default=600)
    ap.add_argument('--tol', type=float, default=0.01)
    ap.add_argument('--snap', type=float, default=0.01)
    ap.add_argument('--out', default=os.path.join(HERE, 'results'))
    ap.add_argument('--verify-only', default='')
    ap.add_argument('--src', default=os.path.join(REPO, 'src'),
                    help='directory put on PYTHONPATH that contains the step2fcstd package')
    ap.add_argument('--merge', default='',
                    help='comma-separated result dirs from batch runs; write one combined results.json/SUMMARY.md to --out')
    a = ap.parse_args()
    a.src = os.path.abspath(a.src)
    if a.merge:
        results, wall, metas = [], 0.0, []
        for d in a.merge.split(','):
            j = json.load(open(os.path.join(d.strip(), 'results.json')))
            results += j['results']
            wall += j['meta']['wall_s']
            metas.append(j['meta'])
        seen = {}
        for r in results:
            seen[r['name']] = r
        results = sorted(seen.values(), key=lambda r: (r['tier'], r['name']))
        fps = sorted({json.dumps(m.get('src_fp'), sort_keys=True) for m in metas})
        changed = any(m.get('src_changed_during_run') for m in metas)
        if len(fps) > 1 or changed:
            print('WARNING: batches ran against different converter sources: %s%s' % (fps, ' (changed mid-run)' if changed else ''))
        meta = dict(metas[0], wall_s=wall, merged_from=a.merge.split(','),
                    batch_started=[m['started'] for m in metas], src_fps=[json.loads(x) for x in fps],
                    src_changed_during_run=changed)
        os.makedirs(a.out, exist_ok=True)
        dump_results({'meta': meta, 'results': results}, os.path.join(a.out, 'results.json'))
        write_summary(results, a.out, meta)
        print('merged %d parts -> %s' % (len(results), os.path.join(a.out, 'SUMMARY.md')))
        return
    tiers = set(t.strip().upper() for t in a.tier.split(',') if t.strip())
    only = set(x.strip() for x in a.only.split(',') if x.strip())
    parts = load_corpus(tiers, only)
    if not parts:
        sys.exit('no corpus parts selected (run tests/corpus/generate.py first?)')
    if not a.verify_only and not os.path.exists(os.path.join(a.src, 'step2fcstd', '__main__.py')):
        sys.exit('%s/step2fcstd/__main__.py not found: converter not built yet' % a.src)
    outdir = os.path.abspath(a.out)
    work = os.path.join(outdir, 'work')
    os.makedirs(work, exist_ok=True)
    t0 = time.time()
    started = time.strftime('%Y-%m-%d %H:%M:%S')
    fpr0 = src_fingerprint(a.src)
    with ThreadPoolExecutor(max_workers=max(1, a.jobs)) as ex:
        results = list(ex.map(lambda e: process(e, a, work), parts))
    meta = {'started': started, 'tol': a.tol, 'snap': a.snap, 'jobs': a.jobs, 'timeout': a.timeout,
            'wall_s': time.time() - t0, 'src': a.src, 'src_fp': fpr0,
            'src_changed_during_run': src_fingerprint(a.src) != fpr0, 'verify_only': a.verify_only, 'tiers': sorted(tiers), 'only': sorted(only)}
    dump_results({'meta': meta, 'results': results}, os.path.join(outdir, 'results.json'))
    write_summary(results, outdir, meta)
    n = {g: sum(1 for r in results if r['grade'] == g) for g in ('pass', 'partial', 'fail')}
    print('pass %(pass)d  partial %(partial)d  fail %(fail)d' % n, '->', os.path.join(outdir, 'SUMMARY.md'))


if __name__ == '__main__':
    main()
