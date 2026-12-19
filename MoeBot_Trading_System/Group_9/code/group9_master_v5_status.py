"""Read-only Windows status, including verified committed units and the next queued work."""
from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import group9_master_v5 as m
import group9_v5_admission as jobs

RUNTIME = jobs.WORK / "group9_runtime/master_v5_20261219"
METRIC = dict(sources="files", admission="roots", linkage="relations", chains="signs",
              locations="locations")


def read_progress():
    raw = RUNTIME / "runtime_manifest.json"
    expected = jobs.sha256_file(raw)
    manifest = json.loads(raw.read_text(encoding="utf-8-sig"))
    for name, digest in manifest["files"].items():
        p = RUNTIME / name
        m.require(p.parent == RUNTIME and jobs.sha256_file(p) == digest, "DRIFT:" + name)
        if name.endswith(".py"):
            m.require(jobs.sha256_file(Path(__file__).with_name(name)) == digest, "CODE_CHANGED:" + name)
    files = jobs.lineage(RUNTIME)
    pin = m.hashed([expected, jobs.OVERLAY, m.stamp(files)])
    output = m.OUTPUT
    rows = {}
    parents = {}
    status = json.loads((output / "status.json").read_text(encoding="utf-8"))
    with closing(sqlite3.connect((output / "progress.sqlite").as_uri()+"?mode=ro", uri=True)) as c:
        c.execute("PRAGMA query_only=ON")
        c.execute("BEGIN")
        m.require(c.execute("SELECT v FROM meta WHERE k='pin'").fetchone()[0] == pin, "INPUT_PIN")
        last = c.execute("SELECT max(finished) FROM unit").fetchone()[0]
        for stage, (_, goals) in jobs.STAGES.items():
            tasks = jobs.plan(stage, files)
            done, counts = m.resume(c, pin, stage, tasks)
            key = METRIC[stage]
            entry = dict(metric=key, saved=counts[key], total=goals[key],
                         committed_units=len(done), pending_units=len(tasks)-len(done))
            if len(done) == len(tasks) and (output / (stage+".json")).is_file():
                rep = m.read_checked(output / (stage+".json"))
                m.check_totals(counts, goals)
                m.require(rep["pin"] == pin and rep["parents"] == parents and
                          rep["stream_sha256"] == m.union(done) and
                          rep["counts"] == dict(counts), "STAGE_DRIFT:" + stage)
                parents[stage] = rep["report_hash"]
                entry["state"] = "VERIFIED_NON_RELEASE"
            else:
                entry["state"] = "PARTIAL" if done else "QUEUED"
            rows[stage] = entry
    if len(parents) == len(rows) and (output / "receipt.json").exists():
        t = m.read_checked(output / "receipt.json")
        m.require(t["pin"] == pin and t["stages"] == parents, "FINAL_RECEIPT")
    return dict(observed=datetime.now().astimezone().isoformat(timespec="seconds"),
                commit=manifest["commit"], last_reported_state=status["state"],
                updated=status["updated"], reason=status.get("reason"),
                last_committed=last, stages=rows, gates=m.GATES, **m.FLAGS)


if __name__ == "__main__":
    print(json.dumps(read_progress(), indent=2))
