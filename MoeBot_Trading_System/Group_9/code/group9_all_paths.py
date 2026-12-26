"""Group 9 diagnostic resolution. No official state writes or authority changes."""
from collections import Counter
from contextlib import closing
import json
import sqlite3
from pathlib import Path

COMPARISON = "0e722edaec8157f34087087b38a0da7fc38c9c565ad40af8dda25502b93b9e07"


def need(x, msg):
    if not x:
        raise ValueError(msg)


def earliest(*values):
    return min((v for v in values if v is not None), default=None)


def resolve(origin, roles, root_stop=None):
    """Half-open support intervals per mandatory role. No source ID tiebreak.
    A newly available alternative can maintain coverage at the same timestamp.
    A gap after completion is terminal. Future alternatives cannot repair it.
    """
    need(roles and (root_stop is None or root_stop >= origin), "INPUT_CLOCK")
    spans = []
    for role in roles:
        merged = []
        for start, stop in sorted(role, key=lambda p: p[0]):
            need(stop is None or stop >= start, "LINK_CLOCK")
            start = max(start, origin)
            if stop is not None and stop <= start:
                continue
            if merged and merged[-1][1] is None:
                continue
            if merged and start <= merged[-1][1]:
                if stop is None or stop > merged[-1][1]:
                    merged[-1][1] = stop
            else:
                merged.append([start, stop])
        spans.append(merged)
    i = [0] * len(spans)
    while all(k < len(rows) for k, rows in zip(i, spans)):
        windows = [rows[k] for k, rows in zip(i, spans)]
        t = max(w[0] for w in windows)
        if root_stop is not None and root_stop <= t:
            break
        end = earliest(root_stop, *(w[1] for w in windows))
        if end is None or end > t:
            return t, end
        for j, (_, stop) in enumerate(windows):
            if stop == end:
                i[j] += 1
    return None, root_stop


def active_count(rows, t):
    return sum(a <= t and (b is None or b > t) for a, b in rows) if t is not None else 0


def structural(c, z, data, policy):
    key = z["root_key"]
    opp, _, axes, names = data
    life = None
    if z["family"] == policy.ST:
        life = c.execute("SELECT * FROM life.structural_lifecycle_candidate WHERE root_key=?", (key,)).fetchone()
    stop = policy.root_terminal(z, life)
    roles = {n: [] for n in names}
    for role, sid, df, av in c.execute(
            "SELECT role,support_id,definition_id,availability FROM integ.evidence_link WHERE root_key=?", (key,)):
        if role in roles:
            inv = opp.get(sid, (None,))[0] if df == policy.PROTECTED else None
            roles[role].append((av, inv))
    same = resolve(z["root_av"], list(roles.values()), stop)
    alias, table = ("st", "structural_interval") if life is not None else ("life", "mtf_interval")
    for role, symbol, tf, direction, lo, hi in c.execute(
            f"SELECT role,symbol,support_tf,support_direction,first_ordinal,last_ordinal FROM {alias}.{table}"
            " WHERE root_key=? AND role IN (?,?)", (key, *names)):
        axis = axes[role, symbol, tf, direction]
        need(0 <= lo <= hi < len(axis), "INTERVAL")
        roles[role].extend((x[0], x[5]) for _, x in axis[lo:hi+1])
    rows = list(roles.values())
    need([len(r) for r in rows] == [z["role1_count"], z["role2_count"]], "PATH_COUNT")
    pair, end = resolve(z["root_av"], rows, stop)
    need(pair == z["derived_pair_av"] and same[0] == z["exact_pair_av"], "PAIR_DRIFT")
    selection = earliest(stop, policy.path(z, "derived")[1])
    alternatives = [active_count(row, pair) for row in rows]
    return dict(first=pair, last=end, exact_first=same[0], exact_last=same[1],
                active_at_completion=alternatives, selected_end=selection,
                selection_changed=pair is not None and selection != end)


