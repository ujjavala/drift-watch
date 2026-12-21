"""Read-only MCP facade over DriftWatch's shared database and intelligence API."""
import os

from mcp.server.fastmcp import FastMCP
from sqlalchemy import select
from main import Evidence, Finding, Session, scan, as_finding, evidence_rows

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
    """Search indexed source evidence. Returns source title, team, and matching text."""
    organization_id = configured_organization()
    with Session() as db:
        q = query.casefold()
        return [{"id": e.id, "title": e.title, "team": e.team, "kind": e.kind, "content": e.content}
                for e in evidence_rows(db, organization_id) if q in (e.title + e.content + e.team).casefold()][:20]


@mcp.tool()
def get_finding_evidence(finding_id: str) -> dict:
    """Return a finding and its original evidence, preserving source attribution."""
    organization_id = configured_organization()
    with Session() as db:
        f = db.scalar(select(Finding).where(Finding.id == finding_id, Finding.organization_id == organization_id))
        if not f:
            return {"error": "Finding not found"}
        return {**as_finding(f), "evidence": [{"id": e.id, "title": e.title, "team": e.team, "kind": e.kind, "content": e.content}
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


if __name__ == "__main__":
    mcp.run()
