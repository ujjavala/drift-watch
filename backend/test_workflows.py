import os
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

_test_storage = tempfile.TemporaryDirectory(prefix="driftwatch-tests-")
os.environ["DRIFTWATCH_DB"] = str(Path(_test_storage.name) / "test.db")
from main import app

client = TestClient(app)


def csrf_headers():
    return {"X-CSRF-Token": client.cookies["dw_csrf"]}


def evidence_multipart(filename, content, *, team="Unassigned", initiative_id="", author="", source_url=""):
    return {
        "file": (filename, content, "text/markdown"),
        "team": (None, team),
        "initiative_id": (None, initiative_id),
        "author": (None, author),
        "source_url": (None, source_url),
    }


def test_demo_scan_and_evidence_workflow():
    registration = client.post("/api/auth/register", json={"organization": "Test Org", "email": "owner@example.com", "password": "CorrectHorseBattery9!"})
    assert registration.status_code == 201
    loaded = client.post("/api/demo/load", headers=csrf_headers())
    assert loaded.status_code == 200
    assert loaded.json()["evidence_count"] >= 8
    result = client.post("/api/scan", headers=csrf_headers())
    assert result.status_code == 200
    types = {f["type"] for f in result.json()["findings"]}
    assert {"overlap", "commitment_drift", "security_governance", "dependency_risk", "decision_conflict", "architecture"} <= types
    finding = client.get("/api/findings").json()[0]
    detail = client.get(f"/api/findings/{finding['id']}").json()
    assert detail["evidence"]
    assert detail["confidence"] > 0
    updated = client.post(f"/api/findings/{finding['id']}/actions", json={"action": "acknowledge"}, headers=csrf_headers())
    assert updated.json()["status"] == "Acknowledged"
    assert any(n["finding_id"] == finding["id"] and n["status"] == "Acknowledged" for n in client.get("/api/notifications").json())
    investigated = client.post(f"/api/findings/{finding['id']}/actions", json={"action": "investigate"}, headers=csrf_headers())
    assert investigated.json()["status"] == "Investigating"
    assigned = client.post(f"/api/findings/{finding['id']}/actions", json={"action": "assign", "owner": "Delivery Lead"}, headers=csrf_headers())
    assert assigned.json()["owner"] == "Delivery Lead"
    resolved = client.post(f"/api/findings/{finding['id']}/actions", json={"action": "resolve"}, headers=csrf_headers())
    assert resolved.json()["status"] == "Resolved"
    another_finding = next(item for item in client.get("/api/findings").json() if item["id"] != finding["id"])
    missing_reason = client.post(f"/api/findings/{another_finding['id']}/actions", json={"action": "dismiss"}, headers=csrf_headers())
    assert missing_reason.status_code == 422
    dismissed = client.post(f"/api/findings/{another_finding['id']}/actions", json={"action": "dismiss", "reason": "Confirmed not applicable"}, headers=csrf_headers())
    assert dismissed.json()["status"] == "Dismissed"
    assert any(row["finding_id"] == finding["id"] for row in client.get("/api/audit").json())


def test_action_validation():
    response = client.post("/api/findings/not-real/actions", json={"action": "dismiss"}, headers=csrf_headers())
    assert response.status_code == 422


def test_tenant_isolation_and_csrf():
    client.post("/api/auth/logout", headers=csrf_headers())
    client.post("/api/auth/register", json={"organization": "Other Org", "email": "other@example.com", "password": "CorrectHorseBattery9!"})
    assert client.get("/api/findings").json() == []
    assert client.post("/api/demo/load").status_code == 403
    assert client.post("/api/demo/load", headers=csrf_headers()).status_code == 200
    assert len(client.get("/api/evidence").json()) >= 8


