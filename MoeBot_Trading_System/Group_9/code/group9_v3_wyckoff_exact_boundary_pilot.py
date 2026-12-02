#!/usr/bin/env python3
"""Independent candidate supplemental evidence on canonical V3 ranges.
Bounded conformance pilot, not an official release or execution authorization.
Uses frozen writer and original PA7 exact transition/retest rules.
"""
from bisect import bisect_left, bisect_right
from collections import Counter,defaultdict
from contextlib import closing
from pathlib import Path
import argparse,json,sqlite3,sys,shutil,time
from group9_real_root_inventory import load_hashed,sha256_file,stable,atomic_json
G8=Path(__file__).resolve().parents[2]/"Group_8"
sys.path.insert(0,str(G8/"code"))
from moebot_group8_engine_v0_8_0 import Group8Engine,normalize_direction
W=Path("C:/MoeBotWork")
V=Path("D:/MoeBotVault/Group_9")
STAGING=Path("D:/MoeBotData/migration/full2023staging/MoeBot_Group8_FULL_2023_STAGING_v1.sqlite")
BASE=Path("D:/MoeBotData/group8_v3_full_surface_recovery/stage5_2023.sqlite")
OUT=V/"supplemental_exact_boundary_pilot_20261202"
def req(v,m):
    if not v:raise RuntimeError(m)
def ro(p):
    c=sqlite3.connect(p.resolve().as_uri()+"?mode=ro&immutable=1",uri=True);c.row_factory=sqlite3.Row
    return c
def one_ref(row,typ):
    refs=[r for r in json.loads(row["upstream_refs_json"]) if r["source_group"]=="group8" and r["source_type"]==typ]
    req(len(refs)==1,"AMBIGUOUS_PARENT:"+typ);return refs[0]
def exact_events(bars,active_from,cutoff,level,direction):
    """One transition per exact identity; no state carried from before eligibility."""
    previous=None;beyond=False
    for b in bars:
        if b.available_at<active_from:continue
        if cutoff is not None and b.available_at>=cutoff:break
        now=b.close>level if direction=="bullish" else b.close<level
        if now and not beyond:yield b,previous
        previous=b;beyond=now
def selftest():
    from types import SimpleNamespace
    b=[SimpleNamespace(id=i,available_at=i,close=p) for i,p in enumerate([101,102,103,99,100,101,102,99,101])]
    assert [(r.id,None if p is None else p.id) for r,p in exact_events(b,1,8,100,"bullish")]==[(1,None),(5,4)]
    assert [(r.id,None if p is None else p.id) for r,p in exact_events(b,1,8,100,"bearish")]==[(3,2),(7,6)]
    print("EXACT_BOUNDARY_REARM_SELFTEST=PASS",flush=True)
