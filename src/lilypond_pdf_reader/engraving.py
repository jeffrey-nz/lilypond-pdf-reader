"""
The reading itself: the music in a LilyPond-made PDF, exactly, with no image recognition.

A LilyPond PDF draws its music as text in the Emmentaler font, and each font's /Encoding
/Differences table names every glyph: noteheads.s2, accidentals.sharp, clefs.G, rests.2 ...
The staff lines, bar lines and ledger lines are plain filled or stroked paths. So the page says,
to a hundredth of a point, which symbol sits where, and a notehead's height on its staff is its
pitch.

    read_pdf(path) -> {creator, pages:[{staves:[Staff]}], warnings:[...]}

A Staff is five lines, its bar boundaries, and its heads in reading order, each already a MIDI
pitch: the clef in force (clef changes included), the key signature printed at the start of the
line, and the accidentals earlier in the bar are all applied here, so a caller never has to know
how notation spells a pitch.

What this does NOT read, on purpose: durations (stems, flags, beams and dots are not interpreted),
ottava brackets (the heads under one are an octave off) and anything in a PDF that has no glyph
names (a scan, abcm2ps, dvips): read_pdf says so in `warnings`.

This module is the internal reading, with every working field left in. The documented result is
lilypond_pdf_reader.read_pdf.
"""
from __future__ import annotations

import math
import re
from collections import defaultdict

from pypdf import PdfReader
from pypdf.generic import ContentStream

IDENT = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def mul(m, n):
    """m applied first, then n (PDF row-vector convention)."""
    a, b, c, d, e, f = m
    A, B, C, D, E, F = n
    return (a * A + b * C, a * B + b * D, c * A + d * C, c * B + d * D, e * A + f * C + E, e * B + f * D + F)


def apply(m, x, y):
    return (m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5])


def _num(x):
    try:
        return float(x)
    except Exception:
        return 0.0


def _font_table(font):
    """code -> glyph name from /Encoding /Differences, and code -> advance width (1/1000 em)."""
    names, widths = {}, {}
    enc = font.get('/Encoding')
    if enc is not None:
        enc = enc.get_object()
        if hasattr(enc, 'get') and '/Differences' in enc:
            code = 0
            for it in enc['/Differences']:
                if isinstance(it, int):
                    code = it
                else:
                    names[code] = str(it)[1:]
                    code += 1
    first = font.get('/FirstChar')
    ws = font.get('/Widths')
    if first is not None and ws is not None:
        for i, w in enumerate(ws.get_object()):
            widths[int(first) + i] = _num(w)
    return names, widths


MUSIC_FONT = re.compile(r'emmentaler|feta|parmesan', re.I)


