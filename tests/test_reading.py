"""
The reader against fixtures engraved with LilyPond 2.24.4 from the .ly files beside them. Each
expected pitch below is written by hand from the .ly source, never taken from the reader.
"""
import json

import pytest

from conftest import fixture
from lilypond_pdf_reader import NotLilyPondError, engraving, read_pdf


@pytest.fixture(scope='module')
def reading():
    return read_pdf(fixture('reading.pdf'))


@pytest.fixture(scope='module')
def clefs():
    return read_pdf(fixture('clefs.pdf'))


@pytest.fixture(scope='module')
def trio():
    return read_pdf(fixture('trio.pdf'))


def staves(r):
    return [s for p in r['pages'] for s in p['staves']]


# ---- reading.pdf: one of each thing the reader has to get right ------------------------------

def test_two_staves_on_the_page(reading):
    assert len(reading['pages']) == 1
    assert [(s['page'], s['staff']) for s in staves(reading)] == [(1, 1), (1, 2)]


def test_creator_is_reported(reading):
    assert reading['creator'].startswith('LilyPond')
    assert reading['warnings'] == []


def test_key_signature_read_on_both_staves(reading):
    assert [s['keySignature'] for s in staves(reading)] == [{'F': 1, 'C': 1}, {'F': 1, 'C': 1}]


def test_key_signature_in_the_internal_reading():
    raw = engraving.read_pdf(fixture('reading.pdf'))
    assert all(s['keysig'] == {3: 1, 0: 1} for s in raw['pages'][0]['staves'])


def test_the_metronome_marks_note_is_not_music(reading):
    assert reading['strayHeads'] == 1
    assert sum(len(s['heads']) for s in staves(reading)) == sum(
        n for g, n in reading['glyphs'].items() if g.startswith('noteheads.')) - 1


def test_the_bass_staff_changes_clef_and_changes_back(reading):
    assert staves(reading)[1]['clefs'] == ['F', 'G_change', 'F_change']
    assert staves(reading)[1]['bars'][3] == [64, 68, 71]        # read in the treble clef
    assert staves(reading)[1]['bars'][5] == [50, 57, 62]        # and in the bass clef again


def test_the_note_tied_over_the_bar_line_keeps_its_sharp(reading):
    treble = [h['midi'] for h in staves(reading)[0]['heads']]
    assert treble[5:7] == [80, 80]
    first, second = staves(reading)[0]['heads'][5:7]
    assert (first['bar'], first['accidental']) == (2, True)
    assert (second['bar'], second['accidental'], second['alter']) == (3, False, 1)


def test_ledger_lines_above_and_below(reading):
    assert 84 in [h['midi'] for h in staves(reading)[0]['heads']]
    assert 38 in [h['midi'] for h in staves(reading)[1]['heads']]


def test_every_bar_of_the_page(reading):
    upper, lower = staves(reading)
    assert [sorted(b) for b in upper['bars']] == [
        [69], [74, 78, 79, 81], [80], [80, 81, 83], [74, 74, 76, 78, 81],
        [74, 76, 78],           # printed pitch: these sound an octave higher, under the ottava bracket
        [84]]
    assert [sorted(b) for b in lower['bars']] == [[], [50], [40, 47, 52], [64, 68, 71], [38, 45], [50, 57, 62], [38]]
    assert len(upper['barLines']) == len(upper['bars']) + 1


def test_the_grace_note_is_marked_small(reading):
    graces = [h for h in staves(reading)[0]['heads'] if h['grace']]
    assert [(h['midi'], h['bar']) for h in graces] == [(76, 4)]


def test_head_shapes_are_reported_not_interpreted(reading):
    heads = staves(reading)[0]['heads']
    assert heads[0]['head'] == 's2'         # a quarter note: a filled head
    assert heads[5]['head'] == 's1'         # a dotted half note: an open head, and no dot in the reading
    assert set(heads[0]) == {'x', 'bar', 'midi', 'step', 'alter', 'accidental', 'grace', 'head', 'tieFromPreviousLine'}


def test_the_reading_is_json(reading):
    assert json.loads(json.dumps(reading)) == reading


# ---- clefs.pdf --------------------------------------------------------------------------------

def test_treble_bass_alto_and_tenor_clefs(clefs):
    first = staves(clefs)[0]
    assert first['clefs'] == ['G', 'F_change', 'C_change', 'C_change', 'G_change']
    assert first['keySignature'] == {}
    assert first['bars'] == [
        [60, 64, 67, 72],       # treble: c' e' g' c''
        [48, 52, 55, 60],       # bass:   c e g c'
        [60, 64, 67, 59],       # alto:   c' e' g' b
        [60, 57, 60, 64],       # tenor:  c' a c' e'
    ]


def test_a_clef_on_another_line_moves_every_step(clefs):
    # the same C clef glyph, on the middle line (alto) and on the fourth line (tenor): middle C
    # is two steps higher on the staff in the second
    heads = staves(clefs)[0]['heads']
    alto_c, tenor_c = heads[8], heads[12]
    assert (alto_c['midi'], tenor_c['midi']) == (60, 60)
    assert tenor_c['step'] - alto_c['step'] == 2


def test_the_clef_that_ends_a_line_is_the_next_lines_clef(clefs):
    second = staves(clefs)[1]
    assert second['clefs'][0] == 'G'
    assert len(second['bars']) == 3


@pytest.mark.xfail(strict=True, reason='known limit: LilyPond 2.24 draws the 8 of an octave clef in the '
                                       'text font, where it has no glyph name, so the mark is not seen')
