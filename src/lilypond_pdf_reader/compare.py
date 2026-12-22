"""
Does a list of pitches hold the notes a LilyPond-made PDF prints?

The expected pitches are plain lists: one list per staff of a system, top to bottom; in it one
list per bar; in that the MIDI pitch of every note that starts in the bar.

    [[[69], [74, 78, 79, 81]],        the upper staff: bar 1, bar 2
     [[],   [50]]]                    the lower staff

The PDF's bars are lined up with the expected bars (a bar = the pitches that start in it, on
every staff together) and every bar is sorted into:

    same      the same pitches, the same number of times
    count     the same pitches, a different number of heads: two voices sharing one printed head,
              a unison printed twice
    octave    the pitches that differ are the printed ones a whole octave away: an ottava bracket
              (the page prints the notes low and a bracket lifts them; the list holds the sound)
    shifted   the same notes on the other side of one bar line (grace notes drawn before it)
    repeat    bars the list has and the page has not, that are the bars just before them again:
              the page prints a repeat sign, the list writes the repeat out
    differs   a pitch printed that the list lacks, or the reverse (named, with page and line)

and the whole comparison gets a verdict:

    match     no bar differs
    differs   some bars differ: the list says which
    scoring   the PDF is not the same scoring as the list (a melody page beside the full score,
              a different number of staves): not comparable, and reported as such
    unread    the PDF has no named glyphs (a scan, another engraver)

Durations are not compared: a right pitch of the wrong length passes.
"""
from __future__ import annotations

from collections import Counter

from . import engraving

NAMES = ['C', 'C#', 'D', 'Eb', 'E', 'F', 'F#', 'G', 'Ab', 'A', 'Bb', 'B']