def page_primitives(reader, page):
    """Every music glyph and every painted path on a page, in page points.

    glyphs: {name, x, y, size}     (the glyph's origin; size = the font size as drawn)
    paths:  {x0, y0, x1, y1, lw, curves}   (bounding box of one painted path; lw = stroke width, 0 if filled)
    """
    fonts = {}
    res = page.get('/Resources') or {}
    for key, f in (res.get('/Font') or {}).items():
        f = f.get_object()
        base = str(f.get('/BaseFont') or '')
        names, widths = _font_table(f)
        fonts[key] = (base, names, widths, bool(MUSIC_FONT.search(base)))

    glyphs, paths, xobjects = [], [], 0
    ctm, stack = IDENT, []
    lw = 1.0
    tm = tlm = IDENT
    font, size, tc, tw, tz, tl = None, 0.0, 0.0, 0.0, 1.0, 0.0
    pts, curves, cur = [], False, None

    def show(bs):
        nonlocal tm
        base, names, widths, music = fonts.get(font, ('', {}, {}, False))
        for b in bs:
            if music:
                x, y = apply(mul(tm, ctm), 0.0, 0.0)
                scale = math.hypot(ctm[0], ctm[1]) * math.hypot(tm[0], tm[1])
                glyphs.append({'name': names.get(b, 'code%d' % b), 'x': x, 'y': y, 'size': size * scale})
            adv = (widths.get(b, 0.0) / 1000.0 * size + tc + (tw if b == 32 else 0.0)) * tz
            tm = mul((1, 0, 0, 1, adv, 0), tm)

    def raw(s):
        ob = getattr(s, 'original_bytes', None)
        if ob is not None:
            return ob
        return s if isinstance(s, bytes) else str(s).encode('latin-1', 'replace')

    for operands, op in ContentStream(page.get_contents(), reader).operations:
        if op == b'q':
            stack.append((ctm, lw))
        elif op == b'Q':
            if stack:
                ctm, lw = stack.pop()
        elif op == b'cm':
            ctm = mul(tuple(_num(v) for v in operands[:6]), ctm)
        elif op == b'w':
            lw = _num(operands[0])
        elif op == b'm':
            cur = (_num(operands[0]), _num(operands[1]))
            pts.append(apply(ctm, *cur))
        elif op == b'l':
            cur = (_num(operands[0]), _num(operands[1]))
            pts.append(apply(ctm, *cur))
        elif op in (b'c', b'v', b'y'):
            curves = True
            vals = [_num(v) for v in operands]
            for i in range(0, len(vals) - 1, 2):
                pts.append(apply(ctm, vals[i], vals[i + 1]))
        elif op == b're':
            x, y, w, h = (_num(v) for v in operands[:4])
            for px, py in ((x, y), (x + w, y), (x + w, y + h), (x, y + h)):
                pts.append(apply(ctm, px, py))
        elif op in (b'S', b's', b'f', b'F', b'f*', b'B', b'B*', b'b', b'b*', b'n'):
            if pts and op != b'n':
                xs = [p[0] for p in pts]
                ys = [p[1] for p in pts]
                stroke = op in (b'S', b's', b'B', b'B*', b'b', b'b*')
                paths.append({'x0': min(xs), 'y0': min(ys), 'x1': max(xs), 'y1': max(ys),
                              'lw': lw * math.hypot(ctm[0], ctm[1]) if stroke else 0.0, 'curves': curves})
            pts, curves = [], False
        elif op == b'BT':
            tm = tlm = IDENT
        elif op == b'Tf':
            font, size = operands[0], _num(operands[1])
        elif op == b'Tc':
            tc = _num(operands[0])
        elif op == b'Tw':
            tw = _num(operands[0])
        elif op == b'Tz':
            tz = _num(operands[0]) / 100.0
        elif op == b'TL':
            tl = _num(operands[0])
        elif op == b'Tm':
            tm = tlm = tuple(_num(v) for v in operands[:6])
        elif op in (b'Td', b'TD'):
            tx, ty = _num(operands[0]), _num(operands[1])
            if op == b'TD':
                tl = -ty
            tm = tlm = mul((1, 0, 0, 1, tx, ty), tlm)
        elif op == b'T*':
            tm = tlm = mul((1, 0, 0, 1, 0, -tl), tlm)
        elif op == b'Tj':
            show(raw(operands[0]))
        elif op == b"'":
            tm = tlm = mul((1, 0, 0, 1, 0, -tl), tlm)
            show(raw(operands[0]))
        elif op == b'"':
            tw, tc = _num(operands[0]), _num(operands[1])
            tm = tlm = mul((1, 0, 0, 1, 0, -tl), tlm)
            show(raw(operands[2]))
        elif op == b'TJ':
            for it in operands[0]:
                if isinstance(it, (int, float)) or it.__class__.__name__ in ('FloatObject', 'NumberObject'):
                    tm = mul((1, 0, 0, 1, -_num(it) / 1000.0 * size * tz, 0), tm)
                else:
                    show(raw(it))
        elif op == b'Do':
            xobjects += 1
    return glyphs, paths, xobjects


# ---------------------------------------------------------------------------------------------
# Staves

