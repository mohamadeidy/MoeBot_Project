"""Group 9, conditional comparison of mandatory-evidence policies on V5 receipts.

No setup state, upstream data or authorization is written. Compare identical inputs
under selected-path vs any-linked invalidation. Keep the raw opposite event separate
from the first terminal event of a structural hypothesis.
"""
from collections import Counter, defaultdict
from contextlib import ExitStack, closing
import hashlib
import json
from pathlib import Path
import sqlite3
import sys

RUNTIME = Path("C:/MoeBotWork/group9_runtime/master_v5_20261219")
MANIFEST = "db24052db1d3d265635423280ca7a732d5fccebb3311a401727b0ce07a5ae51e"
PIN = "151f83c2215f004b3e1a89596d59aa0b80227bbe54da1ca5c406f4791b830413"
ST = "G9_STRUCTURAL_PULLBACK_CONTINUATION"
ICT = "G9_ICT_LIQUIDITY_DELIVERY"
PROTECTED = "dow_protected_pullback"
VERSION = "LINKAGE_POLICY_COMPARISON_1"


def check(ok, why):
    if not ok:
        raise ValueError(why)


def first(*values):
    return min((v for v in values if v is not None), default=None)


def path(z, kind):
    t = z[kind + "_pair_av"]
    raw = z[kind + "_pair_json"]
    if t is None:
        check(raw is None, "PAIR_WITHOUT_TIME")
        return None, None
    components = json.loads(raw)
    check(len(components) == 2 and all(len(x) == 7 for x in components), "PAIR_SCHEMA")
    check(t == max(z["root_av"], *(x[0] for x in components)), "PAIR_CLOCK")
    times = []
    for av, sid, h, definition, method, inv, source in components:
        check(sid and h and method in ("EXACT_IDENTITY", "DERIVED_MTF_NOT_RELEASED"), "LINK")
        check(kind != "exact" or method == "EXACT_IDENTITY", "EXACT_METHOD")
        if inv is not None:
            check(definition == PROTECTED and source is not None and inv > t, "INACTIVE_SELECTION")
            times.append(inv)
    opposite = z["root_invalidator_av"]
    check(opposite is None or opposite > t, "INACTIVE_ROOT")
    return t, first(*times)


def scenario(origin, pair, root_event, linked_event):
    """Timing of the first hypothetical effect. No inference from right censoring."""
    check(linked_event is None or linked_event >= origin, "PRE_ORIGIN")
    check(root_event is None or root_event >= origin, "ROOT_CLOCK")
    check(pair is None or pair >= origin, "PAIR_CLOCK")
    if pair is None:
        return "NO_PAIR", None
    t = first(root_event, linked_event)
    if t is None:
        return "NO_OBSERVED_EVENT", None
    if t < pair:
        return "BEFORE_PAIR", t
    if t == pair:
        return "AT_PAIR", t
    return "AFTER_PAIR", t


def root_terminal(z, life):
    """Reproduce the first-terminal rule for PA10. A tie is not completion."""
    if z["family"] == ICT:
        check(life is None and z["root_invalidator_av"] is None, "ICT_ROOT")
        return None
    check(z["family"] == ST and life is not None and life["root_hash"] == z["root_hash"] and
          life["year"] == z["year"] and life["root_key"] == z["root_key"], "LIFECYCLE")
    opposite = life["opposite_av"]
    continuation = life["continuation_av"]
    check(opposite == z["root_invalidator_av"], "ROOT_OPPOSITE")
    if continuation is not None and (opposite is None or continuation < opposite):
        label, t, invalidation = "completed_descriptive_candidate", continuation, None
    elif opposite is not None:
        label, t, invalidation = "invalidated_candidate", opposite, opposite
    else:
        label, t, invalidation = "no_terminal_candidate", None, None
    check(life["candidate_terminal"] == label and life["candidate_terminal_av"] == t, "TERMINAL")
    return invalidation


