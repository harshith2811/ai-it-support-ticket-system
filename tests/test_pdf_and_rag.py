"""Tests for PDF extraction, text chunking, and ChromaDB RAG retrieval."""

from pathlib import Path

import pytest

from backend.app.config import Settings
from backend.app.database import DatabaseManager
from backend.app.services.embedding_service import EmbeddingService
from backend.app.services.pdf_processor import extract_and_chunk_pdf, split_text_with_overlap
from backend.app.services.rag_service import RAGService


def test_split_text_with_overlap():
    text = ("Paragraph one explains VPN Error 619 resolution steps. " * 20).strip()
    chunks = split_text_with_overlap(text, chunk_size=220, chunk_overlap=40)
    assert len(chunks) > 2
    assert all(len(c) <= 220 for c in chunks)


def test_pdf_extraction_and_chromadb_rag(tmp_path: Path):
    # Generate a temporary PDF
    pdf_path = tmp_path / "vpn_guide.pdf"
    # Build via reportlab directly in tmp_path
    from reportlab.lib.pagesizes import LETTER
    from reportlab.platypus import Paragraph, SimpleDocTemplate
    from reportlab.lib.styles import getSampleStyleSheet

    styles = getSampleStyleSheet()
    doc = SimpleDocTemplate(str(pdf_path), pagesize=LETTER)
    doc.build(
        [
            Paragraph("VPN Error 619 Troubleshooting", styles["Heading1"]),
            Paragraph(
                "To resolve VPN Error 619 on GlobalProtect, enable SSL Fallback TCP 443 "
                "and approve the MFA push prompt in your Authenticator mobile app.",
                styles["BodyText"],
            ),
        ]
    )

    page_count, chunks = extract_and_chunk_pdf(pdf_path, chunk_size=500, chunk_overlap=50)
    assert page_count == 1
    assert len(chunks) >= 1
    assert "SSL Fallback TCP 443" in chunks[0].content

    settings = Settings(
        gemini_api_key="",
        embedding_provider="local",
        sqlite_db_path=str(tmp_path / "test.db"),
        chroma_db_path=str(tmp_path / "chroma"),
        upload_dir=str(tmp_path / "uploads"),
        rag_min_relevance_score=0.1,
    )
    db = DatabaseManager(settings.sqlite_path)
    emb = EmbeddingService(settings)
    assert emb.provider == "local"

    rag = RAGService(db=db, settings=settings, embedding_service=emb)
    indexed = rag.index_pdf(pdf_path=pdf_path, filename="vpn_guide.pdf", doc_id="doc_vpn_test")
    assert indexed.chunk_count >= 1
    assert rag.count_chunks() == indexed.chunk_count

    results = rag.retrieve("GlobalProtect Error 619 MFA", top_k=2, min_score=0.0)
    assert len(results) >= 1
    assert results[0].filename == "vpn_guide.pdf"
    assert "SSL Fallback TCP 443" in results[0].content

    assert rag.delete_document("doc_vpn_test") is True
    assert rag.count_chunks() == 0
