from app.agents.base_agent import BaseAgent, safe_error_message
from app.config import Settings, get_settings
from app.schemas.agent_schema import AgentExecutionStatus, ComplaintIntakeResult
from app.schemas.case_schema import ComplaintExtractionRequest
from app.services.gemini_service import GeminiService


class ComplaintIntakeAgent(BaseAgent):
    """Extract complaint facts with Gemini without treating output as a decision."""

    agent_name = "complaint_intake_agent"

    def __init__(
        self,
        gemini_service: GeminiService | None = None,
        settings: Settings | None = None,
    ) -> None:
        super().__init__()
        self.settings = settings or get_settings()
        self.gemini_service = gemini_service or GeminiService(self.settings)

    def run(self, request: ComplaintExtractionRequest) -> ComplaintIntakeResult:
        case_number = request.case_number or "UNKNOWN-CASE"
        try:
            extraction = self.gemini_service.extract_complaint(request)
            result = ComplaintIntakeResult(
                agent_name=self.agent_name,
                case_number=case_number,
                status=AgentExecutionStatus.SUCCESS,
                warnings=list(extraction.validation_warnings),
                extraction=extraction,
            )
            self.log_result(
                result.status.value,
                allegation_category=extraction.allegation_category.value,
                contradiction_count=len(extraction.contradictions),
                missing_information_count=len(extraction.missing_information),
            )
            return result
        except Exception as exc:
            self.log_error(exc, case_number=case_number)
            return ComplaintIntakeResult(
                agent_name=self.agent_name,
                case_number=case_number,
                status=AgentExecutionStatus.FAILED,
                errors=[safe_error_message(exc, self.settings)],
                extraction=None,
            )
