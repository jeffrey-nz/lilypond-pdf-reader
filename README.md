# lilypond-pdf-reader

**A LilyPond PDF already says which note is where. This reads it.**

A PDF made by LilyPond does not hold a picture of the music. It draws every notehead,
accidental and clef as a character of the Emmentaler font, and the font's encoding table
gives each character its name: `noteheads.s2`, `accidentals.sharp`, `clefs.G`. The staff
lines and bar lines are plain paths with exact coordinates. So the file states, to a
hundredth of a point, which symbol sits where, and a notehead's height on its staff is
its pitch.

`lilypond-pdf-reader` reads that, with no image recognition and nothing to train. It
finds the staves and bar lines, applies the clef, the key signature and the accidentals
earlier in the bar, and gives the MIDI pitch of every notehead, per staff and per bar.

It is for two jobs:

- **Ground truth for optical music recognition.** Render the PDF to images however you
  like; the labels (which pitch, at which x and y, on which staff, in which bar) come from
  the same file and cannot disagree with it.
- **Checking a transcription against its source.** If you have typed, converted or
  generated a score from a LilyPond PDF, `compare` lays your pitches beside the printed
  ones bar by bar and names every note that differs.

It reads pitch, not rhythm. See [What is read](#what-is-read-and-what-is-not).

One dependency, [pypdf](https://pypi.org/project/pypdf/). Python 3.10+.

## Which PDFs

It works on a PDF **made by LilyPond with the Emmentaler font embedded**, which is what
LilyPond writes by default. The Mutopia Project's PDFs are of this kind, and so is
anything you engrave yourself.

It refuses everything else: a scan, a PDF from another engraver (MuseScore, Sibelius,
Finale, abcm2ps), and a LilyPond PDF that has since been printed to a new PDF or had its
fonts turned into outlines. The test is simple: if no glyph named `noteheads.*` is drawn
anywhere in the file, `read_pdf` raises `NotLilyPondError` and the command exits 2. It
does not guess from the shapes, because a guess would be a reading that looks as sure as
a real one.

```
$ lilypond-pdf-reader blank.pdf        # one empty page, written by pypdf
lilypond-pdf-reader: blank.pdf: no named noteheads. This reader works only on a PDF made by LilyPond with the Emmentaler music font embedded; this one (creator '', producer 'pypdf') is a scan, comes from another engraver, or has had its fonts converted to outlines, and it is not read at all rather than read wrongly.
```

## Quick start

```
pip install lilypond-pdf-reader
```

The examples below run on [`tests/fixtures/reading.pdf`](tests/fixtures/reading.pdf), a
seven-bar piano fixture in D major whose source is
[`reading.ly`](tests/fixtures/reading.ly) beside it.

### As a library

```python
from lilypond_pdf_reader import read_pdf

reading = read_pdf('tests/fixtures/reading.pdf')
for staff in reading['pages'][0]['staves']:
    print(staff['clefs'], staff['keySignature'], staff['bars'])
```

```
['G'] {'F': 1, 'C': 1} [[69], [74, 78, 79, 81], [80], [80, 81, 83], [81, 78, 74, 76, 74], [74, 76, 78], [84]]
['F', 'G_change', 'F_change'] {'F': 1, 'C': 1} [[], [50], [40, 47, 52], [64, 68, 71], [45, 38], [50, 57, 62], [38]]
```

Each head carries its place as well as its pitch:

```python
print(reading['pages'][0]['staves'][0]['heads'][5])
```

```
{'x': 155.74, 'bar': 2, 'midi': 80, 'step': 9, 'alter': 1, 'accidental': True, 'grace': False, 'head': 's1', 'tieFromPreviousLine': False}
```

That is the G sharp in the third bar: an open notehead (`s1`) one step above the top
line, raised by a sharp printed in this bar.

### From the command line

```
$ lilypond-pdf-reader tests/fixtures/reading.pdf          # the whole reading, as JSON
$ lilypond-pdf-reader bars tests/fixtures/reading.pdf --staves 2
{"staves": [
 [[69], [74, 78, 79, 81], [80], [80, 81, 83], [74, 78, 81, 76, 74], [74, 76, 78], [84]],
 [[], [50], [40, 47, 52], [64, 68, 71], [38, 45], [50, 57, 62], [38]]
]}
```

`read` (the default when you give only a file) prints the full reading described under
[The reading](#the-reading); `--compact` puts it on one line. `bars` prints only the
pitches, and needs `--staves`, the number of staves to a system, because the reader does
not work that out for itself. `python -m lilypond_pdf_reader` is the same command.
`--help` on the command or on any subcommand prints usage and opens no file.

### Comparing with a transcription

Write the pitches you expect as plain lists: one list per staff of a system, top to
bottom; in it one list per bar; in that the MIDI pitch of every note that starts in the
bar. A bar of rests is `[]`. [`reading.json`](tests/fixtures/reading.json):

```json
{
  "staves": [
    [[69], [74, 78, 79, 81], [80], [80, 81, 83], [74, 78, 81, 76, 74], [86, 88, 90], [84]],
    [[], [50], [40, 47, 52], [64, 68, 71], [38, 45], [50, 57, 62], [38]]
  ]
}
```

```
$ lilypond-pdf-reader compare tests/fixtures/reading.pdf tests/fixtures/reading.json
match  7 bars: 6 same, 0 count, 1 octave, 0 shifted, 0 repeat, 0 differ  (agreement 90.3%)
  bar 6 (page 1, line 1): 3 notes printed an octave from where they sound (ottava)
```

Bar 6 sits under an ottava bracket: the page prints D5 E5 F#5 and the list holds what
sounds, D6 E6 F#6. That is told apart from a wrong note. Change one pitch in the list
(the A in bar 4 to a B flat) and it is named:

```
$ lilypond-pdf-reader compare tests/fixtures/reading.pdf wrong.json
differs  7 bars: 5 same, 0 count, 1 octave, 0 shifted, 0 repeat, 1 differ  (agreement 87.1%)
  bar 4 (page 1, line 1): printed only A5 | expected only Bb5
  bar 6 (page 1, line 1): 3 notes printed an octave from where they sound (ottava)
```

The exit code is 0 for `match`, 1 for `differs` and 2 when the two cannot be compared.
`--json` prints the full report. The expected file may be the bare list or an object
with the list under `"staves"` (other keys are ignored), and `-` reads it from standard
input.

```python
from lilypond_pdf_reader import compare, describe, printed_bars

report = compare('score.pdf', [[[69], [74, 78, 79, 81]], [[], [50]]])
print(report['verdict'])                # match, differs, scoring or unread
print('\n'.join(describe(report)))      # the lines the command prints

printed_bars('score.pdf', 2)            # what `bars --staves 2` prints, as lists
```

## The reading

`read_pdf(path)` returns a dict that is plain JSON. Coordinates are PDF points from the
bottom left of the page, y upwards.

| Field | Meaning |
|---|---|
| `creator`, `producer` | The PDF's own metadata, for example `LilyPond 2.24.4` and `GPL Ghostscript 9.56.1`. |
| `warnings` | A list of strings. See below. |
| `strayHeads` | Noteheads that are not on any staff and so are left out: the note in a metronome mark, a note in a text markup. |
| `keySignaturesReread` | How many staves had their key signature read a second time to agree with the staves around them. See [Limits](#limits). |
| `glyphs` | Every music-font glyph name drawn in the file, with its count. Rests, dots, flags, scripts and time signatures show up here and nowhere else. A glyph the font does not name is `code<N>`. |
| `pages` | One entry per page: `{"page": 1, "staves": [...]}`, the staves from the top of the page down. |

A staff:

| Field | Meaning |
|---|---|
| `page`, `staff` | The page number and the staff's number on that page, both from 1. A staff is one printed line of five lines: a piano score of four systems has eight. |
| `x0`, `x1` | The left and right ends of the staff lines, rounded to a whole point. |
| `lines` | The y of the five lines, bottom to top. |
| `staffSpace` | The distance between two lines. |
| `clefs` | The clef glyphs on this line, left to right: `G`, `F`, `C`, and `G_change`, `F_change`, `C_change` for a small clef in the middle of a line. |
| `keySignature` | The signature the line opens with, in the order printed: `{"F": 1, "C": 1}` is two sharps, `{"B": -1}` one flat, `{}` none. |
| `barLines` | The x of each bar boundary: the left end of the staff, each bar line, and the right end. |
| `bars` | One list per bar on this line: the MIDI pitches of its heads, left to right. The notes of a chord share an x and come in the order the PDF draws them. |
| `heads` | Every notehead on the line, left to right. |

A head:

| Field | Meaning |
|---|---|
| `x` | The x of the glyph's origin, its left edge. |
| `bar` | Index into this staff's `bars`, from 0. It starts again on every line. |
| `midi` | The pitch, 60 = middle C: clef, key signature and accidentals applied. |
| `step` | Height on the staff: 0 is the bottom line, 1 the space above it, 8 the top line, negative below the staff. |
| `alter` | Semitones the note is raised or lowered from its letter: -2 to 2. |
| `accidental` | `true` when `alter` was set by an accidental printed on this note or earlier in its bar; `false` when it comes from the key signature, or from a tie. |
| `grace` | `true` for a head drawn smaller than 0.82 of the staff's usual notehead size: a grace note, or a cue note. |
| `head` | The notehead glyph, without `noteheads.`: `s0` is a whole-note head, `s1` an open (half-note) head, `s2` a filled head. |
| `tieFromPreviousLine` | `true` when a tie arrives at this head from the line above. Its pitch was set there, and an accidental printed there is not applied here. |

`read_pdf(path, strict=False)` returns the same structure for a PDF it would otherwise
refuse, with the reason in `warnings` and no heads. The internal reading, with every
working field, is `lilypond_pdf_reader.engraving.read_pdf`; its shape is not promised.

Warnings:

- `page N: K form XObject(s) not read`: the page draws something through a form XObject
  (an embedded figure or a reused block). Music inside one is not read.
- `page N: ottava`: an ottava glyph is on the page.
- `no named noteheads: not a LilyPond PDF (creator ...)`: only with `strict=False`.

## The report

`compare(pdf_path, expected)` lines the PDF's bars up with the expected bars and returns:

| Field | Meaning |
|---|---|
| `verdict` | `match`: no bar differs. `differs`: some do. `scoring`: the two are not the same scoring, so not comparable (the number of staves does not divide into systems of the size you gave, or one side has more than 1.6 times the notes of the other). `unread`: the PDF names no noteheads. |
| `why` | The reason, for `scoring` and `unread`. |
| `pdfHeads`, `expectedHeads` | Noteheads drawn in the PDF; pitches in the list. |
| `pdfBars`, `expectedBars`, `staves` | Bars found on the page; bars in the list; staves to a system. |
| `octaveShift` | Per staff, the whole-octave shift (0, 12, -12, 24 or -24) that fits the list best. A guitar part is written an octave above where it sounds; this takes that out. |
| `same`, `count`, `octave`, `shifted`, `repeat`, `differs` | How many bars fell into each class. |
| `agreement` | Matched pitches over all pitches, 0 to 1, after `octaveShift` and before the allowances below (so an ottava bar lowers it). |
| `bars` | One entry for every bar that is not `same`. |

The classes:

| `kind` | Meaning |
|---|---|
| (same) | The same pitches the same number of times. Not listed. |
| `count` | The same pitches, a different number of heads: two voices sharing one printed head, a unison printed twice. |
| `octave` | The pitches that differ are the printed ones a whole octave or two away, one for one: an ottava bracket. |
| `shifted` | The same notes on the other side of one bar line, such as grace notes drawn before it. |
| `repeat` | Bars the list has and the page has not, which are the bars just before them again: the page prints a repeat sign and the list writes the repeat out. |
| `differs`, `pdf-only`, `expected-only` | A pitch printed that the list lacks, or the reverse, or a whole bar only one side has. These make the verdict `differs`. |

An entry has `bar` (the expected bar, from 1), `page`, `line` (the system, counted from
1 through the whole file), `box` (`[x0, y0, x1, y1]` of the bar on the page) and `kind`.
A differing bar has `printed` and `expected`, the note names only one side has; `small:
true` marks a bar where the only notes missing from the list are small ones (an ornament
written out). A `count` bar has the two totals as `pdf` and `expected`, and an `octave`
bar has `notes`.

Bars are aligned, not paired by number, so a pickup that the two sides bar differently,
a bar broken across two lines, or a repeat written out does not throw every later bar
off. One bar on either side may stand for up to six on the other.

Durations are not compared. A right pitch of the wrong length passes.

## What is read, and what is not

Read:

- **Staves.** Five evenly spaced lines of one length. Six or more lines at one spacing
  are taken for tablature and skipped.
- **Bar lines.** A thin upright path that spans the staff. A double bar or a repeat
  sign is one boundary.
- **Clefs.** G, F and C clefs on whichever line they are drawn, so treble, bass, alto,
  tenor and the rest, and every change of clef in the middle of a line.
- **Key signatures.** The run of sharps or flats after the opening clef of each line,
  and a change of key in the middle of a line, cancelling naturals included.
- **Accidentals.** Sharp, flat, natural, double sharp and double flat. One holds for
  the notes after it on the same line or space until the bar line, and says nothing
  about the same letter in another octave. A parenthesised accidental counts as the
  accidental.
- **Ties, for one purpose.** A note tied over a bar line keeps the accidental of the
  note it is tied from, as the page means it to, though nothing is printed on it.
- **Ledger lines.** A head above or below the staff belongs to the staff whose ledger
  lines reach it, so a bass note written high is not given to the treble staff.
- **Grace notes**, as heads marked `grace`.

Not read:

- **Rhythm.** Stems, flags, beams, dots, tuplets, rests and time signatures are not
  interpreted. You get each head's glyph (`s0`, `s1`, `s2`), which separates whole,
  half and filled heads and no more, and the glyph census counts the rests and flags.
  There are no durations and no onsets, only left-to-right order.
- **Ties as ties.** A tied note is two heads, and nothing in the reading says they are
  tied. A tie that crosses a line break is flagged on the second head
  (`tieFromPreviousLine`) and that head is read without the first head's accidental.
- **Ottava brackets.** Heads under one are read where they are printed, an octave from
  where they sound. LilyPond 2.24 draws the bracket's "8va" in a text font, so there is
  no warning either; the `page N: ottava` warning appears only when a PDF draws a music
  glyph with `ottava` in its name. `compare` classes such bars as `octave`.
- **Octave marks on clefs.** A `treble_8` or `treble^8` clef is read as the plain clef:
  right letter names, wrong octave. The code looks for an `eight` glyph in the music
  font beside the clef, and LilyPond 2.24 draws that 8 in a text font. A test pins this.
- **Transposition.** A part for B flat clarinet is read at its written pitch.
- **Voices.** All the heads on a staff come in one left-to-right list. Two voices that
  share one printed head are one head.
- **Systems.** Staves are listed top to bottom and not grouped; braces and brackets are
  not read. `bars` and `compare` take the number of staves to a system from you, and
  refuse a page that does not divide by it, so a score that hides empty staves on some
  systems cannot be compared.
- **Bar numbers and repeats.** `bar` counts from 0 on each line. Repeat signs and volta
  brackets are not interpreted.
- **Other clefs and other accidentals.** Heads under a percussion or tab clef are left
  out. Quarter-tone accidentals are ignored and the note is read without them.
- **Everything else.** Lyrics, dynamics, articulations, slurs, fingering, chord names.

## Limits

Which glyph is where is exact: it is read from the file, not recognised. What the
glyphs mean together is worked out by rules of position, and those can be wrong.

- Whether a sharp just after the clef belongs to the key signature or to the first note
  is decided from signature order and spacing. As a guard, a staff whose signature
  differs from the staves on both sides of it, which agree with each other, is read
  again with theirs; `keySignaturesReread` counts those.
- An accidental is matched to the next head on its own line or space within six staff
  spaces. In very dense chords an accidental can be given to the wrong head or missed.
- A stem that happens to run exactly from the bottom line to the top line can be taken
  for a bar line, unless it ends at a notehead. `compare` and `bars` keep only the bar
  lines every staff of a system shares.
- A bar broken across a line break is two bars in the reading.
- Music drawn inside a form XObject is not read, and a warning says so.
- The fixtures here are engraved with LilyPond 2.24.4. The code also knows the
  accidental glyph names of LilyPond 2.8 to 2.10 and fonts named Feta or Parmesan, but
  nothing in this repository tests PDFs from other versions.
- Staff spaces between 2 and 12 points are recognised as staves. A page scaled far
  outside that is not read.

If a reading matters, check it: `compare` against a second source, or read the
`glyphs` census, which counts every notehead in the file whether or not it was placed.

## Tests

```
pip install -e ".[test]"
python -m pytest
```

The fixtures in `tests/fixtures` are three short `.ly` files written for this package,
each with the PDF LilyPond 2.24.4 made from it. The expected pitches in the tests are
written by hand from the `.ly` sources. The PDFs that must be refused are built by the
tests with pypdf: a blank page, and a page of five staff lines, bar lines and text with
no music font.

To engrave a fixture again:

```
lilypond -dno-point-and-click --pdf -o tests/fixtures/trio tests/fixtures/trio.ly
```

Without `-dno-point-and-click`, LilyPond writes the full path of the `.ly` file into the
PDF once for every note.

## License

MIT
