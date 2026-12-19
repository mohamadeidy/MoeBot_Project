"""Non-release Group 9 admission checks. All inputs are immutable, all jobs are fixed."""
from collections import Counter
from functools import lru_cache
from pathlib import Path
import hashlib
import json
import time

from group9_causal_core import setup_id
from group9_real_root_inventory import stable, load_hashed, sha256_file
from group9_v3_compact_premium_reader import logical_row
from group9_v3_resolution_ledger import choose
from group9_v3_supplemental_source_overlay import (
    O, V, INPUTS, FST, FICT, FWY, Q, ro, req, input_path, chain_rows, mtf_rows,
    premium_row, relation, subject_type, boundary_ids)
from group9_v3_structural_adapter import ROLES as ST_ROLES
from group9_v3_supplemental_lifecycle_mtf import ROLES as ICT_ROLES

BASE = V / "base_shards_20261216"
WORK = Path("C:/MoeBotWork")
OVERLAY = "4f09b67b1dab8ee7bfb018dd7a36380aae03f80277511122745c50e104ec3429"
REGISTRY = "c9dad6529c01b9a0d789312c7e1704356b642124e9da8d4afdd426e090a99c1c"
SCHEMA = "7396300608a75288f59407cb35d491b75c06d560a080019a4686d1865eb8a882"
NARRATIVE = "narrative_hypothesis:g8h_"
SCHOOL = "school_interpretation:g8i_"
MANDATORY = {FST: ("structure_context", "confirmation"),
             FICT: ("structure_confirmation", "poi_or_retracement")}
DB = {}


def lineage(config):
    cp = load_hashed(WORK / "group8_checkpoint3.json")
    cl = load_hashed(WORK / "group8_v3_oos_2024/group8_closure.json")
    req(cp["status"] == "PASS" and cp["checkpoint"] == 3 and cp["officially_closed"]
        and cp["report_hash"] == "22179b84144ab12c3b9cdce4c4cb41fdc4b22517ca6f41f3d346c90af587d9be"
        and cl["officially_closed"] and cl["closure_hash"] == cp["group8_closure_hash"]
        and cl["consumption_policy"]["do_not_rebuild_group8_semantics"], "CLOSURE")
    reg = load_hashed(config / "01_DEFINITION_REGISTRY.json")
    req(reg["registry_hash"] == REGISTRY and reg["status"] == "FROZEN"
        and sha256_file(config / "02_SCHEMA.sql") == SCHEMA, "FREEZE")
    r, t = load_hashed(O / "report.json"), load_hashed(O / "receipt.json")
    req(t["status"] == "PASS" and t["report_hash_ref"] == r["report_hash"] == OVERLAY
        and t["db_sha256"] == "ba9e09c473c6887eb40711630d43bf9c900c63e0f4465f3e887c47e5b12ace96"
        and r["status"] == "PASS_SUPPLEMENTAL_SOURCE_OVERLAY_NON_RELEASE", "OVERLAY")
    files = {"overlay": (O / "overlay.sqlite", t["db_sha256"])}
    for name in INPUTS:
        f = input_path(name)
        pin = r["input_pins"][name]
        t = load_hashed(f.parent / "receipt.json")
        h = t["catalog_sha256" if name == "cat" else "db_sha256"]
        req(t["status"] == "PASS" and h == pin["sha256"] and Path(pin["path"]) == f and
            load_hashed(f.parent / "report.json")["report_hash"] ==
            t["report_hash_ref"] == pin["report_hash"], "PARENT:" + name)
        files[name] = f, h
    b = load_hashed(BASE / "report.json")
    t = load_hashed(BASE / "receipt.json")
    req(t["status"] == "PASS" and t["report_hash_ref"] == b["report_hash"] ==
        r["base_report_hash"] and len(b["shards"]) == b["shard_count"] == 166
        and sum(x["roots"] for x in b["shards"]) == b["root_count"] == 621129, "BASE")
    for s in b["shards"]:
        f = BASE / s["filename"]
        req(f.parent == BASE and s["status"] == "PASS" and f.stat().st_size == s["bytes"],
            "BASE_SHARD")
        files[s["filename"]] = f, s["sha256"]
    req(len(files) == 177, "FILE_COUNT")
    return files


