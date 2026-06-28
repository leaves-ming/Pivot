# Pivot Services

Sidecar services live here. They communicate with the Python backend through controlled APIs, job tables, queues, or MCP/tool schemas.

- `parser-worker`: document parsing, Office conversion, OCR placeholder, parser job polling, and parse result upload contract.
- `model-runtime`: optional private model adapter or OpenAI-compatible proxy.