def find_staves(paths):
    """Groups of five evenly spaced horizontal lines of one length. -> [{x0,x1,lines:[y low..high],sp}]"""
    horiz = []
    for p in paths:
        w, h = p['x1'] - p['x0'], p['y1'] - p['y0']
        thick = max(h, p['lw'])
        if w > 40 and h < 0.6 and thick < 1.2 and not p['curves']:
            horiz.append((round(p['x0'], 0), round(p['x1'], 0), (p['y0'] + p['y1']) / 2))
    by_span = defaultdict(list)
    for x0, x1, y in horiz:
        by_span[(x0, x1)].append(y)
    # merge spans that differ by a point (a line drawn as stroke and as fill)
    staves = []
    for (x0, x1), ys in by_span.items():
        ys = sorted(set(round(y, 2) for y in ys))
        merged = []
        for y in ys:
            if merged and y - merged[-1] < 0.5:
                continue
            merged.append(y)
        i = 0
        while i + 4 < len(merged) + 0:
            run = merged[i:i + 5]
            gaps = [run[k + 1] - run[k] for k in range(4)]
            sp = sum(gaps) / 4
            if 2.0 < sp < 12.0 and max(abs(g - sp) for g in gaps) < 0.08 * sp + 0.05:
                # a sixth line at the same spacing means tablature, not a staff
                six = i + 5 < len(merged) and abs((merged[i + 5] - run[4]) - sp) < 0.08 * sp + 0.05
                if six:
                    j = i + 5
                    while j + 1 < len(merged) and abs((merged[j + 1] - merged[j]) - sp) < 0.08 * sp + 0.05:
                        j += 1
                    i = j + 1
                    continue
                staves.append({'x0': x0, 'x1': x1, 'lines': run, 'sp': sp})
                i += 5
            else:
                i += 1
    staves.sort(key=lambda s: (-s['lines'][4], s['x0']))
    return staves


def find_barlines(paths, staff, heads=()):
    """x of each bar line on a staff: a thin upright path whose ends meet the staff's outer lines.

    A stem can do the same (a chord on ledger lines above, its stem drawn down through the whole
    staff), so an upright that ENDS at a notehead is a stem: `heads` are the page's noteheads."""
    sp = staff['sp']
    bottom, top = staff['lines'][0], staff['lines'][4]
    xs = []
    for p in paths:
        w, h = p['x1'] - p['x0'], p['y1'] - p['y0']
        if p['curves'] or max(w, p['lw']) > 0.9 * sp or h < 3.5 * sp:
            continue
        x = (p['x0'] + p['x1']) / 2
        if x < staff['x0'] - sp or x > staff['x1'] + sp:
            continue
        # spans this staff exactly, or runs through it as part of a system-high line
        covers = p['y0'] <= bottom + 0.2 * sp and p['y1'] >= top - 0.2 * sp
        starts = abs(p['y0'] - bottom) < 0.25 * sp or p['y0'] < bottom - 1.5 * sp
        ends = abs(p['y1'] - top) < 0.25 * sp or p['y1'] > top + 1.5 * sp
        if covers and starts and ends:
            stem = any((abs(h['x'] - x) < 0.3 * sp or 0.9 * sp < x - h['x'] < 1.65 * sp)
                       and (abs(h['y'] - p['y0']) < 0.7 * sp or abs(h['y'] - p['y1']) < 0.7 * sp) for h in heads)
            if not stem:
                xs.append(x)
    xs.sort()
    merged = []
    for x in xs:
        if merged and x - merged[-1] < 1.6 * sp:   # double bar, repeat sign: one boundary
            merged[-1] = x
            continue
        merged.append(x)
    return merged


# ---------------------------------------------------------------------------------------------
# Pitch

LETTER_SEMIS = [0, 2, 4, 5, 7, 9, 11]          # C D E F G A B
SHARP_ORDER = [3, 0, 4, 1, 5, 2, 6]            # F C G D A E B (letter indexes)
FLAT_ORDER = [6, 2, 5, 1, 4, 0, 3]             # B E A D G C F

# clef glyph -> (diatonic number of the line the glyph sits on). Diatonic number = 7*octave + letter,
# C4 = 28 (octave 4, letter 0).
CLEF_REF = {'G': 7 * 4 + 4, 'F': 7 * 3 + 3, 'C': 7 * 4 + 0}


def acc_value(name):
    """accidentals.* glyph -> semitones, or None when it is not a plain accidental."""
    n = name.split('.', 1)[1] if '.' in name else name
    table = {
        'sharp': 1, 'flat': -1, 'natural': 0, 'doublesharp': 2, 'flatflat': -2,
        '2': 1, 'M2': -1, '0': 0, '4': 2, 'M4': -2,            # LilyPond 2.8–2.10 names
        'rightparen': None, 'leftparen': None,
    }
    return table.get(n, None)