def wyckoff(c, z):
    key = z["root_key"]
    w = c.execute("SELECT * FROM wy.lifecycle_candidate WHERE root_key=?", (key,)).fetchone()
    b = c.execute("SELECT * FROM bd.boundary_audit WHERE root_key=?", (key,)).fetchone()
    ctx = c.execute("SELECT * FROM dow.context_dow WHERE context_id=?", (w["context_id"],)).fetchone()
    need(w["root_hash"] == z["root_hash"] and w["range_id"] == b["range_id"]
         and w["root_av"] == b["root_av"] == z["root_av"], "WY_IDENTITY")
    flags = []
    if w["context_expired_at_root"]:
        flags.append("expired_range")
    if not ctx["context_binding_indeterminate"]:
        flags.append("dow_overlap_review")
    if b["strict_av"] != b["crossing_av"]:
        flags.append("boundary_clock_disagrees")
    if not w["candidate_completion_av"]:
        return dict(first=None, flags=flags, unresolved=True)
    # Each interval covers one matching breakout and its own last point.
    # Never combine a sign from one chain with another chain's retest.
    paths = []
    for av, fail, retest, side, legs in c.execute("""
        SELECT b.availability,b.failed_time,b.retest_time,b.retest_side,i.distinct_legs
        FROM cat.breakout b JOIN cat.chain_interval i ON i.event_id=b.event_id
        WHERE b.context_id=? AND b.direction=? AND i.last_point_candidate=1 AND i.distinct_legs>0
    """, (w["context_id"], w["direction"])):
        need(retest > av >= w["context_av"] and side == ("above" if w["direction"] == "bullish" else "below"),
             "WY_CHAIN")
        if max(retest, w["root_av"]) <= w["censor"]:
            paths.append((retest, fail))
    scenarios = {}
    for label, when in (("catalog", w["root_invalidator_av"]), ("strict", b["strict_av"]),
                        ("crossing", b["crossing_av"])):
        scenarios[label] = resolve(w["root_av"], [paths], earliest(when, w["range_cutoff"]))
    need(scenarios["catalog"][0] == w["candidate_completion_av"], "WY_PARITY")
    return dict(first=scenarios["catalog"][0], alternatives=scenarios, flags=flags,
                unresolved=True)


def prepare(m, jobs, files, dest, policy, publish):
    import group9_v3_resolution_ledger as ledger
    comparison = m.read_checked(m.OUTPUT.parent / "linkage_policy_20261226/report.json")
    need(comparison["report_hash"] == COMPARISON and comparison["pin"] == policy.PIN, "COMPARISON")
    dest.mkdir(exist_ok=True)
    parents = {}
    overall = Counter()
    with closing(sqlite3.connect(":memory:", uri=True)) as c:
        c.row_factory = sqlite3.Row
        for name in ("ledger", "integ", "life", "st", "wy", "bd", "dow", "cat"):
            ledger.attach(c, name, files[name][0])
        c.execute("PRAGMA query_only=ON")
        scopes = c.execute("SELECT year,family,tf,count(*) FROM ledger.resolution GROUP BY year,family,tf ORDER BY 1,2,3").fetchall()
        need(sum(r[3] for r in scopes) == 621129, "UNIVERSE")
        previous = data = None
        for year, family, tf, n in scopes:
            need(family in (jobs.FST, jobs.FICT, jobs.FWY) and tf in ("M1","M5","M15","M30","H1","H4","D1") and year in (2023, 2024), "SCOPE")
            tag = f"{year}_{family}_{tf}"
            target = dest / (tag + ".json")
            raw = dest / (tag + ".jsonl")
            if target.exists():
                report = m.read_checked(target)
                need(report["comparison"] == COMPARISON and report["scope"] == tag
                     and report["sha256"] == jobs.sha256_file(raw), "SAVED_SCOPE")
            else:
                m.capacity()
                publish("GROUP9_RESOLUTION", scope=tag, saved=overall["roots"])
                if previous != (year, family):
                    data = None
                    if family != jobs.FWY:
                        data = ledger.load_year(c, year, family)
                    previous = (year, family)
                counts = Counter()
                tmp = raw.with_suffix(".partial")
                with tmp.open("w", encoding="ascii") as f:
                    for z in c.execute("SELECT * FROM ledger.resolution WHERE year=? AND family=? AND tf=? ORDER BY root_key",
                                       (year, family, tf)):
                        result = wyckoff(c, z) if family == jobs.FWY else structural(c, z, data, policy)
                        counts["roots"] += 1
                        counts["pairs"] += result["first"] is not None
                        counts["changed_followup"] += result.get("selection_changed", False)
                        counts["multiple_paths"] += any(x > 1 for x in result.get("active_at_completion", []))
                        counts.update(result.get("flags", []))
                        f.write(m.encode([z["setup_id"], result]) + "\n")
                        if counts["roots"] % 10000 == 0:
                            publish("GROUP9_RESOLUTION", scope=tag, saved=overall["roots"] + counts["roots"])
                need(counts["roots"] == n and tmp.stat().st_size <= 2500000000, "SHARD")
                tmp.replace(raw)
                report = m.write_checked(target, dict(scope=tag, comparison=COMPARISON,
                         sha256=jobs.sha256_file(raw), counts=dict(counts), official_release=False))
            overall.update(report["counts"])
            parents[tag] = report["report_hash"]
    need(overall["roots"] == 621129 and overall["pairs"] == 175416, "TOTAL")
    need(m.hashed([policy.MANIFEST, jobs.OVERLAY, m.stamp(files)]) == policy.PIN, "DRIFT")
    return m.write_checked(dest / "preview.json", dict(status="PREVIEW_ONLY", shards=parents,
        counts=dict(overall), comparison=COMPARISON, official_release=False, group9_closed=False,
        limits="Conditional MTF and lifecycle. Wyckoff scenarios unresolved. No censor inference."))