def db(name):
    if name not in DB:
        f = (O / "overlay.sqlite") if name == "overlay" else input_path(name)
        c = ro(f)
        c.execute("PRAGMA query_only=ON")
        c.execute("PRAGMA cache_size=-24576")
        c.execute("PRAGMA mmap_size=4294967296")
        DB[name] = c
    return DB[name]


def get(name, query, *args):
    row = db(name).execute(query, args).fetchone()
    req(row is not None, "ROW_ABSENT:" + name)
    return row


def digest(h, row):
    h.update(json.dumps(row, separators=(",", ":"), ensure_ascii=False).encode() + b"\n")


def sid(root):
    return setup_id(family=root["family"], symbol=root["symbol"], timeframe=root["tf"],
                    direction=root["direction"], root_subject_type=subject_type(root["definition_id"]),
                    root_subject_id=root["source_id"], definition_version="G9-SSI-1.0.0")


def conflicts(root_av, pair_av, earliest, active):
    """Diagnostic only. Already expired alternatives are counted separately."""
    if pair_av is None:
        return "no_pair"
    if active is not None and active <= pair_av:
        return "linked_during_formation"
    if earliest is not None and earliest < root_av:
        return "expired_before_root_only"
    return "no_early_linked_conflict"


def wy_review(r, z, counts):
    key = r["root_key"]
    w = get("wy", "SELECT * FROM lifecycle_candidate WHERE root_key=?", key)
    b = get("bd", "SELECT * FROM boundary_audit WHERE root_key=?", key)
    d = get("dow", "SELECT * FROM root_dow WHERE root_key=?", key)
    ctx = get("dow", "SELECT * FROM context_dow WHERE context_id=?", w["context_id"])
    av = r["availability"]
    pair = z["derived_pair_av"]
    req(w["root_hash"] == r["row_hash"] and w["range_id"] == b["range_id"]
        and w["context_id"] == d["context_id"] and av == w["root_av"] == b["root_av"] == d["root_av"]
        and pair == w["candidate_completion_av"] == b["completion_candidate_av"], "WY_JOIN")
    expired = bool(w["context_expired_at_root"])
    conflict = not bool(ctx["context_binding_indeterminate"])
    strict = b["strict_av"]
    crossing = b["crossing_av"]
    req(strict is None or strict > av, "STRICT_AV")
    counts["wy_expired"] += expired
    counts["wy_dow_at_context_disagrees"] += conflict
    counts["wy_expired_and_dow_disagrees"] += expired and conflict
    if pair is not None:
        req(w["sign_av"] <= w["retest_av"] <= pair and av <= pair, "WY_PAIR")
        before = strict is not None and strict <= pair
        rearmed = crossing is not None and crossing <= pair
        req(before == bool(b["strict_precompletion"]) and
            rearmed == bool(b["crossing_precompletion"]), "BOUNDARY_PARITY")
        counts["wy_pairs"] += 1
        counts["wy_strict_pre"] += before
        counts["wy_rearmed_pre"] += rearmed
        counts["wy_close_disputes"] += before != rearmed
        counts["wy_dow_disputes_after_strict_screen"] += conflict and not before
        counts["wy_dow_matches_after_strict_screen"] += not conflict and not before
    return [w["context_id"], w["range_id"], expired, conflict, strict, crossing, pair,
            w["sign_id"], w["sign_av"], w["retest_av"], b["sign_failure_av"]]


