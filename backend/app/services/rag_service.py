"""ChromaDB vector store service for Knowledge Base indexing and semantic retrieval."""

import logging
from pathlib import Path
from typing import Dict, List, Optional

import chromadb

from ..config import Settings, get_settings
from ..database import DatabaseManager, utc_now_iso
from ..models import KnowledgeDocumentResponse, RetrievedChunk
from .embedding_service import EmbeddingService
from .pdf_processor import extract_and_chunk_pdf

logger = logging.getLogger(__name__)


class RAGService:
    """Manages ChromaDB collections, PDF ingestion, and semantic retrieval."""

    def __init__(
        self,
        db: DatabaseManager,
        settings: Optional[Settings] = None,
        embedding_service: Optional[EmbeddingService] = None,
    ) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.embedding_service = embedding_service or EmbeddingService(self.settings)

        chroma_dir = self.settings.chroma_path
        chroma_dir.mkdir(parents=True, exist_ok=True)
        self.client = chromadb.PersistentClient(path=str(chroma_dir))

    @property
    def active_collection_name(self) -> str:
        return f"it_kb_{self.embedding_service.provider}"

    def _get_collection(self, provider: Optional[str] = None):
        name = f"it_kb_{provider or self.embedding_service.provider}"
        return self.client.get_or_create_collection(
            name=name,
            metadata={"hnsw:space": "cosine"},
        )

    def index_pdf(
        self,
        pdf_path: Path,
        filename: str,
        doc_id: str,
    ) -> KnowledgeDocumentResponse:
        """Extract text, chunk, embed, and store a troubleshooting PDF in ChromaDB."""
        page_count, chunks = extract_and_chunk_pdf(
            pdf_path=pdf_path,
            chunk_size=self.settings.chunk_size,
            chunk_overlap=self.settings.chunk_overlap,
        )

        provider = self.embedding_service.provider
        collection = self._get_collection(provider)

        # Remove stale chunks if re-indexing an existing document ID
        existing = collection.get(where={"doc_id": doc_id})
        if existing and existing.get("ids"):
            collection.delete(ids=existing["ids"])

        texts = [c.content for c in chunks]
        embeddings = self.embedding_service.embed_texts(
            texts, task_type="RETRIEVAL_DOCUMENT"
        )

        ids = [f"{doc_id}_chunk_{c.chunk_index}" for c in chunks]
        metadatas = [
            {
                "doc_id": doc_id,
                "filename": filename,
                "page_number": c.page_number,
                "chunk_index": c.chunk_index,
                "embedding_provider": provider,
            }
            for c in chunks
        ]

        collection.add(
            ids=ids,
            documents=texts,
            embeddings=embeddings,
            metadatas=metadatas,
        )

        doc_record = self.db.upsert_knowledge_document(
            {
                "doc_id": doc_id,
                "filename": filename,
                "file_path": str(pdf_path),
                "page_count": page_count,
                "chunk_count": len(chunks),
                "embedding_provider": provider,
                "uploaded_at": utc_now_iso(),
            }
        )
        return KnowledgeDocumentResponse(**doc_record)

    def delete_document(self, doc_id: str) -> bool:
        """Delete a document from ChromaDB collections, SQLite metadata, and disk."""
        doc = self.db.delete_knowledge_document(doc_id)
        if not doc:
            return False

        for prov in ("gemini", "local"):
            try:
                coll = self._get_collection(prov)
                existing = coll.get(where={"doc_id": doc_id})
                if existing and existing.get("ids"):
                    coll.delete(ids=existing["ids"])
            except Exception as exc:
                logger.warning("Cleanup warning for %s collection: %s", prov, exc)

        file_path = Path(doc["file_path"])
        if file_path.exists() and self.settings.uploads_path in file_path.resolve().parents:
            try:
                file_path.unlink()
            except OSError as exc:
                logger.warning("Could not delete file %s: %s", file_path, exc)

        return True

    def reindex_all_documents(self) -> List[KnowledgeDocumentResponse]:
        """Re-index all stored PDFs using the currently active embedding provider."""
        docs = self.db.list_knowledge_documents()
        reindexed: List[KnowledgeDocumentResponse] = []
        for doc in docs:
            path = Path(doc["file_path"])
            if path.exists():
                reindexed.append(
                    self.index_pdf(
                        pdf_path=path,
                        filename=doc["filename"],
                        doc_id=doc["doc_id"],
                    )
                )
        return reindexed

    def count_chunks(self) -> int:
        """Count indexed chunks in the active collection."""
        try:
            return self._get_collection().count()
        except Exception:
            return 0

    def retrieve(
        self,
        query: str,
        top_k: Optional[int] = None,
        min_score: Optional[float] = None,
    ) -> List[RetrievedChunk]:
        """Perform semantic similarity search against the active ChromaDB collection."""
        collection = self._get_collection()
        total = collection.count()
        if total == 0:
            return []

        k = min(top_k or self.settings.rag_top_k, total)
        threshold = (
            self.settings.rag_min_relevance_score
            if min_score is None
            else min_score
        )

        query_embedding = self.embedding_service.embed_query(query)
        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=k,
            include=["documents", "metadatas", "distances"],
        )

        ids_list = (results.get("ids") or [[]])[0]
        docs_list = (results.get("documents") or [[]])[0]
        metas_list = (results.get("metadatas") or [[]])[0]
        dists_list = (results.get("distances") or [[]])[0]

        retrieved: List[RetrievedChunk] = []
        for chunk_id, content, meta, dist in zip(ids_list, docs_list, metas_list, dists_list):
            score = round(max(0.0, min(1.0, 1.0 - float(dist))), 4)
            if score < threshold:
                continue
            meta_dict: Dict = meta or {}
            retrieved.append(
                RetrievedChunk(
                    chunk_id=str(chunk_id),
                    doc_id=str(meta_dict.get("doc_id", "unknown")),
                    filename=str(meta_dict.get("filename", "unknown.pdf")),
                    page_number=int(meta_dict.get("page_number", 1)),
                    content=str(content),
                    relevance_score=score,
                )
            )

        retrieved.sort(key=lambda c: c.relevance_score, reverse=True)
        return retrieved
