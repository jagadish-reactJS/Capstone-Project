from sqlalchemy.orm import Session

from app.agents.base_agent import BaseAgent, safe_error_message
from app.config import Settings, get_settings
from app.schemas.agent_schema import (
    AgentExecutionStatus,
    PolicyRetrievalInput,
    PolicyRetrievalResult,
)
from app.services.rag_service import RAGService
from app.tools.policy_tool import PolicyEvidenceTool


class BankingPolicyRetrievalAgent(BaseAgent):
    """Retrieve grounded policy passages with citations or explicitly abstain."""

    agent_name = "banking_policy_retrieval_agent"

    def __init__(
        self,
        policy_tool: PolicyEvidenceTool | None = None,
        rag_service: RAGService | None = None,
        settings: Settings | None = None,
    ) -> None:
        super().__init__()
        self.settings = settings or get_settings()
        self.rag_service = rag_service or RAGService(self.settings)
        self.policy_tool = policy_tool or PolicyEvidenceTool(self.rag_service)

    def run(
        self,
        session: Session,
        request: PolicyRetrievalInput,
    ) -> PolicyRetrievalResult:
        try:
            answer = self.policy_tool.answer_question(
                session,
                question=request.question,
                top_k=request.top_k,
                min_similarity=request.min_similarity,
            )
            warnings = list(answer.grounding_warnings)
            result = PolicyRetrievalResult(
                agent_name=self.agent_name,
                case_number=request.case_number,
                status=AgentExecutionStatus.SUCCESS,
                warnings=warnings,
                question=request.question,
                rag_answer=answer,
                abstained=answer.abstained,
                citation_count=len(answer.citations),
            )
            self.log_result(
                result.status.value,
                abstained=answer.abstained,
                citation_count=len(answer.citations),
                retrieved_count=len(answer.retrieved_chunk_ids),
            )
            return result
        except Exception as exc:
            self.log_error(exc, case_number=request.case_number)
            return PolicyRetrievalResult(
                agent_name=self.agent_name,
                case_number=request.case_number,
                status=AgentExecutionStatus.FAILED,
                errors=[safe_error_message(exc, self.settings)],
                question=request.question,
                rag_answer=None,
                abstained=True,
                citation_count=0,
            )
