"""Lossless identity bridge for exact-range PA7/8/9 and compact Wyckoff chains.
Reproduce frozen creation payloads; derived identities are NOT published Group8 records.
"""
import argparse,collections,hashlib,json,os,shutil,sqlite3,time
from pathlib import Path
from contextlib import closing
from group9_real_root_inventory import stable,load_hashed,sha256_file,atomic_json
V=Path("D:/MoeBotVault/Group_9");A=Path("D:/MoeBotData/group9_scratch/wyckoff_identity_bridge_20261215");O=V/"wyckoff_identity_bridge_20261215"
C=V/"supplemental_boundary_catalog_20261205";Y=V/"wyckoff_lifecycle_20261208";B=V/"wyckoff_full_boundary_audit_20261215";D=V/"dow_context_audit_20261215"
PILOT=V/"supplemental_exact_boundary_pilot_20261202/candidate_evidence.sqlite"
BASE={2023:Path("D:/MoeBotData/group8_v3_full_surface_recovery/stage5_2023.sqlite"),2024:Path("D:/MoeBotData/group9_scratch/canonical_support_v3_20261202/stage5_2024_verified_cache.sqlite")}
SRC23=Path("D:/MoeBotData/migration/full2023staging/MoeBot_Group8_FULL_2023_STAGING_v1.sqlite")
SRC24=Path("D:/MoeBotData/group9_scratch/supplemental_2024_sources_20261202/report.json")
CONFIG={"engine_version":"0.8.0","schema_version":"8.0.0","config_id":"cfg8_0e5a4dc3394efff2d2d54c20b0a93fba66b6ddd3d8e8a28a70292e6bb5755ded"}
def req(v,m):
    if not v:raise RuntimeError(m)
def log(*a):print(*a,flush=True)
def ro(p):
    c=sqlite3.connect(p.resolve().as_uri()+"?mode=ro&immutable=1",uri=True);c.row_factory=sqlite3.Row;return c
def disk():req(shutil.disk_usage("C:/").free>=120*1024**3 and shutil.disk_usage("D:/").free>=30*1024**3,"DISK_FLOOR")
def verify(p,name,key="db_sha256"):
    r=load_hashed(p/"report.json");t=load_hashed(p/"receipt.json");req(t["report_hash_ref"]==r["report_hash"],"RECEIPT")
    log("VERIFY",p.name);req(sha256_file(p/name)==t[key],"HASH");return r
def ref(group,typ,sid,av,event=None,tf=None,details=None):
    return dict(source_group=group,source_type=typ,source_id=str(sid),availability_time=int(av),event_time=event,timeframe=tf,relation_type="mandatory_evidence",details=details or {})
def pattern(df,tf,d,bar,av,level,features,refs,related=None):
    body=dict(definition_id=df,symbol="XAUUSD_",timeframe=tf,direction=d,source_bar_id=bar,related_source_bar_id=related,event_time=av,confirmation_time=av,availability_time=av,lower=level,upper=level,intrinsic_pass=True,ambiguous=False,reasons=[],features=features,upstream_refs=refs,**CONFIG)
    return "g8p_"+stable(body),body
def interpretation(df,tf,d,av,refs):
    body=dict(definition_id=df,school="wyckoff",symbol="XAUUSD_",timeframe=tf,direction=d,event_time=av,confirmation_time=av,availability_time=av,mandatory_evidence_complete=True,ambiguous=False,supporting_evidence_count=len(refs),conflicting_evidence_count=0,evidence_strength={},upstream_refs=refs,reasons=[],**CONFIG)
    return "g8i_"+stable(body),body
