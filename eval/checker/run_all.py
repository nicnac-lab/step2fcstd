#!/opt/fc/bin/python
"""Run check_part.py on every STEP/*.stp that has an FCSTD/ output (2 jobs).
Writes eval/results/verdicts.json and eval/results/REPORT.md.
Usage: run_all.py [--force] [--only 01,05] [--jobs 2] [--no-robust] [--report-only]
"""
import os, sys, json, glob, subprocess, time, argparse, collections
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
STEP = ROOT + '/STEP'
FCSTD = ROOT + '/FCSTD'
RES = ROOT + '/eval/results'
PARTS = RES + '/parts'
CHK = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'check_part.py')
PART_TIMEOUT = 1350


def jload(p):
    try:
        return json.load(open(p))
    except Exception:
        return None


def run_one(name, args, runlog):
    step = '%s/%s.stp' % (STEP, name)
    fc = '%s/%s.FCStd' % (FCSTD, name)
    truth = '%s/truth/%s.json' % (STEP, name)
    rep = '%s/%s.report.json' % (FCSTD, name)
    rl = runlog.get(name, {})
    out = '%s/%s.json' % (PARTS, name)
    if not args.force and os.path.exists(out) and os.path.exists(fc) and os.path.getmtime(out) > os.path.getmtime(fc):
        v = jload(out)
        if v:
            return name, v
    cmd = [sys.executable, CHK, step, fc, truth, rep]
    if rl.get('exit') is not None:
        cmd += ['--exit-code', str(rl['exit'])]
    if args.no_robust:
        cmd.append('--no-robust')
    t0 = time.time()
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=PART_TIMEOUT)
        try:
            v = json.loads(p.stdout)
        except Exception:
            v = {'grade': 'FAIL', 'category': 'crash', 'one_line': 'crash: checker produced no verdict: ' + (p.stderr or '')[-200:],
                 'fail_reasons': [{'category': 'crash', 'reason': 'checker crash rc=%s' % p.returncode}], 'measured': {}, 'honesty': {}}
    except subprocess.TimeoutExpired:
        v = {'grade': 'FAIL', 'category': 'timeout', 'one_line': 'timeout: checker exceeded %ds' % PART_TIMEOUT,
             'fail_reasons': [{'category': 'timeout', 'reason': 'checker timeout'}], 'measured': {}, 'honesty': {}}
    v['name'] = name
    v['checker_wall_s'] = round(time.time() - t0, 1)
    v['tool_run'] = rl
    # tool-level crash / timeout recorded by the test author's run log
    if rl.get('timeout') or rl.get('crash'):
        v.setdefault('fail_reasons', []).insert(0, {'category': 'timeout' if rl.get('timeout') else 'crash',
                                                    'reason': 'tool run: timeout=%s crash=%s' % (rl.get('timeout'), rl.get('crash'))})
        if v['grade'] != 'FAIL':
            v['grade'] = 'FAIL'
        v['category'] = v['fail_reasons'][0]['category']
        v['one_line'] = '%s: tool run %s' % (v['category'], rl.get('crash') or 'timed out')
    json.dump(v, open(out, 'w'), indent=1, default=str)
    return name, v


def fmt(x, f='%.4g'):
    return '-' if x is None else (f % x)


def band_of(name, truth):
    return (truth or {}).get('band') or '?'