def diatonic_to_midi(dia, alter):
    octave, letter = divmod(dia, 7)
    return 12 * (octave + 1) + LETTER_SEMIS[letter] + alter


def read_staff(staff, glyphs, paths, force_key=None):
    """Fill staff['heads'], staff['bars'] (x boundaries) and staff['notes'] per bar."""
    sp = staff['sp']
    bottom, top = staff['lines'][0], staff['lines'][4]
    half = sp / 2.0

    def step_of(y):                     # 0 = bottom line, 8 = top line
        return (y - bottom) / half

    inside = [g for g in glyphs if staff['x0'] - 3 * sp <= g['x'] <= staff['x1'] + 2 * sp and g['staff'] is staff]
    bars = find_barlines(paths, staff, [g for g in glyphs if g['name'].startswith('noteheads.')])
    # bar boundaries: the staff's left edge, then every bar line right of the opening one
    bounds = [staff['x0']] + [x for x in bars if x > staff['x0'] + 1.5 * sp]
    if not bounds or bounds[-1] < staff['x1'] - 2 * sp:
        bounds.append(staff['x1'])
    staff['bounds'] = bounds

    clefs = sorted((g for g in inside if g['name'].startswith('clefs.')), key=lambda g: g['x'])
    heads = sorted((g for g in inside if g['name'].startswith('noteheads.')), key=lambda g: g['x'])
    accs = sorted((g for g in inside if g['name'].startswith('accidentals.') and acc_value(g['name']) is not None),
                  key=lambda g: g['x'])
    first_head_x = heads[0]['x'] if heads else staff['x1']

    def clef_at(x):
        cur = None
        for c in clefs:
            if c['x'] <= x + 0.2 * sp:
                cur = c
        if cur is None and clefs:
            cur = clefs[0]
        return cur

    def clef_ref(c):
        """(diatonic number at step 0, octave shift in semitones) for a clef glyph."""
        if c is None:
            return CLEF_REF['G'] - 2, 0
        kind = c['name'].split('.')[1].split('_')[0]
        if kind not in CLEF_REF:
            return None, 0
        line_step = int(round(step_of(c['y'])))
        return CLEF_REF[kind] - line_step, c.get('octave', 0)

    # key signature: the run of accidentals that follows the opening clef, in signature order
    # (sharps F C G D A E B, flats B E A D G C F) and set close together. The order and the spacing
    # are what tell it from an accidental on the first note, which can sit just as near the clef.
    open_clef = clefs[0] if clefs else None
    base0, _ = clef_ref(open_clef)
    keysig, key_accs = {}, []
    if base0 is not None and open_clef is not None:
        after = [a for a in accs if open_clef['x'] < a['x'] < first_head_x]
        order, prev_x = None, open_clef['x']
        # the line after a key change opens with naturals cancelling the old signature: step over them
        cancels = 0
        while cancels < len(after) and acc_value(after[cancels]['name']) == 0 \
                and after[cancels]['x'] - prev_x <= (5.5 if cancels == 0 else 1.9) * sp \
                and not any(0 < h['x'] - after[cancels]['x'] < 3.0 * sp and abs(h['y'] - after[cancels]['y']) < 0.25 * sp for h in heads):
            prev_x = after[cancels]['x']
            cancels += 1
        if cancels and not (cancels < len(after) and acc_value(after[cancels]['name']) in (1, -1)
                            and after[cancels]['x'] - prev_x <= 1.9 * sp):
            cancels, prev_x = 0, open_clef['x']      # naturals with no signature after them: notes' own
        after = after[cancels:]
        for n, a in enumerate(after):
            v = acc_value(a['name'])
            letter = (base0 + int(round(step_of(a['y'])))) % 7
            if v not in (1, -1) or a['x'] - prev_x > (5.5 if n == 0 and not cancels else 1.9) * sp:
                break
            if force_key is not None and n >= force_key:
                break
            # hard against a head on its own line or space: that note's accidental, not the key's
            hard = [h for h in heads if 0 < h['x'] - a['x'] < 1.7 * sp and abs(h['y'] - a['y']) < 0.25 * sp]
            if force_key is None and hard:
                # the signs before it that stand against heads of the same chord are that chord's
                # too (a chord's accidentals are staggered to its left)
                while key_accs and any(abs(h['x'] - hard[0]['x']) < 0.3 * sp and abs(h['y'] - key_accs[-1]['y']) < 0.25 * sp
                                       and h['x'] - key_accs[-1]['x'] < 3.0 * sp for h in heads):
                    gone = key_accs.pop()
                    keysig.pop((base0 + int(round(step_of(gone['y'])))) % 7, None)
                break
            if order is None:
                order = SHARP_ORDER if v == 1 else FLAT_ORDER
            if (v == 1) != (order is SHARP_ORDER) or n >= 7 or order[n] != letter:
                break
            keysig[letter] = v
            key_accs.append(a)
            prev_x = a['x']
    staff['keysig'] = keysig
    note_accs = [a for a in accs if a not in key_accs]

    def bar_of(x):
        for i in range(len(bounds) - 1):
            if x < bounds[i + 1] - 0.2 * sp:
                return i
        return max(0, len(bounds) - 2)

    changes = []            # (x, keysig dict)

    def keysig_at(x):
        ks = keysig
        for cx, k in changes:
            if cx <= x:
                ks = k
        return ks

    # mid-line key changes: a run of accidentals right after a bar line with no head close by
    for i in range(1, len(bounds) - 1):
        bx = bounds[i]
        run = []
        for a in note_accs:
            if a['x'] <= bx - 0.5 * sp:
                continue
            if a['x'] - (run[-1]['x'] if run else bx) > (3.0 if not run else 1.9) * sp:
                break
            run.append(a)
        if not run:
            continue
        # A signature stands clear of the music: a sign hard against a head on its own line or
        # space is that note's accidental, and so is the rest of its group (a chord's accidentals
        # are staggered to the left of it).
        if any(0 < h['x'] - a['x'] < 1.7 * sp and abs(h['y'] - a['y']) < 0.25 * sp for a in run for h in heads):
            continue
        after = [h['x'] for h in heads if h['x'] > run[-1]['x']]
        if after and min(after) - run[-1]['x'] < 1.5 * sp:
            continue
        c = clef_at(run[0]['x'])
        b, _ = clef_ref(c)
        if b is None:
            continue
        ks, letters, vals = {}, [], set()
        for a in run:
            v = acc_value(a['name'])
            letter = (b + int(round(step_of(a['y'])))) % 7
            if v == 0:
                continue                 # naturals cancelling the old signature
            ks[letter] = v
            letters.append(letter)
            vals.add(v)
        # a signature is sharps in the order F C G D A E B or flats in the order B E A D G C F, nothing
        # else: two staggered accidentals of a chord are not one
        order = SHARP_ORDER if vals == {1} else FLAT_ORDER if vals == {-1} else None
        if letters and (order is None or letters != order[:len(letters)]):
            continue
        if not letters and (not keysig or len(run) != len(keysig_at(run[0]['x']))):
            continue                     # naturals alone change the key only when they cancel all of it
        changes.append((run[0]['x'], ks))
        note_accs = [a for a in note_accs if a not in run]

    curves = [p for p in paths if p['curves'] and (p['y1'] - p['y0']) < 1.6 * sp and (p['x1'] - p['x0']) > 1.2 * sp
              and p['y1'] > bottom - 8 * sp and p['y0'] < top + 8 * sp]
    notes = [[] for _ in range(max(1, len(bounds) - 1))]
    out_heads = []
    state_bar, state = -1, {}
    events = sorted([('a', a['x'], a) for a in note_accs] + [('h', h['x'], h) for h in heads], key=lambda e: (e[1], e[0]))
    pending = []            # accidentals waiting for their head: (x, step, value)
    for kind, x, g in events:
        if kind == 'a':
            pending.append((x, int(round(step_of(g['y']))), acc_value(g['name'])))
            continue
        b = bar_of(x)
        if b != state_bar:
            state_bar, state = b, {}
        step_f = step_of(g['y'])
        step = int(round(step_f))
        base, octave = clef_ref(clef_at(x))
        if base is None:
            continue
        dia = base + step
        # an accidental just left of this head on the same line or space is this note's
        mine = [p for p in pending if p[1] == step and 0 < x - p[0] < 6.0 * sp]
        if mine:
            state[dia] = mine[-1][2]
            pending = [p for p in pending if p not in mine]
        pending = [p for p in pending if x - p[0] < 7 * sp]
        alter = state.get(dia, keysig_at(x).get(dia % 7, 0))
        loose = False
        if not mine and dia not in state:
            # A note tied over a bar line keeps its accidental without printing it again. A tie is a
            # shallow curve that ends at this head and begins at a head on the same line or space.
            for c in curves:
                if not (x - 1.8 * sp <= c['x1'] <= x + 1.4 * sp and c['x0'] < x - 1.5 * sp
                        and abs((c['y0'] + c['y1']) / 2 - g['y']) < 1.7 * sp):
                    continue
                src = [h for h in out_heads if h['step'] == step and h['bar'] != b
                       and h['x'] + 0.2 * sp < c['x0'] < h['x'] + 2.6 * sp]
                if src:
                    alter = src[-1]['alter']
                    break
                if c['x0'] < first_head_x - 0.5 * sp or c['x0'] < staff['x0'] + 12 * sp and not any(h['x'] < x for h in out_heads):
                    loose = True            # the tie comes from the line above: its pitch is set there
        midi = diatonic_to_midi(dia, alter) + octave
        grace = g['size'] < 0.82 * staff['size'] if staff.get('size') else False
        h = {'x': round(x, 2), 'step': step, 'off': round(step_f - step, 2), 'midi': midi, 'bar': b, 'grace': grace,
             'alter': alter, 'loose': loose, 'dia': dia, 'plain': not mine and dia not in state,
             'head': g['name'].split('.', 1)[1]}
        out_heads.append(h)
        notes[b].append(midi)
    staff['heads'] = out_heads
    staff['notes'] = notes
    staff['clefs'] = [c['name'].split('.', 1)[1] + ('' if not c.get('octave') else '%+d' % c['octave']) for c in clefs]
    return staff


