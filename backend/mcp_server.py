"""Trusted local MCP facade over DriftWatch monitoring and its shared database."""
import os

from mcp.server.fastmcp import FastMCP
from sqlalchemy import select
from main import (Evidence, Finding, MonitoringRun, MonitoringSchedule, RoutedNotification,
                  Session, StakeholderRoute, as_finding, evidence_rows,
                  monitoring_run_view, monitoring_schedule_view,
                  run_monitoring_cycle as execute_monitoring_cycle, scan)

mcp = FastMCP("DriftWatch")


def configured_organization() -> str:
    organization_id = os.getenv("DRIFTWATCH_MCP_ORGANIZATION_ID", "").strip()
    if not organization_id:
        raise ValueError("Set DRIFTWATCH_MCP_ORGANIZATION_ID to the user's authorized organization ID")
    return organization_id


@mcp.tool()
def search_findings(query: str = "", status: str = "") -> list[dict]:
    """Search evidence-backed organisational findings by title, description, team, or status."""
    organization_id = configured_organization()
    with Session() as db:
        rows = list(db.scalars(select(Finding).where(Finding.organization_id == organization_id).order_by(Finding.updated_at.desc())))
        q = query.casefold()
        return [as_finding(f) for f in rows if (not q or q in (f.title + f.description + " ".join(f.teams)).casefold()) and (not status or f.status.casefold() == status.casefold())]


@mcp.tool()
def search_evidence(query: str) -> list[dict]:
    """Search indexed source evidence, including links back to the original source."""
    organization_id = configured_organization()
    with Session() as db:
        q = query.casefold()
        return [{"id": e.id, "title": e.title, "team": e.team, "kind": e.kind,
                 "source_url": e.source_url, "content": e.content}
                for e in evidence_rows(db, organization_id) if q in (e.title + e.content + e.team).casefold()][:20]


@mcp.tool()
def get_finding_evidence(finding_id: str) -> dict:
    """Return a finding and its original evidence, preserving source attribution."""
    organization_id = configured_organization()
    with Session() as db:
        f = db.scalar(select(Finding).where(Finding.id == finding_id, Finding.organization_id == organization_id))
        if not f:
            return {"error": "Finding not found"}
        return {**as_finding(f), "evidence": [{"id": e.id, "title": e.title, "team": e.team,
                            "kind": e.kind, "source_url": e.source_url, "content": e.content}
                for eid in f.evidence_ids if (e := db.scalar(select(Evidence).where(Evidence.id == eid, Evidence.organization_id == organization_id)))]}


@mcp.tool()
def run_intelligence_scan() -> dict:
    """Run the same deterministic, demo-labelled intelligence pipeline as the web application."""
    organization_id = configured_organization()
    with Session() as db:
        if not evidence_rows(db, organization_id):
            return {"error": "No evidence is available in the configured organization."}
        results = scan(db, organization_id)
        return {"engine": "deterministic-demo-rules", "findings": [as_finding(f) for f in results]}


@mcp.tool()
def run_monitoring_cycle() -> dict:
    """Run one tenant-scoped scan and route matching findings to configured stakeholders in-app."""
    return execute_monitoring_cycle(configured_organization(), "openclaw")


@mcp.tool()
def get_monitoring_status() -> dict:
    """Return this configured organization's schedule, latest run, and enabled route count."""
    organization_id = configured_organization()
    with Session() as db:
        schedule = db.scalar(select(MonitoringSchedule).where(
            MonitoringSchedule.organization_id == organization_id))
        latest_run = db.scalars(select(MonitoringRun).where(
            MonitoringRun.organization_id == organization_id).order_by(
                MonitoringRun.started_at.desc()).limit(1)).first()
        enabled_routes = list(db.scalars(select(StakeholderRoute).where(
            StakeholderRoute.organization_id == organization_id,
            StakeholderRoute.enabled.is_(True))))
        return {"schedule": monitoring_schedule_view(schedule),
                "latest_run": monitoring_run_view(latest_run) if latest_run else None,
                "enabled_routes": len(enabled_routes)}


@mcp.tool()
def list_routed_assignments(status: str = "Unread") -> list[dict]:
    """List routed in-app assignments for the configured organization; use status='' for all."""
    organization_id = configured_organization()
    with Session() as db:
        rows = db.execute(select(RoutedNotification, Finding).join(
            Finding, Finding.id == RoutedNotification.finding_id).where(
                RoutedNotification.organization_id == organization_id,
                Finding.organization_id == organization_id).order_by(RoutedNotification.created_at.desc()))
        return [{"id": routed.id, "finding_id": finding.id, "title": finding.title,
                 "severity": finding.severity, "teams": finding.teams,
                 "recipient": routed.recipient, "status": routed.status,
                 "created_at": routed.created_at.isoformat()}
                for routed, finding in rows
                if not status or routed.status.casefold() == status.casefold()]


if __name__ == "__main__":
    mcp.run()
