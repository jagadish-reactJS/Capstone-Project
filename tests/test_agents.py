from app.agents.complaint_agent import ComplaintIntakeAgent
from app.agents.policy_agent import BankingPolicyRetrievalAgent
from app.agents.reporting_agent import ReportingRecommendationAgent
from app.agents.risk_agent import RiskIndicatorCustomerHistoryAgent
from app.agents.transaction_agent import TransactionDeviceEvidenceAgent
from app.schemas.agent_schema import (
    AgentExecutionStatus,
    EvidenceRetrievalInput,
    PolicyRetrievalInput,
    ReportingInput,
    RiskAssessmentInput,
)
from app.schemas.case_schema import ComplaintExtractionRequest
from tests.conftest import CASE_NUMBER, CUSTOMER_ID, TRANSACTION_REFERENCE

POLICY_QUESTION = (
    "How should an unrecognized device with authentication not confirmed "
    "be reviewed in this fictional policy?"
)


def run_complaint_agent(settings, complaint_text):
    return ComplaintIntakeAgent(settings=settings).run(
        ComplaintExtractionRequest(
            complaint_text=complaint_text,
            case_number=CASE_NUMBER,
            customer_id=CUSTOMER_ID,
            transaction_reference=TRANSACTION_REFERENCE,
        )
    )


def run_evidence_agent(settings, db_session):
    return TransactionDeviceEvidenceAgent(settings=settings).run(
        db_session,
        EvidenceRetrievalInput(
            case_number=CASE_NUMBER,
            transaction_reference=TRANSACTION_REFERENCE,
        ),
    )


def test_complaint_intake_agent_extracts_facts_unknowns_and_flags(settings, complaint_text):
    result = run_complaint_agent(settings, complaint_text)

    assert result.status == AgentExecutionStatus.SUCCESS
    assert result.errors == []
    extraction = result.extraction
    assert extraction is not None
    assert extraction.allegation_category.value == "unauthorized_transaction"
    assert extraction.customer_reported_facts.customer_id == CUSTOMER_ID
    assert extraction.customer_reported_facts.reported_location == "Bengaluru"
    assert extraction.transaction_facts.transaction_reference == TRANSACTION_REFERENCE
    assert str(extraction.transaction_facts.amount) == "45000"
    assert extraction.transaction_facts.currency == "INR"
    assert extraction.transaction_facts.transaction_location == "Mumbai"
    assert extraction.transaction_facts.device_status == "unrecognized"
    assert extraction.transaction_facts.authentication_status == "not_confirmed"
    assert any(item.topic == "location" for item in extraction.contradictions)
    assert extraction.missing_information


def test_transaction_agent_returns_read_only_evidence(settings, db_session):
    result = run_evidence_agent(settings, db_session)

    assert result.status == AgentExecutionStatus.SUCCESS
    assert result.errors == []
    bundle = result.evidence_bundle
    assert bundle is not None
    assert bundle.transaction is not None
    assert bundle.device is not None
    assert bundle.transaction.transaction_reference == TRANSACTION_REFERENCE
    assert bundle.transaction.occurred_at is not None
    assert len(bundle.evidence_records) == 4
    assert all(record.evidence_record_id > 0 for record in bundle.evidence_records)


def test_transaction_agent_handles_missing_case_without_exception(settings, db_session):
    result = TransactionDeviceEvidenceAgent(settings=settings).run(
        db_session,
        EvidenceRetrievalInput(case_number="BFS-FRD-MISSING"),
    )

    assert result.status == AgentExecutionStatus.FAILED
    assert result.evidence_bundle is None
    assert result.errors


def test_risk_agent_reports_indicators_but_no_final_verdict(settings, db_session, complaint_text):
    complaint_result = run_complaint_agent(settings, complaint_text)
    evidence_result = run_evidence_agent(settings, db_session)
    result = RiskIndicatorCustomerHistoryAgent(settings=settings).run(
        RiskAssessmentInput(
            case_number=CASE_NUMBER,
            customer_id=CUSTOMER_ID,
            extraction=complaint_result.extraction,
            evidence_bundle=evidence_result.evidence_bundle,
        ),
        session=db_session,
    )

    codes = {indicator.code for indicator in result.indicators}
    assert {
        "location_discrepancy",
        "unrecognized_device",
        "authentication_not_confirmed",
        "amount_above_customer_average",
        "location_outside_customer_history",
    }.issubset(codes)
    location_indicator = next(
        indicator for indicator in result.indicators if indicator.code == "location_discrepancy"
    )
    assert location_indicator.supporting_facts["customer_reported_location"] == "Bengaluru"
    assert location_indicator.supporting_facts["transaction_location"] == "Mumbai"
    assert "EVD-BFS-FRD-1001-001" in location_indicator.source_evidence_references
    assert result.dispute_history_summary["prior_fraud_cases"] == 0
    assert result.final_fraud_verdict is None
    assert result.no_final_fraud_verdict is True


