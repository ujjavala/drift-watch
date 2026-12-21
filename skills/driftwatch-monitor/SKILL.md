---
name: driftwatch-monitor
description: Run or inspect DriftWatch monitoring cycles and report evidence-backed outcomes without taking external actions.
---

# DriftWatch monitoring

Use this skill when asked to run a DriftWatch monitoring cycle, inspect its schedule, or summarize the latest cycle.

## Available MCP tools

Use the connected `driftwatch` MCP server:

- `driftwatch__get_monitoring_status` to inspect the configured schedule, latest run, and enabled route count.
- `driftwatch__run_monitoring_cycle` to start one tenant-scoped scan and in-app routing cycle.

## Procedure

1. If the user asks about current configuration or the latest run, call `driftwatch__get_monitoring_status` and report the returned values.
2. If the user explicitly asks to run a cycle, call `driftwatch__run_monitoring_cycle` once. Do not retry automatically after an error or timeout; report the uncertainty and ask before retrying.
3. Report the returned run status, finding count, suppressed count, routed count, and unrouted count when present. Explain any returned error using its provided text; suppressed findings remain available for human review in the app.
4. State that findings come from DriftWatch's deterministic rules over stored evidence and require human review. Do not describe them as AI-verified conclusions.
5. A schedule is active only when the returned schedule says `enabled: true`. If scheduling is requested but disabled, explain that an organization administrator must enable it in DriftWatch's Monitoring page; this MCP server cannot change schedules.

## Safety and scope

- Use only the configured DriftWatch organization. Never attempt to inspect another tenant or change the MCP organization setting.
- A monitoring cycle may create or update findings, add in-app routed assignments, set a finding owner when exactly one stakeholder route matches, and record audit events.
- Never send email, chat messages, webhooks, or other external notifications. DriftWatch routing is in-app only.
- Do not resolve, dismiss, acknowledge, or otherwise change finding workflow state as part of monitoring.
- Do not claim a cycle or schedule succeeded unless the tool result confirms it. If the MCP server is unavailable, state that it was not run.
