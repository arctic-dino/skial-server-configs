#!/usr/bin/env python3
"""Check the repo's HJSON files the way the servers read them.

usage: check_hjson.py HJSON2JSON [FILE...]   (no files: every .hjson git tracks)

HJSON2JSON is tools/hjson2json.cpp built against async2 (the servers' own
parser). A file that does not parse fails; then python's hjson package, if
installed, is asked where the error is (a hint: it is not the servers'
parser). Files in entwatch/ are also checked against the ze_entwatch layout.
"""
import json, os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def hint(path):
    """(where, message): python hjson's idea of where the error is (async2 only says no)"""
    try:
        import hjson
    except ImportError:
        return '', ''
    try:
        hjson.loads(open(path, encoding='utf-8').read())
        return '', ' (python hjson reads it, so look for something only async2 rejects)'
    except Exception as e:
        where = ''
        if getattr(e, 'lineno', None):
            where = ',line=%d,col=%d' % (e.lineno, getattr(e, 'colno', 1) or 1)
        return where, ': ' + str(e).splitlines()[0]

def is_int(v): return isinstance(v, int) and not isinstance(v, bool)
def is_num(v): return isinstance(v, (int, float)) and not isinstance(v, bool)

def check_entwatch(data):
    errs = []
    if not isinstance(data, dict) or not isinstance(data.get('items'), list):
        return ['top level must be an object with an "items" array']
    for i, it in enumerate(data['items']):
        where = 'items[%d]' % i
        if not isinstance(it, dict):
            errs.append(where + ' is not an object'); continue
        where += ' (%s)' % it.get('name', '?')
        for k in ('name', 'short'):
            if not isinstance(it.get(k), str) or not it.get(k):
                errs.append('%s: "%s" must be a non-empty string' % (where, k))
        if 'hammerid' in it and not is_int(it['hammerid']):
            errs.append(where + ': hammerid must be a whole number')
        if not it.get('hammerid') and not it.get('targetname'):
            errs.append(where + ': needs a hammerid or a targetname')
        btns = it.get('buttons', [])
        if not isinstance(btns, list):
            errs.append(where + ': buttons must be an array'); continue
        for j, b in enumerate(btns):
            bw = '%s buttons[%d]' % (where, j)
            if not isinstance(b, dict):
                errs.append(bw + ' is not an object'); continue
            t, m = b.get('type', 1), b.get('mode', 0)
            if t not in (1, 2, 3, 4): errs.append(bw + ': type must be 1, 2, 3 or 4')
            if m not in (0, 1, 2, 3, 4): errs.append(bw + ': mode must be 0 to 4')
            if t == 2 and not b.get('output'): errs.append(bw + ': type 2 needs an "output"')
            if b.get('entity') not in (None, '', 'user3'): errs.append(bw + ': entity must be "user3" or absent')
            if not b.get('hammerid') and not b.get('targetname') and b.get('entity') != 'user3':
                errs.append(bw + ': needs a hammerid, a targetname or entity "user3"')
            for k in ('cooldown', 'itemcooldown', 'maxuses'):
                if k in b and not is_num(b[k]): errs.append('%s: %s must be a number' % (bw, k))
            if m in (2, 3) and not b.get('maxuses'): errs.append(bw + ': mode %d needs maxuses' % m)
    return errs

def main():
    tool, files = sys.argv[1], sys.argv[2:]
    if not files:   # the repo's own files only
        out = subprocess.run(['git', '-C', ROOT, 'ls-files', '*.hjson'], capture_output=True, text=True, check=True)
        files = [os.path.join(ROOT, f) for f in out.stdout.split()]
    bad = 0
    for path in sorted(files):
        if not path.endswith('.hjson') or not os.path.exists(path):
            continue
        rel = os.path.relpath(path, ROOT)
        r = subprocess.run([tool, path], capture_output=True, text=True)
        if r.returncode != 0:
            where, msg = hint(path)
            print('::error file=%s%s::does not parse%s' % (rel, where, msg)); bad += 1; continue
        if rel.startswith('entwatch' + os.sep):
            for e in check_entwatch(json.loads(r.stdout)):
                print('::error file=%s::%s' % (rel, e)); bad += 1
    print('%d problem(s) in %d file(s)' % (bad, len(files)))
    return 1 if bad else 0

if __name__ == '__main__':
    sys.exit(main())
