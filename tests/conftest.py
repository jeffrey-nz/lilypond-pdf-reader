import os

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fixtures')


def fixture(name):
    return os.path.join(FIXTURES, name)


@pytest.fixture
def blank_pdf(tmp_path):
    """A PDF with one empty page."""
    w = PdfWriter()
    w.add_blank_page(width=420, height=595)
    path = tmp_path / 'blank.pdf'
    with open(path, 'wb') as f:
        w.write(f)
    return str(path)


@pytest.fixture
def drawn_pdf(tmp_path):
    """A PDF that looks like music to anything but this reader: five staff lines, two bar lines,
    and a line of text in Helvetica. No music font, no glyph names."""
    w = PdfWriter()
    page = w.add_blank_page(width=420, height=595)
    font = DictionaryObject({
        NameObject('/Type'): NameObject('/Font'),
        NameObject('/Subtype'): NameObject('/Type1'),
        NameObject('/BaseFont'): NameObject('/Helvetica'),
    })
    page[NameObject('/Resources')] = DictionaryObject({
        NameObject('/Font'): DictionaryObject({NameObject('/F1'): w._add_object(font)}),
    })
    ops = ['0.4 w']
    for i in range(5):
        ops.append('40 %d m 380 %d l S' % (400 + 5 * i, 400 + 5 * i))
    ops.append('0.6 w 40 400 m 40 420 l S 380 400 m 380 420 l S')
    ops.append('BT /F1 12 Tf 40 450 Td (Allegro: C D E F G) Tj ET')
    stream = DecodedStreamObject()
    stream.set_data('\n'.join(ops).encode('ascii'))
    page[NameObject('/Contents')] = w._add_object(stream)
    path = tmp_path / 'drawn.pdf'
    with open(path, 'wb') as f:
        w.write(f)
    return str(path)
