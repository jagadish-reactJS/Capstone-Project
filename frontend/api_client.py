import os
from typing import Any

import requests


class APIClientError(RuntimeError):
    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


def default_api_base_url() -> str:
    return os.environ.get("FINTRUST_API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")


class FinTrustAPIClient:
    def __init__(self, base_url: str | None = None, token: str | None = None) -> None:
        self.base_url = (base_url or default_api_base_url()).rstrip("/")
        self.token = token

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        timeout: int = 30,
    ) -> Any:
        url = f"{self.base_url}{path}"
        try:
            response = requests.request(
                method,
                url,
                headers=self._headers(),
                json=json_body,
                params=params,
                timeout=timeout,
            )
        except requests.RequestException as exc:
            raise APIClientError(
                "Cannot connect to the FastAPI backend. Verify that it is running and that FINTRUST_API_BASE_URL is correct."
            ) from exc

        if response.status_code >= 400:
            detail = "The backend request failed"
            try:
                payload = response.json()
                raw_detail = payload.get("detail")
                if isinstance(raw_detail, str):
                    detail = raw_detail
                elif raw_detail:
                    detail = "Request validation failed; check the highlighted input values"
            except ValueError:
                pass
            raise APIClientError(detail, status_code=response.status_code)

        if not response.content:
            return None
        try:
            return response.json()
        except ValueError as exc:
            raise APIClientError("The backend returned a response that was not valid JSON") from exc

    def health(self) -> dict[str, Any]:
        return self._request("GET", "/health", timeout=10)

    def login(self, username: str, password: str) -> dict[str, Any]:
        return self._request(
            "POST",
            "/auth/login",
            json_body={"username": username, "password": password},
            timeout=20,
        )

    def me(self) -> dict[str, Any]:
        return self._request("GET", "/auth/me")

    def dashboard_summary(self) -> dict[str, Any]:
        return self._request("GET", "/dashboard/summary")

    def list_cases(
        self,
        *,
        status: str | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        if status:
            params["status"] = status
        return self._request("GET", "/cases", params=params)

    def create_case(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/cases", json_body=payload)

    def get_case(self, case_id: int) -> dict[str, Any]:
        return self._request("GET", f"/cases/{case_id}")

    def investigate(self, case_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/cases/{case_id}/investigate",
            json_body=payload,
            timeout=180,
        )

    def get_report(self, case_id: int) -> dict[str, Any]:
        return self._request("GET", f"/cases/{case_id}/report")

    def submit_review(self, case_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/cases/{case_id}/review",
            json_body=payload,
            timeout=180,
        )

    def get_audit(self, case_id: int, *, limit: int = 200) -> dict[str, Any]:
        return self._request("GET", f"/cases/{case_id}/audit", params={"limit": limit})

    def list_audit(self, case_id: int, *, limit: int = 200) -> dict[str, Any]:
        return self.get_audit(case_id, limit=limit)

    def get_agent_runs(self, case_id: int, *, limit: int = 200) -> dict[str, Any]:
        return self._request("GET", f"/cases/{case_id}/agent-runs", params={"limit": limit})

    def list_agent_runs(self, case_id: int, *, limit: int = 200) -> dict[str, Any]:
        return self.get_agent_runs(case_id, limit=limit)

    def get_orchestration_comparison(self, case_id: int) -> dict[str, Any]:
        return self._request("GET", f"/cases/{case_id}/orchestration-comparison")

    def compare_orchestrations(self, case_id: int) -> dict[str, Any]:
        return self.get_orchestration_comparison(case_id)

    def list_users(self) -> dict[str, Any]:
        return self._request("GET", "/users")

    def create_user(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/users", json_body=payload, timeout=45)

    def update_user(self, user_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("PATCH", f"/users/{user_id}", json_body=payload, timeout=45)
