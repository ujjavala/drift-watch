---
name: driftwatch-routing
description: Review DriftWatch stakeholder assignments and explain in-app routing without contacting recipients or changing finding state.
---

# DriftWatch stakeholder routing

Use this skill when asked to review stakeholder assignments created by DriftWatch monitoring.

## Available MCP tool

Use `driftwatch__list_routed_assignments` to list assignments for the configured DriftWatch organization. The default status is `Unread`; pass an empty `status` to include all statuses when the user requests a complete history.

## Procedure

1. Call the assignments tool with the narrowest status filter that answers the request.
2. Summarize assignments by finding and recipient. Include the finding title, severity, affected teams, assignment status, and timestamp when present.
3. If there are no matching assignments, say so plainly. Do not infer that a monitoring cycle ran successfully; use `driftwatch__get_monitoring_status` if run status is relevant.
4. Describe each recipient as a configured stakeholder label/contact. The stored route does not prove that the recipient is a DriftWatch user or that they received a message.
5. Keep evidence-based findings distinct from user decisions; recommend human review where a finding needs validation.

## Safety and scope

- Use only the organization configured for the connected DriftWatch MCP server.
- Routing creates in-app assignment records only. It does not send email, chat messages, webhooks, or other external notifications.
- This MCP tool is read-only for assignments. Do not claim to acknowledge, reassign, resolve, or dismiss an assignment.
- Do not contact a listed recipient or take consequential action on their behalf. Ask the user for explicit confirmation before any external communication or workflow action through another authorized system.
- If the server is unavailable or returns an error, report that assignments could not be retrieved; do not claim a successful review.
