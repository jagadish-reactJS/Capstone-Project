import asyncio
from datetime import datetime, timezone
from typing import Any, AsyncGenerator, Callable

from google.adk.agents import Agent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events.event import Event
from google.adk.events.event_actions import EventActions
from pydantic import Field


class InvestigationStepAgent(Agent):
    """
    Deterministic ADK agent step that preserves shared investigation context.

    The step uses the google-adk runtime and carries the configured Gemini model
    metadata, but consequential business logic remains inside the explicitly approved
    FinTrust agents/tools rather than in free-form model output.
    """

    step_key: str
    step_handler: Callable[[dict[str, Any]], dict[str, Any]] = Field(exclude=True)

    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        state = dict(ctx.session.state)
        try:
            payload = await asyncio.to_thread(self.step_handler, state)
        except Exception as exc:
            payload = {
                "result": {
                    "agent_name": self.name,
                    "case_number": state.get("investigation_request", {}).get("case_number", "unknown"),
                    "status": "failed",
                    "warnings": [],
                    "errors": [f"unhandled ADK step error: {type(exc).__name__}"],
                },
                "trace_details": {"unhandled_error_type": type(exc).__name__},
                "evidence_references": [],
            }

        result = payload.get("result") or {}
        status = str(result.get("status", "failed"))
        trace = list(state.get("trace") or [])
        trace.append(
            {
                "framework": "adk",
                "step": self.step_key,
                "agent_name": self.name,
                "status": status,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "details": payload.get("trace_details") or {},
                "evidence_references": payload.get("evidence_references") or [],
            }
        )
        state_delta = {
            self.step_key: result,
            "trace": trace,
        }
        yield Event(
            invocation_id=ctx.invocation_id,
            author=self.name,
            actions=EventActions(state_delta=state_delta),
            output={
                "step": self.step_key,
                "status": status,
                "uses_configured_gemini_model": self.model,
            },
        )
