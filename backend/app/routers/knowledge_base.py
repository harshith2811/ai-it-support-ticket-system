"""FastAPI router for Knowledge Base PDF upload, ChromaDB indexing, and semantic search."""

from pathlib import Path
import re
from typing import List
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from ..config import PROJECT_ROOT
from ..container import ServiceContainer, get_container
from ..models import KBSearchRequest, KBSearchResponse, KnowledgeDocumentResponse

router = APIRouter(prefix="/api/kb", tags=["Knowledge Base"])

MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # 20 MB


def _sanitize_filename(filename: str) -> str:
    base = Path(filename).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return cleaned or "document.pdf"


@router.post(
    "/upload",
    response_model=KnowledgeDocumentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and index a troubleshooting PDF into ChromaDB",
)
async def upload_kb_pdf(
    file: UploadFile = File(...),
    container: ServiceContainer = Depends(get_container),
) -> KnowledgeDocumentResponse:
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF (.pdf) files are accepted.",
        )

    content = await file.read()
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded PDF file is empty.",
        )
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="PDF file exceeds 20 MB limit.",
        )

    safe_name = _sanitize_filename(file.filename)
    doc_id = f"doc_{uuid.uuid4().hex[:10]}"
    dest_path = container.settings.uploads_path / f"{doc_id}_{safe_name}"
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    dest_path.write_bytes(content)

    try:
        doc = container.rag_service.index_pdf(
            pdf_path=dest_path,
            filename=safe_name,
            doc_id=doc_id,
        )
        container.realtime.publish("kb_updated", {"action": "upload", "doc_id": doc.doc_id})
        return doc
    except ValueError as exc:
        if dest_path.exists():
            dest_path.unlink(missing_ok=True)
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except Exception as exc:
        if dest_path.exists():
            dest_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to index PDF: {exc}",
        ) from exc


@router.get(
    "/documents",
    response_model=List[KnowledgeDocumentResponse],
    summary="List all indexed troubleshooting PDF documents",
)
def list_kb_documents(
    container: ServiceContainer = Depends(get_container),
) -> List[KnowledgeDocumentResponse]:
    docs = container.db.list_knowledge_documents()
    return [KnowledgeDocumentResponse(**d) for d in docs]


@router.delete(
    "/documents/{doc_id}",
    status_code=status.HTTP_200_OK,
    summary="Delete a document and its embeddings from ChromaDB",
)
def delete_kb_document(
    doc_id: str,
    container: ServiceContainer = Depends(get_container),
) -> dict:
    deleted = container.rag_service.delete_document(doc_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Knowledge Base document '{doc_id}' not found.",
        )
    container.realtime.publish("kb_updated", {"action": "delete", "doc_id": doc_id})
    return {"status": "deleted", "doc_id": doc_id}


@router.post(
    "/search",
    response_model=KBSearchResponse,
    summary="Run semantic similarity search against ChromaDB",
)
def search_kb(
    payload: KBSearchRequest,
    container: ServiceContainer = Depends(get_container),
) -> KBSearchResponse:
    results = container.rag_service.retrieve(
        query=payload.query,
        top_k=payload.top_k,
        min_score=0.0,
    )
    return KBSearchResponse(query=payload.query, results=results)


@router.post(
    "/seed-samples",
    response_model=List[KnowledgeDocumentResponse],
    summary="Index bundled sample troubleshooting PDFs into ChromaDB",
)
def seed_sample_pdfs(
    container: ServiceContainer = Depends(get_container),
) -> List[KnowledgeDocumentResponse]:
    sample_dir = PROJECT_ROOT / "sample_docs"
    pdfs = sorted(sample_dir.glob("*.pdf"))
    if not pdfs:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No sample PDFs found in sample_docs/.",
        )

    existing_by_name = {
        d["filename"]: d["doc_id"] for d in container.db.list_knowledge_documents()
    }
    indexed: List[KnowledgeDocumentResponse] = []
    for pdf_path in pdfs:
        doc_id = existing_by_name.get(pdf_path.name) or f"sample_{pdf_path.stem.lower()[:24]}"
        indexed.append(
            container.rag_service.index_pdf(
                pdf_path=pdf_path,
                filename=pdf_path.name,
                doc_id=doc_id,
            )
        )
    container.realtime.publish("kb_updated", {"action": "seed", "count": len(indexed)})
    return indexed


@router.post(
    "/reindex",
    response_model=List[KnowledgeDocumentResponse],
    summary="Re-index all stored PDFs with the current embedding provider",
)
def reindex_kb(
    container: ServiceContainer = Depends(get_container),
) -> List[KnowledgeDocumentResponse]:
    docs = container.rag_service.reindex_all_documents()
    container.realtime.publish("kb_updated", {"action": "reindex", "count": len(docs)})
    return docs
