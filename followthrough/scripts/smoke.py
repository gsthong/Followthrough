"""Real HTTP canonical lifecycle acceptance; only fictional isolated demo data.

Run with FT_BASE_URL=http://127.0.0.1:8100 uv run python ../../scripts/smoke.py
Worker must be running separately. Does not contact Slack/Trello or live LLM.
"""
import json
import os
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

BASE = os.environ.get("FT_BASE_URL", "http://127.0.0.1:8100").rstrip("/")
TOKEN = ""


def request(path, method="GET", body=None, token=None):
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"}
    if token is not None or TOKEN:
        headers["Authorization"] = "Bearer " + (token if token is not None else TOKEN)
    with urlopen(Request(BASE + path, data=data, headers=headers, method=method), timeout=40) as response:
        return json.load(response) if response.status != 204 else None


def wait_job(job_id):
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        job = request("/v1/jobs/" + job_id)
        if job["state"] == "succeeded":
            assert job["result"]["model_status"] == "DEMO_FIXTURE", job
            return job
        if job["state"] == "failed":
            raise AssertionError(job)
        time.sleep(.2)
    raise AssertionError("Worker did not finish durable job within45seconds")


def main():
    global TOKEN
    assert request("/health")["status"] == "ok"
    session = request("/v1/sessions/demo", "POST", {})
    TOKEN = session["token"]
    project = session["project"]["id"]
    people = request("/v1/people")["items"]
    scenarios = request("/v1/demo/scenarios")["items"]
    scenario = next(s for s in scenarios if s["id"] == "payment-api-lifecycle")
    baseline = len(request("/v1/tasks")["items"])
    canonical_id = None
    for index, step in enumerate(scenario["steps"]):
        actor = next(p["id"] for p in people if p["display_name"] == step["actor_alias"])
        body = {"project_id": project, "text": step["text"], "occurred_at": step["occurred_at"], "timezone": "Asia/Ho_Chi_Minh", "actor_id": actor, "source_type": step["source_type"], "consent_to_process": True, "fixture_mode": True, "external_event_id": f"smoke-{index}"}
        submitted = request("/v1/ingest/text", "POST", body)
        job = wait_job(submitted["job_id"])
        pending = request("/v1/proposals")["items"]
        for proposal in pending:
            if proposal["status"] == "pending" and proposal["id"] in job["result"].get("proposal_ids", []):
                request("/v1/proposals/" + proposal["id"] + "/accept", "POST", {})
        tasks = request("/v1/tasks")["items"]
        task = next(t for t in tasks if t["title"] == "Hoàn thiện tài liệu API thanh toán")
        canonical_id = canonical_id or task["id"]
        assert task["id"] == canonical_id
        assert len(tasks) == baseline + 1, "Lifecycle created duplicate task"
        detail = request("/v1/tasks/" + canonical_id)
        assert detail["evidence"]
        print(json.dumps({"step": index+1, "operation": step["expected_operation"], "task_id": canonical_id, "version": task["version"], "status": task["status"], "evidence": len(detail["evidence"])}, ensure_ascii=False))
        replay = request("/v1/ingest/text", "POST", body)
        assert replay["source_event_id"] == submitted["source_event_id"], "Retry created duplicate source"
    detail = request("/v1/tasks/" + canonical_id)
    assert detail["status"] == "done"
    assert detail["due_date"] == "2026-11-29"
    assert len(detail["evidence"]) >= 5
    assert len(detail["history"]) >= 5
    # A second authenticated demo tenant cannot view first tenant's private task.
    other = request("/v1/sessions/demo", "POST", {}, token="")
    try:
        request("/v1/tasks/" + canonical_id, token=other["token"])
        raise AssertionError("Cross-workspace task leaked")
    except HTTPError as exc:
        assert exc.code in {403,404}
    try:
        request("/v1/tasks/" + canonical_id, "PATCH", {"expected_version": 1, "patch": {"title": "stale"}})
        raise AssertionError("Stale task update accepted")
    except HTTPError as exc:
        assert exc.code == 409
    undone = request("/v1/tasks/" + canonical_id + "/undo", "POST", {"expected_version": detail["version"]})
    assert undone["status"] != "done"
    print("PASS: real DB/API/worker fixture lifecycle; onecanonicalID, evidence, retries, tenant isolation, stale409 and undo. No liveAI/Slack/Trello claim.")


if __name__ == "__main__":
    main()
