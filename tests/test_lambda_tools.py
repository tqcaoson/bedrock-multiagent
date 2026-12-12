import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location(
    "project_tools", ROOT / "lambda" / "project_tools.py"
)
project_tools = importlib.util.module_from_spec(spec)
spec.loader.exec_module(project_tools)

DEMO_DATE = "2026-12-11"


def call(action, params=None):
    return project_tools.lambda_handler(
        {"action": action, "params": params or {}, "demo_date": DEMO_DATE}
    )


def test_summary_matches_demo_seed():
    result = call("get_project_tasks")
    assert result["ok"] is True
    assert result["data"]["summary"] == {
        "total_tasks": 25,
        "completed": 18,
        "in_progress": 7,
        "overdue": 2,
        "critical_risk": 2,
        "high_risk": 2,
        "medium_risk": 1,
        "blocked": 3,
    }


def test_high_risk_tasks():
    tasks = {t["task_id"]: t for t in call("get_project_tasks")["data"]["tasks"]}
    assert tasks["TASK-012"]["risk_level"] == "HIGH"
    assert tasks["TASK-012"]["deadline"] == "2026-12-12"
    assert tasks["TASK-018"]["risk_level"] == "HIGH"
    assert tasks["TASK-018"]["deadline"] == "2026-12-13"
    assert tasks["TASK-009"]["risk_level"] == "CRITICAL"
    assert tasks["TASK-015"]["risk_level"] == "CRITICAL"


def test_task_details_and_not_found():
    found = call("get_task_details", {"task_id": "task-018"})
    assert found["ok"] is True
    assert found["data"]["task"]["blocker"]
    missing = call("get_task_details", {"task_id": "TASK-999"})
    assert missing["ok"] is False
    assert missing["error"]["code"] == "TASK_NOT_FOUND"


def test_team_progress_and_overdue_order():
    members = call("get_team_progress")["data"]["members"]
    assert {m["assignee"] for m in members} == {"Minh", "Linh", "Tuan", "Hoa"}
    overdue = call("get_overdue_tasks")["data"]["overdue_tasks"]
    assert [t["task_id"] for t in overdue] == ["TASK-009", "TASK-015"]


def test_invalid_action():
    result = call("delete_everything")
    assert result["ok"] is False
    assert result["error"]["code"] == "INVALID_ACTION"
