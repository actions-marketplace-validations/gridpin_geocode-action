#!/usr/bin/env python3
"""Steps of the GridPin geocode action: plan (check inputs, name the files), fetch (download and check), summary.

Only the standard library. Every download is checked against a SHA-256 pinned in this repository (engine.json for the
program, sheets.json for the country file), so a mirror or a cache cannot slip in another file.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import platform
import shutil
import sys
import tarfile
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
ENGINE = json.loads((HERE / "engine.json").read_text(encoding="utf-8"))
SHEETS = json.loads((HERE / "sheets.json").read_text(encoding="utf-8"))
# A plain urllib signature is refused by the file host's bot check; name the client.
AGENT = "gridpin-geocode-action/1 (+https://github.com/gridpin/geocode-action)"


def fail(message: str) -> None:
    print(f"::error title=gridpin-geocode::{message}")
    sys.exit(1)


def output(**values: str) -> None:
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
        for key, value in values.items():
            out.write(f"{key}={value}\n")


def platform_key() -> str:
    system = {"Linux": "Linux", "Darwin": "macOS"}.get(platform.system(), platform.system())
    arch = {"x86_64": "X64", "amd64": "X64", "aarch64": "ARM64", "arm64": "ARM64"}.get(platform.machine().lower(), platform.machine())
    return f"{system}-{arch}"


def sheet_of(country: str) -> dict:
    key = country.strip().lower()
    for s in SHEETS["sheets"]:
        if key in (s["code"], s["name"].lower()):
            return s
    known = ", ".join(f"{s['code']} ({s['name']})" for s in SHEETS["sheets"])
    fail(f"no GridPin file for country {country!r}; available: {known}")


def plan() -> None:
    env = os.environ
    src = Path(env.get("INPUT_FILE", ""))
    if not env.get("INPUT_FILE"):
        fail("input 'file' is empty: give the path of a CSV file")
    if not src.is_file():
        fail(f"{src}: no such file in the workspace (check out the repository first)")
    if src.stat().st_size == 0:
        fail(f"{src}: the file is empty, not even a header line with the column names")
    sheet = sheet_of(env.get("INPUT_COUNTRY", ""))
    key = platform_key()
    if key not in ENGINE["archives"]:
        fail(f"no GridPin program for {key}; runners: {', '.join(ENGINE['archives'])}")
    threshold = env.get("INPUT_FAIL_ON_WEAK", "").strip()
    if threshold:
        try:
            ok = 0 <= float(threshold) <= 1
        except ValueError:
            ok = False
        if not ok:
            fail(f"fail-on-weak is a share between 0 and 1 (e.g. 0.05), not {threshold!r}")
    out = env.get("INPUT_OUTPUT", "").strip() or str(src.with_name(src.stem + ".geocoded" + (src.suffix or ".csv")))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    cache = Path(env.get("GRIDPIN_ACTION_HOME") or Path.home() / ".cache" / "gridpin-action") / SHEETS["release"]
    output(dir=str(cache), sheet=str(cache / sheet["file"]), program=str(cache / key / "gridpin"), output=out,
           key=f"gridpin-{SHEETS['release']}-{sheet['code']}-{sheet['sha256'][:12]}-{key}")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def download(url: str, target: Path, size: int | None, digest: str) -> None:
    if target.is_file() and (size is None or target.stat().st_size == size) and sha256(target) == digest:
        print(f"{target.name}: from the cache, SHA-256 checked")
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    print(f"{target.name}: downloading {url}" + (f" ({size / 1e6:.0f} MB)" if size else ""))
    request = urllib.request.Request(url, headers={"User-Agent": AGENT})
    try:
        with urllib.request.urlopen(request, timeout=60) as r, part.open("wb") as f:
            shutil.copyfileobj(r, f, 1 << 20)
        got = sha256(part)
        if got != digest:
            fail(f"{url}: SHA-256 {got} is not the release's {digest}; the file was not kept")
        part.replace(target)
    finally:
        part.unlink(missing_ok=True)


def fetch() -> None:
    env = os.environ
    sheet = sheet_of(env["INPUT_COUNTRY"])
    key = platform_key()
    archive = ENGINE["archives"][key]
    cache = Path(env["PLAN_DIR"])
    tgz = cache / key / archive["file"]
    program = Path(env["PLAN_PROGRAM"])
    engine_base = env.get("GRIDPIN_ACTION_ENGINE_BASE") or ENGINE["base_url"]
    sheet_base = env.get("GRIDPIN_ACTION_SHEET_BASE") or SHEETS["base_url"]
    download(f"{engine_base}/{ENGINE['release']}/{archive['file']}", tgz, None, archive["sha256"])
    if not program.is_file():
        with tarfile.open(tgz) as t:
            member = t.getmember("gridpin")
            t.extract(member, program.parent, filter="data") if sys.version_info >= (3, 12) else t.extract(member, program.parent)
        program.chmod(0o755)
    download(f"{sheet_base}/{SHEETS['release']}/{sheet['file']}", Path(env["PLAN_SHEET"]), sheet["size"], sheet["sha256"])


def summary() -> None:
    env = os.environ
    out = Path(env["PLAN_OUTPUT"])
    tab = out.suffix.lower() in (".tsv", ".tab")
    with out.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f, delimiter="\t" if tab else ","))
    total = len(rows)
    found = sum(1 for r in rows if r.get("gp_lat"))
    weak = sum(1 for r in rows if r.get("gp_weak") == "true")
    levels: dict[str, int] = {}
    for r in rows:
        level = r.get("gp_precision") or "no answer"
        levels[level] = levels.get(level, 0) + 1
    output(rows=str(total), found=str(found), weak=str(weak))
    if not total:
        print(f"::warning title=gridpin-geocode::{out}: the file has a header line and no rows")
    lines = [f"### GridPin: {out}", "", f"{total} rows, {found} with a point, {weak} weak (check before use).", "",
             "| precision | rows |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in sorted(levels.items(), key=lambda kv: -kv[1])]
    if env.get("GITHUB_STEP_SUMMARY"):
        with open(env["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as s:
            s.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    threshold = env.get("INPUT_FAIL_ON_WEAK", "").strip()
    if threshold and total:
        bad = (weak + total - found) / total
        if bad > float(threshold):
            fail(f"{weak} weak and {total - found} unanswered of {total} rows: {bad:.1%} is over fail-on-weak {float(threshold):.1%}")


if __name__ == "__main__":
    {"plan": plan, "fetch": fetch, "summary": summary}[sys.argv[1]]()
