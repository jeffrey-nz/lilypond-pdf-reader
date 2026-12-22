\version "2.24.0"
% Test fixture, written for this package: there is no source but this file.
% Three staves in three clefs over two systems: a key signature of three flats, accidentals
% that carry to the end of their bar and no further, an accidental that holds in its own
% octave only, chords with accidentals, a change of key in the middle of a line, and a
% double sharp and a double flat.
\header { title = "Trio fixture" tagline = ##f }
\paper { #(set-paper-size "a5") indent = 0 }
\score {
  \new StaffGroup <<
    \new Staff { \key ees \major \time 4/4
      bes'4 b' b' bes' | b'4 bes' ees'' e'' | \break
      aes'4 a' a'' aes'' | \key g \major fis'4 f' fis' g' | fisis'2 beses' \bar "|." }
    \new Staff { \clef alto \key ees \major \time 4/4
      ees'2 d' | c'4 bes aes g |
      <ees' g'>2 <d' fis'> | \key g \major d'1 | d'1 \bar "|." }
    \new Staff { \clef bass \key ees \major \time 4/4
      ees1 | bes,2 ees |
      aes,2 a, | \key g \major g,1 | g,1 \bar "|." }
  >>
}
