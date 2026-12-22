import hashlib
import logging
import math
import re
import time
from datetime import datetime, timezone
from typing import Any

from google import genai
from google.genai import types
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database.models import Policy, PolicyChunk
from app.services.gemini_service import (
    GeminiConfigurationError,
    GeminiServiceError,
    build_genai_client,
    is_retryable_exception,
)

logger = logging.getLogger(__name__)


class EmbeddingServiceError(RuntimeError):
    pass


class EmptyEmbeddingError(EmbeddingServiceError):
    pass


class EmbeddingService:
    """Generate deterministic mock embeddings or live Google embeddings."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        mock_mode: bool | None = None,
        client: genai.Client | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.mock_mode = self.settings.gemini_mock_mode if mock_mode is None else mock_mode
        self._client = client if client is not None else (
            None if self.mock_mode else build_genai_client(self.settings)
        )

    @property
    def client(self) -> genai.Client:
        if self.mock_mode:
            raise GeminiConfigurationError("No live Gemini client is available in mock mode")
        if self._client is None:
            self._client = build_genai_client(self.settings)
        return self._client

    def embed_texts(
        self,
        texts: list[str],
        *,
        task_type: str = "RETRIEVAL_DOCUMENT",
    ) -> list[list[float]]:
        if not texts:
            return []
        if any(not isinstance(text, str) or not text.strip() for text in texts):
            raise ValueError("Embedding input texts must be non-empty strings")
        if self.mock_mode:
            return [self._mock_embed(text) for text in texts]
        return [self._embed_one_live(text, task_type=task_type) for text in texts]

    def embed_policy_chunks(
        self,
        session: Session,
        *,
        document_name: str | None = None,
        version: str | None = None,
        force: bool = False,
    ) -> dict[str, int]:
        """Embed matching policy chunks and flush changes without committing the session."""
        statement = (
            select(PolicyChunk, Policy)
            .join(Policy, PolicyChunk.policy_id == Policy.id)
            .order_by(Policy.document_name, Policy.version, PolicyChunk.chunk_index)
        )
        if document_name is not None:
            statement = statement.where(Policy.document_name == document_name)
        if version is not None:
            statement = statement.where(Policy.version == version)

        rows = session.execute(statement).all()
        result = {"examined": len(rows), "embedded": 0, "skipped": 0}
        expected_dimensions = self.settings.gemini_embedding_dimensions

        for chunk, policy in rows:
            metadata = dict(chunk.chunk_metadata or {})
            existing_embedding = chunk.embedding if isinstance(chunk.embedding, list) else None
            already_current = (
                not force
                and existing_embedding is not None
                and len(existing_embedding) == expected_dimensions
                and metadata.get("embedding_model") == self.settings.gemini_embedding_model
                and metadata.get("mock_embedding") == self.mock_mode
            )
            if already_current:
                result["skipped"] += 1
                continue

            embedding_input = f"Section: {chunk.section}\n\n{chunk.content}"
            vector = self.embed_texts(
                [embedding_input],
                task_type="RETRIEVAL_DOCUMENT",
            )[0]
            embedded_at = datetime.now(timezone.utc).isoformat()
            metadata.update(
                {
                    "document_name": policy.document_name,
                    "version": policy.version,
                    "section": chunk.section,
                    "chunk_index": chunk.chunk_index,
                    "chunk_id": chunk.id,
                    "embedding_model": self.settings.gemini_embedding_model,
                    "embedding_dimensions": len(vector),
                    "embedding_task_type": "RETRIEVAL_DOCUMENT",
                    "embedded_at": embedded_at,
                    "mock_embedding": self.mock_mode,
                }
            )
            chunk.embedding = vector
            chunk.chunk_metadata = metadata
            result["embedded"] += 1

        session.flush()
        logger.info("Policy chunk embedding completed", extra=result)
        return result

    def _embed_one_live(self, text: str, *, task_type: str) -> list[float]:
        last_error: BaseException | None = None
        attempts = self.settings.gemini_max_attempts
        for attempt in range(1, attempts + 1):
            try:
                config = types.EmbedContentConfig(
                    task_type=task_type,
                    output_dimensionality=self.settings.gemini_embedding_dimensions,
                )
                response = self.client.models.embed_content(
                    model=self.settings.gemini_embedding_model,
                    contents=text,
                    config=config,
                )
                return self._parse_embedding_response(response)
            except Exception as exc:
                last_error = exc
                retryable = is_retryable_exception(exc) or isinstance(exc, EmptyEmbeddingError)
                logger.warning(
                    "Gemini embedding attempt failed",
                    extra={
                        "attempt": attempt,
                        "max_attempts": attempts,
                        "retryable": retryable,
                        "error_type": type(exc).__name__,
                    },
                )
                if not retryable or attempt == attempts:
                    break
                delay = min(
                    self.settings.gemini_retry_max_delay_seconds,
                    self.settings.gemini_retry_initial_delay_seconds * (2 ** (attempt - 1)),
                )
                time.sleep(delay)

        raise GeminiServiceError(
            f"Gemini embedding failed after {attempts} bounded attempt(s); "
            f"last error type: {type(last_error).__name__ if last_error else 'unknown'}"
        ) from last_error

    def _parse_embedding_response(self, response: Any) -> list[float]:
        embeddings = getattr(response, "embeddings", None)
        if not embeddings:
            raise EmptyEmbeddingError("Gemini returned no embeddings")
        values = getattr(embeddings[0], "values", None)
        if not values:
            raise EmptyEmbeddingError("Gemini returned an empty embedding vector")
        vector = [float(value) for value in values]
        if len(vector) != self.settings.gemini_embedding_dimensions:
            raise EmptyEmbeddingError(
                "Gemini embedding dimensionality did not match GEMINI_EMBEDDING_DIMENSIONS"
            )
        if any(not math.isfinite(value) for value in vector):
            raise EmptyEmbeddingError("Gemini embedding contained non-finite values")
        return vector

    def _mock_embed(self, text: str) -> list[float]:
        """Create a deterministic bag-of-words hash embedding for offline tests."""
        dimensions = self.settings.gemini_embedding_dimensions
        vector = [0.0] * dimensions
        tokens = re.findall(r"[a-z0-9]+", text.casefold())
        counts: dict[str, int] = {}
        for token in tokens:
            counts[token] = counts.get(token, 0) + 1
        if not counts:
            counts[text] = 1

        for token, count in counts.items():
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            index = int.from_bytes(digest[:8], "big") % dimensions
            sign = 1.0 if digest[8] % 2 == 0 else -1.0
            weight = 1.0 + math.log(count)
            vector[index] += sign * weight

        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0:
            digest = hashlib.sha256(text.encode("utf-8")).digest()
            vector[int.from_bytes(digest[:8], "big") % dimensions] = 1.0
            norm = 1.0
        return [round(value / norm, 8) for value in vector]