def test_octave_marks_on_clefs(clefs):
    assert staves(clefs)[1]['bars'] == [
        [48, 52, 55, 60],       # treble_8: c e g c'
        [36, 40, 43, 48],       # bass_8:   c, e, g, c
        [72, 76, 79, 84],       # treble^8: c'' e'' g'' c'''
    ]


def test_an_octave_clef_is_read_at_its_plain_clefs_pitch(clefs):
    # what the limit above means in practice: right letter names, the octave of the plain clef
    assert staves(clefs)[1]['bars'] == [[60, 64, 67, 72], [48, 52, 55, 60], [60, 64, 67, 72]]


# ---- trio.pdf: three staves, two systems ------------------------------------------------------

def test_three_staves_to_a_system_over_two_systems(trio):
    ss = staves(trio)
    assert len(ss) == 6
    assert [s['clefs'][0] for s in ss] == ['G', 'C', 'F', 'G', 'C', 'F']
    assert [s['staff'] for s in ss] == [1, 2, 3, 4, 5, 6]
    assert [len(s['bars']) for s in ss] == [2, 2, 2, 3, 3, 3]
    # top to bottom on the page: each staff lies below the one before
    assert all(a['lines'][0] > b['lines'][4] for a, b in zip(ss, ss[1:]))


def test_flat_key_signature_in_three_clefs(trio):
    assert all(s['keySignature'] == {'B': -1, 'E': -1, 'A': -1} for s in staves(trio))


def test_the_key_signature_is_applied_without_being_printed_on_the_note(trio):
    viola, cello = staves(trio)[1], staves(trio)[2]
    assert viola['bars'] == [[63, 62], [60, 58, 56, 55]]      # ees' d' | c' bes aes g
    assert cello['bars'] == [[51], [46, 51]]                  # ees | bes, ees
    assert not any(h['accidental'] for h in viola['heads'] + cello['heads'])
    assert [h['alter'] for h in viola['heads']] == [-1, 0, 0, -1, -1, 0]


def test_an_accidental_carries_to_the_end_of_its_bar(trio):
    violin = staves(trio)[0]
    # bes' b' b' bes': the natural is printed once and holds for the next note; the flat is printed again
    assert violin['bars'][0] == [70, 71, 71, 70]
    assert [h['accidental'] for h in violin['heads'][:4]] == [False, True, True, True]


def test_an_accidental_ends_at_the_bar_line(trio):
    violin = staves(trio)[0]
    # b' bes' ees'' e'': the natural of the bar before is printed again, it did not carry over
    assert violin['bars'][1] == [71, 70, 75, 76]


def test_an_accidental_holds_in_its_own_octave_only(trio):
    # aes' a' a'' aes'': the natural on a' says nothing about a''
    assert staves(trio)[3]['bars'][0] == [68, 69, 81, 80]


def test_accidentals_on_the_notes_of_a_chord(trio):
    # <ees' g'> <d' fis'> in the alto clef, three flats
    assert staves(trio)[4]['bars'][0] == [63, 67, 62, 66]


def test_a_key_change_in_the_middle_of_a_line(trio):
    violin, viola, cello = staves(trio)[3:]
    # three flats cancelled, one sharp: fis' f' fis' g' (the f' carries a natural, the fis' a sharp again)
    assert violin['bars'][1] == [66, 65, 66, 67]
    assert viola['bars'][1:] == [[62], [62]]
    assert cello['bars'][1:] == [[43], [43]]
    # the staff reports the signature its line opens with; the change shows in the pitches
    assert violin['keySignature'] == {'B': -1, 'E': -1, 'A': -1}
    assert [(h['midi'], h['alter'], h['accidental']) for h in violin['heads'][4:8]] == [
        (66, 1, False), (65, 0, True), (66, 1, True), (67, 0, False)]


def test_double_sharp_and_double_flat(trio):
    assert staves(trio)[3]['bars'][2] == [67, 69]             # fisis' beses'
    assert [h['alter'] for h in staves(trio)[3]['heads'][-2:]] == [2, -2]


# ---- PDFs that are not LilyPond's -------------------------------------------------------------

def test_a_blank_pdf_is_refused(blank_pdf):
    with pytest.raises(NotLilyPondError) as e:
        read_pdf(blank_pdf)
    assert 'no named noteheads' in str(e.value)
    assert 'LilyPond' in str(e.value)
    assert blank_pdf in str(e.value)


def test_staff_lines_and_text_without_the_music_font_are_refused(drawn_pdf):
    with pytest.raises(NotLilyPondError):
        read_pdf(drawn_pdf)


def test_the_refusal_is_a_value_error(blank_pdf):
    assert issubclass(NotLilyPondError, ValueError)
    with pytest.raises(ValueError):
        read_pdf(blank_pdf)


def test_not_strict_returns_no_notes_and_says_why(drawn_pdf):
    r = read_pdf(drawn_pdf, strict=False)
    assert any('no named noteheads' in w for w in r['warnings'])
    ss = staves(r)
    assert len(ss) == 1                     # the five lines are found
    assert ss[0]['heads'] == [] and ss[0]['bars'] == [[]]       # and nothing is read on them
    assert r['glyphs'] == {}


def test_a_file_that_is_not_a_pdf_raises(tmp_path):
    p = tmp_path / 'notes.pdf'
    p.write_text('this is not a PDF')
    with pytest.raises(Exception):
        read_pdf(str(p))