def issue_groups(vs):
    """Group failures across parts into reproducible issues; returns [(score, category, text)]."""
    G = collections.OrderedDict()   # key -> dict(sev, cat, title, parts{name:evidence}, how)

    def add(key, sev, cat, title, part, ev, how):
        g = G.setdefault(key, {'sev': sev, 'cat': cat, 'title': title, 'parts': collections.OrderedDict(), 'how': how})
        g['parts'][part] = ev

    for name, v in sorted(vs.items()):
        m = v.get('measured') or {}
        h = v.get('honesty') or {}
        raw = v.get('raw') or {}
        for o in h.get('overclaims', []):
            add(('hon-over',), 100, 'honesty', 'OVERCLAIM: report/exit says ok or understates deviation, my measurement disagrees', name, o,
                'bidirectional sampled face-to-surface distance vs report fields status/exit/max_deviation_mm')
        for u in h.get('underclaims', []):
            add(('hon-under',), 45, 'honesty', 'UNDERCLAIM: report partial/failed although output measures fine', name, u, 'same measurement, nothing flagged or measured wrong')
        if v.get('grade') == 'ACCEPTABLE-PARTIAL':
            continue       # honest flagged partials the truth allows are not defects
        if v.get('grade') == 'PASS':
            continue
        for r in v.get('fail_reasons', []):
            c, t = r['category'], r['reason']
            if c == 'honesty':
                continue
            if c in ('crash', 'timeout'):
                add(('crash', c), 90, c, 'tool/checker %s' % c, name, t, 'run_log.json / checker stage status')
            elif c == 'geometry':
                rg = (m.get('deviating_regions') or [])[:2]
                ev = '%s | max dev %s mm, vol err %s; regions: %s' % (
                    (m.get('file_problems') or [''])[0], fmt(m.get('max_dev')), fmt(m.get('vol_rel_err'), '%.3g'),
                    '; '.join('%s..%s dev %.2f (%s)' % (x['min'], x['max'], x['max_dev'], x.get('side')) for x in rg))
                key = ('geom-multisolid',) if 'solids' in ' '.join(m.get('file_problems') or []) else ('geom', 'deviation')
                title = ('Body ends up with several solids (failed boolean features leave disjoint pieces)' if key[0] == 'geom-multisolid'
                         else 'Output geometry deviates from STEP')
                add(key, 80, 'geometry', title, name, ev, 'Body.Shape.Solids count after full recompute; two-way surface sampling')
                break   # one geometry entry per part
            elif c == 'constraints':
                add(('cons',), 70, 'constraints', 'Sketch not solvable / not fully constrained after recompute', name,
                    str([(x['name'], 'solve=%s' % x['solve'], 'dof=%s' % x['dof'], 'redundant=%s' % x['redundant'], 'conflict=%s' % x['conflicting']) for x in m.get('unhealthy_sketches', [])][:2]),
                    'sk.solve(), sk.DoF, sk.RedundantConstraints/ConflictingConstraints after touch+recompute')
            elif c == 'robustness':
                rf = (raw.get('robust') or {}).get('failing') or m.get('robust_failing') or []
                kinds = collections.Counter()
                for e in rf:
                    w = '|'.join(e['why'])
                    kinds['sketch' if 'unhealthy' in w else ('solids' if ('solids' in w or 'shell' in w or 'invalid' in w) else 'feature')] += 1
                dom = kinds.most_common(1)[0][0] if kinds else 'sketch'
                title = {'sketch': 'Sketch becomes unsolvable (solve<0) when a Dims alias is scaled +/-10%',
                         'solids': 'Edit splits Body into several solids / internal void / invalid shape (+/-10% edit)',
                         'feature': 'Fillet/Pocket feature errors out after a +/-10% Dims edit'}[dom]
                ex = '; '.join('%s x%.1f: %s' % (e['alias'], e['factor'], '|'.join(e['why'])[:70]) for e in rf[:3])
                add(('rob', dom), 60, 'robustness', title, name, '%d of %d edits fail (%.0f%% robust). %s' % (len(rf), (m.get('robust_done') or [0, 0])[1] or 0, 100 * (m.get('robust_ratio') or 0), ex),
                    'fresh copy per edit: set Dims cell to x1.1/x0.9, recompute, check objects/solids/shells/sketch solve')
            elif c == 'dims':
                soft = (raw.get('dims') or {}).get('soft_half_double') or []
                miss = m.get('truth_missing') or []
                if not m.get('has_dims'):
                    add(('dims', 'nosheet'), 55, 'dims', 'No Dims spreadsheet', name, t, 'object list')
                elif m.get('hardcoded') or m.get('hardcoded_features'):
                    add(('dims', 'hard'), 55, 'dims', 'Sketch/feature dimensions without Dims expression', name, str((m.get('hardcoded') or m.get('hardcoded_features'))[:2]), 'ExpressionEngine vs driving constraints')
                if soft:
                    add(('dims', 'halfdbl'), 40, 'dims', 'Truth value only present in Dims as half/double (diameters exposed as radii, or coincidence)', name,
                        'missing %s; Dims has %s' % (miss, list(((raw.get('dims') or {}).get('dims_values') or {}).items())[:5]), 'truth design_dims vs Dims cell values (tol 0.01 mm)')
                rest = [x for x in miss if not any(x.split('=')[0] == y.split('=')[0] for y in soft)]
                if rest:
                    add(('dims', 'absent'), 42, 'dims', 'Truth design dimension not exposed in Dims at all', name,
                        'missing %s; Dims has %s' % (rest, list(((raw.get('dims') or {}).get('dims_values') or {}).items())[:6]), 'truth design_dims (selected via dims_perfect_conversion_exposes) vs Dims cell values')
    out = []
    for k, g in G.items():
        n = len(g['parts'])
        ex = '; '.join('%s -> %s' % (p, e) for p, e in list(g['parts'].items())[:3])
        out.append((g['sev'] * (1 + 0.15 * n), g['cat'], '**%s** - %d part(s): %s. Evidence: %s. Measured by: %s.' % (
            g['title'], n, ', '.join(g['parts']), ex, g['how'])))
    out.sort(key=lambda x: -x[0])
    return out


