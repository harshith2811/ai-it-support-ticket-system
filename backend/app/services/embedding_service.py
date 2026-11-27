"""Text embedding provider supporting Google Gemini Embeddings and local ONNX fallback."""

import logging
from typing import List, Literal, Optional

from chromadb.utils.embedding_functions import DefaultEmbeddingFunction
from google import genai
from google.genai import types

from ..config import Settings, get_settings

logger = logging.getLogger(__name__)


class EmbeddingService:
    """Generates dense vector embeddings for KB documents and ticket queries."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()
        self._local_ef: Optional[DefaultEmbeddingFunction] = None
        self._genai_client: Optional[genai.Client] = None

    @property
    def provider(self) -> Literal["gemini", "local"]:
        return self.settings.active_embedding_provider

    def _get_genai_client(self) -> genai.Client:
        if self._genai_client is None:
            self._genai_client = genai.Client(api_key=self.settings.gemini_api_key)
        return self._genai_client

    def _get_local_ef(self) -> DefaultEmbeddingFunction:
        if self._local_ef is None:
            self._local_ef = DefaultEmbeddingFunction()
        return self._local_ef

    def embed_texts(
        self,
        texts: List[str],
        task_type: Literal["RETRIEVAL_DOCUMENT", "RETRIEVAL_QUERY"] = "RETRIEVAL_DOCUMENT",
    ) -> List[List[float]]:
        """Embed a list of texts using the active embedding provider."""
        if not texts:
            return []

        if self.provider == "gemini":
            return self._embed_with_gemini(texts, task_type=task_type)
        return self._embed_local(texts)

    def embed_query(self, query: str) -> List[float]:
        """Embed a single query string."""
        vectors = self.embed_texts([query], task_type="RETRIEVAL_QUERY")
        return vectors[0]

    def _embed_with_gemini(
        self,
        texts: List[str],
        task_type: str,
    ) -> List[List[float]]:
        client = self._get_genai_client()
        vectors: List[List[float]] = []
        batch_size = 50

        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            config = types.EmbedContentConfig(
                output_dimensionality=self.settings.gemini_embedding_dim,
                task_type=task_type,
            )
            response = client.models.embed_content(
                model=self.settings.gemini_embedding_model,
                contents=batch,
                config=config,
            )
            for emb in response.embeddings:
                vectors.append(list(emb.values))

        return vectors

    def _embed_local(self, texts: List[str]) -> List[List[float]]:
        ef = self._get_local_ef()
        raw_embeddings = ef(texts)
        return [[float(x) for x in vec] for vec in raw_embeddings]