def test_login_logout_and_cross_tenant_resource_access():
    client.post("/api/auth/logout", headers=csrf_headers())
    anonymous = TestClient(app)
    assert anonymous.get("/api/summary").status_code == 401
    assert anonymous.post("/api/auth/login", json={"email": "owner@example.com", "password": "CorrectHorseBattery9!"}).status_code == 200
    owned_finding = anonymous.get("/api/findings").json()[0]
    replay = TestClient(app)
    replay.cookies.update(anonymous.cookies)
    anonymous.post("/api/auth/logout", headers={"X-CSRF-Token": anonymous.cookies["dw_csrf"]})
    assert replay.get("/api/auth/me").status_code == 401
    anonymous.post("/api/auth/register", json={"organization": "Isolated Org", "email": "isolated@example.net", "password": "CorrectHorseBattery9!"})
    assert anonymous.get(f"/api/findings/{owned_finding['id']}").status_code == 404


def test_customer_teams_initiatives_and_uploaded_content_drive_scan():
    client.post("/api/auth/register", json={"organization": "Customer Org", "email": "customer@example.org", "password": "CorrectHorseBattery9!"})
    response = client.post("/api/teams", json={"name": "Experience Engineering"}, headers=csrf_headers())
    team_a = response.json()["id"]
    response = client.post("/api/teams", json={"name": "Core Platform"}, headers=csrf_headers())
    team_b = response.json()["id"]
    initiative_a = client.post("/api/initiatives", json={"name": "Customer Alerts", "summary": "Send customer notifications with templates and channel preferences.", "team_id": team_a}, headers=csrf_headers()).json()
    initiative_b = client.post("/api/initiatives", json={"name": "Shared Messaging", "summary": "A reusable messaging capability for channels and delivery receipts.", "team_id": team_b}, headers=csrf_headers()).json()
    first_upload = client.post("/api/evidence/upload", files=evidence_multipart("alerts.md", b"Customer alerts need reusable notification message templates and recipient channel preferences.", team="Experience Engineering", initiative_id=initiative_a["id"]), headers=csrf_headers())
    second_upload = client.post("/api/evidence/upload", files=evidence_multipart("messaging.md", b"Shared messaging provides reusable notification templates, recipient channel preferences and delivery receipts.", team="Core Platform", initiative_id=initiative_b["id"]), headers=csrf_headers())
    assert first_upload.status_code == second_upload.status_code == 200
    uploaded_rows = {item["id"]: item for item in client.get("/api/evidence").json()}
    assert uploaded_rows[first_upload.json()["id"]]["initiative_id"] == initiative_a["id"]
    assert uploaded_rows[second_upload.json()["id"]]["team"] == "Core Platform"
    result = client.post("/api/scan", headers=csrf_headers())
    assert result.status_code == 200
    overlaps = [finding for finding in result.json()["findings"] if finding["type"] == "overlap"]
    assert any(set(finding["initiatives"]) == {"Customer Alerts", "Shared Messaging"} for finding in overlaps)
    dependency = client.post("/api/dependencies", json={"source_initiative_id": initiative_a["id"], "target_initiative_id": initiative_b["id"], "description": "Launch depends on shared messaging", "status": "At Risk"}, headers=csrf_headers())
    assert dependency.status_code == 201
    first_decision = client.post("/api/decisions", json={"title": "Use shared API", "scope": "customer messaging", "decision": "Use shared messaging API", "status": "Accepted", "initiative_id": initiative_a["id"]}, headers=csrf_headers())
    second_decision = client.post("/api/decisions", json={"title": "Build local API", "scope": "customer messaging", "decision": "Build a local messaging API", "status": "Accepted", "initiative_id": initiative_b["id"]}, headers=csrf_headers())
    assert first_decision.status_code == 201
    assert second_decision.status_code == 201
    result = client.post("/api/scan", headers=csrf_headers())
    new_types = {finding["type"] for finding in result.json()["findings"]}
    assert {"dependency_risk", "decision_conflict"} <= new_types
    assert client.get("/api/summary").json()["unresolved_dependencies"] == 1
    dependency_finding = next(f for f in client.get("/api/findings").json() if f["type"] == "dependency_risk")
    client.patch(f"/api/dependencies/{dependency.json()['id']}", json={"status": "Delivered"}, headers=csrf_headers())
    assert client.get(f"/api/findings/{dependency_finding['id']}").json()["status"] == "Resolved"
    decisions = client.get("/api/decisions").json()
    assert len(decisions) == 2
    client.patch(f"/api/decisions/{second_decision.json()['id']}", json={"status": "Superseded"}, headers=csrf_headers())
    result = client.post("/api/scan", headers=csrf_headers())
    assert not any(finding["type"] == "decision_conflict" for finding in result.json()["findings"])
    audit_rows = client.get("/api/audit").json()
    assert audit_rows
    assert all("subject_type" in row and "subject" in row for row in audit_rows)
    notifications = client.get("/api/notifications").json()
    assert notifications
    notification_id = notifications[0]["id"]
    missing_reason = client.post(f"/api/notifications/{notification_id}/actions", json={"action": "dismiss"}, headers=csrf_headers())
    assert missing_reason.status_code == 422

    outsider = TestClient(app)
    outsider.post("/api/auth/register", json={"organization": "Unrelated Org", "email": "outsider@example.com", "password": "CorrectHorseBattery9!"})
    assert outsider.get("/api/notifications").json() == []
    assert outsider.get("/api/dependencies").json() == []
    assert outsider.get("/api/decisions").json() == []
    inaccessible = outsider.post(f"/api/notifications/{notification_id}/actions", json={"action": "acknowledge"}, headers={"X-CSRF-Token": outsider.cookies["dw_csrf"]})
    assert inaccessible.status_code == 404
    assert outsider.patch(f"/api/dependencies/{dependency.json()['id']}", json={"status": "Delivered"}, headers={"X-CSRF-Token": outsider.cookies["dw_csrf"]}).status_code == 404
    assert outsider.patch(f"/api/decisions/{first_decision.json()['id']}", json={"status": "Superseded"}, headers={"X-CSRF-Token": outsider.cookies["dw_csrf"]}).status_code == 404


