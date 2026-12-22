import os
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select
from jira_connector import JiraIssue

_test_storage = tempfile.TemporaryDirectory(prefix="driftwatch-tests-")
os.environ["DRIFTWATCH_DB"] = str(Path(_test_storage.name) / "test.db")
import main
from main import app, run_due_monitoring_schedules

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


def test_startup_adopts_legacy_dismissal_reason(tmp_path, monkeypatch):
    from sqlalchemy import create_engine, inspect

    legacy_engine = create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    with legacy_engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE audit_events (id VARCHAR PRIMARY KEY, finding_id VARCHAR, "
            "action VARCHAR(80), actor VARCHAR(120), created_at DATETIME)"
        )
        connection.exec_driver_sql(
            "INSERT INTO audit_events VALUES "
            "('legacy-event', 'legacy-finding', 'dismiss: Keep this reason', 'owner@example.com', '2026-01-01 00:00:00')"
        )

    monkeypatch.setattr(main, "engine", legacy_engine)
    main.initialize_schema()

    with legacy_engine.connect() as connection:
        event = connection.exec_driver_sql(
            "SELECT action, reason FROM audit_events WHERE id = 'legacy-event'"
        ).one()
        monitoring_columns = {column["name"] for column in inspect(connection).get_columns("monitoring_runs")}
        finding_columns = {column["name"] for column in inspect(connection).get_columns("findings")}
    assert event == ("dismiss", "Keep this reason")
    assert "suppressed_count" in monitoring_columns
    assert {"identity_fingerprint", "evidence_state_hash"} <= finding_columns
    legacy_engine.dispose()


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


def test_finding_identity_is_stable_when_evidence_set_changes():
    first_evidence = main.Evidence(
        id="evidence-one", title="Vault design", team="Security", content="Original evidence",
    )
    second_evidence = main.Evidence(
        id="evidence-two", title="Review note", team="Security", content="Additional evidence",
    )
    evidence_by_id = {first_evidence.id: first_evidence, second_evidence.id: second_evidence}
    candidate = (
        "security_governance", "Security review needed: Vault", "Original description", "High", .72,
        ["Security"], ["Vault"], [first_evidence.id], "Sensitive information needs review", ["Request review"],
    )
    presentation_change = (
        "security_governance", "Updated title", "Rewritten description", "Medium", .75,
        ["Security"], ["Vault"], [first_evidence.id], "Sensitive information needs review", ["Request review"],
    )
    evidence_added = (*candidate[:7], [first_evidence.id, second_evidence.id], *candidate[8:])
    evidence_removed = (*candidate[:7], [second_evidence.id], *candidate[8:])

    identity = main.candidate_identity_fingerprint(candidate)
    state = main.candidate_evidence_state_hash(candidate, evidence_by_id)
    assert main.candidate_identity_fingerprint(presentation_change) == identity
    assert main.candidate_evidence_state_hash(presentation_change, evidence_by_id) == state
    assert main.candidate_identity_fingerprint(evidence_added) == identity
    assert main.candidate_identity_fingerprint(evidence_removed) == identity
    assert main.candidate_evidence_state_hash(evidence_added, evidence_by_id) != state
    assert main.candidate_evidence_state_hash(evidence_removed, evidence_by_id) != state


