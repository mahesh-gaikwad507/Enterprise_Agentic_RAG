import io

import docx
import pytest

from app import parsing

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def test_chunks_overlap_and_keep_page():
    text = " ".join(f"word{i}" for i in range(600))
    chunks = parsing.chunk([(3, text)])
    assert len(chunks) > 1
    assert all(page == 3 and len(piece) <= 1000 for page, piece in chunks)
    assert chunks[0][1][-50:] in chunks[1][1]
    assert chunks[-1][1].endswith("word599")


def test_each_chunk_keeps_its_headings():
    text = "# Leave\n## Sick\n10 days.\n## Parental\n16 weeks."
    assert [c for _, c in parsing.chunk([(None, text)])] == [
        "Leave > Sick\n10 days.", "Leave > Parental\n16 weeks."]


def test_split_table_repeats_its_header():
    rows = ["Grade | Pay"] + [f"L{i} | {i} units" for i in range(200)]
    chunks = [c for _, c in parsing.chunk([(None, "\n".join(rows))], size=200)]
    assert len(chunks) > 1 and all(c.startswith("Grade | Pay") for c in chunks)
    assert all(any(row in c for c in chunks) for row in rows)


def test_heading_without_body_is_kept():
    assert parsing.chunk([(None, "# Only a title")]) == [(None, "Only a title")]


def test_docx_headings_become_context():
    document = docx.Document()
    document.add_heading("Leave", level=1)
    document.add_paragraph("24 days.")
    buffer = io.BytesIO()
    document.save(buffer)
    assert parsing.chunk(parsing.extract(DOCX, buffer.getvalue())) == [(None, "Leave\n24 days.")]


def test_pages_are_never_mixed():
    assert parsing.chunk([(1, "one"), (2, "two")]) == [(1, "one"), (2, "two")]


def test_docx_keeps_table_rows_in_order():
    document = docx.Document()
    document.add_paragraph("Leave")
    table = document.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text, table.rows[0].cells[1].text = "Annual", "24 days"
    buffer = io.BytesIO()
    document.save(buffer)
    assert parsing.extract(DOCX, buffer.getvalue()) == [(None, "Leave\nAnnual | 24 days")]


@pytest.mark.parametrize("media,data", [
    ("text/plain", b"   "), ("text/plain", b"x" * (parsing.MAX_CHARS + 1)),
    ("application/pdf", b"%PDF-broken")])
def test_unusable_documents_fail(media, data):
    with pytest.raises(Exception):
        parsing.extract(media, data)
