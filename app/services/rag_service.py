import logging
import math
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database.models import Policy, PolicyChunk
from app.schemas.report_schema import (
    GeneratedGroundedResponse,
    PolicyCitation,
    RAGAnswer,
    RetrievedPassage,
)
from app.services.embedding_service import EmbeddingService
from app.services.gemini_service import GeminiService, detect_prompt_injection_warnings

logger = logging.getLogger(__name__)


def cosine_similarity(left: Iterable[float], right: Iterable[float]) -> float:
    left_values = [float(value) for value in left]
    right_values = [float(value) for value in right]
    if len(left_values) != len(right_values) or not left_values:
        return 0.0
    dot_product = sum(a * b for a, b in zip(left_values, right_values, strict=True))
    left_norm = math.sqrt(sum(value * value for value in left_values))
    right_norm = math.sqrt(sum(value * value for value in right_values))
    if left_norm == 0.0 or right_norm == 0.0:
        return 0.0
    return max(-1.0, min(1.0, dot_product / (left_norm * right_norm)))


class RAGService:
    """Small MySQL-backed retrieval-augmented generation demonstration."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        embedding_service: EmbeddingService | None = None,
        gemini_service: GeminiService | None = None,
        mock_mode: bool | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.mock_mode = self.settings.gemini_mock_mode if mock_mode is None else mock_mode
        self.embedding_service = embedding_service or EmbeddingService(
            self.settings,
            mock_mode=self.mock_mode,
        )
        self.gemini_service = gemini_service or GeminiService(
            self.settings,
            mock_mode=self.mock_mode,
        )

    def retrieve(
        self,
        session: Session,
        *,
        query: str,
        top_k: int | None = None,
        min_similarity: float | None = None,
    ) -> list[RetrievedPassage]:
        if not query or not query.strip():
            raise ValueError("Retrieval query cannot be empty")
        effective_top_k = top_k if top_k is not None else self.settings.rag_top_k
        effective_threshold = (
            min_similarity if min_similarity is not None else self.settings.rag_min_similarity
        )
        query_embedding = self.embedding_service.embed_texts(
            [query],
            task_type="RETRIEVAL_QUERY",
        )[0]

        statement = (
            select(PolicyChunk, Policy)
            .join(Policy, PolicyChunk.policy_id == Policy.id)
            .where(Policy.is_active.is_(True))
            .where(PolicyChunk.embedding.is_not(None))
        )
        rows = session.execute(statement).all()
        scored: list[tuple[float, PolicyChunk, Policy]] = []
        for chunk, policy in rows:
            if not isinstance(chunk.embedding, list):
                continue
            chunk_metadata = chunk.chunk_metadata or {}
            if chunk_metadata.get("embedding_model") != self.settings.gemini_embedding_model:
                continue
            if chunk_metadata.get("mock_embedding") is not self.embedding_service.mock_mode:
                continue
            similarity = cosine_similarity(query_embedding, chunk.embedding)
            scored.append((similarity, chunk, policy))

        scored.sort(key=lambda item: item[0], reverse=True)
        passages: list[RetrievedPassage] = []
        for similarity, chunk, policy in scored:
            if similarity < effective_threshold:
                continue
            metadata = dict(chunk.chunk_metadata or {})
            metadata.update(
                {
                    "document_name": policy.document_name,
                    "version": policy.version,
                    "section": chunk.section,
                    "chunk_index": chunk.chunk_index,
                    "chunk_id": chunk.id,
                }
            )
            passages.append(
                RetrievedPassage(
                    chunk_id=chunk.id,
                    policy_id=policy.id,
                    document_name=policy.document_name,
                    version=policy.version,
                    section=chunk.section,
                    chunk_index=chunk.chunk_index,
                    content=chunk.content,
                    similarity=round(similarity, 6),
                    metadata=metadata,
                )
            )
            if len(passages) >= effective_top_k:
                break

        logger.info(
            "RAG retrieval completed",
            extra={
                "candidate_count": len(scored),
                "retrieved_count": len(passages),
                "top_similarity": round(scored[0][0], 6) if scored else None,
                "threshold": effective_threshold,
            },
        )
        return passages

    def answer_question(
        self,
        session: Session,
        *,
        question: str,
        top_k: int | None = None,
        min_similarity: float | None = None,
    ) -> RAGAnswer:
        passages = self.retrieve(
            session,
            query=question,
            top_k=top_k,
            min_similarity=min_similarity,
        )
        retrieved_ids = [passage.chunk_id for passage in passages]
        warnings = detect_prompt_injection_warnings(question, "question")
        for passage in passages:
            warnings.extend(
                detect_prompt_injection_warnings(
                    passage.content,
                    f"retrieved policy chunk {passage.chunk_id}",
                )
            )

        if not passages:
            return self._abstained_answer(
                question=question,
                reason="Relevant policy evidence is unavailable in the retrieved passages.",
                retrieved_ids=[],
                warnings=warnings,
            )

        generated = self.gemini_service.generate_grounded_answer(
            question=question,
            passages=passages,
        )
        return self._finalize_generated_answer(
            question=question,
            generated=generated,
            passages=passages,
            retrieved_ids=retrieved_ids,
            warnings=warnings,
        )

    def _finalize_generated_answer(
        self,
        *,
        question: str,
        generated: GeneratedGroundedResponse,
        passages: list[RetrievedPassage],
        retrieved_ids: list[int],
        warnings: list[str],
    ) -> RAGAnswer:
        passages_by_id = {passage.chunk_id: passage for passage in passages}
        valid_citation_ids = list(
            dict.fromkeys(
                chunk_id for chunk_id in generated.cited_chunk_ids if chunk_id in passages_by_id
            )
        )
        invalid_citation_ids = [
            chunk_id for chunk_id in generated.cited_chunk_ids if chunk_id not in passages_by_id
        ]
        if invalid_citation_ids:
            warnings.append(
                "Model output cited chunk ids outside the retrieved set; those citations were rejected"
            )

        if generated.abstained:
            return self._abstained_answer(
                question=question,
                reason=generated.abstention_reason
                or "The model abstained because retrieved evidence was insufficient.",
                retrieved_ids=retrieved_ids,
                warnings=warnings,
            )

        if not valid_citation_ids:
            warnings.append(
                "A non-abstaining model answer had no valid retrieved citations, so it was converted to abstention"
            )
            return self._abstained_answer(
                question=question,
                reason="Valid policy citations were unavailable for the generated answer.",
                retrieved_ids=retrieved_ids,
                warnings=warnings,
            )

        citations = [
            self._citation_from_passage(passages_by_id[chunk_id])
            for chunk_id in valid_citation_ids
        ]
        return RAGAnswer(
            question=question,
            answer=generated.answer,
            abstained=False,
            abstention_reason=None,
            citations=citations,
            retrieved_chunk_ids=retrieved_ids,
            grounding_warnings=list(dict.fromkeys(warnings)),
            generation_model=self.settings.gemini_generation_model,
            embedding_model=self.settings.gemini_embedding_model,
            mock_mode=self.mock_mode,
        )

    def _abstained_answer(
        self,
        *,
        question: str,
        reason: str,
        retrieved_ids: list[int],
        warnings: list[str],
    ) -> RAGAnswer:
        return RAGAnswer(
            question=question,
            answer=(
                "Relevant policy evidence is unavailable, so no grounded policy answer can be provided."
            ),
            abstained=True,
            abstention_reason=reason,
            citations=[],
            retrieved_chunk_ids=retrieved_ids,
            grounding_warnings=list(dict.fromkeys(warnings)),
            generation_model=self.settings.gemini_generation_model,
            embedding_model=self.settings.gemini_embedding_model,
            mock_mode=self.mock_mode,
        )

    @staticmethod
    def _citation_from_passage(passage: RetrievedPassage) -> PolicyCitation:
        excerpt = passage.content.strip().replace("\n", " ")[:500]
        return PolicyCitation(
            chunk_id=passage.chunk_id,
            document_name=passage.document_name,
            version=passage.version,
            section=passage.section,
            chunk_index=passage.chunk_index,
            excerpt=excerpt,
            similarity=passage.similarity,
        )