def test_dismissal_feedback_is_scoped_visible_to_openclaw_and_fingerprint_aware(monkeypatch):
    visitor = TestClient(app)
    assert visitor.post("/api/demo/start").status_code == 200
    headers = {"X-CSRF-Token": visitor.cookies["dw_csrf"]}
    identity = visitor.get("/api/auth/me").json()
    with main.Session() as db:
        organization_id = db.scalar(select(main.User).where(
            main.User.email == identity["email"])).organization_id

    dependency_row = next(item for item in visitor.get("/api/dependencies").json()
                          if item["description"].startswith("Customer Hub launch depends"))
    original_description = dependency_row["description"]
    findings = visitor.get("/api/findings").json()
    dependency_finding = next(item for item in findings if item["type"] == "dependency_risk")
    reason = "This dependency is already covered by the shared contract. " * 4
    dismissed = visitor.post(f"/api/findings/{dependency_finding['id']}/actions", json={
        "action": "dismiss", "feedback_category": "false_positive", "reason": reason,
    }, headers=headers)
    assert dismissed.status_code == 200
    assert dismissed.json()["status"] == "Dismissed"
    invalid_category = visitor.post(f"/api/findings/{dependency_finding['id']}/actions", json={
        "action": "dismiss", "feedback_category": "not_a_category", "reason": "Invalid category test",
    }, headers=headers)
    assert invalid_category.status_code == 422
    oversized_reason = visitor.post(f"/api/findings/{dependency_finding['id']}/actions", json={
        "action": "dismiss", "feedback_category": "other", "reason": "x" * 1001,
    }, headers=headers)
    assert oversized_reason.status_code == 422

    audit = next(item for item in visitor.get("/api/audit").json()
                 if item["finding_id"] == dependency_finding["id"] and item["action"] == "dismiss")
    assert audit["feedback_category"] == "false_positive"
    assert audit["reason"] == reason.strip()
    open_notification = next(item for item in visitor.get("/api/notifications").json()
                             if item["status"] == "Unread")
    notification_reason = "This notification can be closed after review. " * 5
    notification_dismissal = visitor.post(
        f"/api/notifications/{open_notification['id']}/actions",
        json={"action": "dismiss", "reason": notification_reason}, headers=headers,
    )
    assert notification_dismissal.status_code == 200
    notification_audit = next(item for item in visitor.get("/api/audit").json()
                              if item["finding_id"] == open_notification["finding_id"]
                              and item["action"] == "notification_dismiss")
    assert notification_audit["reason"] == notification_reason.strip()

    monkeypatch.setenv("DRIFTWATCH_MCP_ORGANIZATION_ID", organization_id)
    from mcp_server import list_dismissal_feedback, list_recent_finding_events, summarize_dismissal_feedback
    from mcp_server import mcp

    import asyncio
    tool_names = {tool.name for tool in asyncio.run(mcp.list_tools())}
    assert len(tool_names) == 10
    assert {"list_dismissal_feedback", "list_recent_finding_events",
            "summarize_dismissal_feedback"} <= tool_names
    feedback = list_dismissal_feedback()
    assert len(feedback) == 1
    assert feedback[0]["finding_id"] == dependency_finding["id"]
    assert feedback[0]["category"] == "false_positive"
    assert feedback[0]["reason"] == reason.strip()
    assert feedback[0]["matches_current_candidate"] is True
    feedback_summary = summarize_dismissal_feedback()
    assert feedback_summary["total_dismissal_events"] == 1
    assert feedback_summary["by_category"] == {"false_positive": 1}
    assert feedback_summary["by_fingerprint_state"] == {"same_candidate": 1}

    unchanged_scan = visitor.post("/api/scan", headers=headers)
    assert unchanged_scan.status_code == 200
    current = visitor.get(f"/api/findings/{dependency_finding['id']}").json()
    assert current["status"] == "Dismissed"

    changed = visitor.patch(f"/api/dependencies/{dependency_row['id']}", json={
        "description": original_description + " Updated acceptance criteria.",
    }, headers=headers)
    assert changed.status_code == 200
    changed_scan = visitor.post("/api/scan", headers=headers)
    assert changed_scan.status_code == 200
    assert visitor.get(f"/api/findings/{dependency_finding['id']}").json()["status"] == "Dismissed"

    original_state_hash = main.candidate_evidence_state_hash

    def confidence_jitter(candidate, evidence_by_id):
        jittered_candidate = (*candidate[:4], candidate[4] + 0.03, *candidate[5:])
        return original_state_hash(jittered_candidate, evidence_by_id)

    monkeypatch.setattr(main, "candidate_evidence_state_hash", confidence_jitter)
    confidence_scan = visitor.post("/api/scan", headers=headers)
    assert confidence_scan.status_code == 200
    assert visitor.get(f"/api/findings/{dependency_finding['id']}").json()["status"] == "Dismissed"
    monkeypatch.setattr(main, "candidate_evidence_state_hash", original_state_hash)

    restored = visitor.patch(f"/api/dependencies/{dependency_row['id']}", json={
        "description": original_description,
    }, headers=headers)
    assert restored.status_code == 200
    restored_scan = visitor.post("/api/scan", headers=headers)
    assert restored_scan.status_code == 200
    assert visitor.get(f"/api/findings/{dependency_finding['id']}").json()["status"] == "Dismissed"

    with main.Session() as db:
        changed_evidence = db.scalar(select(main.Evidence).where(
            main.Evidence.organization_id == organization_id,
            main.Evidence.title == "Customer Hub dependency ticket",
        ))
        assert changed_evidence is not None
        original_evidence_content = changed_evidence.content
        changed_evidence.content = original_evidence_content + "\nAcceptance criteria now require a verified service contract."
        db.commit()

    material_change_scan = visitor.post("/api/scan", headers=headers)
    assert material_change_scan.status_code == 200
    assert visitor.get(f"/api/findings/{dependency_finding['id']}").json()["status"] == "New"
    reopened_notification = next(item for item in visitor.get("/api/notifications").json()
                                if item["finding_id"] == dependency_finding["id"])
    assert reopened_notification["status"] == "Unread"
    assert "false_positive" in reopened_notification["response"]
    assert reason.strip() in reopened_notification["response"]
    reopened_events = [item for item in visitor.get("/api/audit").json()
                       if item["finding_id"] == dependency_finding["id"]
                       and item["action"] == "finding_reopened"]
    assert len(reopened_events) == 1
    assert reopened_events[0]["reason"] == reason.strip()
    assert reopened_events[0]["feedback_category"] == "false_positive"
    recent_finding_events = list_recent_finding_events(hours=168, limit=100)
    recent_reopen = next(item for item in recent_finding_events
                         if item["finding_id"] == dependency_finding["id"]
                         and item["action"] == "finding_reopened")
    assert recent_reopen["reason"] == reason.strip()
    assert recent_reopen["feedback_category"] == "false_positive"

    repeated_material_change_scan = visitor.post("/api/scan", headers=headers)
    assert repeated_material_change_scan.status_code == 200
    assert visitor.get(f"/api/findings/{dependency_finding['id']}").json()["status"] == "New"
    assert len([item for item in visitor.get("/api/audit").json()
                if item["finding_id"] == dependency_finding["id"]
                and item["action"] == "finding_reopened"]) == 1

    with main.Session() as db:
        changed_evidence = db.scalar(select(main.Evidence).where(
            main.Evidence.organization_id == organization_id,
            main.Evidence.title == "Customer Hub dependency ticket",
        ))
        assert changed_evidence is not None
        changed_evidence.content = original_evidence_content
        db.commit()
    restored_evidence_scan = visitor.post("/api/scan", headers=headers)
    assert restored_evidence_scan.status_code == 200
    assert visitor.get(f"/api/findings/{dependency_finding['id']}").json()["status"] == "Dismissed"

    monitoring = main.run_monitoring_cycle(organization_id)
    assert monitoring["status"] == "completed"
    assert monitoring["suppressed_count"] >= 1

    outsider = TestClient(app)
    outsider.post("/api/auth/register", json={
        "organization": "Feedback Isolation Org", "email": "feedback-outsider@example.com",
        "password": "CorrectHorseBattery9!",
    })
    outsider_identity = outsider.get("/api/auth/me").json()
    with main.Session() as db:
        outsider_org = db.scalar(select(main.User).where(
            main.User.email == outsider_identity["email"])).organization_id
    monkeypatch.setenv("DRIFTWATCH_MCP_ORGANIZATION_ID", outsider_org)
    assert list_dismissal_feedback() == []
    assert list_recent_finding_events() == []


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


