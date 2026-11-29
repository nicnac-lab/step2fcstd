#!/opt/fc/bin/python
"""Self-test of the harness (no real converter needed).

1. KindleStand proof of concept: verify proof_of_concept/kindlestand/KindleStand.FCStd against
   the corpus copy of KindleStand.stp (--verify-only).  Expected: max deviation about 0.47 mm,
   all in the cable channel (|x| < 2), sketches fully constrained, Dims ok, param edit ok.
2. Mock converter (selftest/mock_src) in several fault modes on t1_box and t2_through_hole,
   asserting the grade the harness gives.
Exit 0 if every expectation holds.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
H = os.path.dirname(HERE)
REPO = os.path.abspath(os.path.join(H, '..', '..'))
PY = sys.executable  # the FreeCAD-capable interpreter running this script
RUN = os.path.join(H, 'run_corpus.py')

CASES = [  # mode, part, expected grade, substring expected in reasons
    ('honest', 't1_box', 'pass', ''),
    ('honest', 't1_plate_unrounded', 'pass', ''),
    ('honest', 't2_through_hole', 'partial', 'deviation'),
    ('liar', 't2_through_hole', 'fail', 'silent wrong geometry'),
    ('underdef', 't1_box', 'partial', 'sketches not fully constrained'),
    ('redundant', 't1_box', 'fail', ''),
    ('nodims', 't1_box', 'partial', 'no Dims'),
    ('crash', 't1_box', 'fail', 'crash'),
]


def run(args, env=None):
    p = subprocess.run([PY, RUN] + args, capture_output=True, text=True, env=env)
    return p


def main():
    ok = True
    tmp = tempfile.mkdtemp(prefix='s2f_selftest_')
    # ---- 1. proof of concept
    vo = os.path.join(tmp, 'poc')
    os.makedirs(vo)
    shutil.copyfile(os.path.join(REPO, 'proof_of_concept', 'kindlestand', 'KindleStand.FCStd'),
                    os.path.join(vo, 't6_kindlestand.FCStd'))
    run(['--only', 't6_kindlestand', '--verify-only', vo, '--out', os.path.join(tmp, 'poc_out')])
    r = json.load(open(os.path.join(tmp, 'poc_out', 'results.json')))['results'][0]
    C = r['verify']['checks']
    dev = C['deviation']
    xs = [f['bbox'] for k in ('ref_to_out', 'out_to_ref') for f in dev[k]['faces_above_tol']]
    in_channel = all(b[0] >= -2.0 and b[3] <= 2.0 for b in xs)
    good = (0.44 <= dev['max'] <= 0.50 and in_channel and C['sketches']['ok'] and C['dims']['ok']
            and C['param']['ok'] and C['body']['ok'])
    sw = C.get('param_sweep', {})
    print('     KindleStand PoC param sweep: %s/%s robust edits, failing %s' % (
        sw.get('n_robust'), sw.get('n_edits'), [(f['alias'], f['factor']) for f in sw.get('failing', [])][:6]))
    print('%-4s KindleStand PoC: max dev %.4f mm, faces>tol all in cable channel: %s, sketches %s, dims %s, param %s, verify %.1fs'
          % ('OK' if good else 'BAD', dev['max'], in_channel, C['sketches']['ok'], C['dims']['ok'],
             C['param']['ok'], r['verify_s']))
    ok &= good
    # ---- 2. mock fault modes
    for mode, part, want, sub in CASES:
        env = dict(os.environ, MOCK_MODE=mode)
        out = os.path.join(tmp, 'mock_%s_%s' % (mode, part))
        run(['--src', os.path.join(HERE, 'mock_src'), '--only', part, '--out', out], env)
        r = json.load(open(os.path.join(out, 'results.json')))['results'][0]
        why = '; '.join(r['reasons'])
        good = r['grade'] == want and sub in why
        if mode == 'honest' and part.startswith('t1_'):
            good &= r.get('param_robust_ratio') == 1.0   # bbox mock is fully parametric
        ok &= good
        print('%-4s mock %-9s %-20s -> %-7s (want %s) robust %s %s' % ('OK' if good else 'BAD', mode, part, r['grade'], want,
                                                                    r.get('param_robust'), why[:100]))
    shutil.rmtree(tmp, ignore_errors=True)
    print('SELFTEST', 'PASSED' if ok else 'FAILED')
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
