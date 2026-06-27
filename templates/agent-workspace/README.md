# Agent Workspace Template

Agent operator workspace package for running and reviewing agent traces, approvals, tool policy, connector readiness, and the read-only Code Agent POC.

The workspace exposes two modes:

- Agent Run: generic planner/tool loop runs.
- Code Agent: repository search and file-read actions through GitHub read-only tools.

Import from the backend:

```json
{
  "source_path": "agent-workspace"
}
```

Local package smoke:

```bash
python3 templates/agent-workspace/smoke.py
```