def test_scheduled_monitoring_and_team_stakeholder_routing():
    monitor = TestClient(app)
    registration = monitor.post("/api/auth/register", json={
        "organization": "Monitoring Test Org", "email": "monitoring@example.com",
        "password": "CorrectHorseBattery9!",
    })
    assert registration.status_code == 201
    headers = {"X-CSRF-Token": monitor.cookies["dw_csrf"]}
    assert monitor.post("/api/demo/load", headers=headers).status_code == 200

    route = monitor.post("/api/monitoring/routes", json={
        "team_name": "Customer Experience", "recipient": "Customer Experience Lead",
    }, headers=headers)
    assert route.status_code == 201
    duplicate = monitor.post("/api/monitoring/routes", json={
        "team_name": "customer experience", "recipient": "customer experience lead",
    }, headers=headers)
    assert duplicate.status_code == 409

    schedule = monitor.put("/api/monitoring/schedule", json={
        "enabled": True, "interval_minutes": 15,
    }, headers=headers)
    assert schedule.status_code == 200
    assert schedule.json()["enabled"] is True
    assert schedule.json()["next_run_at"]

    manual = monitor.post("/api/monitoring/run", headers=headers)
    assert manual.status_code == 200
    assert manual.json()["status"] == "completed"
    assert manual.json()["routed_count"] > 0
    assert any(item["recipient"] == "Customer Experience Lead"
               for item in monitor.get("/api/routed-notifications").json())
    assert any(item["action"].startswith("auto_routed:")
               for item in monitor.get("/api/audit").json())

    scheduled = run_due_monitoring_schedules(datetime.now(timezone.utc) + timedelta(days=30))
    assert any(item["trigger"] == "scheduled" and item["status"] == "completed" for item in scheduled)
    assert any(item["trigger"] == "scheduled" for item in monitor.get("/api/monitoring/runs").json())

    demo = TestClient(app)
    assert demo.post("/api/demo/start").status_code == 200
    assert demo.put("/api/monitoring/schedule", json={"enabled": True, "interval_minutes": 15},
                    headers={"X-CSRF-Token": demo.cookies["dw_csrf"]}).status_code == 403

    paused = monitor.put("/api/monitoring/schedule", json={
        "enabled": False, "interval_minutes": 15,
    }, headers=headers)
    assert paused.status_code == 200
    assert paused.json()["next_run_at"] is None


