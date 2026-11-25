"""Agent-task catalog and routing receipts for the benchmarks page.

A saved receipt records that a prompt file reached a model. It keeps the
benchmark id, host alias, selected model, returned model id and prompt
SHA-256. The model reply is dropped. This is not a quality score.

    python3 tools/agent_benchmarks.py save receipt.json
    python3 tools/agent_benchmarks.py self-test
"""

import hashlib
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timezone
from html import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CATALOG = os.path.join(ROOT, "data", "agent-benchmarks.json")
RUNS = os.path.join(ROOT, "data", "agent-runs")

HOST = re.compile(r"^[a-z][a-z0-9-]{0,31}$")
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
SHA = re.compile(r"^[0-9a-f]{64}$")
RUN_ID = re.compile(r"^[0-9a-f]{16}$")
NOTE = (
    "Routing smoke test. The prompt reached this model. "
    "This is not a quality score, and the reply is not stored."
)
PUBLIC_KEYS = (
    "id",
    "benchmark",
    "title",
    "host",
    "selected_model",
    "returned_model",
    "prompt_sha256",
    "routed",
    "kind",
    "note",
)


def load_catalog(path=CATALOG):
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if data.get("kind") != "agent-task-catalog" or not isinstance(data.get("benchmarks"), list):
        raise ValueError("agent benchmark catalog is missing or the wrong kind")
    return data


def catalog_count(path=CATALOG):
    return len(load_catalog(path)["benchmarks"])


def _public(receipt, catalog):
    if not isinstance(receipt, dict):
        raise ValueError("receipt must be a JSON object")
    bench = str(receipt.get("benchmark", "")).strip()
    host = str(receipt.get("host", "")).strip()
    selected = str(receipt.get("selected_model", "")).strip()
    returned = str(receipt.get("returned_model", "")).strip()
    digest = str(receipt.get("prompt_sha256", "")).strip().lower()
    known = {entry["id"]: entry for entry in catalog["benchmarks"]}
    if bench not in known:
        raise ValueError(f"unknown benchmark {bench!r}")
    if not HOST.match(host):
        raise ValueError("host must be a short alias such as strix1")
    if not NAME.match(selected) or not NAME.match(returned):
        raise ValueError("model id has unexpected characters")
    if not SHA.match(digest):
        raise ValueError("prompt_sha256 must be 64 hex characters")
    if digest != known[bench]["prompt_sha256"]:
        raise ValueError("prompt_sha256 does not match the published catalog")
    raw = "\n".join((bench, host, selected, returned, digest)).encode()
    return {
        "id": hashlib.sha256(raw).hexdigest()[:16],
        "benchmark": bench,
        "title": known[bench]["title"],
        "host": host,
        "selected_model": selected,
        "returned_model": returned,
        "prompt_sha256": digest,
        "routed": selected == returned,
        "kind": "routing-smoke",
        "note": NOTE,
    }


def save_receipt(receipt, saved_at=None, runs_dir=RUNS, catalog_path=CATALOG):
    catalog = load_catalog(catalog_path)
    public = _public(receipt, catalog)
    if not RUN_ID.match(public["id"]):
        raise ValueError("refusing to write a run id that is not 16 hex characters")
    os.makedirs(runs_dir, exist_ok=True)
    path = os.path.join(runs_dir, public["id"] + ".json")
    if os.path.lexists(path):
        with open(path, encoding="utf-8") as handle:
            old = json.load(handle)
        if {key: old.get(key) for key in PUBLIC_KEYS} != public:
            raise ValueError(f"run {public['id']} already exists with different contents")
        return path, False
    public["saved_at"] = saved_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    temporary = path + ".tmp"
    with open(temporary, "w", encoding="utf-8") as handle:
        json.dump(public, handle, indent=1)
        handle.write("\n")
    os.replace(temporary, path)
    return path, True


def load_runs(runs_dir=RUNS):
    if not os.path.isdir(runs_dir):
        return []
    runs = []
    for name in os.listdir(runs_dir):
        if not name.endswith(".json") or not RUN_ID.match(name[:-5]):
            continue
        with open(os.path.join(runs_dir, name), encoding="utf-8") as handle:
            runs.append(json.load(handle))
    runs.sort(key=lambda item: (item.get("saved_at", ""), item.get("id", "")))
    return runs