def main():
    p=argparse.ArgumentParser();p.add_argument("--selftest",action="store_true");p.add_argument("--verify-base",action="store_true");a=p.parse_args()
    selftest()
    if a.selftest:return
    req(shutil.disk_usage("C:/").free>=120*1024**3,"C_FLOOR")
    req(shutil.disk_usage("D:/").free>=20*1024**3,"D_FLOOR")
    req(not OUT.exists(),"PRESERVE_EXISTING_PILOT")
    intake=V/"v3_stage6_intake_20261128"
    ir=load_hashed(intake/"intake_report.json");tr=load_hashed(intake/"transfer_receipt.json")
    cp=load_hashed(W/"group8_checkpoint3.json")
    req(ir["checkpoint3_hash"]==cp["report_hash"] and tr["report_hash_ref"]==ir["report_hash"],"STAGE6_LINEAGE")
    f=next(f for f in tr["files"] if f["name"]=="stage6_support_overlay.sqlite")
    overlay=intake/f["name"]
    req(sha256_file(overlay)==f["sha256"] and overlay.stat().st_size==f["bytes"],"OVERLAY_HASH")
    report=load_hashed(V/"canonical_inventory_20261128/report.json")
    from group9_real_root_inventory import logical_fingerprint
    with closing(ro(V/"canonical_inventory_20261128/canonical_root_inventory.sqlite")) as inv,closing(ro(overlay)) as ov:
        req(logical_fingerprint(inv)==report["logical_sha256"],"INVENTORY_DRIFT")
        selected={}
        for month in range(1,13):
            r=inv.execute("""SELECT * FROM root_candidate WHERE dataset_year=2023 AND timeframe='H1'
                AND setup_family='G9_WYCKOFF_RANGE_RESOLUTION' AND root_month=? ORDER BY root_key LIMIT 1""",(f"2023-{month:02d}",)).fetchone()
            if not r:continue
            s=ov.execute("SELECT * FROM subject WHERE subject_id=?",(r["source_id"],)).fetchone()
            req(s is not None and s["row_hash"]==r["source_row_hash"],"ROOT_HASH")
            ref=one_ref(s,"school_interpretation")
            ctx=ov.execute("SELECT * FROM subject WHERE subject_id=?",(ref["source_id"],)).fetchone()
            req(ctx is not None and ctx["definition_id"]=="wyckoff_range_context" and ctx["timeframe"]==s["timeframe"] and ctx["dataset_year"]==2023 and ctx["availability_time"]==ref["availability_time"],"CONTEXT_IDENTITY")
            selected[ctx["subject_id"]]=dict(ctx)
    req(len(selected)>0,"NO_OFFICIAL_CONTEXTS")
    sr=json.loads((G8/"reports/48_FULL_2023_STAGING_RELEASE.json").read_text())
    req(STAGING.stat().st_size==sr["raw_size_bytes"] and sha256_file(STAGING)==sr["raw_sha256"],"STAGING_HASH")
    br=load_hashed(W/"group8_v3_stage5_2023_archive_report.json")
    req(BASE.stat().st_size==br["raw_size_bytes"] and br["annual_manifest_hash"]==cp["annual_2023_manifest_hash"],"BASE_LINEAGE")
    if a.verify_base:req(sha256_file(BASE)==br["raw_sha256"],"BASE_SHA")
    print("INPUTS_VERIFIED canonical_contexts="+str(len(selected))+" full_stage5_sha_verified="+str(a.verify_base),flush=True)
    OUT.mkdir(parents=True)
    e=Group8Engine(staging_db=STAGING,output_db=OUT/"candidate_evidence.sqlite",artifacts_root=G8,year=2023,symbol="XAUUSD_")
    try:
        # Use only H1 in pilot while retaining entire annual H1 history.
        from moebot_group8_engine_v0_8_0 import Bar
        bars=[Bar(int(r["id"]),r["symbol"],r["timeframe"],int(r["open_time"]),int(r["close_time"]),int(r["available_at"]),float(r["open"]),float(r["high"]),float(r["low"]),float(r["close"]),r["tick_volume"]) for r in e.input.execute("SELECT * FROM source__bars WHERE symbol='XAUUSD_' AND timeframe='H1' ORDER BY close_time,id")]
        req(all(b.close_time==b.available_at for b in bars),"PILOT_BAR_AVAILABILITY_ASSUMPTION")
        e.bars_by_tf={("XAUUSD_","H1"):bars};e.bar_pos={b.id:(("XAUUSD_","H1"),i) for i,b in enumerate(bars)}
        invalidators=defaultdict(list)
        for table,tcol,scol in (("group4__zone_transitions","transition_time","to_status"),("group4__zone_interactions","interaction_time","status_after")):
            for r in e.input.execute(f"SELECT zone_id,{tcol},{scol} FROM {table}"):
                if not e._status_active(r[2]):invalidators[str(r[0])].append(int(r[1]))
        for t in invalidators.values():t.sort()
        legs=[dict(r) for r in e._validated_legs() if r["timeframe"]=="H1" and normalize_direction(r["direction"]) in ("bullish","bearish") and str(r["validation_result"]).lower() in ("pass","validated","true","1","accepted","valid")]
        plans={};patterns={}
        with closing(ro(BASE)) as base:
            for ctx in selected.values():
                ref=one_ref(ctx,"price_action_pattern_candidate")
                rg=base.execute("SELECT * FROM price_action_pattern_candidate WHERE candidate_id=?",(ref["source_id"],)).fetchone()
                req(rg is not None and rg["definition_id"]=="pa_bounded_range_context" and rg["symbol"]==ctx["symbol"] and rg["timeframe"]==ctx["timeframe"] and rg["availability_time"]==ref["availability_time"] and rg["availability_time"]<=ctx["availability_time"],"RANGE_LINEAGE")
                feat=json.loads(rg["features_json"]);cut=[]
                for zid in (feat["lower_zone_id"],feat["upper_zone_id"]):
                    times=invalidators[str(zid)];i=bisect_right(times,rg["availability_time"])
                    if i<len(times):cut.append(times[i])
                cutoff=min(cut) if cut else None
                bnd={"group":"group8","type":"pa_bounded_range_context","id":rg["candidate_id"],"availability":rg["availability_time"],"event":rg["event_time"],"lower":rg["lower"],"upper":rg["upper"],"inactive_at":cutoff}
                patterns[rg["candidate_id"]]=dict(rg)
                plans[ctx["subject_id"]]=(bnd,cutoff)
        # Frozen writer, exact range identity only, no buffered PA7 variants.
        seen=set()
        for bnd,cutoff in plans.values():
            if bnd["id"] in seen:continue
            seen.add(bnd["id"])
            for d,level in (("bullish",bnd["upper"]),("bearish",bnd["lower"])):
                for b,prev in exact_events(bars,bnd["availability"],cutoff,level,d):
                    e._pa7_emit_transition("pa_breakout_exact",d,b,bnd,increment=None,atr_fraction=0.0,previous_bar_id=None if prev is None else prev.id,initialization_transition=prev is None)
        e.out.commit()
        e.process_failed_breakouts_and_retests()
        candidates=defaultdict(list);failures={};retests={}
        for r in e.out.execute("SELECT * FROM price_action_pattern_candidate ORDER BY availability_time,candidate_id"):
            f=json.loads(r["features_json"])
            if r["definition_id"]=="pa_breakout_exact":
                candidates[(f["boundary_identity"],r["direction"])].append(dict(r))
            elif r["definition_id"]=="pa_failed_breakout":failures[f["breakout_candidate_id"]]=dict(r)
            elif r["definition_id"]=="pa_retest":retests[f["breakout_candidate_id"]]=dict(r)
        e.out.executescript("""CREATE TABLE supplemental_context(context_id TEXT PRIMARY KEY,range_id TEXT NOT NULL,context_hash TEXT NOT NULL,range_hash TEXT NOT NULL,cutoff INTEGER);
        CREATE TABLE supplemental_chain(sign_id TEXT PRIMARY KEY,context_id TEXT NOT NULL,range_id TEXT NOT NULL,leg_id TEXT NOT NULL,breakout_id TEXT NOT NULL,last_point_id TEXT,retest_id TEXT,failure_id TEXT,failure_availability INTEGER);
        """)
        stats=Counter()
        for cid,ctx in selected.items():
            bnd,cutoff=plans[cid];e.out.execute("INSERT INTO supplemental_context VALUES(?,?,?,?,?)",(cid,bnd["id"],ctx["row_hash"],patterns[bnd["id"]]["candidate_hash"],cutoff))
            for d,sd,ld,want in (("bullish","wyckoff_sign_of_strength","wyckoff_last_point_of_support","above"),("bearish","wyckoff_sign_of_weakness","wyckoff_last_point_of_supply","below")):
                brs=candidates[(bnd["id"],d)];keys=[r["event_time"] for r in brs]
                for leg in legs:
                    if normalize_direction(leg["direction"])!=d:continue
                    floor=max(ctx["availability_time"],leg["validation_availability"])
                    pos=bisect_left(keys,floor)
                    if pos>=len(brs):continue
                    b=brs[pos];av=max(ctx["availability_time"],leg["validation_availability"],b["availability_time"])
                    if cutoff is not None and av>=cutoff:continue
                    sid=e._write_interpretation(sd,symbol=ctx["symbol"],timeframe=ctx["timeframe"],direction=d,event_time=b["event_time"],confirmation_time=b["confirmation_time"],availability_time=av,upstream_refs=[e._ref("group8","school_interpretation",cid,ctx["availability_time"]),e._ref("group6","displacement_legs",leg["leg_id"],leg["availability_time"],event_time=leg["end_time"],timeframe=leg["timeframe"]),e._ref("group8","price_action_pattern_candidate",b["candidate_id"],b["availability_time"])])
                    if e.out.execute("SELECT 1 FROM supplemental_chain WHERE sign_id=?",(sid,)).fetchone():continue
                    ret=retests.get(b["candidate_id"]);fb=failures.get(b["candidate_id"]);lp=None
                    if ret and ret["event_time"]>av and ret["availability_time"]>av and (fb is None or fb["availability_time"]>ret["availability_time"]):
                        if json.loads(ret["features_json"])["close_side"]==want:
                            lp=e._write_interpretation(ld,symbol=ctx["symbol"],timeframe=ctx["timeframe"],direction=d,event_time=ret["event_time"],confirmation_time=ret["confirmation_time"],availability_time=ret["availability_time"],upstream_refs=[e._ref("group8","school_interpretation",sid,av),e._ref("group8","price_action_pattern_candidate",ret["candidate_id"],ret["availability_time"])])
                        else:stats["retest_wrong_side"]+=1
                    elif ret and fb is not None and fb["availability_time"]<=ret["availability_time"]:stats["failed_before_retest"]+=1
                    else:stats["no_eligible_retest"]+=1
                    e.out.execute("INSERT INTO supplemental_chain VALUES(?,?,?,?,?,?,?,?,?)",(sid,cid,bnd["id"],leg["leg_id"],b["candidate_id"],lp,None if ret is None else ret["candidate_id"],None if fb is None else fb["candidate_id"],None if fb is None else fb["availability_time"]))
            e.out.commit()
            print("CONTEXT_COMPLETE",cid,flush=True)
        counts=dict(e.out.execute("SELECT definition_id,count(*) FROM school_interpretation GROUP BY definition_id"))
        pc=dict(e.out.execute("SELECT definition_id,count(*) FROM price_action_pattern_candidate GROUP BY definition_id"))
        req(e.out.execute("PRAGMA quick_check").fetchone()[0]=="ok","SQLITE_CHECK")
        req(e.out.execute("PRAGMA foreign_key_check").fetchone() is None,"SQLITE_FK")
        req(e.out.execute("""SELECT count(*) FROM supplemental_chain c JOIN school_interpretation l ON l.interpretation_id=c.last_point_id WHERE c.failure_availability<=l.availability_time""").fetchone()[0]==0,"PRE_RETEST_FAILURE")
    finally:e.close()
    r={"status":"PASS_BOUNDED_SUPPLEMENTAL_CANDIDATE_ONLY","scope":"2023_H1_MONTH_STRATIFIED_CANONICAL_CONTEXTS","context_count":len(selected),"pattern_counts":pc,"interpretation_counts":counts,"rejected_retest_counts":dict(stats),"root_inventory_hash":report["report_hash"],"stage6_intake_hash":ir["report_hash"],"full_stage5_sha_verified_this_run":a.verify_base,"staging_sha256":sr["raw_sha256"],"db_sha256":sha256_file(OUT/"candidate_evidence.sqlite"),"exact_boundary_identity_required":True,"first_retest_same_breakout_required":True,"all_family_lifecycle_parity_proven":False,"annual_execution_authorized":False,"group8_modified":False}
    r["report_hash"]=stable(r);atomic_json(OUT/"report.json",r)
    print("SUPPLEMENTAL_PILOT_COMPLETE",json.dumps(r,sort_keys=True),flush=True)
if __name__=="__main__":main()
