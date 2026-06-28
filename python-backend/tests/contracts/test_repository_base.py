from __future__ import annotations

from datetime import datetime, timezone

import pytest

from pivot.infrastructure.repositories.base import (
    TenantGuard,
    json_object,
    page_from_params,
    parse_timestamp,
)


def test_tenant_guard_rejects_cross_tenant_rows() -> None:
    guard = TenantGuard("tenant-a")
    guard.assert_row({"tenant_id": "tenant-a"})

    with pytest.raises(ValueError, match="cross-tenant"):
        guard.assert_row({"tenant_id": "tenant-b"})


def test_page_from_params_clamps_limit_and_offset() -> None:
    page = page_from_params(limit=1000, offset=-5, max_limit=200)

    assert page.limit == 200
    assert page.offset == 0


def test_json_object_accepts_dict_or_json_object_string() -> None:
    assert json_object({"a": 1}) == {"a": 1}
    assert json_object('{"a": 1}') == {"a": 1}
    assert json_object(None) == {}

    with pytest.raises(ValueError):
        json_object("[1, 2]")


def test_parse_timestamp_accepts_datetime_or_iso_string() -> None:
    value = datetime(2026, 6, 25, tzinfo=timezone.utc)

    assert parse_timestamp(value) is value
    assert parse_timestamp("2026-06-25T00:00:00Z") == value