def render_agent_section(catalog_path=CATALOG, runs_dir=RUNS):
    catalog = load_catalog(catalog_path)
    runs = load_runs(runs_dir)
    by_bench = {}
    for run in runs:
        by_bench.setdefault(run.get("benchmark"), []).append(run)
    rows = []
    for index, entry in enumerate(catalog["benchmarks"], 1):
        saved = len(by_bench.get(entry["id"], []))
        saved_cell = str(saved) if saved else "—"
        rows.append(
            "<tr><td class='num'>"
            + str(index)
            + "</td><td>"
            + escape(entry["title"])
            + "<div class='small mut'>"
            + escape(entry["id"])
            + "</div></td><td><code>"
            + escape(entry["prompt_sha256"][:12])
            + "</code></td><td class='num'>"
            + saved_cell
            + "</td></tr>"
        )
    if runs:
        run_rows = []
        for run in runs:
            flag = "same model id" if run.get("routed") else "returned a different model id"
            run_rows.append(
                "<tr><td><code>"
                + escape(str(run.get("id", "")))
                + "</code><div class='small mut'>"
                + escape(str(run.get("saved_at", "")))
                + "</div></td><td>"
                + escape(str(run.get("title") or run.get("benchmark", "")))
                + "</td><td>"
                + escape(str(run.get("host", "")))
                + "</td><td>"
                + escape(str(run.get("selected_model", "")))
                + "</td><td>"
                + escape(str(run.get("returned_model", "")))
                + "<div class='small mut'>"
                + flag
                + "</div></td><td><a href='data/agent-runs/"
                + escape(str(run.get("id", "")))
                + ".json'>receipt</a></td></tr>"
            )
        run_table = (
            "<h3>Saved routing receipts</h3>"
            "<div class='wrap' tabindex='0' role='region' aria-label='Saved agent routing receipts'>"
            "<table><caption class='sr-only'>Saved routing receipts</caption><thead><tr>"
            "<th scope='col'>Run</th><th scope='col'>Benchmark</th><th scope='col'>Host</th>"
            "<th scope='col'>Selected</th><th scope='col'>Returned</th><th scope='col'>File</th>"
            "</tr></thead><tbody>"
            + "".join(run_rows)
            + "</tbody></table></div>"
        )
    else:
        run_table = (
            "<p class='note'>No routing receipt has been saved yet. "
            "The local lab prints one. "
            "<code>python3 tools/agent_benchmarks.py save receipt.json</code> "
            "writes the public fields here, and the next site build lists them. "
            "The model reply is not kept.</p>"
        )
    return (
        "<h2 id=\"agent\">Agent benchmarks</h2>"
        "<p>"
        + str(len(catalog["benchmarks"]))
        + " tasks from the local agent suite. A saved row records that a prompt file "
        "reached a model: the host alias, the model that was selected, the model id the server "
        "returned, and the SHA-256 of the prompt. It is a routing receipt. It is not a score, "
        "and it does not include the reply.</p>"
        "<p class=\"small mut\">"
        + str(len(catalog["benchmarks"]))
        + " tasks in <a href=\"data/agent-benchmarks.json\">data/agent-benchmarks.json</a>. "
        "Catalog dated "
        + escape(str(catalog.get("generated", "")))
        + ". The hash shown is the first 12 characters of SHA-256 over the prompt file bytes.</p>"
        "<div class=\"wrap\" tabindex=\"0\" role=\"region\" aria-label=\"Agent benchmark catalog\">"
        "<table><caption class=\"sr-only\">Agent benchmark tasks</caption><thead><tr>"
        "<th scope=\"col\">#</th><th scope=\"col\">Task</th>"
        "<th scope=\"col\">Prompt SHA-256</th><th scope=\"col\">Saved</th>"
        "</tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table></div>"
        + run_table
    )


def _fail(message):
    print("self-test failed: " + message, file=sys.stderr)
    return 1


def self_test():
    catalog = load_catalog()
    first = catalog["benchmarks"][0]
    receipt = {
        "benchmark": first["id"],
        "host": "strix2",
        "selected_model": "flash-next",
        "returned_model": "flash-next",
        "prompt_sha256": first["prompt_sha256"],
        "response": "do not publish this reply",
    }
    with tempfile.TemporaryDirectory() as directory:
        path, created = save_receipt(receipt, saved_at="2026-11-25T20:00:00Z", runs_dir=directory)
        if not created:
            return _fail("first save should create a file")
        stored = json.loads(open(path, encoding="utf-8").read())
        if "response" in stored or "do not publish" in json.dumps(stored):
            return _fail("reply was stored")
        if stored["kind"] != "routing-smoke" or stored["routed"] is not True:
            return _fail("kind or routed flag")
        again, created = save_receipt(receipt, saved_at="2026-11-25T21:00:00Z", runs_dir=directory)
        if created or again != path:
            return _fail("second save should be a no-op")
        if json.loads(open(path, encoding="utf-8").read())["saved_at"] != "2026-11-25T20:00:00Z":
            return _fail("saved_at changed on a repeat save")
        mismatch = dict(receipt, prompt_sha256="0" * 64)
        try:
            save_receipt(mismatch, runs_dir=directory)
        except ValueError:
            pass
        else:
            return _fail("bad prompt hash was accepted")
        try:
            save_receipt(dict(receipt, host="../strix1"), runs_dir=directory)
        except ValueError:
            pass
        else:
            return _fail("path-like host was accepted")
        try:
            save_receipt(dict(receipt, benchmark="not-a-task"), runs_dir=directory)
        except ValueError:
            pass
        else:
            return _fail("unknown benchmark was accepted")
        different = dict(receipt, returned_model="other-model")
        other, created = save_receipt(different, saved_at="2026-11-25T20:05:00Z", runs_dir=directory)
        if not created or json.loads(open(other, encoding="utf-8").read())["routed"] is not False:
            return _fail("model mismatch should be stored as not routed")
        section = render_agent_section(runs_dir=directory)
        if first["title"] not in section or "do not publish" in section:
            return _fail("rendered section")
        if "other-model" not in section:
            return _fail("saved run missing from section")
    print("self-test ok")
    return 0


def main(argv):
    if argv[1:2] == ["self-test"]:
        return self_test()
    if argv[1:2] == ["save"] and len(argv) == 3:
        with open(argv[2], encoding="utf-8") as handle:
            receipt = json.load(handle)
        path, created = save_receipt(receipt)
        print(("saved " if created else "already saved ") + path)
        return 0
    print("usage: python3 tools/agent_benchmarks.py save receipt.json", file=sys.stderr)
    print("       python3 tools/agent_benchmarks.py self-test", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