def boundary_ids(row,range_event):
    tf,d,rid,rav,lower,upper,bar,av,prev,fb,ft,rb,rt,side,duration=[row[k] for k in ("tf","direction","range_id","range_av","lower","upper","bar_id","availability","previous_bar_id","failed_bar_id","failed_time","retest_bar_id","retest_time","retest_side","retest_duration")]
    bside="upper" if d=="bullish" else "lower";level=float(upper if d=="bullish" else lower);bid=f"group8:pa_bounded_range_context:{rid}:{bside}"
    sk="g8pa7state_"+stable(dict(symbol="XAUUSD_",timeframe=tf,direction=d,boundary_identity=bid,variant="pa_breakout_exact"))
    feat=dict(boundary_identity=rid,state_boundary_identity=bid,boundary_side=bside,locked_level=level,pa7_variant="pa_breakout_exact",state_key=sk,transition_from="NOT_BEYOND_BOUNDARY",transition_to="BEYOND_BOUNDARY",previous_eligible_bar_id=prev,initialization_transition=prev is None)
    br,brbody=pattern("pa_breakout_exact",tf,d,bar,av,level,feat,[ref("source","bars",bar,av,av,tf),ref("group8","pa_bounded_range_context",rid,rav,range_event,tf,dict(boundary_identity=rid,state_boundary_identity=bid,lower=lower,upper=upper))])
    fail=ret=None;fbody=rbody=None
    if fb is not None:
        req(ft>av,"FAIL_CAUSAL")
        fail,fbody=pattern("pa_failed_breakout",tf,"bearish" if d=="bullish" else "bullish",fb,ft,level,dict(breakout_candidate_id=br,boundary_identity=rid,locked_level=level),[ref("group8","price_action_pattern_candidate",br,av),ref("source","bars",fb,ft,ft,tf)],bar)
    if rb is not None:
        req(rt>av and duration>0 and side in ("above","below","equal"),"RETEST_CAUSAL")
        ret,rbody=pattern("pa_retest",tf,d,rb,rt,level,dict(breakout_candidate_id=br,touch=True,penetration=0.0,close_side=side,duration_bars=duration,max_penetration=0.0,right_censored=False),[ref("group8","price_action_pattern_candidate",br,av),ref("source","bars",rb,rt,rt,tf)],bar)
    return (br,fail,ret),(brbody,fbody,rbody)
def chain_rows(cat,r,ids):
    # The interval is the exact first eligible breakout per validation in Stage14.
    lo,hi,n=r["validation_after_exclusive"],r["validation_through_inclusive"],r["distinct_legs"]
    if n is None or n==0:return
    q="""SELECT leg_id,leg_av,leg_event,leg_hash,min(validation_av) AS v FROM validation WHERE year=? AND tf=? AND direction=? AND validation_av<=?"""
    a=[r["year"],r["tf"],r["direction"],hi]
    if lo is not None:q+=" AND validation_av>?";a.append(lo)
    q+=" GROUP BY leg_id,leg_av,leg_event,leg_hash ORDER BY leg_id"
    br,fail,ret=ids;seen=set();d=r["direction"];tf=r["tf"];av=r["availability"];cid=r["context_id"];ctxav=r["context_av"]
    for leg in cat.execute(q,a):
        lid,lav,lev,lh,v=leg
        req(lid not in seen and lev<=lav<=v<=av and ctxav<=av,"LEG_CAUSALITY");seen.add(lid)
        sd="wyckoff_sign_of_strength" if d=="bullish" else "wyckoff_sign_of_weakness";ld="wyckoff_last_point_of_support" if d=="bullish" else "wyckoff_last_point_of_supply"
        sign,_=interpretation(sd,tf,d,av,[ref("group8","school_interpretation",cid,ctxav),ref("group6","displacement_legs",lid,lav,lev,tf),ref("group8","price_action_pattern_candidate",br,av)])
        lp=None
        if r["last_point_candidate"]:
            rt=r["retest_time"];req(ret and rt>av and (r["failed_time"] is None or r["failed_time"]>rt),"LP_CAUSALITY")
            lp,_=interpretation(ld,tf,d,rt,[ref("group8","school_interpretation",sign,av),ref("group8","price_action_pattern_candidate",ret,rt)])
        yield (sign,cid,r["range_id"],lid,br,lp,ret,fail,r["failed_time"])
    req(len(seen)==n,"VALIDATION_IDENTITY_COUNT")
Q="""SELECT b.*,k.year,k.tf,k.range_id,k.range_hash,k.range_av,k.lower,k.upper,k.context_av,i.validation_after_exclusive,i.validation_through_inclusive,i.distinct_legs,i.last_point_candidate FROM breakout b JOIN context k ON k.context_id=b.context_id LEFT JOIN chain_interval i ON i.event_id=b.event_id"""
def range_lookup(base,r):
    x=base.execute("SELECT event_time,availability_time,lower,upper,candidate_hash FROM price_action_pattern_candidate WHERE candidate_id=? AND definition_id='pa_bounded_range_context'",(r["range_id"],)).fetchone()
    req(x is not None and tuple(x[1:])==(r["range_av"],r["lower"],r["upper"],r["range_hash"]),"RANGE_IDENTITY")
    return x[0]