def review(lo, hi, counts, out):
    q = "SELECT * FROM resolution WHERE root_key>=? AND root_key<? ORDER BY root_key"
    for z in db("ledger").execute(q, (lo, hi)):
        k = z["root_key"]
        r = get("integ", "SELECT * FROM root WHERE root_key=?", k)
        req(sid(r) == z["setup_id"] and r["row_hash"] == z["root_hash"] and
            r["family"] == z["family"] and z["root_av"] == r["availability"] and
            r["event_time"] <= r["availability"], "ROOT_IDENTITY")
        counts["roots"] += 1
        counts[r["family"]] += 1
        counts[z["classification"]] += 1
        exact, pair = z["exact_pair_av"], z["derived_pair_av"]
        counts["candidate_pairs"] += pair is not None
        if r["family"] == FWY:
            data = wy_review(r, z, counts)
        else:
            inv = z["earliest_linked_invalidator_av"]
            counts["mtf_earlier"] += exact is not None and pair < exact
            counts["early_linked_review"] += pair is not None and inv is not None and inv <= pair
            data = [exact, pair, inv, z["root_invalidator_av"], z["selected_path_later_invalidator_av"]]
        digest(out, [k, z["setup_id"], z["classification"], data])


@lru_cache(maxsize=65536)
def opposite(year, subject, expected_hash, av):
    v = get("life", "SELECT * FROM opposite_event WHERE year=? AND subject_id=?", year, subject)
    req(v["subject_hash"] == expected_hash and v["subject_av"] == av, "OPPOSITE_IDENTITY")
    inv = v["availability"]
    if inv is None:
        return None, None
    req(av < inv and v["event_time"] <= inv, "OPPOSITE_TIME")
    s = get("overlay", "SELECT * FROM invalidation_candidate WHERE year=? AND subject_id=? AND availability=?",
            year, subject, inv)
    body = json.loads(s["body_json"])
    req(s["id"] == "g9supinv_" + stable(body) and body["subject_hash"] == expected_hash
        and body["source_id"] == str(v["source_id"]) and body["source_hash"] == v["source_hash"]
        and body["subject_id"] == subject and body["availability"] == inv, "OPPOSITE_OVERLAY")
    return inv, v["source_id"]


def link(r, role, subject, row_hash, av, definition, method, roles):
    req(roles.get(definition) == role, "ROLE")
    iv = (opposite(r["year"], subject, row_hash, av)
          if definition == "dow_protected_pullback" else (None, None))
    return av, subject, row_hash, definition, method, *iv


def pairs(r, z, counts, out):
    k, family, start = r["root_key"], r["family"], r["availability"]
    roles = ST_ROLES if family == FST else ICT_ROLES
    a, b = MANDATORY[family]
    exact = {a: [], b: []}
    for x in db("integ").execute("SELECT * FROM evidence_link WHERE root_key=? ORDER BY role,support_id", (k,)):
        role = x["role"]
        if role in exact:
            exact[role].append(link(r, role, x["support_id"], x["source_hash"], x["availability"],
                                    x["definition_id"], "EXACT_IDENTITY", roles))
    all_links = {role: list(rows) for role, rows in exact.items()}
    witnesses = {(x["role"], x["source_id"]): x for x in db("overlay").execute(
        "SELECT * FROM completion_witness WHERE root_key=?", (k,))}
    expected = set()
    if z["derived_pair_json"] is not None:
        expected = {(role, item[1]) for role, item in zip((a, b), json.loads(z["derived_pair_json"]))
                    if item[4] == "DERIVED_MTF_NOT_RELEASED"}
    req(set(witnesses) == expected, "WITNESS_SCOPE")
    ids = set()
    for role, s, rel in mtf_rows(DB, k):
        subject = s["subject_id"]
        key = (role, subject)
        req(roles.get(s["definition_id"]) == role and key not in ids, "MTF_ROLE_OR_DUPLICATE")
        ids.add(key)
        if role in all_links:
            req(s["direction"] == r["direction"] or
                (role == "poi_or_retracement" and s["direction"] == "neutral"), "DIRECTION")
            all_links[role].append(link(r, role, subject, s["subject_hash"], s["availability"],
                                        s["definition_id"], "DERIVED_MTF_NOT_RELEASED", roles))
        if key in witnesses:
            x = witnesses.pop(key)
            req(x["relation_id"] == rel["supplemental_relation_id"] and
                stable(json.loads(x["relation_json"])) == stable(rel), "WITNESS_ID")
            counts["witnesses"] += 1
        counts[role] += 1
        counts["relations"] += 1
        digest(out, [k, role, rel["supplemental_relation_id"], rel["availability_time"]])
    req(not witnesses and len(all_links[a]) == z["role1_count"] and
        len(all_links[b]) == z["role2_count"], "MANDATORY_COVERAGE")
    root_iv = (opposite(r["year"], r["source_id"], r["row_hash"], start)[0]
               if family == FST else None)
    req(root_iv == z["root_invalidator_av"], "ROOT_INVALIDATOR")
    for typ, paths in (("exact", exact), ("derived", all_links)):
        result = choose(paths[a], paths[b], start, root_iv)
        data = None if result is None else [list(x) for x in result[1:]]
        prior = z[typ + "_pair_json"]
        req((result[0] if result else None) == z[typ + "_pair_av"] and
            data == (json.loads(prior) if prior else None), "PAIR_REPLAY:" + typ)
    invalidations = [x[5] for role in (a, b) for x in all_links[role] if x[5] is not None]
    earliest = min(invalidations, default=None)
    req(z["earliest_linked_invalidator_av"] == earliest, "LINKED_INVALIDATOR")
    during = min((x for x in invalidations if x >= start), default=None)
    pair = z["derived_pair_av"]
    label = conflicts(start, pair, earliest, during)
    counts[label] += 1
    counts["expired_before_root"] += earliest is not None and earliest < start
    counts["tie_at_pair"] += during is not None and during == pair
    counts["after_pair"] += pair is not None and during is not None and during > pair
    counts["roots"] += 1
    digest(out, [k, "PATH_REVIEW", pair, earliest, during, label])


