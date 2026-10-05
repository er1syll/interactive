"""Text out of uploaded files, as paragraphs with their page and section heading.

PDF (pypdf), DOCX (python-docx), Markdown and plain text. Repeated page headers
and footers, bare page numbers and end-of-line hyphenation are cleaned up.
Scanned PDFs have no text layer: they come out empty (OCR is out of scope).
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

PDF = "application/pdf"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
MARKDOWN = "text/markdown"
TEXT = "text/plain"
TYPES = {".pdf": PDF, ".docx": DOCX, ".md": MARKDOWN, ".markdown": MARKDOWN, ".txt": TEXT}

HYPHEN_BREAK = re.compile(r"(\w)-\n(\w)")
PAGE_NUMBER = re.compile(r"^\s*[-–—]?\s*\d{1,4}\s*[-–—]?\s*$")
MD_HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*#*\s*$")


@dataclass(frozen=True)
class Paragraph:
    text: str
    page: int | None
    heading: str | None


@dataclass(frozen=True)
class Extracted:
    paragraphs: list[Paragraph]
    pages: int | None


class ExtractError(Exception):
    """The file can't be read as the type it claims to be."""


def extract(path: Path, mime: str) -> Extracted:
    if mime == PDF:
        return _pdf(path)
    if mime == DOCX:
        return _docx(path)
    if mime in (MARKDOWN, TEXT):
        return _markdown(path.read_text(encoding="utf-8", errors="replace"))
    raise ExtractError(f"unsupported type {mime}")


def _blocks(text: str) -> list[str]:
    """Paragraphs of a page: split on blank lines, lines joined with spaces."""
    text = HYPHEN_BREAK.sub(r"\1\2", text)
    return [
        " ".join(line.strip() for line in block.splitlines() if line.strip())
        for block in re.split(r"\n\s*\n", text)
        if block.strip()
    ]


def _pdf(path: Path) -> Extracted:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(path)
        pages = [page.extract_text() or "" for page in reader.pages]
    except (PdfReadError, ValueError, KeyError) as exc:
        raise ExtractError(f"not a readable PDF: {exc}") from exc

    # Lines repeated at the top or bottom of most pages are running headers/footers.
    def edges(text: str) -> list[str]:
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        return lines[:2] + lines[-2:]

    counts = Counter(re.sub(r"\d+", "#", line) for text in pages for line in set(edges(text)))
    repeated = (
        {line for line, n in counts.items() if n >= max(3, len(pages) // 2)}
        if len(pages) >= 3
        else set()
    )
    paragraphs = []
    for number, text in enumerate(pages, start=1):
        kept = [
            line
            for line in text.splitlines()
            if not PAGE_NUMBER.match(line) and re.sub(r"\d+", "#", line.strip()) not in repeated
        ]
        paragraphs += [Paragraph(block, number, None) for block in _blocks("\n".join(kept))]
    return Extracted(paragraphs, len(pages))


def _docx(path: Path) -> Extracted:
    from zipfile import BadZipFile

    import docx
    from docx.opc.exceptions import PackageNotFoundError

    try:
        document = docx.Document(str(path))
    except (PackageNotFoundError, BadZipFile, KeyError, ValueError) as exc:
        raise ExtractError(f"not a readable DOCX: {exc}") from exc
    paragraphs = []
    heading: str | None = None
    for item in document.paragraphs:
        text = item.text.strip()
        if not text:
            continue
        style = (item.style.name if item.style is not None else "") or ""
        if style.startswith(("Heading", "Title", "Заголовок")):
            heading = text[:300]
            continue
        paragraphs.append(Paragraph(text, None, heading))
    for table in document.tables:
        for row in table.rows:
            cells = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
            if cells:
                paragraphs.append(Paragraph(cells, None, heading))
    return Extracted(paragraphs, None)


def _markdown(text: str) -> Extracted:
    paragraphs = []
    heading: str | None = None
    for block in re.split(r"\n\s*\n", text):
        lines = [line for line in block.splitlines() if line.strip()]
        body: list[str] = []
        for line in lines:
            match = MD_HEADING.match(line.strip())
            if match:
                if body:
                    paragraphs.append(Paragraph(" ".join(body), None, heading))
                    body = []
                heading = match.group(1)[:300]
            else:
                body.append(line.strip())
        if body:
            paragraphs.append(Paragraph(" ".join(body), None, heading))
    return Extracted(paragraphs, None)


def detect_language(text: str) -> str:
    """ru / kk / en from the letters used (Kazakh has letters Russian doesn't)."""
    sample = text[:20000].lower()
    if re.search(r"[әғқңөұүһі]", sample):
        return "kk"
    cyrillic = len(re.findall(r"[а-яё]", sample))
    latin = len(re.findall(r"[a-z]", sample))
    return "ru" if cyrillic >= latin else "en"
