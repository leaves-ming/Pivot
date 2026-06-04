from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

from .config import WorkerConfig
from .schemas import (
    ClaimJobRequest,
    FailJobRequest,
    ParserJob,
    ParseResult,
    UploadParseResultRequest,
)


class BackendClientError(RuntimeError):
    pass


@dataclass(frozen=True)
class BackendClient:
    config: WorkerConfig

    def claim_parse_job(self) -> ParserJob | None:
        payload = ClaimJobRequest(
            worker_id=self.config.worker_id,
            queue=self.config.queue,
        )
        try:
            response = self._request_json(
                "POST",
                "/api/workers/parser/jobs/claim",
                payload.model_dump(mode="json"),
            )
        except urllib.error.HTTPError as error:
            if error.code in (204, 404):
                return None
            raise

        data = unwrap_data(response)
        if data is None:
            return None
        return ParserJob.model_validate(data)

    def heartbeat(self, job_id: str) -> None:
        self._request_json(
            "POST",
            f"/api/workers/parser/jobs/{job_id}/heartbeat",
            {"worker_id": self.config.worker_id},
        )

    def upload_parse_result(self, job_id: str, result: ParseResult) -> dict[str, Any]:
        payload = UploadParseResultRequest(
            worker_id=self.config.worker_id,
            result=result,
        )
        response = self._request_json(
            "POST",
            f"/api/workers/parser/jobs/{job_id}/result",
            payload.model_dump(mode="json"),
        )
        data = unwrap_data(response)
        if isinstance(data, dict):
            return data
        return {"data": data}

    def fail_parse_job(self, job_id: str, error_message: str, retryable: bool = True) -> None:
        payload = FailJobRequest(
            worker_id=self.config.worker_id,
            error_message=error_message,
            retryable=retryable,
        )
        self._request_json(
            "POST",
            f"/api/workers/parser/jobs/{job_id}/fail",
            payload.model_dump(mode="json"),
        )

    def _request_json(self, method: str, path: str, payload: dict[str, Any]) -> dict[str, Any] | None:
        url = self.config.backend_url.rstrip("/") + path
        body = json.dumps(payload).encode("utf-8")
        headers = {
            "content-type": "application/json",
            "x-pivot-worker-id": self.config.worker_id,
        }
        if self.config.callback_token:
            headers["x-pivot-parser-token"] = self.config.callback_token

        request = urllib.request.Request(
            url,
            data=body,
            method=method,
            headers=headers,
        )

        try:
            with urllib.request.urlopen(
                request,
                timeout=self.config.request_timeout_seconds,
            ) as response:
                if response.status == 204:
                    return None
                raw = response.read()
        except urllib.error.HTTPError:
            raise
        except urllib.error.URLError as error:
            raise BackendClientError(str(error)) from error

        if not raw:
            return None
        return json.loads(raw.decode("utf-8"))


def unwrap_data(response: dict[str, Any] | None) -> Any:
    if response is None:
        return None
    return response.get("data", response)