def mtf(lo, hi, counts, out):
    for name in ("integ", "life", "st"):
        db(name)
    for r in db("integ").execute(
            "SELECT * FROM root WHERE root_key>=? AND root_key<? AND family!=? ORDER BY root_key",
            (lo, hi, FWY)):
        z = get("ledger", "SELECT * FROM resolution WHERE root_key=?", r["root_key"])
        pairs(r, z, counts, out)


def wy_chains(lo, hi, counts, out):
    for e in db("ident").execute(
            "SELECT * FROM boundary_identity WHERE event_id>=? AND event_id<? ORDER BY event_id", (lo, hi)):
        event = e["event_id"]
        r = get("cat", Q + " WHERE b.event_id=?", event)
        ids, _ = boundary_ids(r, e["range_event"])
        req(ids == (e["pa7_id"], e["pa8_id"], e["pa9_id"]) and r["context_id"] == e["context_id"]
            and r["range_id"] == e["range_id"] and e["breakout_av"] == r["availability"]
            and r["failed_time"] == e["fail_av"] and r["retest_time"] == e["retest_av"], "BOUNDARY_ID")
        n = lp = 0
        stream = hashlib.sha256()
        for row in chain_rows(db("cat"), r, ids):
            digest(stream, row)
            n += 1
            lp += row[5] is not None
        req(n == e["leg_count"] and lp == (n if e["last_point_candidate"] else 0), "CHAIN_COUNT")
        ref = db("ident").execute("SELECT * FROM selected_chain_certificate WHERE event_id=?", (event,)).fetchone()
        if ref is not None:
            req(ref["stream_sha256"] == stream.hexdigest() and ref["chain_count"] == n
                and ref["last_point_count"] == lp, "SELECTED_CHAIN")
            counts["selected_events"] += 1
            counts["selected_chains"] += n
        counts["events"] += 1
        counts["signs"] += n
        counts["last_points"] += lp
        digest(out, [event, ids, n, lp, stream.hexdigest()])


