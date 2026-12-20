#!/usr/bin/env python3
"""Check the repo's HJSON files the way the servers read them.

usage: check_hjson.py HJSON2JSON [--smc SMCCHECK] [FILE...]
       (no files: every .hjson git tracks, and with --smc every freak_fortress_2/ and
       stripper/ .cfg)

HJSON2JSON is tools/hjson2json.cpp built against async2 (the servers' own
parser). A file that does not parse fails, with the line, column and reason
the parser gives. Files in entwatch/ are also checked against the ze_entwatch
layout. SMCCHECK is tools/smc/smccheck.cpp: SourceMod's own KeyValues (SMC)
parser, which FF2 and Stripper read their configs with; .cfg files go to it,
those in stripper/ with Stripper's own rules too (--stripper).
"""
import json, os, re, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def parse_error(stderr):
    """(where, message) from hjson2json's 'LINE:COLUMN: message'"""
    m = re.match(r'(\d+):(\d+): (.*)', stderr.strip())
    if not m:
        return '', ': ' + (stderr.strip() or 'no reason given')
    return ',line=%s,col=%s' % (m.group(1), m.group(2)), ' at line %s column %s: %s' % m.groups()


def is_int(v): return isinstance(v, int) and not isinstance(v, bool)
def is_num(v): return isinstance(v, (int, float)) and not isinstance(v, bool)

def check_entwatch(data):
    errs = []
    if not isinstance(data, dict):
        return ['top level must be an object']
    if 'disabled' in data and not isinstance(data['disabled'], bool):
        return ['"disabled" must be true or false']
    if data.get('disabled') and 'items' not in data:
        return []
    if not isinstance(data.get('items'), list):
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

def report(problems, nfiles):
    """Markdown for the PR comment: each problem with a link to its line."""
    repo, sha = os.environ.get('GITHUB_REPOSITORY'), os.environ.get('REPORT_SHA')
    lines = ['**Config check: %d problem(s)** in %d file(s) checked. '
             'The servers would not read these right as they are.' % (len(problems), nfiles), '']
    for rel, line, msg in problems:
        where = '`%s`' % rel + (' line %d' % line if line else '')
        if repo and sha:
            where = '[%s](https://github.com/%s/blob/%s/%s%s)' % (where, repo, sha, rel, '#L%d' % line if line else '')
        lines.append('- %s: %s' % (where, msg))
    return '\n'.join(lines) + '\n'

def main():
    args = sys.argv[1:]
    tool, args = args[0], args[1:]
    smc = None
    if args[:1] == ['--smc']:
        smc, args = args[1], args[2:]
    files = args
    if not files:   # the repo's own files only
        pats = ['*.hjson'] + (['freak_fortress_2/*.cfg', 'stripper/*.cfg'] if smc else [])
        out = subprocess.run(['git', '-C', ROOT, 'ls-files'] + pats, capture_output=True, text=True, check=True)
        files = [os.path.join(ROOT, f) for f in out.stdout.split()]
    problems = []   # (file, line or 0, message)
    for path in sorted(files):
        if not os.path.exists(path):
            continue
        rel = os.path.relpath(path, ROOT)
        if path.endswith('.cfg') and smc:
            stripper = rel.startswith('stripper' + os.sep)
            r = subprocess.run([smc] + (['--stripper'] if stripper else []) + [path], capture_output=True, text=True)
            for out_line in r.stdout.splitlines():
                m = re.match(r'.*?:(\d+):(\d+): (.*)', out_line)
                if not m:
                    continue
                line, col, msg = int(m.group(1)), int(m.group(2)), m.group(3)
                where = ',line=%d,col=%d' % (line, max(col, 1)) if line else ''
                print('::error file=%s%s::%s' % (rel, where, msg))
                problems.append((rel, line, msg))
            continue
        if not path.endswith('.hjson'):
            continue
        r = subprocess.run([tool, path], capture_output=True, text=True)
        if r.returncode != 0:
            where, msg = parse_error(r.stderr)
            print('::error file=%s%s::does not parse%s' % (rel, where, msg))
            m = re.match(r'(\d+):\d+: (.*)', r.stderr.strip())
            problems.append((rel, int(m.group(1)), 'does not parse: ' + m.group(2)) if m
                            else (rel, 0, 'does not parse' + msg))
            continue
        if rel.startswith('entwatch' + os.sep):
            for e in check_entwatch(json.loads(r.stdout)):
                print('::error file=%s::%s' % (rel, e))
                problems.append((rel, 0, e))
    print('%d problem(s) in %d file(s)' % (len(problems), len(files)))
    if os.environ.get('CHECK_REPORT') and problems:
        with open(os.environ['CHECK_REPORT'], 'w') as f:
            f.write(report(problems, len(files)))
    return 1 if problems else 0

if __name__ == '__main__':
    sys.exit(main())
