"""Durable admission queue for the frozen Group 9 snapshot. No execution or release path."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
from concurrent.futures.process import BrokenProcessPool
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import ctypes
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import time
import traceback

HERE = Path(__file__).resolve().parent
OUTPUT = Path("D:/MoeBotVault/Group_9/admission_20261219")
FLAGS = dict(group=9, master_version=5, group9_closed=False, annual_execution_authorized=False,
             live_execution_authorized=False, group8_modified=False, official_release=False)
GATES = ["Supplemental lineage and compact representation approval",
         "Adjudicate range expiry, Dow overlap and mandatory linked invalidation semantics",
         "Final resolver, real sizing, resource preflight and separate annual authorization"]


def require(value, error):
    if not value:
        raise RuntimeError(error)


def now():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def hashed(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


def put(path, value):
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(value, f, sort_keys=True, indent=2)
        f.flush()
        os.fsync(f.fileno())
    for attempt in range(5):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(0.1)


def read_checked(path):
    value = json.loads(path.read_text(encoding="utf-8"))
    h = value.pop("report_hash")
    require(hashed(value) == h, "HASH:" + path.name)
    return dict(value, report_hash=h)


def write_checked(path, body):
    value = dict(body, report_hash=hashed(body))
    if path.exists():
        require(read_checked(path) == value, "EXISTING_ARTIFACT:" + path.name)
    else:
        put(path, value)
    return value


def verify_runtime(expected):
    raw = (HERE / "runtime_manifest.json").read_bytes()
    require(hashlib.sha256(raw).hexdigest() == expected, "MANIFEST_DRIFT")
    manifest = json.loads(raw.decode("utf-8-sig"))
    for name, digest in manifest["files"].items():
        p = HERE / name
        require(p.parent == HERE and hashlib.sha256(p.read_bytes()).hexdigest() == digest,
                "RUNTIME_DRIFT:" + name)
    return manifest


def open_book(path, pin):
    conn = sqlite3.connect(path, timeout=8)
    conn.execute("PRAGMA synchronous=FULL")
    conn.executescript("""
       CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT NOT NULL);
       CREATE TABLE IF NOT EXISTS unit(stage TEXT, name TEXT, result TEXT NOT NULL,
          checksum TEXT NOT NULL, finished TEXT NOT NULL, PRIMARY KEY(stage,name));
    """)
    with conn:
        conn.execute("INSERT OR IGNORE INTO meta VALUES('pin',?)", (pin,))
        require(conn.execute("SELECT v FROM meta WHERE k='pin'").fetchone()[0] == pin, "PIN_DRIFT")
    return conn


def save(c, pin, stage, name, result):
    with c:
        c.execute("INSERT INTO unit VALUES(?,?,?,?,?)",
                  (stage, name, encode(result), hashed([pin, stage, name, result]), now()))


def resume(c, pin, stage, tasks):
    done = {}
    counts = Counter()
    for key, raw, checksum in c.execute("SELECT name,result,checksum FROM unit WHERE stage=?", (stage,)):
        result = json.loads(raw)
        require(key in tasks and checksum == hashed([pin, stage, key, result]), "CHECKPOINT_DRIFT:" + key)
        done[key] = result
        counts.update(result["counts"])
    return done, counts


def check_totals(counts, expected):
    for name, n in expected.items():
        require(counts.get(name, 0) == n, f"UNION:{name}:{counts.get(name, 0)}:{n}")


def union(done):
    return hashed([[k, r["counts"], r["digest"]] for k, r in sorted(done.items())])


def stamp(files):
    return hashed([(name, p.stat().st_size, p.stat().st_mtime_ns, h)
                   for name, (p, h) in sorted(files.items())])


class ResourceWait(Exception):
    pass


def capacity():
    if shutil.disk_usage("C:/").free < 123 * 2**30 or shutil.disk_usage("D:/").free < 33 * 2**30:
        raise ResourceWait("DISK_FLOOR")
    buf = ctypes.create_string_buffer(64)
    ctypes.c_uint32.from_buffer(buf).value = 64
    require(ctypes.windll.kernel32.GlobalMemoryStatusEx(buf), "MEMORY_PROBE")
    mem = ctypes.c_uint64.from_buffer(buf, 16).value // 2**30
    if mem < 6:
        raise ResourceWait("MEMORY_FLOOR")
    return max(1, min(6, (os.cpu_count() or 1) // 4, (mem - 4) // 2))


def emit(state, **kwargs):
    record = dict(FLAGS, updated=now(), state=state, **kwargs)
    put(OUTPUT / "status.json", record)
    if state != "RUNNING":
        with (OUTPUT / "events.jsonl").open("a", encoding="utf-8") as f:
            f.write(encode(record) + "\n")


def run_stage(c, mod, pin, stage, files, workers, pool, parents):
    tasks = mod.plan(stage, files)
    done, counts = resume(c, pin, stage, tasks)
    expected = mod.STAGES[stage][1]
    report = OUTPUT / (stage + ".json")
    progress = dict(stage=stage, total=len(tasks), workers=workers, finished_stages=list(parents),
                    expected=expected, running_since=now())
    if len(done) < len(tasks):
        require(not report.exists(), "LOST_CHECKPOINTS:" + stage)
        emit("STAGE_START", **progress, completed=len(done), counts=counts)
        remaining = iter((k, v) for k, v in tasks.items() if k not in done)
        pending = {}
        last = 0
        while len(done) < len(tasks):
            slots = min(workers, capacity(), 2 if stage == "sources" else workers)
            while len(pending) < slots:
                job = next(remaining, None)
                if job is None:
                    break
                k, args = job
                pending[pool.submit(mod.run_unit, stage, args)] = k
            require(pending, "EMPTY_QUEUE")
            completed, _ = wait(pending, timeout=10, return_when=FIRST_COMPLETED)
            for future in completed:
                k = pending.pop(future)
                result = future.result()
                save(c, pin, stage, k, result)
                done[k] = result
                counts.update(result["counts"])
            if time.monotonic() - last >= 10 or len(done) == len(tasks):
                recent = c.execute("SELECT max(finished) FROM unit WHERE stage=?", (stage,)).fetchone()[0]
                emit("RUNNING", **progress, completed=len(done), counts=counts, last_checkpoint=recent,
                     in_flight=len(pending), runtime_pin=pin)
                last = time.monotonic()
    check_totals(counts, expected)
    body = dict(FLAGS, status="PASS_NON_RELEASE", stage=stage, pin=pin, parents=dict(parents),
                partitions=len(done), counts=dict(counts), stream_sha256=union(done),
                worker_seconds=round(sum(x["seconds"] for _, x in sorted(done.items())), 3))
    existed = report.exists()
    result = write_checked(report, body)
    if not existed:
        emit("STAGE_PASS", stage=stage, completed=len(done), counts=counts, report_hash=result["report_hash"])
    return result["report_hash"]


def execute(expected):
    manifest = verify_runtime(expected)
    sys.path.insert(0, str(HERE))
    import group9_v5_admission as mod
    files = mod.lineage(HERE)
    label = stamp(files)
    pin = hashed([expected, mod.OVERLAY, label])
    final = OUTPUT / "receipt.json"
    if final.exists():
        receipt = read_checked(final)
        require(receipt["pin"] == pin and receipt["status"] == "COMPLETE_NON_RELEASE", "FINAL_PIN")
        for stage, h in receipt["stages"].items():
            require(read_checked(OUTPUT / (stage + ".json"))["report_hash"] == h, "FINAL_STAGE:" + stage)
        return
    workers = capacity()
    parents = {}
    with closing(open_book(OUTPUT / "progress.sqlite", pin)) as c:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            for stage in mod.STAGES:
                require(stamp(files) == label, "INPUT_STAMP_CHANGED")
                parents[stage] = run_stage(c, mod, pin, stage, files, workers, pool, parents)
        require(stamp(mod.lineage(HERE)) == label, "INPUT_STAMP_CHANGED")
        require(c.execute("PRAGMA quick_check").fetchone()[0] == "ok", "PROGRESS_DB")
    verify_runtime(expected)
    body = dict(FLAGS, status="COMPLETE_NON_RELEASE", pin=pin, commit=manifest["commit"],
                overlay=mod.OVERLAY, stages=parents, gates=GATES)
    write_checked(final, body)
    emit("REVIEW_REQUIRED", stages=parents, gates=GATES, result=body["status"])


def dispatch(expected):
    with closing(sqlite3.connect(OUTPUT / "owner.sqlite", timeout=0)) as lock:
        try:
            lock.execute("BEGIN EXCLUSIVE")
        except sqlite3.OperationalError as error:
            if error.sqlite_errorcode == sqlite3.SQLITE_BUSY:
                return 0
            raise
        state = OUTPUT / "status.json"
        prior = json.loads(state.read_text(encoding="utf-8")) if state.exists() else {}
        if prior.get("state") == "BLOCKED_INTEGRITY":
            return 2
        if prior.get("state") == "RETRY" and time.time() < prior["retry_after"]:
            return 0
        try:
            execute(expected)
            return 0
        except ResourceWait as e:
            if prior.get("reason") != str(e):
                emit("WAIT_RESOURCE", reason=str(e))
            return 0
        except Exception as exc:
            transient = isinstance(exc, (OSError, BrokenProcessPool, sqlite3.OperationalError))
            retries = int(prior.get("retries", 0)) + 1
            with (OUTPUT / "errors.log").open("a", encoding="utf-8") as f:
                f.write(now() + "\n")
                traceback.print_exc(file=f)
            kwargs = dict(reason=str(exc)[:400], retries=retries)
            if transient and retries <= 5:
                emit("RETRY", retry_after=time.time()+120*2**(retries-1), **kwargs)
                return 0
            emit("BLOCKED_INTEGRITY", **kwargs)
            return 2


if __name__ == "__main__":
    if len(sys.argv) != 2 or len(sys.argv[1]) != 64:
        raise SystemExit("expected pinned runtime SHA256")
    raise SystemExit(dispatch(sys.argv[1]))