def pilot(cat):
    with closing(ro(PILOT)) as p,closing(ro(BASE[2023])) as base:
        expected={r[0] for r in p.execute("SELECT candidate_id FROM price_action_pattern_candidate")};got=set();chains=set()
        for cid, in p.execute("SELECT context_id FROM supplemental_context"):
            for r in cat.execute(Q+" WHERE b.context_id=?",(cid,)):
                ids,bodies=boundary_ids(r,range_lookup(base,r))
                for sid,body in zip(ids,bodies):
                    if sid is None:continue
                    original=p.execute("SELECT * FROM price_action_pattern_candidate WHERE candidate_id=?",(sid,)).fetchone()
                    req(original is not None and original["candidate_hash"]==sid[4:] and json.loads(original["features_json"])==body["features"] and json.loads(original["upstream_refs_json"])==body["upstream_refs"],"FROZEN_PATTERN_PARITY")
                    got.add(sid)
                for row in chain_rows(cat,r,ids):chains.add(row)
        want={tuple(x) for x in p.execute("SELECT * FROM supplemental_chain")}
        req(got==expected and chains==want,"PILOT_SET_PARITY")
        log("FROZEN_IDENTITY_PARITY_PASS",len(got),len(chains),sum(x[5] is not None for x in chains))
        return [len(got),len(chains),sum(x[5] is not None for x in chains)]
