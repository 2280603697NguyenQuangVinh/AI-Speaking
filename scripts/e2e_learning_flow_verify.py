#!/usr/bin/env python3
import json
import sys
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Optional, Union
from urllib import request, error


BASE_URL = "http://localhost:8000"


@dataclass
class HttpResult:
    status: int
    body: Optional[Union[dict, list]]
    raw: str


def http_json(method: str, path: str, payload: Any = None, token: Optional[str] = None) -> HttpResult:
    url = f"{BASE_URL}{path}"
    data = None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
    req = request.Request(url, method=method, data=data, headers=headers)
    try:
        with request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8")
            body = json.loads(raw) if raw else None
            return HttpResult(resp.status, body, raw)
    except error.HTTPError as e:
        raw = e.read().decode("utf-8")
        try:
            body = json.loads(raw) if raw else None
        except json.JSONDecodeError:
            body = None
        return HttpResult(e.code, body, raw)


def require(cond: bool, message: str):
    if not cond:
        raise AssertionError(message)


def main():
    run_id = uuid.uuid4().hex[:8]
    email = f"qa_{run_id}@example.com"
    password = "Test@123456"
    now = datetime.utcnow().isoformat()

    report = {"runId": run_id, "startedAt": now, "steps": []}

    # 0) register
    register_res = http_json(
        "POST",
        "/auth/register",
        {"email": email, "password": password, "displayName": f"QA {run_id}", "jlptLevel": "N5"},
    )
    require(register_res.status in (201, 400), f"register unexpected status: {register_res.status}")
    report["steps"].append({"step": "register", "status": register_res.status, "response": register_res.body})

    # 1) login
    login_res = http_json("POST", "/auth/login", {"email": email, "password": password})
    require(login_res.status == 200, f"login failed: {login_res.status} {login_res.raw}")
    require(isinstance(login_res.body, dict) and "accessToken" in login_res.body, "login missing accessToken")
    token = login_res.body["accessToken"]
    report["steps"].append({"step": "login", "status": login_res.status, "response": login_res.body})

    # 2) get scenarios
    scenarios_res = http_json("GET", "/scenarios", token=token)
    require(scenarios_res.status == 200, f"get scenarios failed: {scenarios_res.status}")
    require(isinstance(scenarios_res.body, list) and len(scenarios_res.body) > 0, "scenarios empty")
    scenario = next((s for s in scenarios_res.body if len(s.get("steps", [])) >= 3), scenarios_res.body[0])
    scenario_id = scenario["id"]
    report["steps"].append({"step": "get_scenarios", "status": scenarios_res.status, "scenarioId": scenario_id, "count": len(scenarios_res.body)})

    # 3) create session
    create_session_res = http_json("POST", "/learning/sessions", {"scenarioId": scenario_id}, token=token)
    require(create_session_res.status == 201, f"create session failed: {create_session_res.status} {create_session_res.raw}")
    require(isinstance(create_session_res.body, dict) and create_session_res.body.get("id"), "session id missing")
    require(create_session_res.body.get("status") == "active", f"session status not active: {create_session_res.body}")
    session_id = create_session_res.body["id"]
    report["steps"].append({"step": "create_session", "status": create_session_res.status, "response": create_session_res.body})

    # 3b) verify only one active session per user+scenario
    create_conflict_res = http_json("POST", "/learning/sessions", {"scenarioId": scenario_id}, token=token)
    require(create_conflict_res.status == 409, f"expected 409 conflict for duplicate active session, got {create_conflict_res.status}")
    report["steps"].append({"step": "create_session_duplicate", "status": create_conflict_res.status, "response": create_conflict_res.body})

    # 4) chat loop x3
    steps = scenario.get("steps", [])
    current_idx = 0
    chat_logs = []
    for i in range(3):
        kw = None
        if current_idx < len(steps):
            expected = steps[current_idx].get("expectedKeywords", [])
            if expected:
                kw = expected[0]
        content = f"message {i+1} {kw or 'practice'}"
        chat_res = http_json("POST", "/ai/chat", {"sessionId": session_id, "content": content}, token=token)
        require(chat_res.status == 200, f"chat failed step {i+1}: {chat_res.status} {chat_res.raw}")
        require(isinstance(chat_res.body, dict), "chat response not object")
        for k in ["id", "role", "content", "timestamp", "meta"]:
            require(k in chat_res.body, f"chat missing {k}")
        require("isStepComplete" in chat_res.body["meta"], "chat meta missing isStepComplete")
        require("nextStepIndex" in chat_res.body["meta"], "chat meta missing nextStepIndex")
        if chat_res.body["meta"]["nextStepIndex"] is not None:
            current_idx = int(chat_res.body["meta"]["nextStepIndex"])
        chat_logs.append(chat_res.body)
    report["steps"].append({"step": "chat_loop", "status": 200, "responses": chat_logs})

    # 5) evaluation
    eval_res = http_json("GET", f"/evaluation/{session_id}", token=token)
    require(eval_res.status == 200, f"evaluation failed: {eval_res.status} {eval_res.raw}")
    require(isinstance(eval_res.body, dict), "evaluation response not object")
    require("avgScore" in eval_res.body, "evaluation missing avgScore")
    require(float(eval_res.body["avgScore"]) > 0, f"avgScore must be > 0, got {eval_res.body.get('avgScore')}")
    report["steps"].append({"step": "get_evaluation", "status": eval_res.status, "response": eval_res.body})

    # 6) end session
    end_res = http_json("PATCH", f"/learning/sessions/{session_id}/end", token=token)
    require(end_res.status == 200, f"end session failed: {end_res.status} {end_res.raw}")
    require(end_res.body.get("status") == "completed", f"session not completed: {end_res.body}")
    report["steps"].append({"step": "end_session", "status": end_res.status, "response": end_res.body})

    # 7) verify via list sessions
    list_res = http_json("GET", "/learning/sessions", token=token)
    require(list_res.status == 200 and isinstance(list_res.body, list), "list sessions failed")
    matched = [s for s in list_res.body if s.get("id") == session_id]
    require(len(matched) == 1, "session missing from history")
    report["steps"].append({"step": "list_sessions", "status": list_res.status, "session": matched[0]})

    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"E2E_FAILED: {exc}", file=sys.stderr)
        sys.exit(1)
