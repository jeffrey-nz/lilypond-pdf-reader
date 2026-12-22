"""
lilypond-pdf-reader: read the music out of a LilyPond-made PDF, exactly, with no image recognition.

    from lilypond_pdf_reader import read_pdf, compare, printed_bars, NotLilyPondError
"""
__version__ = '1.0.0'

from .compare import compare, describe, printed_bars  # noqa: E402
from .reader import NotLilyPondError, read_pdf  # noqa: E402

__all__ = ['read_pdf', 'compare', 'describe', 'printed_bars', 'NotLilyPondError', '__version__']
