import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import requests
from dotenv import load_dotenv
from streamlit.testing.v1 import AppTest

APP_PATH = Path(__file__).resolve().parents[1] / "frontend" / "streamlit_app.py"
ANALYST_PAGES = [
    "Dashboard",
    "Complaint Registration",
    "Case Management",
    "Case Details",
    "Investigation Workspace",
    "Evidence Viewer",
    "Policy RAG",
    "Investigation Report",
    "Human Review",
    "Agent Monitoring",
    "Audit History",
    "Framework Comparison",
]


def login(base_url: str, username: str, password: str) -> str:
    response = requests.post(
        f"{base_url}/auth/login",
        json={"username": username, "password": password},
        timeout=15,
    )
    response.raise_for_status()
    return response.json()["access_token"]


def find_reference_case_id(base_url: str, token: str) -> int | None:
    response = requests.get(
        f"{base_url}/cases",
        headers={"Authorization": f"Bearer {token}"},
        params={"limit": 200},
        timeout=15,
    )
    response.raise_for_status()
    items = response.json().get("items", [])
    for item in items:
        if item.get("case_number") == "BFS-FRD-1001":
            return item.get("id")
    return items[0].get("id") if items else None


def render_page(token: str, page: str, case_id: int | None) -> dict[str, object]:
    app = AppTest.from_file(str(APP_PATH), default_timeout=25)
    app.session_state["token"] = token
    if case_id is not None:
        app.session_state["selected_case_id"] = case_id
    app.run()
    if not app.exception:
        app.sidebar.radio[0].set_value(page)
        app.run()
    exceptions = [str(item.value) for item in app.exception]
    errors = [str(item.value) for item in app.error]
    return {
        "page": page,
        "passed": not exceptions and not errors,
        "exceptions": exceptions,
        "errors": errors,
    }


def main() -> int:
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    base_url = os.environ.get("FINTRUST_API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
    analyst_password = os.environ.get("AUTH_BOOTSTRAP_ANALYST_PASSWORD")
    admin_password = os.environ.get("AUTH_BOOTSTRAP_ADMIN_PASSWORD")
    admin_username = os.environ.get("AUTH_BOOTSTRAP_ADMIN_USERNAME", "demo.admin")
    if not analyst_password or not admin_password:
        print(json.dumps({"passed": False, "error": "Bootstrap passwords are not configured in .env"}, indent=2))
        return 2

    try:
        analyst_token = login(base_url, "demo.fraud.analyst", analyst_password)
        admin_token = login(base_url, admin_username, admin_password)
        case_id = find_reference_case_id(base_url, analyst_token)
    except Exception as exc:
        print(json.dumps({"passed": False, "error": f"FastAPI authentication or case lookup failed: {exc}"}, indent=2))
        return 2

    results = [render_page(analyst_token, page, case_id) for page in ANALYST_PAGES]
    admin_result = render_page(admin_token, "Administration", case_id)
    results.append(admin_result)

    passed = all(bool(item["passed"]) for item in results)
    print(
        json.dumps(
            {
                "passed": passed,
                "api_base_url": base_url,
                "reference_case_id": case_id,
                "screens_tested": len(results),
                "results": results,
                "notes": [
                    "This is a live FastAPI integration render test using Streamlit AppTest.",
                    "It does not submit a human review or create/update users because those operations alter persistent records.",
                    "No password or token is printed.",
                ],
            },
            indent=2,
        )
    )
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
