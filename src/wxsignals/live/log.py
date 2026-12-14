"""Append-only signal log.

One CSV per UTC day of `created_at`: `log/signals/YYYY-MM-DD.csv`. Rows are only
ever appended. A correction is a new row whose `supersedes` names the old
`signal_id`. The files are committed to the `data` branch after every run, so git
history timestamps each signal before its outcome exists; `log/hashes.json` holds
the SHA-256 of every day file.

CSV, not Parquet, on purpose: a text file that only grows gives a readable git diff,
and "old file is a prefix of new file" is a complete append-only check.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

FIELDS = ["signal_id", "model_version", "git_sha", "issue_time", "nwp_run", "delivery_period",
          "signal_name", "value", "quantiles", "created_at", "supersedes"]


class AppendOnlyError(RuntimeError):
    """An existing log row was changed or removed."""


def signal_id(issue_time: str, nwp_run: str, delivery_period: str, name: str,
              model_version: str) -> str:
    key = "|".join([issue_time, nwp_run, delivery_period, name, model_version])
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def day_file(root: Path, day: str) -> Path:
    return root / "signals" / f"{day}.csv"


def append(root: Path, rows: Iterable[dict[str, Any]], now: datetime | None = None) -> int:
    """Append rows to today's file. Rows whose signal_id is already logged are skipped,
    so a rerun of the same job cannot write a signal twice. Returns rows written."""
    now = now or datetime.now(UTC)
    path = day_file(root, now.strftime("%Y-%m-%d"))
    path.parent.mkdir(parents=True, exist_ok=True)
    seen = existing_ids(root)
    new = not path.exists()
    n = 0
    with open(path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        if new:
            w.writeheader()
        for r in rows:
            if r["signal_id"] in seen:
                continue
            seen.add(r["signal_id"])
            row = {k: r.get(k, "") for k in FIELDS}
            row["created_at"] = now.isoformat(timespec="seconds")
            if isinstance(row["quantiles"], dict | list):
                row["quantiles"] = json.dumps(row["quantiles"], separators=(",", ":"))
            w.writerow(row)
            n += 1
    return n


def existing_ids(root: Path) -> set[str]:
    ids: set[str] = set()
    for p in sorted((root / "signals").glob("*.csv")):
        with open(p, newline="") as f:
            ids.update(r["signal_id"] for r in csv.DictReader(f))
    return ids


def read_all(root: Path) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for p in sorted((root / "signals").glob("*.csv")):
        with open(p, newline="") as f:
            rows.extend(csv.DictReader(f))
    return rows


def verify_append_only(old: bytes, new: bytes, n_fields: int = len(FIELDS)) -> None:
    """Raise unless `new` is `old` plus zero or more complete extra lines."""
    if not new.startswith(old):
        raise AppendOnlyError("existing log rows were changed or removed")
    if old and not old.endswith(b"\n"):
        raise AppendOnlyError("previous log file did not end with a newline")
    extra = new[len(old):]
    if extra and not extra.endswith(b"\n"):
        raise AppendOnlyError("appended data does not end with a newline")
    # Every appended line must parse to the right number of fields.
    for row in csv.reader(io.StringIO(extra.decode())):
        if row and len(row) != n_fields:
            raise AppendOnlyError(f"appended row has {len(row)} fields, expected {n_fields}")


def write_hashes(root: Path) -> dict[str, str]:
    hashes = {p.stem: hashlib.sha256(p.read_bytes()).hexdigest()
              for p in sorted((root / "signals").glob("*.csv"))}
    (root / "hashes.json").write_text(json.dumps(hashes, indent=1) + "\n")
    return hashes


def verify_checkout(branch_dir: Path) -> int:
    """Compare every log file in a git checkout of the data branch with its committed
    version. Raises AppendOnlyError on any edit or deletion. Returns files checked."""
    import subprocess

    def git(*args: str) -> bytes:
        return subprocess.run(["git", *args], cwd=branch_dir, capture_output=True,
                              check=True).stdout

    tracked = git("ls-files", "log/signals", "log/scores").decode().split()
    for rel in tracked:
        path = branch_dir / rel
        if not path.exists():
            raise AppendOnlyError(f"{rel} was deleted")
        old = git("show", f"HEAD:{rel}")
        n = len(old.split(b"\n", 1)[0].split(b","))
        try:
            verify_append_only(old, path.read_bytes(), n)
        except AppendOnlyError as e:
            raise AppendOnlyError(f"{rel}: {e}") from e
    return len(tracked)


if __name__ == "__main__":
    import sys

    print(f"append-only check passed for {verify_checkout(Path(sys.argv[1]))} files")
