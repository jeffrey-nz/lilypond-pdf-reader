\version "2.24.0"
% Test fixture, written for this package: there is no source but this file.
% One staff, no key signature, a different clef in every bar, and a second line that opens
% with clefs carrying an octave mark.
\header { title = "Clef fixture" tagline = ##f }
\paper { #(set-paper-size "a5") indent = 0 }
\score {
  \new Staff { \time 4/4
    \clef treble c'4 e' g' c'' |
    \clef bass c4 e g c' |
    \clef alto c'4 e' g' b |
    \clef tenor c'4 a c' e' | \break
    \clef "treble_8" c4 e g c' |
    \clef "bass_8" c,4 e, g, c |
    \clef "treble^8" c''4 e'' g'' c''' \bar "|." }
}
