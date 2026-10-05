"""Text extraction and chunking of course materials (no database)."""

import itertools

import docx
import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.rag.chunking import CHUNK_CHARS, OVERLAP_CHARS, chunk_paragraphs
from app.rag.extract import (
    DOCX,
    MARKDOWN,
    PDF,
    TEXT,
    ExtractError,
    Paragraph,
    detect_language,
    extract,
)


def make_pdf(path, pages):
    """Each page: a running header, its paragraphs (lists of lines), a page number."""
    pdf = canvas.Canvas(str(path), pagesize=A4)
    for number, paragraphs in enumerate(pages, start=1):
        y = 800
        pdf.drawString(72, y, "Physics I - Lab manual")
        y -= 40
        for lines in paragraphs:
            for line in lines:
                pdf.drawString(72, y, line)
                y -= 14
            y -= 20  # blank line between paragraphs
        pdf.drawString(290, 40, str(number))
        pdf.showPage()
    pdf.save()


def test_pdf_pages_headers_and_hyphenation(tmp_path):
    path = tmp_path / "manual.pdf"
    make_pdf(
        path,
        [
            [["The period of a simple pendulum depends on its length", "and on gravity."]],
            [["For small angles the period does not depend on the ampli-", "tude of swinging."]],
            [["Damping makes the amplitude decay."], ["Energy is lost to friction."]],
        ],
    )

    extracted = extract(path, PDF)

    assert extracted.pages == 3
    texts = [p.text for p in extracted.paragraphs]
    assert all("Lab manual" not in t for t in texts)  # running header removed
    assert all(t.strip() not in {"1", "2", "3"} for t in texts)  # page numbers removed
    assert any("amplitude of swinging" in t for t in texts)  # hyphen joined
    assert {p.page for p in extracted.paragraphs} == {1, 2, 3}
    # pypdf gives no blank lines between paragraphs, so a page is one block of text.
    third = " ".join(p.text for p in extracted.paragraphs if p.page == 3)
    assert third == "Damping makes the amplitude decay. Energy is lost to friction."


def test_a_fake_pdf_is_an_extract_error(tmp_path):
    path = tmp_path / "fake.pdf"
    path.write_bytes(b"%PDF-1.4 this is not really a pdf")
    with pytest.raises(ExtractError):
        extract(path, PDF)


def test_docx_headings_paragraphs_and_tables(tmp_path):
    path = tmp_path / "lecture.docx"
    document = docx.Document()
    document.add_heading("Математический маятник", level=1)
    document.add_paragraph("Период малых колебаний не зависит от массы груза.")
    document.add_paragraph("")
    document.add_heading("Затухание", level=2)
    document.add_paragraph("Сила сопротивления пропорциональна скорости.")
    table = document.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "L, м"
    table.rows[0].cells[1].text = "T, с"
    document.save(path)

    extracted = extract(path, DOCX)

    assert extracted.pages is None
    assert [(p.heading, p.text) for p in extracted.paragraphs] == [
        ("Математический маятник", "Период малых колебаний не зависит от массы груза."),
        ("Затухание", "Сила сопротивления пропорциональна скорости."),
        ("Затухание", "L, м | T, с"),
    ]


def test_markdown_headings_follow_the_text(tmp_path):
    path = tmp_path / "notes.md"
    path.write_text(
        "# Колебания\n\nВведение в колебания.\n\n## Маятник\nПериод $T_0 = 2\\pi\\sqrt{L/g}$\n"
        "при малых углах.\n\nВторой абзац.\n",
        encoding="utf-8",
    )
    extracted = extract(path, MARKDOWN)
    assert [(p.heading, p.text) for p in extracted.paragraphs] == [
        ("Колебания", "Введение в колебания."),
        ("Маятник", "Период $T_0 = 2\\pi\\sqrt{L/g}$ при малых углах."),
        ("Маятник", "Второй абзац."),
    ]
    assert extract(path, TEXT).paragraphs  # plain text goes the same way


@pytest.mark.parametrize(
    ("text", "language"),
    [("Период колебаний маятника", "ru"), ("Тербеліс периоды", "kk"), ("Pendulum period", "en")],
)
def test_language_detection(text, language):
    assert detect_language(text) == language


def words(n, word="слово"):
    return " ".join(f"{word}{i}" for i in range(n))


def test_short_paragraphs_share_a_chunk_and_headings_split():
    chunks = chunk_paragraphs(
        [
            Paragraph("Первый абзац.", 1, "A"),
            Paragraph("Второй абзац.", 1, "A"),
            Paragraph("Новый раздел.", 2, "B"),
        ]
    )
    assert [(c.text, c.heading, c.page) for c in chunks] == [
        ("Первый абзац. Второй абзац.", "A", 1),
        ("Новый раздел.", "B", 2),
    ]
    assert chunks[1].embed_text == "B\nНовый раздел."


def test_long_text_is_cut_with_overlap():
    paragraphs = [Paragraph(f"{words(40, f'p{i}w')}.", i, None) for i in range(1, 12)]
    chunks = chunk_paragraphs(paragraphs)

    assert len(chunks) > 1
    assert all(len(c.text) <= CHUNK_CHARS + OVERLAP_CHARS for c in chunks)
    for previous, current in itertools.pairwise(chunks):
        tail = previous.text[-60:]
        assert tail in current.text  # the start of each chunk repeats the end of the last
    assert [c.index for c in chunks] == list(range(len(chunks)))
    assert chunks[0].page == 1 and chunks[-1].page > 1


def test_one_huge_paragraph_is_split_on_sentences():
    sentence = f"{words(30)}."
    chunks = chunk_paragraphs([Paragraph(" ".join([sentence] * 30), 4, "H")])
    assert len(chunks) > 2
    assert all(c.page == 4 and c.heading == "H" for c in chunks)
    assert all(len(c.text) <= CHUNK_CHARS + OVERLAP_CHARS for c in chunks)


def test_nothing_in_nothing_out():
    assert chunk_paragraphs([]) == []