def test_public_jira_sync_is_admin_scoped_and_idempotent(monkeypatch):
    issues = [JiraIssue(
        key="KAFKA-21884", summary="Consumer cannot resolve an assigned topic ID",
        status="Open", created="2026-12-21T11:11:52.000+0000",
        updated="2026-12-21T12:28:33.000+0000",
    )]

    def fake_fetch(project_key, max_results):
        assert project_key == "KAFKA"
        assert max_results == 5
        return issues[:max_results]

    monkeypatch.setattr(main, "fetch_public_jira_issues", fake_fetch)
    workspace = TestClient(app)
    registration = workspace.post("/api/auth/register", json={
        "organization": "Jira Import Org", "email": "jira-import@example.com",
        "password": "CorrectHorseBattery9!",
    })
    assert registration.status_code == 201
    headers = {"X-CSRF-Token": workspace.cookies["dw_csrf"]}

    first = workspace.post("/api/integrations/jira/sync", json={
        "project_key": "KAFKA", "max_results": 5,
    }, headers=headers)
    assert first.status_code == 200
    assert first.json()["created"] == 1
    assert first.json()["write_back"] is False
    imported = [item for item in workspace.get("/api/evidence").json() if item["kind"] == "jira"]
    assert len(imported) == 1
    assert imported[0]["source_url"].endswith("/KAFKA-21884")
    assert "Status: Open" in imported[0]["content"]

    repeated = workspace.post("/api/integrations/jira/sync", json={
        "project_key": "KAFKA", "max_results": 5,
    }, headers=headers)
    assert repeated.status_code == 200
    assert repeated.json()["created"] == 0
    assert repeated.json()["unchanged"] == 1

    issues[0] = JiraIssue(
        key="KAFKA-21884", summary="Consumer cannot resolve a topic ID",
        status="In Progress", created="2026-12-21T11:11:52.000+0000",
        updated="2026-12-22T09:00:00.000+0000",
    )
    refreshed = workspace.post("/api/integrations/jira/sync", json={
        "project_key": "KAFKA", "max_results": 5,
    }, headers=headers)
    assert refreshed.status_code == 200
    assert refreshed.json()["updated"] == 1
    assert len([item for item in workspace.get("/api/evidence").json() if item["kind"] == "jira"]) == 1

    with main.Session() as db:
        first_organization_id = db.scalar(select(main.User).where(
            main.User.email == "jira-import@example.com")).organization_id
    other_workspace = TestClient(app)
    assert other_workspace.post("/api/auth/register", json={
        "organization": "Other Jira Import Org", "email": "jira-other@example.com",
        "password": "CorrectHorseBattery9!",
    }).status_code == 201
    issues[:] = [JiraIssue(
        key="KAFKA-21883", summary="A separate issue in another tenant",
        status="Open", created="2026-12-20T11:11:52.000+0000",
        updated="2026-12-20T12:28:33.000+0000",
    )]
    other_import = other_workspace.post("/api/integrations/jira/sync", json={
        "project_key": "KAFKA", "max_results": 5,
    }, headers={"X-CSRF-Token": other_workspace.cookies["dw_csrf"]})
    assert other_import.status_code == 200
    assert other_import.json()["created"] == 1
    with main.Session() as db:
        other_organization_id = db.scalar(select(main.User).where(
            main.User.email == "jira-other@example.com")).organization_id

    from mcp_server import search_evidence

    monkeypatch.setenv("DRIFTWATCH_MCP_ORGANIZATION_ID", first_organization_id)
    first_results = search_evidence("KAFKA-21884")
    assert len(first_results) == 1
    assert first_results[0]["source_url"].endswith("/KAFKA-21884")
    assert search_evidence("KAFKA-21883") == []
    monkeypatch.setenv("DRIFTWATCH_MCP_ORGANIZATION_ID", other_organization_id)
    other_results = search_evidence("KAFKA-21883")
    assert len(other_results) == 1
    assert other_results[0]["source_url"].endswith("/KAFKA-21883")


