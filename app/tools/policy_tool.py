import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Policy, PolicyChunk
from app.schemas.evidence_schema import PolicyChunkEvidence
from app.schemas.report_schema import RAGAnswer, RetrievedPassage
from app.services.rag_service import RAGService

logger = logging.getLogger(__name__)


def policy_chunk_to_schema(chunk: PolicyChunk, policy: Policy) -> PolicyChunkEvidence:
    return PolicyChunkEvidence(
        chunk_id=chunk.id,
        policy_id=policy.id,
        document_name=policy.document_name,
        version=policy.version,
        section=chunk.section,
        chunk_index=chunk.chunk_index,
        content=chunk.content,
        chunk_metadata=dict(chunk.chunk_metadata or {}),
        has_embedding=isinstance(chunk.embedding, list) and bool(chunk.embedding),
        created_at=chunk.created_at,
        updated_at=chunk.updated_at,
    )


class PolicyEvidenceTool:
    """Approved read-only policy retrieval access."""

    name = "policy_tool"

    def __init__(self, rag_service: RAGService) -> None:
        self.rag_service = rag_service

    def list_active_policy_chunks(self, session: Session) -> list[PolicyChunkEvidence]:
        """Read active policy chunks without modifying embeddings, rows, or metadata."""
        rows = session.execute(
            select(PolicyChunk, Policy)
            .join(Policy, PolicyChunk.policy_id == Policy.id)
            .where(Policy.is_active.is_(True))
            .order_by(Policy.document_name, Policy.version, PolicyChunk.chunk_index)
        ).all()
        return [policy_chunk_to_schema(chunk, policy) for chunk, policy in rows]

    def retrieve_passages(
        self,
        session: Session,
        *,
        query: str,
        top_k: int | None = None,
        min_similarity: float | None = None,
    ) -> list[RetrievedPassage]:
        """Retrieve policy passages read-only using the configured RAG service."""
        passages = self.rag_service.retrieve(
            session,
            query=query,
            top_k=top_k,
            min_similarity=min_similarity,
        )
        logger.info(
            "Policy passages retrieved through read-only tool",
            extra={"retrieved_count": len(passages)},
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
        """Generate a grounded answer or explicit abstention using read-only retrieval."""
        answer = self.rag_service.answer_question(
            session,
            question=question,
            top_k=top_k,
            min_similarity=min_similarity,
        )
        logger.info(
            "Policy answer generated through read-only tool",
            extra={
                "abstained": answer.abstained,
                "citation_count": len(answer.citations),
            },
        )
        return answer
