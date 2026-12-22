\version "2.24.0"
% Test fixture, written for this package: there is no source but this file.
% It holds one of each thing the reader has to get right: a key signature, a pickup, a
% metronome mark (its note is not music), an accidental held by a tie over a bar line, a chord,
% a grace note, an ottava bracket, ledger lines above and below, and a clef change.
\header { title = "Reading fixture" tagline = ##f }
\paper { #(set-paper-size "a5") indent = 0 }
\score {
  \new PianoStaff <<
    \new Staff { \key d \major \time 3/4 \tempo 4 = 96 \partial 4
      a'4 | d''4 fis''8 g''8 a''4 | gis''2.~ | gis''4 a''4 b''4 | <d'' fis'' a''>2 \grace e''8 d''4 |
      \ottava 1 d'''4 e'''4 fis'''4 \ottava 0 | c'''2. \bar "|." }
    \new Staff { \clef bass \key d \major \time 3/4 \partial 4
      r4 | d2. | e,4 b,4 e4 | \clef treble e'4 gis'4 b'4 | \clef bass <d, a,>2. |
      d4 a4 d'4 | d,2. \bar "|." }
  >>
}
