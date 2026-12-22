"""The command line: read, bars, compare."""
from __future__ import annotations

import argparse
import json
import sys

from . import __version__

COMMANDS = ('read', 'bars', 'compare')

EPILOG = """\
examples:
  lilypond-pdf-reader score.pdf                         the whole reading, as JSON
  lilypond-pdf-reader bars score.pdf --staves 2         only the pitches, bar by bar
  lilypond-pdf-reader compare score.pdf expected.json   is this transcription what the page prints?

exit codes:
  0  read; or compared and no bar differs
  1  compared and some bars differ
  2  not read or not comparable: not a LilyPond PDF, a different scoring, a file that cannot be opened
"""


def parser():
    p = argparse.ArgumentParser(
        prog='lilypond-pdf-reader',
        description='Read the music out of a LilyPond-made PDF, exactly, from its named glyphs.',
        epilog=EPILOG, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--version', action='version', version='lilypond-pdf-reader ' + __version__)
    sub = p.add_subparsers(dest='command', metavar='{read,bars,compare}')

    r = sub.add_parser('read', help='print the reading as JSON (the default when only a file is given)',
                       description='Print the reading of a PDF as JSON: every staff, its clefs, key signature, '
                                   'bars and noteheads, each head a MIDI pitch.')
    r.add_argument('pdf')
    r.add_argument('--compact', action='store_true', help='one line of JSON, no indenting')

    b = sub.add_parser('bars', help='print only the pitches, per staff and bar, as JSON',
                       description='Print the printed pitches as JSON: one list per staff of a system, in it one '
                                   'list per bar, in that the MIDI pitches left to right. This is the shape '
                                   '`compare` expects.')
    b.add_argument('pdf')
    b.add_argument('--staves', type=int, required=True, metavar='N', help='the number of staves to a system')

    c = sub.add_parser('compare', help='compare the PDF with a JSON list of expected pitches',
                       description='Compare a PDF, bar by bar, with expected pitches: a JSON list with one list per '
                                   'staff of a system, in it one list per bar, in that the MIDI pitch of every '
                                   'note that starts in the bar. An object with that list under "staves" is '
                                   'read too.')
    c.add_argument('pdf')
    c.add_argument('expected', help='a JSON file, or - for standard input')
    c.add_argument('--json', action='store_true', help='print the full report as JSON')
    return p


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] not in COMMANDS and not argv[0].startswith('-'):
        argv.insert(0, 'read')
    p = parser()
    args = p.parse_args(argv)
    if not args.command:
        p.print_usage(sys.stderr)
        return 2

    # imported here so that --help never opens pypdf or a file
    from .compare import compare, describe, printed_bars
    from .reader import read_pdf

    try:
        if args.command == 'read':
            reading = read_pdf(args.pdf)
            print(json.dumps(reading, indent=None if args.compact else 1))
            return 0
        if args.command == 'bars':
            staves = printed_bars(args.pdf, args.staves)
            print('{"staves": [\n%s\n]}' % ',\n'.join(' ' + json.dumps(s) for s in staves))
            return 0
        if args.expected == '-':
            expected = json.load(sys.stdin)
        else:
            with open(args.expected, encoding='utf8') as f:
                expected = json.load(f)
        rep = compare(args.pdf, expected)
    except Exception as e:      # every failure is one line on stderr and exit 2, never a traceback
        print('lilypond-pdf-reader: %s' % (e if isinstance(e, ValueError) else '%s: %s' % (type(e).__name__, e)),
              file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(rep, indent=1))
    else:
        print('\n'.join(describe(rep)))
    return {'match': 0, 'differs': 1}.get(rep['verdict'], 2)


if __name__ == '__main__':
    sys.exit(main())
