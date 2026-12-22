"""The command line, run as a child process the way a user runs it."""
import json
import os
import re
import subprocess
import sys

import pytest

import lilypond_pdf_reader
from conftest import fixture

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(*args, stdin=None):
    return subprocess.run([sys.executable, '-m', 'lilypond_pdf_reader'] + list(args), input=stdin,
                          capture_output=True, text=True)


def test_a_file_alone_prints_the_reading_as_json():
    p = run(fixture('reading.pdf'))
    assert p.returncode == 0 and p.stderr == ''
    assert json.loads(p.stdout) == lilypond_pdf_reader.read_pdf(fixture('reading.pdf'))


def test_read_compact_is_one_line():
    p = run('read', fixture('reading.pdf'), '--compact')
    assert p.returncode == 0 and p.stdout.count('\n') == 1
    assert json.loads(p.stdout)['strayHeads'] == 1


@pytest.mark.parametrize('args', [['--help'], ['-h'], ['read', '--help'], ['bars', '--help'], ['compare', '--help'],
                                  ['compare', 'missing.pdf', 'missing.json', '--help']])
def test_help_prints_usage_only(args):
    p = run(*args)
    assert p.returncode == 0 and p.stderr == ''
    assert p.stdout.startswith('usage: lilypond-pdf-reader')
    assert '"pages"' not in p.stdout and 'verdict' not in p.stdout


def test_no_arguments_prints_usage_and_exits_2():
    p = run()
    assert p.returncode == 2 and p.stdout == '' and p.stderr.startswith('usage: lilypond-pdf-reader')


def test_version_matches_the_package_metadata():
    p = run('--version')
    assert p.stdout.strip() == 'lilypond-pdf-reader ' + lilypond_pdf_reader.__version__
    with open(os.path.join(ROOT, 'pyproject.toml'), encoding='utf8') as f:
        assert re.search(r'^version = "(.+)"$', f.read(), re.M).group(1) == lilypond_pdf_reader.__version__


def test_a_pdf_that_is_not_lilyponds_is_refused_with_one_line(blank_pdf):
    p = run(blank_pdf)
    assert p.returncode == 2 and p.stdout == ''
    assert p.stderr.startswith('lilypond-pdf-reader: ') and 'no named noteheads' in p.stderr
    assert 'Traceback' not in p.stderr and p.stderr.count('\n') == 1


def test_a_missing_file_is_one_line_not_a_traceback():
    p = run('no-such-file.pdf')
    assert p.returncode == 2 and p.stdout == ''
    assert 'Traceback' not in p.stderr and 'no-such-file.pdf' in p.stderr


def test_bars_prints_the_shape_compare_expects():
    p = run('bars', fixture('reading.pdf'), '--staves', '2')
    assert p.returncode == 0
    staves = json.loads(p.stdout)['staves']
    assert staves[1] == [[], [50], [40, 47, 52], [64, 68, 71], [38, 45], [50, 57, 62], [38]]
    q = run('compare', fixture('reading.pdf'), '-', stdin=p.stdout)
    assert q.returncode == 0 and q.stdout.startswith('match  7 bars: 7 same')


def test_bars_needs_the_number_of_staves():
    p = run('bars', fixture('reading.pdf'))
    assert p.returncode == 2 and '--staves' in p.stderr


def test_compare_matches_and_exits_0():
    p = run('compare', fixture('reading.pdf'), fixture('reading.json'))
    assert p.returncode == 0
    assert p.stdout.splitlines()[0].startswith('match  7 bars: 6 same, 0 count, 1 octave')


def test_compare_differs_and_exits_1(tmp_path):
    with open(fixture('reading.json'), encoding='utf8') as f:
        exp = json.load(f)
    exp['staves'][0][3][1] = 82
    path = tmp_path / 'wrong.json'
    path.write_text(json.dumps(exp))
    p = run('compare', fixture('reading.pdf'), str(path))
    assert p.returncode == 1
    assert 'bar 4 (page 1, line 1): printed only A5 | expected only Bb5' in p.stdout
    j = run('compare', fixture('reading.pdf'), str(path), '--json')
    assert j.returncode == 1 and json.loads(j.stdout)['verdict'] == 'differs'


def test_compare_with_a_pdf_that_is_not_lilyponds_exits_2(blank_pdf):
    p = run('compare', blank_pdf, fixture('reading.json'))
    assert p.returncode == 2 and p.stdout.startswith('unread')


def test_compare_with_a_malformed_list_exits_2(tmp_path):
    path = tmp_path / 'bad.json'
    path.write_text('[[60, 62]]')
    p = run('compare', fixture('reading.pdf'), str(path))
    assert p.returncode == 2 and p.stdout == '' and 'expected pitches' in p.stderr
