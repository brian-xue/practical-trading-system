"""Copied into a single Luna job. Check packaging only, with no access to scoring."""

import json
import os
import re
import sys
from pathlib import Path


def unique(pairs):
    obj = dict(pairs)
    if len(pairs) != len(obj):
        raise ValueError("Duplicate JSON key")
    return obj


def invalid_number(_):
    raise ValueError("Invalid JSON constant")


def submit(directory, raw):
    task = (directory / "task.md").read_text(encoding="utf-8")
    job = task.splitlines()[0].split()[-1]
    questions = task.split("## Questions\n", 1)[1].split("## Save one answer", 1)[0]
    keys = re.findall(r"^- ([a-z_]+) — ", questions, re.M)
    fields = json.loads(raw, object_pairs_hook=unique, parse_constant=invalid_number)
    if not isinstance(fields, dict) or not keys or set(fields) != set(keys):
        raise SystemExit("Supply the field map only, with the exact requested field IDs.")
    data = json.dumps({"job": job, "fields": fields}, allow_nan=False, ensure_ascii=False).encode()
    if len(data) > 131072:
        raise SystemExit("Response exceeds 128 KiB.")
    with (directory / "response.json").open("xb") as output:
        output.write(data)
    print(job, "saved")


if __name__ == "__main__":
    os.umask(0o077)
    try:
        submit(Path(__file__).resolve().parent, sys.stdin.read())
    except FileExistsError:
        raise SystemExit("Existing response preserved. Do not submit twice.") from None
    except (ValueError, RecursionError):
        raise SystemExit("Invalid JSON. Correct serialization only.") from None
