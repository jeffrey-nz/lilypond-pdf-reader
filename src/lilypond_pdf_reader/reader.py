"""
The documented result: engraving.read_pdf's reading, with its working fields left out and the
rest named in full.
"""
from __future__ import annotations

from . import engraving

LETTERS = 'CDEFGAB'


class NotLilyPondError(ValueError):
    """The PDF names no noteheads, so nothing in it can be read exactly."""


def has_named_noteheads(raw):
    return any(name.startswith('noteheads.') for name in raw['glyphs'])


def refusal(path, raw):
    return ('%s: no named noteheads. This reader works only on a PDF made by LilyPond with the '
            'Emmentaler music font embedded; this one (creator %r, producer %r) is a scan, comes '
            'from another engraver, or has had its fonts converted to outlines, and it is not '
            'read at all rather than read wrongly.' % (path, raw['creator'], raw['producer']))


def _staff(s, number):
    return {
        'page': s['page'],
        'staff': number,
        'x0': s['x0'],
        'x1': s['x1'],
        'lines': [round(y, 2) for y in s['lines']],
        'staffSpace': round(s['sp'], 3),
        'clefs': list(s['clefs']),
        'keySignature': {LETTERS[letter]: v for letter, v in s['keysig'].items()},
        'barLines': [round(x, 2) for x in s['bounds']],
        'bars': [list(bar) for bar in s['notes']],
        'heads': [{
            'x': h['x'],
            'bar': h['bar'],
            'midi': h['midi'],
            'step': h['step'],
            'alter': h['alter'],
            'accidental': not h['plain'],
            'grace': h['grace'],
            'head': h['head'],
            'tieFromPreviousLine': h['loose'],
        } for h in s['heads']],
    }


def read_pdf(path, strict=True):
    """Read the music out of a LilyPond-made PDF. -> the reading (see the README, "The reading").

    A PDF with no named noteheads raises NotLilyPondError. With strict=False it is returned
    instead, with the reason in `warnings` and whatever staff lines were found holding no notes.
    """
    raw = engraving.read_pdf(path)
    if strict and not has_named_noteheads(raw):
        raise NotLilyPondError(refusal(path, raw))
    return {
        'creator': raw['creator'],
        'producer': raw['producer'],
        'warnings': list(raw['warnings']),
        'strayHeads': raw.get('notMusic', 0),
        'keySignaturesReread': raw.get('rereadKey', 0),
        'glyphs': dict(sorted(raw['glyphs'].items())),
        'pages': [{'page': n + 1, 'staves': [_staff(s, i + 1) for i, s in enumerate(page['staves'])]}
                  for n, page in enumerate(raw['pages'])],
    }