def test_demo_reset_preserves_customer_records():
    client.post("/api/auth/register", json={"organization": "Reset Test Org", "email": "reset@example.com", "password": "CorrectHorseBattery9!"})
    team = client.post("/api/teams", json={"name": "Customer Owned Team"}, headers=csrf_headers()).json()
    initiative = client.post("/api/initiatives", json={"name": "Customer Owned Initiative", "summary": "Independent customer work", "team_id": team["id"]}, headers=csrf_headers()).json()
    upload = client.post("/api/evidence/upload", files=evidence_multipart("customer-note.md", b"Customer-owned evidence must remain after demo reset.", team="Customer Owned Team", initiative_id=initiative["id"], author="Project owner"), headers=csrf_headers())
    assert upload.status_code == 200
    assert any(item["title"] == "customer-note.md" for item in client.get("/api/evidence").json())
    uploaded = next(item for item in client.get("/api/evidence").json() if item["id"] == upload.json()["id"])
    assert (uploaded["team"], uploaded["initiative_id"], uploaded["author"]) == ("Customer Owned Team", initiative["id"], "Project owner")
    assert client.post("/api/demo/load", headers=csrf_headers()).status_code == 200
    assert any(item["title"] == "customer-note.md" for item in client.get("/api/evidence").json())
    reset = client.post("/api/demo/reset", headers=csrf_headers())

    assert reset.status_code == 200
    assert any(item["name"] == "Customer Owned Team" for item in client.get("/api/teams").json())
    assert any(item["name"] == "Customer Owned Initiative" for item in client.get("/api/initiatives").json())
    evidence = client.get("/api/evidence").json()
    api_match = next((item for item in evidence if item["id"] == upload.json()["id"]), None)
    assert api_match is not None
    assert (api_match["title"], api_match["author"], api_match["team"]) == ("customer-note.md", "Project owner", "Customer Owned Team")
    assert any(item["title"] == "Notification preferences PRD" for item in evidence)


def test_demo_start_creates_ready_workspace_without_credentials():
    visitor = TestClient(app)

    started = visitor.post("/api/demo/start")

    assert started.status_code == 200
    assert started.json()["organization"] == "Northstar Demo"
    assert started.json()["role"] == "demo"
    identity = visitor.get("/api/auth/me")
    assert identity.status_code == 200
    assert identity.json()["role"] == "demo"
    assert visitor.get("/api/summary").json()["open_findings"] > 0
    assert visitor.get("/api/dependencies").json()
    assert visitor.get("/api/decisions").json()
