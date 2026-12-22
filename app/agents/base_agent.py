import logging
from typing import Any

from app.config import Settings


def safe_error_message(exc: BaseException, settings: Settings | None = None) -> str:
    """Return a bounded error string with configured secret values redacted."""
    message = str(exc) or "no error detail supplied"
    if settings is not None and settings.gemini_api_key is not None:
        secret = settings.gemini_api_key.get_secret_value()
        if secret:
            message = message.replace(secret, "[redacted-secret]")
    if settings is not None and settings.mysql_password is not None:
        secret = settings.mysql_password.get_secret_value()
        if secret:
            message = message.replace(secret, "[redacted-secret]")
    return f"{type(exc).__name__}: {message[:500]}"


class BaseAgent:
    """Small shared agent base with a stable name and class-specific logger."""

    agent_name = "base_agent"

    def __init__(self) -> None:
        self.logger = logging.getLogger(f"{__package__}.{self.__class__.__name__}")

    def log_result(self, status: str, **fields: Any) -> None:
        self.logger.info(
            "Agent execution completed",
            extra={"agent_name": self.agent_name, "status": status, **fields},
        )

    def log_error(self, exc: BaseException, **fields: Any) -> None:
        self.logger.error(
            "Agent execution failed",
            exc_info=True,
            extra={
                "agent_name": self.agent_name,
                "error_type": type(exc).__name__,
                **fields,
            },
        )