def name(m):
    return '%s%d' % (NAMES[m % 12], m // 12 - 1)


def expected_bars(expected):
    """The expected lists -> ([[Counter of midi per bar] per staff], number of bars)."""
    if isinstance(expected, dict):
        expected = expected.get('staves')
    if not isinstance(expected, list) or not expected or not all(isinstance(s, list) for s in expected):
        raise ValueError('expected pitches: a list of staves, each a list of bars, each a list of MIDI pitches')
    staves = []
    for si, staff in enumerate(expected):
        bars = []
        for bi, bar in enumerate(staff):
            if not isinstance(bar, list) or not all(isinstance(m, int) and not isinstance(m, bool) for m in bar):
                raise ValueError('expected pitches: staff %d, bar %d is not a list of whole MIDI numbers' % (si + 1, bi + 1))
            bars.append(Counter(bar))
        staves.append(bars)
    nbars = max(len(b) for b in staves)
    for bars in staves:
        while len(bars) < nbars:
            bars.append(Counter())
    while nbars and all(not bars[nbars - 1] for bars in staves):
        for bars in staves:
            bars.pop()
        nbars -= 1
    return staves, nbars


def pdf_bars(pdf, k):
    """-> (bars: [ {roles: [Counter]*k, page, line, heads:[...]} ], problem or None).

    The PDF's staves are taken k at a time, top to bottom (k = the staves to a system).
    `pdf` is engraving.read_pdf's reading."""
    bars = []
    line = 0
    for page in pdf['pages']:
        staves = page['staves']
        if not staves:
            continue
        if len(staves) % k:
            return None, 'page %d has %d staves, the expected pitches have %d to a system' % (staves[0]['page'], len(staves), k)
        for s0 in range(0, len(staves), k):
            system = staves[s0:s0 + k]
            line += 1
            # a bar line is one every staff of the system shows at the same x: a stem that happens to
            # run from the bottom line to the top line is on one staff only
            sp = system[0]['sp']
            bounds = [b for b in system[0]['bounds']
                      if all(any(abs(b - c) < 0.6 * sp for c in s['bounds']) for s in system[1:])]
            if len(bounds) < 2:
                bounds = [system[0]['x0'], system[0]['x1']]
            for b in range(len(bounds) - 1):
                # where the bar is on the page, in PDF points from the bottom left: [x0, y0, x1, y1]
                box = [round(bounds[b], 1), round(system[-1]['lines'][0], 1), round(bounds[b + 1], 1), round(system[0]['lines'][4], 1)]
                entry = {'roles': [], 'page': system[0]['page'], 'line': line, 'loose': Counter(), 'box': box,
                         'heads': [], 'small': Counter()}
                lo = None if b == 0 else bounds[b] - 0.2 * sp
                hi = None if b == len(bounds) - 2 else bounds[b + 1] - 0.2 * sp
                for s in system:
                    c = Counter()
                    for h in s['heads']:
                        if (lo is None or h['x'] >= lo) and (hi is None or h['x'] < hi):
                            c[h['midi']] += 1
                            ri = len(entry['roles'])
                            if h.get('loose'):
                                entry['loose'][(ri, h['midi'])] += 1
                            if h.get('grace'):
                                entry['small'][(ri, h['midi'])] += 1
                            entry['heads'].append((h['x'], ri, h['midi'], h.get('dia'), h.get('plain'), h.get('alter')))
                    entry['roles'].append(c)
                # the sliver between a repeat sign and the end of the line is not a bar
                if not entry['heads'] and bounds[b + 1] - bounds[b] < 3.5 * sp:
                    continue
                entry['heads'].sort()
                bars.append(entry)
    return bars, None


def printed_bars(pdf_path, staves):
    """The PDF's pitches in the shape `compare` expects: one list per staff of a system, in it one
    list per bar (the systems run on, one after another), in that the printed pitches left to right.

    `staves` is the number of staves to a system. Raises ValueError when the page does not divide
    into systems of that many staves, and NotLilyPondError when the PDF names no noteheads."""
    from .reader import NotLilyPondError, has_named_noteheads, refusal
    if not isinstance(staves, int) or staves < 1:
        raise ValueError('staves: a whole number, 1 or more')
    pdf = engraving.read_pdf(pdf_path)
    if not has_named_noteheads(pdf):
        raise NotLilyPondError(refusal(pdf_path, pdf))
    bars, problem = pdf_bars(pdf, staves)
    if problem:
        raise ValueError(problem.replace('the expected pitches have', 'you asked for'))
    out = [[] for _ in range(staves)]
    for b in bars:
        for ri in range(staves):
            out[ri].append([h[2] for h in b['heads'] if h[1] == ri])
    return out


def total(c):
    return sum(c.values())


def diff(a, b):
    """heads in a not in b, heads in b not in a (multisets)."""
    return a - b, b - a


def best_shift(pdf_all, exp_all):
    best, score = 0, -1
    for sh in (0, -12, 12, -24, 24):
        s = sum(min(v, exp_all.get(m + sh, 0)) for m, v in pdf_all.items())
        if s > score:
            best, score = sh, s
    return best


MERGE = 6


def align(P, S):
    """Needleman-Wunsch over bars. One bar on one side may equal up to MERGE on the other (a line
    break inside a bar, a pickup the two sides bar differently, a page with no bar lines).
    A pitch both sides have, in different numbers, costs less than a pitch only one side has:
    two voices sharing one head are common, a wrong note is what is being looked for.
    P, S: lists of Counter. -> list of (pi list, si list)."""
    n, m = len(P), len(S)
    INF = 10 ** 9
    cost = [[INF] * (m + 1) for _ in range(n + 1)]
    back = [[None] * (m + 1) for _ in range(n + 1)]
    cost[0][0] = 0
    tp = [total(c) for c in P]
    ts = [total(c) for c in S]

    def d(a, b):
        x, y = diff(a, b)
        v = 0.0
        for q in list(x):                   # an octave apart, one for one: an ottava bracket
            for sh in (12, -12, 24, -24):
                n = min(x.get(q, 0), y.get(q + sh, 0))
                if n:
                    x[q] -= n
                    y[q + sh] -= n
                    v += 0.6 * n
        for side in (x, y):
            for q, n in side.items():
                if n > 0:
                    v += n * (0.3 if a.get(q) and b.get(q) else 1.0)
        return v

    for i in range(n + 1):
        for j in range(m + 1):
            c = cost[i][j]
            if c >= INF:
                continue
            if i < n and j < m:
                v = c + d(P[i], S[j])
                if v < cost[i + 1][j + 1]:
                    cost[i + 1][j + 1], back[i + 1][j + 1] = v, (1, 1)
            if i < n:
                v = c + tp[i] + 1
                if v < cost[i + 1][j]:
                    cost[i + 1][j], back[i + 1][j] = v, (1, 0)
            if j < m:
                v = c + ts[j] + 1
                if v < cost[i][j + 1]:
                    cost[i][j + 1], back[i][j + 1] = v, (0, 1)
            if j < m:
                acc = Counter(P[i]) if i < n else None
                for r in range(2, MERGE + 1):
                    if i + r > n:
                        break
                    acc = acc + P[i + r - 1]
                    v = c + d(acc, S[j]) + 0.5 * (r - 1)
                    if v < cost[i + r][j + 1]:
                        cost[i + r][j + 1], back[i + r][j + 1] = v, (r, 1)
            if i < n:
                acc = Counter(S[j]) if j < m else None
                for r in range(2, MERGE + 1):
                    if j + r > m:
                        break
                    acc = acc + S[j + r - 1]
                    v = c + d(P[i], acc) + 0.5 * (r - 1)
                    if v < cost[i + 1][j + r]:
                        cost[i + 1][j + r], back[i + 1][j + r] = v, (1, r)
    pairs = []
    i, j = n, m
    while i or j:
        di, dj = back[i][j]
        pairs.append((list(range(i - di, i)), list(range(j - dj, j))))
        i, j = i - di, j - dj
    pairs.reverse()
    return pairs


def compare(pdf_path, expected):
    """Compare a PDF with the expected pitches. -> the report (see the README, "The report")."""
    ebars, nexp = expected_bars(expected)
    pdf = engraving.read_pdf(pdf_path)
    rep = {'pdf': str(pdf_path), 'creator': pdf['creator'], 'warnings': list(pdf['warnings'])}
    heads = sum(v for g, v in pdf['glyphs'].items() if g.startswith('noteheads.'))
    if not heads:
        rep.update(verdict='unread', why='the PDF names no glyphs (%s)' % (pdf['creator'] or 'no creator'))
        return rep
    k = len(ebars)
    exp_heads = sum(total(c) for bars in ebars for c in bars)
    if not exp_heads:
        raise ValueError('expected pitches: there are none')
    rep.update(pdfHeads=heads, expectedHeads=exp_heads, expectedBars=nexp, staves=k)
    pbars, problem = pdf_bars(pdf, k)
    staff_total = sum(len(p['staves']) for p in pdf['pages'])
    if problem is None and (heads > 1.6 * exp_heads or exp_heads > 1.6 * heads):
        problem = 'the PDF prints %d heads, the expected pitches are %d notes' % (heads, exp_heads)
    if problem:
        rep.update(verdict='scoring', why=problem, pdfStaves=staff_total)
        return rep

    # one octave shift per staff: a guitar part is written an octave above where it sounds
    shifts = []
    for ri in range(k):
        pa, sa = Counter(), Counter()
        for b in pbars:
            pa.update(b['roles'][ri])
        for c in ebars[ri]:
            sa.update(c)
        shifts.append(best_shift(pa, sa))
    P = []
    for b in pbars:
        c = Counter()
        for ri in range(k):
            for m, v in b['roles'][ri].items():
                c[m + shifts[ri]] += v
        P.append(c)
    S = []
    for j in range(nexp):
        c = Counter()
        for ri in range(k):
            c.update(ebars[ri][j])
        S.append(c)
    rep['octaveShift'] = shifts

    pairs = align(P, S)
    matched = 0
    recs = []
    for pi, si in pairs:
        a = sum((P[i] for i in pi), Counter())
        b = sum((S[j] for j in si), Counter())
        matched += total(a & b)
        only_pdf, only_exp = diff(a, b)
        # a note tied in from the line above carries an accidental printed there: let it be the
        # expected pitch when that is a semitone or two away
        for i in pi:
            for (ri, m), v in pbars[i]['loose'].items():
                m += shifts[ri]
                for q in sorted(only_exp):
                    if only_pdf.get(m) and only_exp.get(q) and 0 < abs(q - m) <= 2:
                        only_pdf[m] -= 1
                        only_exp[q] -= 1
        # one expected bar over several of the page (a repeat sign in the middle of a bar): an
        # accidental printed before the sign still holds after it
        if len(pi) > 1:
            said = {}
            for i in pi:
                for x, ri, m, dia, plain, alter in pbars[i]['heads']:
                    if dia is None:
                        continue
                    if not plain:
                        said[(ri, dia)] = alter
                    elif (ri, dia) in said and said[(ri, dia)] != alter:
                        m2 = m + shifts[ri]
                        q = m2 + said[(ri, dia)] - alter
                        if only_pdf.get(m2) and only_exp.get(q):
                            only_pdf[m2] -= 1
                            only_exp[q] -= 1
        only_pdf, only_exp = +only_pdf, +only_exp
        # pitches an exact octave or two apart, one for one: under an ottava bracket
        oct_pairs = 0
        for m in sorted(only_pdf):
            for sh in (12, -12, 24, -24):
                n = min(only_pdf.get(m, 0), only_exp.get(m + sh, 0))
                if n:
                    only_pdf[m] -= n
                    only_exp[m + sh] -= n
                    oct_pairs += n
        recs.append({'pi': pi, 'si': si, 'a': a, 'b': b, 'pdf': +only_pdf, 'exp': +only_exp, 'oct': oct_pairs, 'moved': Counter()})
    # Notes the two sides put on opposite sides of one bar line (grace notes drawn before it, an
    # upbeat after a repeat sign): the bar before lacks what the bar after has too many of.
    for u, w in zip(recs, recs[1:]):
        for x, y in (('exp', 'pdf'), ('pdf', 'exp')):
            mv = u[x] & w[y]
            if mv:
                u[x], w[y] = u[x] - mv, w[y] - mv
                u['moved'] += mv
                w['moved'] += mv
    # A stretch the list has and the page has not, that is the stretch just before it again: the
    # page prints a repeat sign, the list writes the repeat out.
    k0 = 0
    while k0 < len(recs):
        k1 = k0
        while k1 < len(recs) and not recs[k1]['pi'] and recs[k1]['si']:
            k1 += 1
        run = k1 - k0
        if run:
            js = [j for r in recs[k0:k1] for j in r['si']]
            if js[0] - len(js) >= 0 and all(S[j] == S[j - len(js)] for j in js):
                for r in recs[k0:k1]:
                    r['repeat'] = True
        k0 = max(k1, k0 + 1)

    same = count = octave = shifted = repeat = differs = 0
    out = []
    for r in recs:
        pi, si, a, b = r['pi'], r['si'], r['a'], r['b']
        where = {'bar': (si[0] + 1) if si else None, 'page': pbars[pi[0]]['page'] if pi else None,
                 'line': pbars[pi[0]]['line'] if pi else None, 'box': pbars[pi[0]]['box'] if pi else None}
        if r.get('repeat'):
            repeat += 1
            where.update(kind='repeat')
        elif not r['pdf'] and not r['exp']:
            if r['moved']:
                shifted += 1
                where.update(kind='shifted', printed=[name(m) for m in sorted(r['moved'].elements())], expected=[])
            elif r['oct']:
                octave += 1
                where.update(kind='octave', notes=r['oct'])
            else:
                same += 1
                continue
        elif pi and si and all(a.get(m) and b.get(m) for m in list(r['pdf']) + list(r['exp'])):
            # every pitch is on both sides, in different numbers: two voices on one head, a unison
            # printed twice
            count += 1
            where.update(kind='count', pdf=total(a), expected=total(b))
        else:
            differs += 1
            where.update(kind='differs' if (pi and si) else ('pdf-only' if pi else 'expected-only'),
                         printed=[name(m) for m in sorted(r['pdf'].elements())],
                         expected=[name(m) for m in sorted(r['exp'].elements())])
            small = Counter()
            for i in pi:
                for (ri, m), v in pbars[i]['small'].items():
                    small[m + shifts[ri]] += v
            if r['pdf'] and not r['exp'] and not (r['pdf'] - small):
                where['small'] = True       # only small notes (an ornament written out) are missing
        out.append(where)
    rep.update(pdfBars=len(P), same=same, count=count, octave=octave, shifted=shifted, repeat=repeat, differs=differs, bars=out,
               agreement=round(2.0 * matched / max(1, sum(total(c) for c in P) + sum(total(c) for c in S)), 4))
    if any('ottava' in w for w in pdf['warnings']):
        rep['warnings'].append('an ottava bracket is printed: bars under it will show an octave apart')
    rep['verdict'] = 'match' if differs == 0 else 'differs'
    return rep


def describe(rep):
    """The report as lines of text: the verdict, then one line for every bar that is not `same`."""
    v = rep['verdict']
    if v in ('match', 'differs'):
        lines = ['%s  %d bars: %d same, %d count, %d octave, %d shifted, %d repeat, %d differ  (agreement %.1f%%)' % (
            v, rep['expectedBars'], rep['same'], rep['count'], rep['octave'], rep['shifted'], rep['repeat'],
            rep['differs'], 100 * rep['agreement'])]
    else:
        lines = ['%s  %s' % (v, rep.get('why', ''))]
    for b in rep.get('bars') or []:
        at = 'bar %s (page %s, line %s)' % (b['bar'], b['page'], b['line'])
        if b['kind'] == 'shifted':
            lines.append('  %s: %s on the other side of the bar line' % (at, ' '.join(b['printed'])))
        elif b['kind'] == 'repeat':
            lines.append('  bar %s: the bars before it again (the page prints a repeat sign)' % b['bar'])
        elif b['kind'] == 'octave':
            lines.append('  %s: %d notes printed an octave from where they sound (ottava)' % (at, b['notes']))
        elif b['kind'] == 'count':
            lines.append('  %s: same pitches, %d printed heads, %d expected notes' % (at, b['pdf'], b['expected']))
        else:
            lines.append('  %s: printed only %s | expected only %s%s' % (
                at, ' '.join(b['printed']) or '-', ' '.join(b['expected']) or '-',
                '  (small notes)' if b.get('small') else ''))
    for w in rep.get('warnings') or []:
        lines.append('  warning: ' + w)
    return lines