def test_public_jira_sync_rejects_demo_users_and_invalid_project_keys():
    visitor = TestClient(app)
    assert visitor.post("/api/demo/start").status_code == 200
    csrf = {"X-CSRF-Token": visitor.cookies["dw_csrf"]}

    denied = visitor.post("/api/integrations/jira/sync", json={
        "project_key": "KAFKA", "max_results": 5,
    }, headers=csrf)
    assert denied.status_code == 403

    admin = TestClient(app)
    assert admin.post("/api/auth/register", json={
        "organization": "Jira Validation Org", "email": "jira-validation@example.com",
        "password": "CorrectHorseBattery9!",
    }).status_code == 201
    invalid = admin.post("/api/integrations/jira/sync", json={
        "project_key": "KAFKA OR project = HADOOP", "max_results": 5,
    }, headers={"X-CSRF-Token": admin.cookies["dw_csrf"]})
    assert invalid.status_code == 422


def test_public_jira_demo_is_fixed_demo_scoped_and_resettable(monkeypatch):
    calls = []
    issues = [JiraIssue(
        key="KAFKA-21884", summary="Consumer cannot resolve an assigned topic ID",
        status="Open", created="2026-12-21T11:11:52.000+0000",
        updated="2026-12-21T12:28:33.000+0000",
    )]

    def fake_fetch(project_key, max_results):
        calls.append((project_key, max_results))
        return issues[:max_results]

    monkeypatch.setattr(main, "fetch_public_jira_issues", fake_fetch)
    visitor = TestClient(app)
    assert visitor.post("/api/demo/start").status_code == 200
    headers = {"X-CSRF-Token": visitor.cookies["dw_csrf"]}

    first = visitor.post("/api/demo/jira/load", headers=headers)
    assert first.status_code == 200
    assert first.json()["created"] == 1
    assert first.json()["write_back"] is False
    assert calls == [("KAFKA", 5)]
    imported = [item for item in visitor.get("/api/evidence").json() if item["kind"] == "jira"]
    assert len(imported) == 1
    assert imported[0]["source_url"].endswith("/KAFKA-21884")

    repeated = visitor.post("/api/demo/jira/load", headers=headers)
    assert repeated.status_code == 200
    assert repeated.json()["unchanged"] == 1
    assert len([item for item in visitor.get("/api/evidence").json() if item["kind"] == "jira"]) == 1

    admin = TestClient(app)
    assert admin.post("/api/auth/register", json={
        "organization": "Jira Demo Access Org", "email": "jira-demo-access@example.com",
        "password": "CorrectHorseBattery9!",
    }).status_code == 201
    denied = admin.post("/api/demo/jira/load", headers={"X-CSRF-Token": admin.cookies["dw_csrf"]})
    assert denied.status_code == 403
    assert calls == [("KAFKA", 5), ("KAFKA", 5)]

    assert visitor.post("/api/demo/reset", headers=headers).status_code == 200
    assert not [item for item in visitor.get("/api/evidence").json() if item["kind"] == "jira"]

    monkeypatch.setattr(main, "ENVIRONMENT", "production")
    unavailable = visitor.post("/api/demo/jira/load", headers=headers)
    assert unavailable.status_code == 404
    assert calls == [("KAFKA", 5), ("KAFKA", 5)]


def test_feedback_classification_fallback():
    classified = client.post("/api/ai/feedback-classify", json={
        "reason": "PDF extraction returned an empty result",
        "finding_title": "Security review needed",
        "finding_type": "security_governance",
    }, headers=csrf_headers())
    assert classified.status_code == 200
    assert classified.json() == {"category": "evidence_quality", "source": "driftwatch-backend"}

    outsider = TestClient(app)
    outsider.post("/api/auth/register", json={
        "organization": "AI Fallback Org",
        "email": "ai-fallback@example.com",
        "password": "CorrectHorseBattery9!",
    })
    assert outsider.post("/api/ai/feedback-classify", json={
        "reason": "This is covered by another team",
        "finding_title": "Shared capability",
        "finding_type": "overlap",
    }, headers={"X-CSRF-Token": outsider.cookies["dw_csrf"]}).json()["category"] == "duplicate"