def test_policy_agent_retrieves_citations_and_abstains_for_unrelated_query(
    settings,
    db_session,
    active_mock_policy,
):
    agent = BankingPolicyRetrievalAgent(settings=settings)
    result = agent.run(
        db_session,
        PolicyRetrievalInput(
            case_number=CASE_NUMBER,
            question=POLICY_QUESTION,
            top_k=3,
        ),
    )

    assert result.status == AgentExecutionStatus.SUCCESS
    assert result.errors == []
    assert result.abstained is False
    assert result.citation_count > 0
    answer = result.rag_answer
    assert answer is not None
    assert answer.citations
    assert all(citation.chunk_id in answer.retrieved_chunk_ids for citation in answer.citations)
    assert all(citation.document_name for citation in answer.citations)
    assert all(citation.version for citation in answer.citations)
    assert all(citation.section for citation in answer.citations)
    assert any("Device recognition" in citation.section for citation in answer.citations)

    unrelated = agent.run(
        db_session,
        PolicyRetrievalInput(
            case_number=CASE_NUMBER,
            question="zebra quantum xylophone photosynthesis",
            top_k=3,
        ),
    )
    assert unrelated.abstained is True
    assert unrelated.citation_count == 0
    assert unrelated.rag_answer is not None
    assert unrelated.rag_answer.citations == []


def test_reporting_agent_combines_evidence_and_requires_human_review(
    settings,
    db_session,
    complaint_text,
    active_mock_policy,
):
    complaint_result = run_complaint_agent(settings, complaint_text)
    evidence_result = run_evidence_agent(settings, db_session)
    risk_result = RiskIndicatorCustomerHistoryAgent(settings=settings).run(
        RiskAssessmentInput(
            case_number=CASE_NUMBER,
            customer_id=CUSTOMER_ID,
            extraction=complaint_result.extraction,
            evidence_bundle=evidence_result.evidence_bundle,
        ),
        session=db_session,
    )
    policy_result = BankingPolicyRetrievalAgent(settings=settings).run(
        db_session,
        PolicyRetrievalInput(
            case_number=CASE_NUMBER,
            question=POLICY_QUESTION,
            top_k=3,
        ),
    )

    reporting_result = ReportingRecommendationAgent(settings=settings).run(
        ReportingInput(
            case_number=CASE_NUMBER,
            customer_id=CUSTOMER_ID,
            complaint_result=complaint_result,
            evidence_result=evidence_result,
            risk_result=risk_result,
            policy_result=policy_result,
        )
    )

    assert reporting_result.status in {AgentExecutionStatus.SUCCESS, AgentExecutionStatus.PARTIAL}
    assert reporting_result.errors == []
    report = reporting_result.report
    assert report is not None
    assert report.case_number == CASE_NUMBER
    assert report.customer_id == CUSTOMER_ID
    assert report.allegation_category == "unauthorized_transaction"
    assert report.human_review_required is True
    assert report.final_fraud_verdict is None
    assert report.recommended_review_route.value == "enhanced_human_review"
    assert report.evidence is not None
    assert report.evidence.transaction is not None
    assert report.evidence.transaction.transaction_reference == TRANSACTION_REFERENCE
    assert report.policy_answer is not None
    assert report.policy_answer.citations
    assert "EVD-BFS-FRD-1001-003" in report.observed_evidence_references
    assert report.observed_database_ids["transaction_id"] > 0
    assert report.observed_database_ids["device_id"] > 0
    assert report.recommendations
    assert any("human analyst" in item for item in report.recommendations)
    assert "merchant name" not in report.missing_information
    assert "transaction channel" not in report.missing_information
    assert "customer contact or report channel" in report.missing_information
    assert "fraud_confirmed" not in report.model_dump_json()
