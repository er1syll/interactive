"""Paragraphs → overlapping chunks of about 500 tokens (docs/06_ai_modules.md §3.1).

Sizes are in characters (~4 per token), so no tokenizer is needed. Paragraphs are
kept whole when they fit (a formula stays with its paragraph); a new heading
always starts a new chunk; longer paragraphs are split on sentences.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .extract import Paragraph

CHUNK_CHARS = 2000
OVERLAP_CHARS = 320
SENTENCE_END = re.compile(r"(?<=[.!?…])\s+")


@dataclass(frozen=True)
class Chunk:
    index: int
    text: str
    page: int | None
    heading: str | None

    @property
    def tokens(self) -> int:
        return max(1, len(self.text) // 4)

    @property
    def embed_text(self) -> str:
        return f"{self.heading}\n{self.text}" if self.heading else self.text


def _pieces(text: str) -> list[str]:
    if len(text) <= CHUNK_CHARS:
        return [text]
    pieces: list[str] = []
    for sentence in SENTENCE_END.split(text):
        while len(sentence) > CHUNK_CHARS:  # one huge "sentence": cut at a space
            cut = sentence.rfind(" ", 0, CHUNK_CHARS)
            cut = cut if cut > CHUNK_CHARS // 2 else CHUNK_CHARS
            pieces.append(sentence[:cut])
            sentence = sentence[cut:].lstrip()
        if sentence:
            pieces.append(sentence)
    return pieces


def _tail(text: str) -> str:
    """The last ~OVERLAP_CHARS of a chunk, starting at a word."""
    if len(text) <= OVERLAP_CHARS:
        return text
    start = text.find(" ", len(text) - OVERLAP_CHARS)
    return text[start + 1 :] if start >= 0 else text[-OVERLAP_CHARS:]


def chunk_paragraphs(paragraphs: list[Paragraph]) -> list[Chunk]:
    chunks: list[Chunk] = []
    buffer: list[str] = []
    page: int | None = None
    heading: str | None = None
    fresh = False  # does the buffer hold anything beyond the overlap?

    def flush(keep_overlap: bool) -> None:
        nonlocal buffer, fresh
        if buffer and fresh:
            text = " ".join(buffer)
            chunks.append(Chunk(len(chunks), text, page, heading))
            buffer = [_tail(text)] if keep_overlap else []
        elif not keep_overlap:
            buffer = []
        fresh = False

    for paragraph in paragraphs:
        if paragraph.heading != heading:
            flush(keep_overlap=False)
            heading = paragraph.heading
        for piece in _pieces(paragraph.text):
            if fresh and len(" ".join(buffer)) + len(piece) + 1 > CHUNK_CHARS:
                flush(keep_overlap=True)
            if not fresh:
                page = paragraph.page
            buffer.append(piece)
            fresh = True
    flush(keep_overlap=False)
    return chunks
