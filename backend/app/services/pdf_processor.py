"""PDF text extraction and overlapping chunking utilities."""

from dataclasses import dataclass
from pathlib import Path
import re
from typing import List

from pypdf import PdfReader


@dataclass(frozen=True)
class TextChunk:
    """Represents a single chunk extracted from a PDF page."""

    chunk_index: int
    page_number: int
    content: str


def normalize_text(text: str) -> str:
    """Clean extracted PDF text while preserving paragraph structure."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def split_text_with_overlap(
    text: str,
    chunk_size: int = 700,
    chunk_overlap: int = 120,
) -> List[str]:
    """Split text into overlapping chunks preferring paragraph and sentence boundaries."""
    cleaned = normalize_text(text)
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    if chunk_overlap >= chunk_size:
        chunk_overlap = max(0, chunk_size // 4)

    chunks: List[str] = []
    start = 0
    text_len = len(cleaned)

    while start < text_len:
        end = min(start + chunk_size, text_len)
        if end < text_len:
            # Prefer breaking at paragraph, then newline, then sentence, then space
            window = cleaned[start:end]
            split_at = -1
            for sep in ("\n\n", "\n", ". ", "? ", "! ", " "):
                idx = window.rfind(sep)
                if idx > chunk_size * 0.4:
                    split_at = start + idx + len(sep)
                    break
            if split_at > start:
                end = split_at

        piece = cleaned[start:end].strip()
        if piece:
            chunks.append(piece)

        if end >= text_len:
            break

        next_start = end - chunk_overlap
        start = next_start if next_start > start else end

    return chunks


def extract_and_chunk_pdf(
    pdf_path: Path,
    chunk_size: int = 700,
    chunk_overlap: int = 120,
) -> tuple[int, List[TextChunk]]:
    """Extract text from all pages of a PDF and return (page_count, chunks)."""
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF file not found: {pdf_path}")

    reader = PdfReader(str(pdf_path))
    page_count = len(reader.pages)
    if page_count == 0:
        raise ValueError(f"PDF '{pdf_path.name}' contains zero pages.")

    all_chunks: List[TextChunk] = []
    chunk_counter = 0

    for page_idx, page in enumerate(reader.pages, start=1):
        raw_text = page.extract_text() or ""
        page_chunks = split_text_with_overlap(
            raw_text, chunk_size=chunk_size, chunk_overlap=chunk_overlap
        )
        for piece in page_chunks:
            all_chunks.append(
                TextChunk(
                    chunk_index=chunk_counter,
                    page_number=page_idx,
                    content=piece,
                )
            )
            chunk_counter += 1

    if not all_chunks:
        raise ValueError(
            f"No extractable text found in '{pdf_path.name}'. "
            "Scanned image-only PDFs require OCR before indexing."
        )

    return page_count, all_chunks