def schema(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT);
    CREATE TABLE IF NOT EXISTS checkpoint(year INTEGER,tf TEXT,n INTEGER,PRIMARY KEY(year,tf));
    CREATE TABLE IF NOT EXISTS boundary_identity(event_id TEXT PRIMARY KEY,year INTEGER,tf TEXT,context_id TEXT,range_id TEXT,range_event INTEGER,pa7_id TEXT NOT NULL UNIQUE,pa8_id TEXT,pa9_id TEXT,breakout_av INTEGER,fail_av INTEGER,retest_av INTEGER,leg_count INTEGER,last_point_candidate INTEGER);
    CREATE TABLE IF NOT EXISTS selected_chain_certificate(event_id TEXT PRIMARY KEY,chain_count INTEGER,last_point_count INTEGER,stream_sha256 TEXT,first_sign_id TEXT,first_last_point_id TEXT);
    """)
def scope(c,cat,y,tf):
    if c.execute("SELECT 1 FROM checkpoint WHERE year=? AND tf=?",(y,tf)).fetchone():return
    cache={};n=0
    with closing(ro(BASE[y])) as base:
        for r in cat.execute(Q+" WHERE k.year=? AND k.tf=? ORDER BY k.range_id,b.event_id",(y,tf)):
            rid=r["range_id"]
            if rid not in cache:cache[rid]=range_lookup(base,r)
            ids,_=boundary_ids(r,cache[rid])
            c.execute("INSERT INTO boundary_identity VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(r["event_id"],y,tf,r["context_id"],rid,cache[rid],*ids,r["availability"],r["failed_time"],r["retest_time"],r["distinct_legs"],r["last_point_candidate"]))
            n+=1
            if n%100000==0:log("IDENTITY_PROGRESS",y,tf,n)
    req(n==cat.execute("SELECT count(*) FROM breakout b JOIN context k ON k.context_id=b.context_id WHERE k.year=? AND k.tf=?",(y,tf)).fetchone()[0],"SCOPE_COUNT")
    c.execute("INSERT INTO checkpoint VALUES(?,?,?)",(y,tf,n));c.commit();disk();log("SCOPE_PASS",y,tf,n)
def selected(c,cat,wy):
    ids=[x[0] for x in wy.execute("SELECT DISTINCT sign_id FROM lifecycle_candidate WHERE candidate_completion_av IS NOT NULL ORDER BY sign_id")]
    for eid in ids:
        if c.execute("SELECT 1 FROM selected_chain_certificate WHERE event_id=?",(eid,)).fetchone():continue
        r=cat.execute(Q+" WHERE b.event_id=?",(eid,)).fetchone();row=c.execute("SELECT pa7_id,pa8_id,pa9_id FROM boundary_identity WHERE event_id=?",(eid,)).fetchone();req(r and row,"SELECTED_EVENT")
        h=hashlib.sha256();n=lp=0;first=None
        for x in chain_rows(cat,r,tuple(row)):
            h.update(json.dumps(x,separators=(",",":")).encode()+b"\n");n+=1;lp+=int(x[5] is not None)
            if first is None:first=x
        req(n==r["distinct_legs"] and lp==n and n>0,"SELECTED_CHAIN_COUNT")
        c.execute("INSERT INTO selected_chain_certificate VALUES(?,?,?,?,?,?)",(eid,n,lp,h.hexdigest(),first[0],first[5]))
        if len(ids)>0 and c.execute("SELECT count(*) FROM selected_chain_certificate").fetchone()[0]%100==0:c.commit()
    c.commit();req(c.execute("SELECT count(*) FROM selected_chain_certificate").fetchone()[0]==len(ids),"SELECTED_COVERAGE")
def main():
    a=argparse.ArgumentParser();a.add_argument("--pilot",action="store_true");a=a.parse_args();disk();A.mkdir(parents=True,exist_ok=True)
    with closing(ro(C/"catalog.sqlite")) as cat,closing(ro(Y/"lifecycle.sqlite")) as wy:
        if a.pilot:pilot(cat);return
        with closing(sqlite3.connect(A/"lock.sqlite",timeout=0)) as lock:
            lock.execute("BEGIN EXCLUSIVE")
            if (O/"receipt.json").exists():
                t=load_hashed(O/"receipt.json");req(sha256_file(O/"identity.sqlite")==t["db_sha256"],"OUTPUT_HASH");log("ALREADY_COMPLETE");return
            started=time.monotonic();cr=verify(C,"catalog.sqlite","catalog_sha256");yr=verify(Y,"lifecycle.sqlite");br=verify(B,"audit.sqlite");dr=verify(D,"dow.sqlite")
            req(br["catalog_hash"]==cr["report_hash"]==yr["catalog_report_hash"] and dr["boundary_report_hash"]==br["report_hash"],"PARENT")
            for f in BASE.values():
                r=cat.execute("SELECT bytes,mtime_ns,sha256 FROM input_file WHERE path=?",(str(f.resolve()),)).fetchone();s=f.stat();req(r and tuple(r[:2])==(s.st_size,s.st_mtime_ns),"BASE_DRIFT")
            req(sha256_file(PILOT)=="122c325406ed3c2eded8f1fc42ceb6c29d50a0420b9ddfe9a8289b4c8e916d50","PILOT_HASH")
            parity=pilot(cat);db=A/"identity.sqlite"
            with closing(sqlite3.connect(db)) as c:
                schema(c);pin=stable([sha256_file(Path(__file__)),cr["report_hash"],yr["report_hash"],br["report_hash"],dr["report_hash"]]);old=c.execute("SELECT value FROM meta WHERE key='pin'").fetchone()
                if old:req(old[0]==pin,"RESUME_PIN")
                else:c.execute("INSERT INTO meta VALUES('pin',?)",(pin,));c.commit()
                for y in (2023,2024):
                    for tf in ("H4","H1","M15"):scope(c,cat,y,tf)
                selected(c,cat,wy)
                counts=list(c.execute("SELECT year,tf,count(*),sum(pa8_id IS NOT NULL),sum(pa9_id IS NOT NULL),sum(leg_count),sum(leg_count*last_point_candidate) FROM boundary_identity GROUP BY 1,2"))
                n=c.execute("SELECT count(*) FROM boundary_identity").fetchone()[0];req(n==cat.execute("SELECT count(*) FROM breakout").fetchone()[0],"TOTAL_COUNT")
                selected_counts=list(c.execute("SELECT count(*),sum(chain_count),sum(last_point_count) FROM selected_chain_certificate"))[0]
                req(c.execute("PRAGMA quick_check").fetchone()[0]=="ok","INTEGRITY")
            report={"status":"PASS_FROZEN_CREATION_IDENTITY_BRIDGE_NON_RELEASE","catalog_hash":cr["report_hash"],"lifecycle_hash":yr["report_hash"],"boundary_hash":br["report_hash"],"dow_hash":dr["report_hash"],"pilot_exact_pattern_sign_lastpoint_counts":parity,"boundary_event_count":n,"columns":["year","tf","PA7_ids","PA8_ids","PA9_ids","compact_sign_count","compact_last_point_count"],"counts":counts,"selected_event_chain_lastpoint_counts":list(selected_counts),"elapsed_seconds":round(time.monotonic()-started,3),"limitations":"Reconstructed IDs match exact-boundary frozen-engine pilot, not an official Group8 release. Complete PA7/8/9 locator coverage; all sign identities available via compact validation interval; selected completion chains streamed, not full global sign union. Active-range policy, strict invalidation interpretation, supplemental release and MTF admission remain separate gates.","annual_execution_authorized":False,"group8_modified":False,"group9_closed":False}
            report["report_hash"]=stable(report);O.mkdir(parents=True,exist_ok=True);h=sha256_file(db);dst=O/"identity.sqlite"
            if not dst.exists():
                tmp=O/"identity.sqlite.copying";shutil.copy2(db,tmp);req(sha256_file(tmp)==h,"COPY_HASH");os.replace(tmp,dst)
            req(sha256_file(dst)==h,"VAULT_HASH");atomic_json(O/"report.json",report)
            t={"status":"PASS","report_hash_ref":report["report_hash"],"db_sha256":h,"annual_execution_authorized":False};t["report_hash"]=stable(t);atomic_json(O/"receipt.json",t);log("IDENTITY_BRIDGE_COMPLETE",json.dumps(report,sort_keys=True))
if __name__=="__main__":main()