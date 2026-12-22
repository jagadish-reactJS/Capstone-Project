from sqlalchemy.orm import Session

from app.agents.base_agent import BaseAgent, safe_error_message
from app.config import Settings, get_settings
from app.schemas.agent_schema import (
    AgentExecutionStatus,
    EvidenceRetrievalInput,
    EvidenceRetrievalResult,
)
from app.tools.transaction_tool import TransactionEvidenceTool


class TransactionDeviceEvidenceAgent(BaseAgent):
    """Retrieve transaction, device, and authentication evidence through read-only tools."""

    agent_name = "transaction_device_evidence_agent"

    def __init__(
        self,
        transaction_tool: TransactionEvidenceTool | None = None,
        settings: Settings | None = None,
    ) -> None:
        super().__init__()
        self.settings = settings or get_settings()
        self.transaction_tool = transaction_tool or TransactionEvidenceTool()

    def run(
        self,
        session: Session,
        request: EvidenceRetrievalInput,
    ) -> EvidenceRetrievalResult:
        try:
            bundle = self.transaction_tool.get_case_evidence_bundle(
                session,
                case_number=request.case_number,
                transaction_reference=request.transaction_reference,
            )
            status = (
                AgentExecutionStatus.PARTIAL
                if bundle.missing_evidence
                else AgentExecutionStatus.SUCCESS
            )
            result = EvidenceRetrievalResult(
                agent_name=self.agent_name,
                case_number=request.case_number,
                status=status,
                warnings=list(bundle.retrieval_warnings),
                evidence_bundle=bundle,
            )
            self.log_result(
                status.value,
                transaction_present=bundle.transaction is not None,
                device_present=bundle.device is not None,
                evidence_record_count=len(bundle.evidence_records),
                missing_evidence_count=len(bundle.missing_evidence),
            )
            return result
        except Exception as exc:
            self.log_error(exc, case_number=request.case_number)
            return EvidenceRetrievalResult(
                agent_name=self.agent_name,
                case_number=request.case_number,
                status=AgentExecutionStatus.FAILED,
                errors=[safe_error_message(exc, self.settings)],
                evidence_bundle=None,
            )