class Recheck:
    """V5 stored the earliest link time even if older than the root. Only then
    recover the first non-expired time from the indexed mandatory supports."""
    def __init__(self, db):
        self.db = db
        self.times = {(year, sid): t for year, sid, t in db["life"].execute(
            "SELECT year,subject_id,availability FROM opposite_event WHERE definition_id=?",
            (PROTECTED,))}
        self.axes = {}

    def axis(self, scope):
        if scope not in self.axes:
            axis = []
            for i, sid, definition in self.db["st"].execute(
                    """SELECT ordinal,subject_id,definition_id FROM support_axis
                    WHERE year=? AND role='structure_context' AND symbol=? AND tf=? AND direction=?
                    ORDER BY ordinal""", scope):
                check(i == len(axis), "SUPPORT_GAP")
                axis.append(self.times[scope[0], sid] if definition == PROTECTED else None)
            self.axes[scope] = axis
        return self.axes[scope]

    def since_origin(self, z):
        earliest = z["earliest_linked_invalidator_av"]
        start = z["root_av"]
        if earliest is None or earliest >= start:
            return earliest
        check(z["family"] == ST, "UNEXPECTED_ICT_INVALIDATOR")
        key = z["root_key"]
        iv = [self.times[z["year"], row[0]] for row in self.db["integ"].execute(
            """SELECT support_id FROM evidence_link WHERE root_key=? AND
               role='structure_context' AND definition_id=?""", (key, PROTECTED))]
        for year, symbol, tf, direction, lo, hi in self.db["st"].execute(
                """SELECT year,symbol,support_tf,support_direction,first_ordinal,last_ordinal
                   FROM structural_interval WHERE root_key=? AND role='structure_context'""", (key,)):
            axis = self.axis((year, symbol, tf, direction))
            check(year == z["year"] and 0 <= lo <= hi < len(axis), "INTERVAL")
            iv.extend(axis[lo:hi+1])
        check(first(*iv) == earliest, "EARLIEST_LINK")
        return min((v for v in iv if v is not None and v >= start), default=None)


def classify(z, life, links):
    origin = z["root_av"]
    raw = z["root_invalidator_av"]
    root = root_terminal(z, life)
    exact, exact_inv = path(z, "exact")
    pair, selected_inv = path(z, "derived")
    check(exact is None or (pair is not None and pair <= exact), "EXACT_SUBSET")
    if pair is None:
        return ["no_pair", "no_pair_root_event" if root is not None else "no_pair_unresolved"]
    any_inv = links.since_origin(z)
    check(selected_inv is None or (any_inv is not None and any_inv <= selected_inv), "SELECTION_SCOPE")
    check(first(raw, selected_inv) == z["selected_path_later_invalidator_av"], "LATER_PARITY")
    a = scenario(origin, pair, root, selected_inv)
    b = scenario(origin, pair, root, any_inv)
    check(a[0] in ("AFTER_PAIR", "NO_OBSERVED_EVENT"), "SELECTED_AT_FORMATION")
    tags = ["paired", "selected_" + a[0], "any_" + b[0],
            "mtf_required" if exact is None else "mtf_earlier" if pair < exact else "same_pair_time"]
    if exact is not None:
        exact_outcome = scenario(origin, exact, root, exact_inv)
        tags.append("exact_" + exact_outcome[0])
        if exact == pair and exact_outcome != a:
            tags.append("same_completion_different_followup")
    if a != b:
        tags.append("policy_changes_time_or_outcome")
    if a[0] != b[0]:
        tags.append("policy_changes_outcome")
    if raw is not None and root is None:
        tags.append("opposite_after_descriptive_completion")
        if scenario(origin, pair, raw, selected_inv) != a:
            tags.append("root_terminal_changes_selected_followup")
    if any_inv is None:
        tags.append("no_link_event_since_origin")
    elif any_inv <= pair:
        tags.append("linked_during_formation")
        tags.append("tie_at_pair" if any_inv == pair else "before_pair")
    else:
        tags.append("after_pair")
        tags.append("selected_also_at_first_later_time" if selected_inv == any_inv
                    else "other_link_first_after_pair")
    if selected_inv is not None:
        tags.append("selected_component_later_event")
    return tags


def compare_scope(db, links, year, family):
    stats = Counter()
    stream = hashlib.sha256()
    rows = db["ledger"].execute(
        "SELECT * FROM resolution WHERE year=? AND family=? ORDER BY root_key", (year, family))
    for z in rows:
        life = None
        if family == ST:
            life = db["life"].execute(
                "SELECT * FROM structural_lifecycle_candidate WHERE root_key=?",
                (z["root_key"],)).fetchone()
        tags = classify(z, life, links)
        stats["roots"] += 1
        stats.update(tags)
        stream.update(json.dumps([z["setup_id"], tags], separators=(",", ":")).encode() + b"\n")
    check(stats["paired"] + stats["no_pair"] == stats["roots"], "PARTITION")
    check(stats["linked_during_formation"] + stats["after_pair"] +
          stats["no_link_event_since_origin"] == stats["paired"], "CLOCK_PARTITION")
    return dict(counts=dict(stats), stream_sha256=stream.hexdigest())


