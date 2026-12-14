from __future__ import annotations

from datetime import UTC, datetime

import pytest

from wxsignals.live import log


def _row(i: int) -> dict:
    sid = log.signal_id("2026-12-14T09:00Z", "2026-12-14T00Z", f"p{i}", "surprise", "0.1.0")
    return {"signal_id": sid, "model_version": "0.1.0", "git_sha": "abc", "nwp_run": "x",
            "issue_time": "2026-12-14T09:00Z", "delivery_period": f"p{i}",
            "signal_name": "surprise", "value": 1.5, "quantiles": {"q10": 1, "q90": 2}}


def test_append_is_idempotent_and_append_only(tmp_path):
    now = datetime(2026, 12, 14, 9, 5, tzinfo=UTC)
    assert log.append(tmp_path, [_row(1), _row(2)], now) == 2
    p = log.day_file(tmp_path, "2026-12-14")
    old = p.read_bytes()
    assert log.append(tmp_path, [_row(2), _row(3)], now) == 1  # row 2 already logged
    new = p.read_bytes()
    log.verify_append_only(old, new)
    assert len(log.read_all(tmp_path)) == 3
    assert len(log.write_hashes(tmp_path)["2026-12-14"]) == 64


def test_edit_or_delete_is_rejected(tmp_path):
    now = datetime(2026, 12, 14, 9, 5, tzinfo=UTC)
    log.append(tmp_path, [_row(1), _row(2)], now)
    old = log.day_file(tmp_path, "2026-12-14").read_bytes()
    with pytest.raises(log.AppendOnlyError):
        log.verify_append_only(old, old.replace(b"1.5", b"9.9", 1))
    with pytest.raises(log.AppendOnlyError):
        log.verify_append_only(old, old[: len(old) // 2])
    with pytest.raises(log.AppendOnlyError):
        log.verify_append_only(old, old + b"too,few,fields\n")
