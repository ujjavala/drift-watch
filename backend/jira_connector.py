"""Read a bounded sample of issues from Apache's public Jira instance."""

from __future__ import annotations

from dataclasses import dataclass
import json
import re
from urllib.parse import urlencode
from urllib.request import Request, urlopen

PUBLIC_JIRA_SEARCH_URL = "https://issues.apache.org/jira/rest/api/2/search"
PUBLIC_JIRA_BROWSE_URL = "https://issues.apache.org/jira/browse"
_PROJECT_KEY = re.compile(r"^[A-Z][A-Z0-9]{1,14}$")


class PublicJiraError(Exception):
    """The public Jira endpoint returned an unusable response."""


@dataclass(frozen=True)
class JiraIssue:
    key: str
    summary: str
    status: str
    created: str
    updated: str


def _read_search_response(query: str) -> dict:
    request = Request(
        f"{PUBLIC_JIRA_SEARCH_URL}?{query}",
        headers={
            "Accept": "application/json",
            "User-Agent": "DriftWatch-public-Jira-sample/1.0",
        },
    )
    try:
        with urlopen(request, timeout=15) as response:
            payload = json.load(response)
    except (OSError, ValueError) as error:
        raise PublicJiraError("Public Apache Jira could not be read") from error
    rows = payload.get("issues") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        raise PublicJiraError("Public Apache Jira returned an unexpected response")
    return payload


def _normalize_issue(row: object, issue_key_pattern: re.Pattern[str]) -> JiraIssue | None:
    if not isinstance(row, dict):
        return None
    key, fields = row.get("key"), row.get("fields")
    if not isinstance(key, str) or not issue_key_pattern.fullmatch(key) or not isinstance(fields, dict):
        return None
    summary = fields.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        return None
    status = fields.get("status")
    status_name = status.get("name") if isinstance(status, dict) else None
    created, updated = fields.get("created"), fields.get("updated")
    return JiraIssue(
        key=key,
        summary=summary.strip()[:500],
        status=status_name[:80] if isinstance(status_name, str) else "Unknown",
        created=created[:40] if isinstance(created, str) else "",
        updated=updated[:40] if isinstance(updated, str) else "",
    )


def fetch_public_jira_issues(project_key: str, max_results: int = 5) -> list[JiraIssue]:
    """Fetch only issue summaries and workflow metadata from public Apache Jira."""
    if not _PROJECT_KEY.fullmatch(project_key):
        raise ValueError("Project key must be uppercase letters and digits")
    if not 1 <= max_results <= 20:
        raise ValueError("A Jira import must request between 1 and 20 issues")
    query = urlencode({
        "jql": f"project = {project_key} ORDER BY updated DESC",
        "startAt": 0,
        "maxResults": max_results,
        "fields": "summary,status,created,updated",
    })
    payload = _read_search_response(query)
    issue_key_pattern = re.compile(rf"^{re.escape(project_key)}-\d+$")
    return [issue for row in payload["issues"][:max_results]
            if (issue := _normalize_issue(row, issue_key_pattern)) is not None]
