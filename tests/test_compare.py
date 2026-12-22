"""The comparison: a PDF beside a plain list of expected pitches per staff and bar."""
import copy
import json

import pytest

from conftest import fixture
from lilypond_pdf_reader import NotLilyPondError, compare, describe, printed_bars

PDF = fixture('reading.pdf')


def expected():
    with open(fixture('reading.json'), encoding='utf8') as f:
        return json.load(f)['staves']


def differing(rep):
    return [b for b in rep['bars'] if b['kind'] == 'differs']


def test_the_true_pitches_match():
    rep = compare(PDF, expected())
    assert rep['verdict'] == 'match'
    assert rep['octave'] == 1 and rep['differs'] == 0          # the ottava bar is told apart
    assert rep['pdfBars'] == rep['expectedBars'] == 7           # and every bar found
    assert rep['same'] == 6


def test_an_object_with_staves_is_read_too():
    assert compare(PDF, {'staves': expected()})['verdict'] == 'match'


def test_a_wrong_pitch_is_named_with_its_bar_and_its_place_on_the_page():
    exp = expected()
    exp[0][3][1] = 82
    rep = compare(PDF, exp)
    bars = differing(rep)
    assert rep['verdict'] == 'differs' and len(bars) == 1
    assert bars[0]['bar'] == 4 and bars[0]['printed'] == ['A5'] and bars[0]['expected'] == ['Bb5']
    assert bars[0]['page'] == 1 and bars[0]['line'] == 1 and len(bars[0]['box']) == 4


def test_a_dropped_note_is_named():
    exp = expected()
    exp[1][2].remove(47)
    bars = differing(compare(PDF, exp))
    assert len(bars) == 1 and bars[0]['printed'] == ['B2'] and bars[0]['expected'] == []


def test_a_tied_note_expected_without_its_accidental_is_caught():
    exp = expected()
    exp[0][3][0] = 79
    rep = compare(PDF, exp)
    assert rep['verdict'] == 'differs'
    assert differing(rep)[0]['printed'] == ['Ab5'] and differing(rep)[0]['expected'] == ['G5']


def test_a_melody_beside_a_fuller_score_is_scoring_not_a_fault():
    rep = compare(PDF, [expected()[0][:2]])
    assert rep['verdict'] == 'scoring'
    assert rep['pdfStaves'] == 2 and rep['staves'] == 1


def test_three_expected_staves_against_two_printed_is_scoring():
    rep = compare(PDF, expected() + [[[60]]])
    assert rep['verdict'] == 'scoring' and '2 staves' in rep['why']


def test_two_voices_on_one_head_is_count_not_differs():
    exp = expected()
    exp[1][1] = [50, 50]
    rep = compare(PDF, exp)
    assert rep['verdict'] == 'match' and rep['count'] == 1
    assert [b['kind'] for b in rep['bars']].count('count') == 1


def test_a_note_expected_on_the_other_side_of_a_bar_line_is_shifted():
    exp = expected()
    exp[0][3].remove(83)
    exp[0][4].append(83)
    rep = compare(PDF, exp)
    assert rep['verdict'] == 'match' and rep['shifted'] == 2
    assert [(b['bar'], b['printed']) for b in rep['bars'] if b['kind'] == 'shifted'] == [(4, ['B5']), (5, ['B5'])]


def test_printed_bars_round_trips_except_under_the_ottava():
    printed = printed_bars(PDF, 2)
    exp = expected()
    assert len(printed) == 2 and len(printed[0]) == len(printed[1]) == 7
    for staff in range(2):
        for bar in range(7):
            if (staff, bar) == (0, 5):
                assert printed[0][5] == [m - 12 for m in exp[0][5]]
            else:
                assert sorted(printed[staff][bar]) == sorted(exp[staff][bar])
    rep = compare(PDF, printed)
    assert rep['verdict'] == 'match' and rep['same'] == 7 and rep['agreement'] == 1.0


def test_printed_bars_of_three_staves_over_two_systems():
    printed = printed_bars(fixture('trio.pdf'), 3)
    assert printed == [
        [[70, 71, 71, 70], [71, 70, 75, 76], [68, 69, 81, 80], [66, 65, 66, 67], [67, 69]],
        [[63, 62], [60, 58, 56, 55], [63, 67, 62, 66], [62], [62]],
        [[51], [46, 51], [44, 45], [43], [43]],
    ]
    assert compare(fixture('trio.pdf'), copy.deepcopy(printed))['verdict'] == 'match'


def test_printed_bars_refuses_a_staff_count_the_page_does_not_divide_into():
    with pytest.raises(ValueError, match='6 staves'):
        printed_bars(fixture('trio.pdf'), 4)


def test_a_pdf_that_is_not_lilyponds_is_unread(drawn_pdf, blank_pdf):
    for path in (drawn_pdf, blank_pdf):
        rep = compare(path, [[[60]]])
        assert rep['verdict'] == 'unread' and 'bars' not in rep
        with pytest.raises(NotLilyPondError):
            printed_bars(path, 1)


@pytest.mark.parametrize('bad', [None, [], 'C4', [[60, 62]], [[['C4']]], [[[60.5]]], {'bars': []}])
def test_malformed_expected_pitches_are_refused(bad):
    with pytest.raises(ValueError, match='expected pitches'):
        compare(PDF, bad)


def test_no_expected_pitches_at_all_is_refused():
    with pytest.raises(ValueError, match='there are none'):
        compare(PDF, [[[], []]])


def test_describe():
    exp = expected()
    exp[0][3][1] = 82
    lines = describe(compare(PDF, exp))
    assert lines[0].startswith('differs  7 bars: 5 same')
    assert '  bar 4 (page 1, line 1): printed only A5 | expected only Bb5' in lines
    assert any('ottava' in line for line in lines)