def read_pdf(path):
    reader = PdfReader(path)
    meta = reader.metadata or {}
    out = {'creator': str(meta.get('/Creator') or ''), 'producer': str(meta.get('/Producer') or ''),
           'pages': [], 'warnings': [], 'glyphs': defaultdict(int)}
    named = False
    all_staves = []
    for pno, page in enumerate(reader.pages):
        glyphs, paths, xobjects = page_primitives(reader, page)
        if xobjects:
            out['warnings'].append('page %d: %d form XObject(s) not read' % (pno + 1, xobjects))
        for g in glyphs:
            out['glyphs'][g['name']] += 1
            if g['name'].startswith('noteheads.'):
                named = True
        staves = find_staves(paths)
        # Each glyph belongs to the staff whose band it is nearest. A notehead outside every band is
        # different: between two staves it belongs to the one whose LEDGER LINES reach it (a bass
        # note written high sits nearer the treble staff than its own), and a head with no ledger
        # line at all is not music (the note in a metronome mark).
        short = [p for p in paths if not p['curves'] and (p['y1'] - p['y0']) < 1.0
                 and 3.0 < (p['x1'] - p['x0']) < 40.0]

        def has_ledger(s, g):
            sp = s['sp']
            step = (g['y'] - s['lines'][0]) / (sp / 2.0)
            if -1.5 < step < 9.5:
                return True
            y = s['lines'][0] + (10 if step > 0 else -2) * sp / 2.0
            return any(abs((p['y0'] + p['y1']) / 2 - y) < 0.2 * sp and p['x0'] - 0.5 * sp <= g['x'] + 0.6 * sp
                       and g['x'] <= p['x1'] + 0.3 * sp for p in short)

        dropped = 0
        for g in glyphs:
            cands = []
            for s in staves:
                if not (s['x0'] - 3 * s['sp'] <= g['x'] <= s['x1'] + 2 * s['sp']):
                    continue
                lo, hi = s['lines'][0], s['lines'][4]
                d = 0.0 if lo <= g['y'] <= hi else min(abs(g['y'] - lo), abs(g['y'] - hi))
                cands.append((d, id(s), s))
            cands.sort(key=lambda c: c[0])
            g['staff'] = None
            if g['name'].startswith('noteheads.'):
                for d, _, s in cands:
                    on_grid = abs((g['y'] - s['lines'][0]) / (s['sp'] / 2.0) - round((g['y'] - s['lines'][0]) / (s['sp'] / 2.0))) < 0.06
                    if d < 14 * s['sp'] and on_grid and has_ledger(s, g):
                        g['staff'] = s
                        break
                if g['staff'] is None:
                    dropped += 1
            elif cands and cands[0][0] < 7.5 * cands[0][2]['sp']:
                g['staff'] = cands[0][2]
        # an accidental goes with the head it stands before
        heads_all = [g for g in glyphs if g['name'].startswith('noteheads.') and g['staff'] is not None]
        for g in glyphs:
            if not g['name'].startswith('accidentals.'):
                continue
            near = [h for h in heads_all if 0 < h['x'] - g['x'] < 6.0 * h['staff']['sp'] and abs(h['y'] - g['y']) < 0.25 * h['staff']['sp']]
            if near:
                g['staff'] = min(near, key=lambda h: h['x'] - g['x'])['staff']
        if dropped:
            out['notMusic'] = out.get('notMusic', 0) + dropped
        # font size of a staff = the commonest notehead size on it
        for s in staves:
            sizes = defaultdict(int)
            for g in glyphs:
                if g['staff'] is s and g['name'].startswith('noteheads.'):
                    sizes[round(g['size'], 1)] += 1
            s['size'] = max(sizes, key=sizes.get) if sizes else 0
        # octave marks on clefs: an "8" (a text glyph, eight) just below or above a clef
        for g in glyphs:
            if g['staff'] is None or not g['name'].startswith('clefs.'):
                continue
            s = g['staff']
            for e in glyphs:
                if e['name'] in ('eight', 'code56') and abs(e['x'] - g['x']) < 2.5 * s['sp'] and e is not g:
                    if e['y'] < s['lines'][0] - 0.5 * s['sp']:
                        g['octave'] = -12
                    elif e['y'] > s['lines'][4] + 0.5 * s['sp']:
                        g['octave'] = 12
        for s in staves:
            read_staff(s, glyphs, paths)
            s['page'] = pno + 1
            s['_glyphs'], s['_paths'] = glyphs, paths
            all_staves.append(s)
        if any(g['name'].startswith('scripts.') and 'ottava' in g['name'] for g in glyphs):
            out['warnings'].append('page %d: ottava' % (pno + 1))
        out['pages'].append({'staves': staves, 'stray_heads': dropped})
    # A key signature is the same on the lines around it. A staff whose signature differs from the
    # two staves before AND the two after, which all agree, has been misread (its first note's
    # accidental taken for a signature, or the reverse): read it again with theirs.
    sigs = [tuple(sorted(s['keysig'].items())) for s in all_staves]
    for i in range(len(all_staves)):
        around = [sigs[j] for j in (i - 2, i - 1, i + 1, i + 2) if 0 <= j < len(sigs)]
        # the staves two away count too: a score that prints the signature on one staff of each
        # pair (it happens) alternates, and is not a misreading
        inner = 0 < i < len(all_staves) - 1
        mine, theirs = set(sigs[i]), set(around[0]) if around else set()
        # at the first or last staff there is only one side to judge by: correct it only when it is
        # the neighbours' signature with a sign dropped or one sign too many
        edge_ok = len(around) >= 2 and (mine < theirs or (theirs < mine and len(mine) == len(theirs) + 1))
        if len(set(around)) == 1 and around[0] != sigs[i] and (inner or edge_ok):
            s = all_staves[i]
            read_staff(s, s['_glyphs'], s['_paths'], force_key=len(around[0]))
            out['rereadKey'] = out.get('rereadKey', 0) + 1
    for s in all_staves:
        s.pop('_glyphs', None)
        s.pop('_paths', None)
    if not named:
        out['warnings'].append('no named noteheads: not a LilyPond PDF (creator %r)' % out['creator'])
    out['glyphs'] = dict(out['glyphs'])
    return out
