from __future__ import annotations

from typing import Any


def api_envelope(data: Any) -> dict[str, object]:
    return {"data": data}


def error_envelope(code: str, message: str) -> dict[str, dict[str, str]]:
    return {"error": {"code": code, "message": message}}
