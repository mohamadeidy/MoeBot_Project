"""Local Service supervisor. Only administrator-installed frozen bundles can execute."""
import hashlib
import json
import sqlite3
import subprocess
import sys
import traceback
from pathlib import Path
from contextlib import closing
from datetime import datetime

HERE = Path(__file__).resolve().parent
OUT = Path("D:/MoeBotVault/Group_9/sequence_20261226")
APPROVED = HERE / "approved"
CP8 = "7c4d272ba53ac8f217503a6d0855b6091208304ea3b0186124bbbb5edbec0dea"


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"),
                                    ensure_ascii=False).encode()).hexdigest()


def read(file, field=None):
    record = json.loads(file.read_text(encoding="utf-8-sig"))
    if field:
        need(record.get(field) == digest({k: v for k, v in record.items() if k != field}),
             "Invalid " + file.name)
    return record


def publish(state, **data):
    path = OUT / "status.json"
    record = dict(state=state, live_enabled=False, **data)
    if path.exists():
        last = read(path)
        last.pop("updated", None)
        if record == last:
            return
    record["updated"] = datetime.now().astimezone().isoformat(timespec="seconds")
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(record, indent=2), encoding="utf-8")
    temp.replace(path)
    with (OUT / "events.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")
    print(state, data, flush=True)


def validate_closure(folder, g, parent):
    cl = read(folder / "closure.json", "closure_hash")
    need(cl.get("group") == g and cl.get("officially_closed") is True and
         cl.get("status") == "OFFICIALLY_CLOSED" and cl.get("predecessor_closure_hash") == parent,
         "Official predecessor closure required")
    u = read(folder / "union.json")
    r = read(folder / "release.json", "release_hash")
    h = read(folder / "handoff.json", "manifest_hash")
    need(all(x.get("status") == "PASS" and not x.get("failures") for x in (u, r, h))
         and u.get("group") == r.get("group") == h.get("source_group") == g
         and h.get("target_group") == g+1 and u.get("expected_shards", 0) > 0
         and u["expected_shards"] == u.get("observed_manifests"), "Incomplete handoff")
    need(h.get("union_report_hash") == digest(u) and h.get("release_hash") == digest(r)
         and cl.get("handoff_hash") == h["manifest_hash"] and cl.get("release_hash") == r["release_hash"]
         and r.get("predecessor_closure_hash") == parent, "Handoff lineage")
    if g == 14:
        need(cl.get("robustness_edge_pass") is True, "Robustness required")
    return cl["closure_hash"]


def annual(folder, g, parent, work):
    need(9 <= g <= 14, "No live execution")
    pf = read(folder / "preflight.json", "report_hash")
    plan = read(folder / "plan.json", "report_hash")
    command = read(folder / "EXECUTION_COMMAND.json")
    status = read(folder / "STATUS.json")
    need(pf.get("status") == "PASS" and pf.get("group") == plan.get("group") == status.get("group") == g
         and pf.get("real_execution_authorized") is True and pf.get("purpose") == "FULL_ANNUAL_SHARDS"
         and pf.get("plan_hash") == plan["report_hash"] and pf.get("predecessor_closure_hash") == parent
         and pf.get("command_hash") == digest(command) and command.get("status") == "FROZEN"
         and status.get("semantic_freeze_complete") is True and status.get("real_execution_authorized") is True
         and not pf.get("failures") and pf.get("resource_gate_pass") is True, "Annual gate")
    if g == 14:
        holdout = read(folder / "holdout.json", "report_hash")
        need(holdout.get("status") == "FROZEN" and holdout.get("untouched") is True and
             pf.get("holdout_hash") == holdout["report_hash"], "Holdout required")
    entry = (folder / command["entrypoint"]).resolve()
    need(entry.is_relative_to(folder.resolve()) and entry.suffix == ".py"
         and command.get("entrypoint_sha256") == hashlib.sha256(entry.read_bytes()).hexdigest(), "Entrypoint")
    from group9_master_v5 import capacity
    capacity()
    subprocess.run([sys.executable, "-I", "-B", "-S", str(HERE / "group_executor.py"),
                    "--group-dir", str(folder), "--plan", str(folder / "plan.json"),
                    "--preflight", str(folder / "preflight.json"), "--work-root", str(work),
                    "--python", sys.executable], check=True)
    state = read(work / "progress.json")
    need(state["status"] == "SHARDS_COMPLETE" and state["preflight_hash"] == pf["report_hash"],
         "Incomplete execution")
    return pf["report_hash"]


def sequence(approved, out, preview, launch, notify):
    parent = CP8
    for g in range(9, 15):
        folder = approved / f"Group_{g}"
        if (folder / "closure.json").is_file():
            parent = validate_closure(folder, g, parent)
            continue
        work = out / f"Group_{g}"
        if not (folder / "preflight.json").is_file():
            notify("WAIT_OFFICIAL_CLOSURE", group=g, preview_hash=preview,
                   missing="Official closure or authorized frozen execution bundle")
            return
        pf = read(folder / "preflight.json", "report_hash")
        marker = work / "executed.json"
        if not marker.exists():
            notify("EXECUTING", group=g)
            result = launch(folder, g, parent, work)
            need(result == pf["report_hash"], "Preflight changed")
            marker.write_text(json.dumps(dict(parent=parent, preflight=result)), encoding="utf-8")
        need(read(marker) == dict(parent=parent, preflight=pf["report_hash"]), "Changed execution")
        if not (folder / "closure.json").is_file():
            notify("WAIT_OFFICIAL_CLOSURE", group=g, shards_complete=True)
            return
        parent = validate_closure(folder, g, parent)
    notify("GROUP15_INTEGRATION_REVIEW", group=15, predecessor=parent, broker_enabled=False)


def main():
    sys.path.insert(0, str(HERE))
    import group9_linkage_policy_comparison as policy
    import group9_all_paths as fix
    m, jobs, files, receipt, _ = policy.verify_sources()
    need(m.read_checked(jobs.WORK / "group8_checkpoint3.json")["group8_closure_hash"] == CP8,
         "Group 8 closure mismatch")
    dest = OUT / "review"
    preview = dest / "preview.json"
    if not preview.exists():
        if (OUT / "integrity_hold.txt").exists():
            raise ValueError("Integrity failure. Review integrity_hold.txt")
        publish("VERIFYING_GROUP9", group=9)
        try:
            for name in ("ledger", "life", "st", "integ", "cat", "wy", "bd", "dow"):
                p, h = files[name]
                need(jobs.sha256_file(p) == h, "Drift " + name)
            fix.prepare(m, jobs, files, dest, policy, publish)
        except (ValueError, RuntimeError) as err:
            (OUT / "integrity_hold.txt").write_text(str(err), encoding="utf-8")
            raise
    report = m.read_checked(preview)
    need(report["comparison"] == fix.COMPARISON and report["status"] == "PREVIEW_ONLY"
         and report["counts"]["roots"] == 621129, "Preview drift")
    sequence(APPROVED, OUT, report["report_hash"], annual, publish)


if __name__ == "__main__":
    with closing(sqlite3.connect(OUT / "owner.sqlite", timeout=0)) as lock:
        try:
            lock.execute("BEGIN EXCLUSIVE")
        except sqlite3.OperationalError as e:
            if e.sqlite_errorcode == sqlite3.SQLITE_BUSY:
                sys.exit(0)
            raise
        try:
            main()
        except Exception as e:
            publish("BLOCKED", reason=str(e))
            (OUT / "last_error.txt").write_text(traceback.format_exc(), encoding="utf-8")
            raise