def premium(lo, hi, counts, out):
    """Stream the optional evidence in Reader order. Never expand it to disk."""
    idx = db("pd")
    last = None
    q = """SELECT * FROM ict_optional_window WHERE root_key>=? AND root_key<?
           ORDER BY root_key,support_tf"""
    for w in idx.execute(q, (lo, hi)):
        k, tf, year = w["root_key"], w["support_tf"], w["year"]
        if k != last:
            root = get("integ", "SELECT * FROM root WHERE root_key=?", k)
            setup = sid(root)
            req(root["family"] == FICT and root["symbol"] == "XAUUSD_" and
                setup == get("ledger", "SELECT setup_id FROM resolution WHERE root_key=?", k)[0],
                "PREMIUM_ROOT")
            last = k
            counts["roots"] += 1
        req(root["year"] == year and tf != root["tf"], "PREMIUM_SCOPE")
        n = 0
        h = hashlib.sha256()
        bars = idx.execute("""SELECT * FROM bar_axis WHERE year=? AND tf=? AND ordinal BETWEEN ? AND ?
                              ORDER BY ordinal""", (year, tf, w["first_ordinal"], w["last_ordinal"]))
        m = 0
        for b in bars:
            req(b["ordinal"] == w["first_ordinal"] + m, "BAR_GAP")
            m += 1
            bar = (b["bar_id"], b["event_time"], b["availability"], b["close"])
            ranges = idx.execute("""SELECT range_id, range_av, lower, upper FROM range_locator
                                  WHERE year=? AND tf=? AND first_ordinal<=? AND last_ordinal>=?
                                  ORDER BY range_id""", (year, tf, b["ordinal"], b["ordinal"]))
            active = 0
            for r in ranges:
                src = premium_row(tuple(r), bar, tf)
                req(src["availability_time"] == bar[2], "ASOF_RANGE")
                row = logical_row(root, setup, src)
                support = dict(year=year, tf=tf, symbol=src["symbol"], subject_id=src["subject_id"],
                               subject_hash=src["row_hash"], event_time=src["event_time"],
                               availability=src["availability_time"], definition_id=src["definition_id"],
                               direction=src["direction"])
                rel = relation(root, support)
                req(row[13] == rel["availability_time"], "ASOF_LOCATION")
                digest(h, [row[0], row[1], rel["supplemental_relation_id"]])
                active += 1
            req(active == b["active_ranges"], "ACTIVE_RANGE_COUNT")
            n += active
        req(m == w["last_ordinal"] - w["first_ordinal"] + 1 and n == w["represented_rows"],
            "PREMIUM_INTERVAL")
        digest(out, [k, tf, n, h.hexdigest()])
        counts["windows"] += 1
        counts["locations"] += n


def verify_file(path, expected, counts, out):
    req(sha256_file(path) == expected, "INPUT_DRIFT:" + path.name)
    counts.update(files=1, bytes=path.stat().st_size)
    digest(out, [str(path), expected])


STAGES = {
    "sources": (verify_file, {"files": 177}),
    "admission": (review, {"roots": 621129, FST: 231814, FWY: 361422, FICT: 27893,
                           "candidate_pairs": 175416, "wy_pairs": 5849, "wy_expired": 308827,
                           "wy_strict_pre": 1163, "wy_rearmed_pre": 0}),
    "linkage": (mtf, {"roots": 259707, "relations": 46901249, "witnesses": 202688,
                      "structure_context": 10867540, "confirmation": 574258,
                      "optional_poi": 18642824, "optional_retracement": 8665135,
                      "optional_liquidity": 392874, "poi_or_retracement": 7716915,
                      "structure_confirmation": 41703}),
    "chains": (wy_chains, {"events": 845229, "signs": 145254364, "last_points": 42451377,
                           "selected_events": 3899, "selected_chains": 632886}),
    "locations": (premium, {"windows": 74416, "locations": 1401765005}),
}


def plan(stage, files):
    if stage == "sources":
        return dict(sorted(files.items()))
    prefixes = {"admission": (NARRATIVE, SCHOOL), "linkage": (NARRATIVE, SCHOOL),
                "chains": ("g9supb_",), "locations": (SCHOOL,)}[stage]
    digits = 2 if stage in ("admission", "linkage") else 3
    tasks = {}
    for i in range(16 ** digits):
        for p in prefixes:
            start = p + format(i, "0%dx" % digits)
            end = p + (format(i+1, "0%dx" % digits) if i+1 < 16 ** digits else "g")
            tasks[start] = (start, end)
    return tasks


def run_unit(stage, args):
    started = time.monotonic()
    counts, out = Counter(), hashlib.sha256()
    STAGES[stage][0](*args, counts, out)
    return dict(counts=dict(counts), digest=out.hexdigest(),
                seconds=round(time.monotonic() - started, 4))