def write_report(vs, truths):
    L = []
    names = sorted(vs)
    grades = ['PASS', 'ACCEPTABLE-PARTIAL', 'FAIL']
    L.append('# step2fcstd independent check report\n')
    L.append('Generated %s by eval/checker (own code; no use of src/, tests/ or docs/). %d parts checked.\n' % (time.strftime('%Y-%m-%d %H:%M'), len(names)))
    bands = sorted({band_of(n, truths.get(n)) for n in names})
    L.append('## Summary by band\n')
    L.append('| Band | ' + ' | '.join(grades) + ' | total |')
    L.append('|---|' + '---|' * (len(grades) + 1))
    tot = collections.Counter()
    for b in bands:
        row = collections.Counter(vs[n]['grade'] for n in names if band_of(n, truths.get(n)) == b)
        L.append('| %s | %s | %d |' % (b, ' | '.join(str(row[g]) for g in grades), sum(row.values())))
        tot.update(row)
    L.append('| **all** | %s | %d |' % (' | '.join('**%d**' % tot[g] for g in grades), sum(tot.values())))
    L.append('')
    L.append('## Per-part results\n')
    L.append('| Part | Band | Grade | Tool status/exit | max dev mm | vol err | sketches OK | expr share (sk/feat) | truth dims missing | robust | honesty | category / reason |')
    L.append('|---|---|---|---|---|---|---|---|---|---|---|---|')
    for n in names:
        v = vs[n]
        m = v.get('measured') or {}
        h = v.get('honesty') or {}
        rd = m.get('robust_done') or (None, None)
        rb = '-' if m.get('robust_ratio') is None else '%.0f%% (%s/%s)' % (100 * m['robust_ratio'], rd[0], rd[1])
        hon = 'ok' if h.get('honest') else ('OVERCLAIM' if h.get('overclaims') else ('underclaim' if h.get('underclaims') else 'inconsistent'))
        why = ''
        if v['grade'] != 'PASS':
            why = '; '.join('%s: %s' % (r['category'], r['reason']) for r in v.get('fail_reasons', []))[:230].replace('|', '/')
        L.append('| %s | %s | %s | %s/%s | %s | %s | %s | %s/%s | %s | %s | %s | %s |' % (
            n, band_of(n, truths.get(n)), v['grade'], h.get('report_status'), h.get('exit_code'),
            fmt(m.get('max_dev')), fmt(m.get('vol_rel_err'), '%.2g'), m.get('sketches_all_healthy'),
            fmt(m.get('sketch_expr_share'), '%.2f'), fmt(m.get('feature_expr_share'), '%.2f'),
            len(m.get('truth_missing') or []) if m.get('truth_missing') is not None else '-', rb, hon, why))
    L.append('')
    L.append('## Failure categories (ranked by number of parts)\n')
    cc = collections.Counter()
    for n in names:
        v = vs[n]
        if v['grade'] == 'FAIL' or (v['grade'] == 'ACCEPTABLE-PARTIAL' and False):
            for c in {r['category'] for r in v.get('fail_reasons', [])}:
                cc[c] += 1
    L.append('| Category | parts affected (any failing reason) | parts where it is the first reason |')
    L.append('|---|---|---|')
    first = collections.Counter(vs[n].get('category') for n in names if vs[n]['grade'] == 'FAIL')
    for c, k in cc.most_common():
        L.append('| %s | %d | %d |' % (c, k, first[c]))
    if not cc:
        L.append('| (none) | 0 | 0 |')
    L.append('')
    ov = [(n, o) for n in names for o in (vs[n].get('honesty') or {}).get('overclaims', [])]
    L.append('## Overclaims (tool said ok/verified but measurement disagrees)\n')
    if ov:
        for n, o in ov:
            L.append('- **%s**: %s' % (n, o))
    else:
        L.append('- none found')
    L.append('')
    L.append('## Top 10 issues for the developer\n')
    iss = issue_groups(vs)
    for i, (sc, c, t) in enumerate(iss[:10], 1):
        L.append('%d. [%s] %s' % (i, c, t))
    if not iss:
        L.append('(no issues)')
    L.append('')
    L.append('Remaining issues (%d more) are in verdicts.json under fail_reasons.\n' % max(0, len(iss) - 10))
    L.append('## Method notes\n')
    L.append('- Geometry: two-way point sampling of every face (UV grid filtered by isPartOfDomain, >=25 pts/face, ~0.3 mm spacing on small faces, <=30k face points per shape) plus edge discretisation; distance is to the other shape\'s *faces* (surface, not solid), nearest-face search with bbox pruning.')
    L.append('- Sketches: recompute (all objects touched), then solve()==0, DoF==0, no conflicting/redundant/partially-redundant/malformed constraints, non-empty, used by a feature; `FullyConstrained` property is compared but not trusted.')
    L.append('- Robustness: for every numeric non-formula Dims alias, x1.1 and x0.9 on a freshly opened copy; valid single solid, same shell count, no object errors, all sketches still healthy.')
    L.append('- Required truth dims = design_dims selected through dims_perfect_conversion_exposes (counts and orientation angles excluded), matched within 0.01 mm / 0.1 deg against Dims cell values.')
    open(RES + '/REPORT.md', 'w').write('\n'.join(L) + '\n')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--force', action='store_true')
    ap.add_argument('--only', default='')
    ap.add_argument('--jobs', type=int, default=2)
    ap.add_argument('--no-robust', action='store_true')
    ap.add_argument('--report-only', action='store_true')
    a = ap.parse_args()
    os.makedirs(PARTS, exist_ok=True)
    rlraw = jload(FCSTD + '/run_log.json') or []
    runlog = {}
    if isinstance(rlraw, list):
        runlog = {e.get('name'): e for e in rlraw}
    elif isinstance(rlraw, dict):
        runlog = rlraw
    names = []
    for s in sorted(glob.glob(STEP + '/*.stp')):
        n = os.path.basename(s)[:-4]
        if os.path.exists('%s/%s.FCStd' % (FCSTD, n)) or os.path.exists('%s/%s.report.json' % (FCSTD, n)) or n in runlog:
            names.append(n)
    if a.only:
        sel = a.only.split(',')
        names = [n for n in names if any(n.startswith(x) for x in sel)]
    vs = {}
    if a.report_only:
        for n in names:
            v = jload('%s/%s.json' % (PARTS, n))
            if v:
                vs[n] = v
    else:
        with ThreadPoolExecutor(a.jobs) as ex:
            futs = [ex.submit(run_one, n, a, runlog) for n in names]
            for f in futs:
                n, v = f.result()
                vs[n] = v
                print('%-28s %-18s %s' % (n, v.get('grade'), (v.get('one_line') or '')[:150]), flush=True)
                json.dump(vs, open(RES + '/verdicts.json', 'w'), indent=1, default=str)
    truths = {n: jload('%s/truth/%s.json' % (STEP, n)) for n in vs}
    json.dump(vs, open(RES + '/verdicts.json', 'w'), indent=1, default=str)
    write_report(vs, truths)
    print('wrote', RES + '/verdicts.json', RES + '/REPORT.md')


if __name__ == '__main__':
    main()