def verify_sources():
    raw = (RUNTIME / "runtime_manifest.json").read_bytes()
    check(hashlib.sha256(raw).hexdigest() == MANIFEST, "RUNTIME_PIN")
    for name, digest in json.loads(raw.decode("utf-8-sig"))["files"].items():
        path = RUNTIME / name
        check(path.parent == RUNTIME and hashlib.sha256(path.read_bytes()).hexdigest() == digest,
              "RUNTIME_FILE:" + name)
    sys.path.insert(0, str(RUNTIME))
    import group9_master_v5 as m
    import group9_v5_admission as jobs
    files = jobs.lineage(RUNTIME)
    check(m.hashed([MANIFEST, jobs.OVERLAY, m.stamp(files)]) == PIN, "SNAPSHOT_DRIFT")
    receipt = m.read_checked(m.OUTPUT / "receipt.json")
    check(receipt["status"] == "COMPLETE_NON_RELEASE" and receipt["pin"] == PIN and
          not receipt["official_release"] and not receipt["annual_execution_authorized"] and
          not receipt["live_execution_authorized"], "NOT_V5_REVIEW")
    parents, reports = {}, {}
    for stage, (_, totals) in jobs.STAGES.items():
        r = m.read_checked(m.OUTPUT / (stage + ".json"))
        check(r["pin"] == PIN and r["parents"] == parents and r["stage"] == stage and
              r["status"] == "PASS_NON_RELEASE", "STAGE:" + stage)
        m.check_totals(r["counts"], totals)
        parents[stage] = r["report_hash"]
        reports[stage] = r["counts"]
    check(receipt["stages"] == parents, "RECEIPT_CHAIN")
    return m, jobs, files, receipt, reports


def compare():
    m, jobs, files, receipt, reports = verify_sources()
    dest = m.OUTPUT.parent / "linkage_policy_20261226"
    dest.mkdir(exist_ok=True)
    key = dict(version=VERSION, parent=receipt["report_hash"], pin=PIN,
               official_release=False, group9_closed=False,
               annual_execution_authorized=False, live_execution_authorized=False)
    scopes = [(year, family) for year in (2023, 2024) for family in (ST, ICT)]
    totals, parents = Counter(), {}
    with ExitStack() as stack:
        owner = stack.enter_context(closing(sqlite3.connect(dest / "lock.sqlite", timeout=0)))
        owner.execute("BEGIN EXCLUSIVE")
        db, links = {}, None
        for year, family in scopes:
            tag = str(year) + "_" + family
            path = dest / (tag + ".json")
            if path.exists():
                result = m.read_checked(path)
                check(result["scope"] == tag and all(result[k] == v for k, v in key.items()),
                      "SCOPE_PIN")
            else:
                if links is None:
                    m.capacity()
                    for name in ("ledger", "life", "integ", "st"):
                        p, digest = files[name]
                        check(jobs.sha256_file(p) == digest, "SOURCE_HASH:" + name)
                        db[name] = stack.enter_context(closing(jobs.ro(p)))
                        db[name].execute("PRAGMA query_only=ON")
                        db[name].execute("PRAGMA mmap_size=4294967296")
                    links = Recheck(db)
                print("Comparing", tag, flush=True)
                scope = compare_scope(db, links, year, family)
                check(m.hashed([MANIFEST, jobs.OVERLAY, m.stamp(files)]) == PIN, "INPUT_CHANGE")
                result = m.write_checked(path, dict(key, scope=tag, **scope))
            parents[tag] = result["report_hash"]
            totals.update(result["counts"])
        expected = reports["linkage"]
        for k in ("roots", "no_pair", "linked_during_formation", "tie_at_pair", "after_pair"):
            check(totals[k] == expected[k], "V5_RECONCILIATION:" + k)
        check(totals["paired"] == reports["admission"]["candidate_pairs"] -
              reports["admission"]["wy_pairs"], "PAIR_RECONCILIATION")
        check(totals["mtf_required"] == reports["admission"]["MTF_REQUIRED_PAIR_CANDIDATE"]
              and totals["mtf_earlier"] == reports["admission"]["mtf_earlier"], "MTF_RECONCILIATION")
        report = m.write_checked(dest / "report.json", dict(
            key, scopes=parents, counts=dict(totals), status="COMPARISON_ONLY",
            scope="Structural and ICT candidates. Wyckoff is separate.",
            assumptions=["Use only modeled invalidators of protected pullbacks in linked evidence.",
                         "Compare the same candidate pair under both linked-event policies.",
                         "Separate opposite events after descriptive completion from terminal invalidation.",
                         "No authority, strategy, censored outcome, or release inferred."]))
    print("COMPARISON_ONLY", report["report_hash"])
    print(json.dumps(dict(sorted(totals.items())), indent=2))
    print("ANNUAL=OFF LIVE=OFF RELEASE=OFF")


if __name__ == "__main__":
    compare()
