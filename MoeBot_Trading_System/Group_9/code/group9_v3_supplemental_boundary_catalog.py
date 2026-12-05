#!/usr/bin/env python3
"""Resumable full-scope candidate boundary catalog; compact exact-identity chain intervals.
Not a Group8 amendment, official invalidation release or Group9 annual execution grant.
"""
import argparse,hashlib,json,sqlite3,shutil,sys,time,os
from bisect import bisect_right,bisect_left
from collections import defaultdict,Counter
from contextlib import closing,ExitStack
from functools import lru_cache
from pathlib import Path
import numpy as np
from group9_real_root_inventory import load_hashed,sha256_file,stable,atomic_json
W=Path("C:/MoeBotWork")
V=Path("D:/MoeBotVault/Group_9")
S=Path("D:/MoeBotData/group9_scratch")
A=S/"supplemental_boundary_catalog_20261205"
OUT=V/"supplemental_boundary_catalog_20261205"
G8=Path(__file__).resolve().parents[2]/"Group_8"
BASE={2023:Path("D:/MoeBotData/group8_v3_full_surface_recovery/stage5_2023.sqlite"),2024:S/"canonical_support_v3_20261202/stage5_2024_verified_cache.sqlite"}
STAGING=Path("D:/MoeBotData/migration/full2023staging/MoeBot_Group8_FULL_2023_STAGING_v1.sqlite")
PILOT=V/"supplemental_exact_boundary_pilot_20261202"
S6=V/"v3_stage6_intake_20261128"
EXPECTED={(2023,"H1"):12503,(2023,"H4"):2747,(2023,"M15"):50221,(2024,"H1"):12467,(2024,"H4"):2705,(2024,"M15"):50114}
def req(v,m):
    if not v:raise RuntimeError(m)
def log(*x):print(*x,flush=True)
def ro(p):
    c=sqlite3.connect(p.resolve().as_uri()+"?mode=ro&immutable=1",uri=True);c.row_factory=sqlite3.Row;return c
def disk():
    req(shutil.disk_usage("C:/").free>=120*1024**3,"C_FLOOR")
    req(shutil.disk_usage("D:/").free>=30*1024**3,"D_FLOOR")
def ref(row,typ):
    a=[r for r in json.loads(row["upstream_refs_json"]) if r["source_group"]=="group8" and r["source_type"]==typ]
    req(len(a)==1,"EXACT_PARENT_REQUIRED:"+typ);return a[0]
def direction(s):
    s=str(s).lower()
    return "bullish" if s in ("bullish","up","buy","buy_side","positive") else "bearish" if s in ("bearish","down","sell","sell_side","negative") else "neutral"
def identity(p):
    st=p.stat();return (st.st_size,st.st_mtime_ns)
def verify(c,p,size,h):
    q=str(p.resolve());sz,mt=identity(p);req(sz==size,"SIZE_DRIFT:"+q)
    old=c.execute("SELECT bytes,mtime_ns,sha256 FROM input_file WHERE path=?",(q,)).fetchone()
    if old:
        req(tuple(old)==(sz,mt,h),"VERIFIED_INPUT_CHANGED:"+q)
    else:
        log("HASH_START",q,sz)
        req(sha256_file(p)==h and identity(p)==(sz,mt),"INPUT_HASH_DRIFT:"+q)
        c.execute("INSERT INTO input_file VALUES(?,?,?,?)",(q,sz,mt,h));c.commit();log("HASH_PASS",q)
def schema(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS input_file(path TEXT PRIMARY KEY,bytes INTEGER,mtime_ns INTEGER,sha256 TEXT);
    CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS context(context_id TEXT PRIMARY KEY,year INTEGER,tf TEXT,context_hash TEXT,context_av INTEGER,range_id TEXT UNIQUE,range_hash TEXT,range_av INTEGER,lower REAL,upper REAL,dow_id TEXT,lower_zone_id TEXT,upper_zone_id TEXT,cutoff INTEGER,cutoff_type TEXT,cutoff_id TEXT,censor INTEGER);
    CREATE INDEX IF NOT EXISTS ix_context_scope ON context(year,tf);
    CREATE TABLE IF NOT EXISTS validation(year INTEGER,tf TEXT,direction TEXT,validation_id TEXT,leg_id TEXT,validation_av INTEGER,leg_av INTEGER,leg_event INTEGER,validation_hash TEXT,leg_hash TEXT,PRIMARY KEY(year,validation_id));
    CREATE INDEX IF NOT EXISTS ix_validation_scope ON validation(year,tf,direction,validation_av,leg_id);
    CREATE TABLE IF NOT EXISTS breakout(event_id TEXT PRIMARY KEY,context_id TEXT NOT NULL REFERENCES context(context_id),direction TEXT,level REAL,bar_id INTEGER,event_time INTEGER,availability INTEGER,previous_bar_id INTEGER,failed_bar_id INTEGER,failed_time INTEGER,retest_bar_id INTEGER,retest_time INTEGER,retest_side TEXT,retest_duration INTEGER);
    CREATE INDEX IF NOT EXISTS ix_breakout_context ON breakout(context_id,direction,availability);
    CREATE TABLE IF NOT EXISTS chain_interval(event_id TEXT PRIMARY KEY REFERENCES breakout(event_id),validation_after_exclusive INTEGER,validation_through_inclusive INTEGER,distinct_legs INTEGER,last_point_candidate INTEGER);
    CREATE TABLE IF NOT EXISTS scope_checkpoint(year INTEGER,tf TEXT,contexts INTEGER,PRIMARY KEY(year,tf));
    """)
def first(a,i):
    k=int(np.searchsorted(a,i,side="left"));return int(a[k]) if k<len(a) else None
class Bars:
    def __init__(self,rows):
        req(bool(rows),"NO_BARS")
        self.ids=np.array([r[0] for r in rows],dtype=np.int64)
        self.times=np.array([r[1] for r in rows],dtype=np.int64)
        req(all(r[1]==r[2] for r in rows),"BAR_AVAILABILITY_DIFFERS_FROM_CLOSE")
        req(bool(np.all(np.diff(self.times)>0)),"BAR_TIME_NOT_STRICT")
        self.close=np.array([r[3] for r in rows]);self.high=np.array([r[4] for r in rows]);self.low=np.array([r[5] for r in rows])
        req(bool(np.all(np.isfinite(self.close))) and bool(np.all(self.low<=self.high)),"BAR_INVALID")
    @lru_cache(maxsize=256)
    def indices(self,level,d):
        beyond=self.close>level if d=="bullish" else self.close<level
        fail=self.close<level if d=="bullish" else self.close>level
        overlap=(self.low<=level)&(self.high>=level)
        return beyond,np.flatnonzero(beyond&np.r_[True,~beyond[:-1]]),np.flatnonzero(fail),np.flatnonzero(~overlap),np.flatnonzero(overlap)
    def events(self,level,d,av,cut):
        beyond,trans,fail,no,yes=self.indices(level,d)
        start=int(np.searchsorted(self.times,av));end=len(self.times) if cut is None else int(np.searchsorted(self.times,cut))
        if start>=end:return
        inds=[start] if beyond[start] else []
        inds.extend(int(i) for i in trans[np.searchsorted(trans,start+1):np.searchsorted(trans,end)])
        for i in inds:
            f=first(fail,i+1);n=first(no,i+1);r=None if n is None else first(yes,n+1)
            side=None if r is None else "above" if self.close[r]>level else "below" if self.close[r]<level else "equal"
            yield (int(self.ids[i]),int(self.times[i]),None if i==start else int(self.ids[i-1]),None if f is None else int(self.ids[f]),None if f is None else int(self.times[f]),None if r is None else int(self.ids[r]),None if r is None else int(self.times[r]),side,None if r is None else r-i)
def selftest():
    prices=[101,102,103,99,100,101,102,99,101]
    b=Bars([(i,i,i,p,p,p) for i,p in enumerate(prices)])
    a=list(b.events(100,"bullish",1,8));z=list(b.events(100,"bearish",1,8))
    req([(r[0],r[2]) for r in a]==[(1,None),(5,4)],"BULL_REARM")
    req([(r[0],r[2]) for r in z]==[(3,2),(7,6)],"BEAR_REARM")
    req(a[0][3:8]==(3,3,4,4,"equal"),"RETEST_FAIL_PARITY")
    req(a[1][3:8]==(7,7,None,None,None),"RIGHT_CENSOR")
    import random
    rng=random.Random(52)
    for trial in range(200):
        rows=[]
        for i in range(40):
            p=rng.randint(95,105);rows.append((i,i,i,p,p+rng.randint(0,2),p-rng.randint(0,2)))
        b=Bars(rows);a=rng.randint(0,20);cut=rng.randint(a+1,40);level=rng.randint(96,104)
        for d in ("bullish","bearish"):
            wanted=[];prev=False
            for i in range(a,cut):
                p=rows[i][3];beyond=p>level if d=="bullish" else p<level
                if beyond and not prev:
                    f=next((j for j in range(i+1,len(rows)) if (rows[j][3]<level if d=="bullish" else rows[j][3]>level)),None)
                    n=next((j for j in range(i+1,len(rows)) if not rows[j][5]<=level<=rows[j][4]),None)
                    r=None if n is None else next((j for j in range(n+1,len(rows)) if rows[j][5]<=level<=rows[j][4]),None)
                    side=None if r is None else "above" if rows[r][3]>level else "below" if rows[r][3]<level else "equal"
                    wanted.append((i,i,None if i==a else i-1,f,f,r,r,side,None if r is None else r-i))
                prev=beyond
            req(list(b.events(level,d,a,cut))==wanted,"RANDOMIZED_NAIVE_PARITY")
    Bars.indices.cache_clear()
    log("BOUNDARY_CATALOG_SELFTEST=PASS randomized_cases=400")
def sources(c,year,cp,stack):
    br=load_hashed(W/("group8_v3_stage5_2023_archive_report.json" if year==2023 else "group8_v3_oos_2024/stage5_2024_archive_report.json"))
    req(br["status"]=="PASS" and br["annual_manifest_hash"]==cp["annual_2023_manifest_hash" if year==2023 else "annual_2024_oos_manifest_hash"] and br["raw_sha256"]==br["roundtrip_sha256"],"STAGE5_LINEAGE")
    verify(c,BASE[year],br["raw_size_bytes"],br["raw_sha256"]);base=stack.enter_context(closing(ro(BASE[year])))
    if year==2023:
        sr=json.loads((G8/"reports/48_FULL_2023_STAGING_RELEASE.json").read_text())
        req(sr["raw_sha256"]=="edada1e9bf01eae8a960be44caa3ab1e119957a785eab8614ab723c3d5a9ce77","STAGING_PIN")
        verify(c,STAGING,sr["raw_size_bytes"],sr["raw_sha256"]);s=stack.enter_context(closing(ro(STAGING)))
        return base,s,s,s,"source__","group4__","group6__"
    sr=load_hashed(S/"supplemental_2024_sources_20261202/report.json")
    req(sr["status"]=="PASS_SELECTED_2024_SUPPLEMENTAL_DEPENDENCIES_ONLY" and sr["checkpoint3_hash"]==cp["report_hash"],"SOURCE24_LINEAGE")
    db=[]
    for k in ("source","group4","group6"):
        r=sr["identities"][k];p=Path(r["file"]);verify(c,p,r["bytes"],r["sha256"]);db.append(stack.enter_context(closing(ro(p))))
    return base,*db,"","",""
def cutoff_index(zdb,prefix):
    by=defaultdict(list)
    for table,tcol,scol,idcol in (("zone_transitions","transition_time","to_status","transition_id"),("zone_interactions","interaction_time","status_after","interaction_id")):
        for r in zdb.execute(f"SELECT zone_id,{tcol},{scol},{idcol} FROM {prefix}{table}"):
            if any(x in str(r[2]).lower() for x in ("invalid","expired","broken","deleted","inactive")):
                by[str(r[0])].append((int(r[1]),"group4_"+table,str(r[3])))
    return {k:sorted(v) for k,v in by.items()}
def scope(c,ov,year,tf,src,selected_pilot,pdb):
    base,bdb,zdb,ldb,bpre,zpre,lpre=src
    contexts=list(ov.execute("SELECT * FROM subject WHERE dataset_year=? AND timeframe=? AND definition_id='wyckoff_range_context' ORDER BY subject_id",(year,tf)))
    req(len(contexts)==EXPECTED[(year,tf)],"CONTEXT_COUNT")
    if c.execute("SELECT 1 FROM scope_checkpoint WHERE year=? AND tf=?",(year,tf)).fetchone():return
    bars=Bars(list(bdb.execute(f"SELECT id,close_time,available_at,close,high,low FROM {bpre}bars WHERE symbol='XAUUSD_' AND timeframe=? ORDER BY close_time,id",(tf,))))
    inv=cutoff_index(zdb,zpre)
    vl=defaultdict(list)
    for r in ldb.execute(f"""SELECT l.leg_id,l.direction,l.availability_time,l.end_time,l.record_hash,v.validation_id,v.availability_time,v.record_hash,v.result
        FROM {lpre}displacement_legs l JOIN {lpre}displacement_validation_events v ON v.leg_id=l.leg_id WHERE l.timeframe=? ORDER BY v.availability_time,v.validation_id""",(tf,)):
        d=direction(r[1])
        if str(r[8]).lower() not in ("pass","validated","true","1","accepted","valid") or d=="neutral":continue
        req(r[6]>=r[2]>=r[3],"VALIDATION_CAUSALITY")
        vl[d].append((int(r[6]),str(r[0])))
        c.execute("INSERT OR IGNORE INTO validation VALUES(?,?,?,?,?,?,?,?,?,?)",(year,tf,d,r[5],r[0],r[6],r[2],r[3],r[7],r[4]))
    c.commit()
    vtimes={d:[x[0] for x in vl[d]] for d in ("bullish","bearish")}
    # Pilot contexts first, followed by all other official contexts; every commit atomic.
    contexts.sort(key=lambda r:(r["subject_id"] not in selected_pilot,ref(r,"price_action_pattern_candidate")["source_id"]))
    n=0;pilot_checked=False
    for ctx in contexts:
        cid=ctx["subject_id"]
        if selected_pilot and cid not in selected_pilot and not pilot_checked:
            parity(c,pdb);pilot_checked=True
        if c.execute("SELECT 1 FROM context WHERE context_id=?",(cid,)).fetchone():continue
        rr=ref(ctx,"price_action_pattern_candidate");dr=ref(ctx,"school_interpretation")
        rg=base.execute("SELECT * FROM price_action_pattern_candidate WHERE candidate_id=?",(rr["source_id"],)).fetchone()
        req(rg is not None and rg["definition_id"]=="pa_bounded_range_context" and rg["symbol"]==ctx["symbol"]=="XAUUSD_" and rg["timeframe"]==tf and rg["availability_time"]==rr["availability_time"] and rg["availability_time"]<=ctx["availability_time"] and rg["lower"]<rg["upper"],"RANGE_PARENT")
        feat=json.loads(rg["features_json"]);zones=[str(feat["lower_zone_id"]),str(feat["upper_zone_id"])]
        invalid=[]
        for zid in zones:
            items=inv.get(zid,[]);i=bisect_right(items,(int(rg["availability_time"]),"\uffff","\uffff"))
            if i<len(items):invalid.append(items[i])
        cut=min(invalid) if invalid else (None,None,None)
        c.execute("INSERT INTO context VALUES("+",".join(["?"]*17)+")",(cid,year,tf,ctx["row_hash"],ctx["availability_time"],rg["candidate_id"],rg["candidate_hash"],rg["availability_time"],rg["lower"],rg["upper"],dr["source_id"],*zones,*cut,int(bars.times[-1])))
        for d,level,want in (("bullish",float(rg["upper"]),"above"),("bearish",float(rg["lower"]),"below")):
            prev=None
            for bar,t,prior,fb,ft,ret,rt,side,duration in bars.events(level,d,rg["availability_time"],cut[0]):
                eid="g9supb_"+stable([year,rg["candidate_id"],d,bar])
                c.execute("INSERT INTO breakout VALUES("+",".join(["?"]*14)+")",(eid,cid,d,level,bar,t,t,prior,fb,ft,ret,rt,side,duration))
                if t<ctx["availability_time"]:continue
                lo=0 if prev is None else bisect_right(vtimes[d],prev);hi=bisect_right(vtimes[d],t)
                nlegs=len({x[1] for x in vl[d][lo:hi]})
                valid=int(rt is not None and rt>t and side==want and (ft is None or ft>rt))
                c.execute("INSERT INTO chain_interval VALUES(?,?,?,?,?)",(eid,prev,t,nlegs,valid))
                prev=t
        n+=1
        if n%256==0 or cid in selected_pilot:
            c.commit();disk()
            if n%256==0:log("CONTEXT_CHECKPOINT",year,tf,c.execute("SELECT count(*) FROM context WHERE year=? AND tf=?",(year,tf)).fetchone()[0],EXPECTED[(year,tf)])
    c.commit()
    req(c.execute("SELECT count(*) FROM context WHERE year=? AND tf=?",(year,tf)).fetchone()[0]==EXPECTED[(year,tf)],"SCOPE_COUNT")
    c.execute("INSERT INTO scope_checkpoint VALUES(?,?,?)",(year,tf,EXPECTED[(year,tf)]));c.commit();log("SCOPE_COMPLETE",year,tf,EXPECTED[(year,tf)])
    bars.indices.cache_clear()
def parity(c,pdb):
    count=0
    for x in pdb.execute("SELECT context_id,range_id FROM supplemental_context"):
        cid=x["context_id"]
        expect={}
        for r in pdb.execute("SELECT * FROM price_action_pattern_candidate WHERE definition_id='pa_breakout_exact'"):
            f=json.loads(r["features_json"])
            if f["boundary_identity"]!=x["range_id"]:continue
            expect[(r["direction"],r["source_bar_id"])]=(r["candidate_id"],f["previous_eligible_bar_id"])
        got={(r[0],r[1]):tuple(r[2:]) for r in c.execute("SELECT direction,bar_id,previous_bar_id,failed_bar_id,retest_bar_id FROM breakout WHERE context_id=?",(cid,))}
        req(set(got)==set(expect),"PILOT_BREAKOUT_PARITY:"+cid)
        for k,(pid,prior) in expect.items():
            related={}
            for r in pdb.execute("SELECT definition_id,source_bar_id FROM price_action_pattern_candidate WHERE json_extract(features_json,'$.breakout_candidate_id')=?",(pid,)):related[r[0]]=r[1]
            req(got[k]==(prior,related.get("pa_failed_breakout"),related.get("pa_retest")),"PILOT_FOLLOWUP_PARITY:"+cid)
        for d in ("bullish","bearish"):
            p=pdb.execute("""SELECT count(*),sum(last_point_id IS NOT NULL) FROM supplemental_chain c JOIN school_interpretation s ON s.interpretation_id=c.sign_id WHERE context_id=? AND s.direction=?""",(cid,d)).fetchone()
            g=c.execute("""SELECT coalesce(sum(i.distinct_legs),0),coalesce(sum(i.distinct_legs*i.last_point_candidate),0) FROM chain_interval i JOIN breakout b ON b.event_id=i.event_id WHERE b.context_id=? AND b.direction=?""",(cid,d)).fetchone()
            req(tuple(g)==(p[0],p[1] or 0),"PILOT_CHAIN_COUNT_PARITY:"+cid+str(tuple(g))+str(tuple(p)))
        count+=1
    req(count==12,"PILOT_CONTEXT_COUNT")
    log("PILOT_12_CONTEXT_EXACT_PARITY=PASS")
def main():
    ap=argparse.ArgumentParser();ap.add_argument("--selftest",action="store_true");ap.add_argument("--artifacts-root",type=Path);a=ap.parse_args()
    selftest()
    if a.selftest:return
    global G8
    if a.artifacts_root:G8=a.artifacts_root.resolve()
    A.mkdir(parents=True,exist_ok=True);disk()
    os.environ["TEMP"]=os.environ["TMP"]=os.environ["SQLITE_TMPDIR"]=str(A)
    with closing(sqlite3.connect(A/"lock.sqlite",timeout=0)) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        if (OUT/"receipt.json").exists():
            r=load_hashed(OUT/"receipt.json");req(sha256_file(OUT/"catalog.sqlite")==r["catalog_sha256"],"VAULT_DRIFT");log("ALREADY_COMPLETE");return
        db=A/"catalog.sqlite"
        with closing(sqlite3.connect(db)) as c:
            c.execute("PRAGMA journal_mode=DELETE");c.execute("PRAGMA synchronous=FULL");c.execute("PRAGMA foreign_keys=ON");schema(c)
            cp=load_hashed(W/"group8_checkpoint3.json");ir=load_hashed(S6/"intake_report.json");tr=load_hashed(S6/"transfer_receipt.json")
            req(ir["checkpoint3_hash"]==cp["report_hash"] and tr["report_hash_ref"]==ir["report_hash"],"S6_LINEAGE")
            f=next(f for f in tr["files"] if f["name"]=="stage6_support_overlay.sqlite")
            op=S6/f["name"];verify(c,op,f["bytes"],f["sha256"])
            pr=load_hashed(PILOT/"report.json");pp=PILOT/"candidate_evidence.sqlite";verify(c,pp,pp.stat().st_size,pr["db_sha256"])
            support=load_hashed(V/"canonical_support_v3_20261202/report.json");req(support["checkpoint3_hash"]==cp["report_hash"] and pr["root_inventory_hash"]==support["root_inventory_hash"],"SUPPORT_LINEAGE")
            pin=stable([cp["report_hash"],ir["report_hash"],pr["report_hash"],support["report_hash"],sha256_file(Path(__file__))])
            old=c.execute("SELECT value FROM meta WHERE key='input_pin'").fetchone()
            if old:req(old[0]==pin,"RUNTIME_OR_INPUT_DRIFT")
            else:c.execute("INSERT INTO meta VALUES('input_pin',?)",(pin,));c.commit()
            with closing(ro(op)) as ov,closing(ro(pp)) as pdb:
                selected={r[0] for r in pdb.execute("SELECT context_id FROM supplemental_context")}
                for y in (2023,2024):
                    with ExitStack() as st:
                        src=sources(c,y,cp,st)
                        for tf in ("H1","H4","M15"):
                            scope(c,ov,y,tf,src,selected if y==2023 and tf=="H1" else set(),pdb)
                            if y==2023 and tf=="H1":parity(c,pdb)
            req(c.execute("PRAGMA quick_check").fetchone()[0]=="ok" and c.execute("PRAGMA foreign_key_check").fetchone() is None,"SQLITE_INTEGRITY")
            counts=list(c.execute("""SELECT c.year,c.tf,b.direction,count(*),coalesce(sum(i.distinct_legs),0),coalesce(sum(i.distinct_legs*i.last_point_candidate),0) FROM breakout b JOIN context c ON c.context_id=b.context_id LEFT JOIN chain_interval i ON i.event_id=b.event_id GROUP BY 1,2,3 ORDER BY 1,2,3"""))
            req(c.execute("SELECT count(*) FROM context").fetchone()[0]==sum(EXPECTED.values()),"TOTAL_CONTEXTS")
            req(c.execute("SELECT count(*) FROM scope_checkpoint").fetchone()[0]==6,"ALL_SCOPES")
        report={"status":"PASS_FULL_SCOPE_COMPACT_CANDIDATE_BOUNDARY_CATALOG_ONLY","context_count":sum(EXPECTED.values()),"scope_counts":counts,"columns":["year","timeframe","direction","breakouts","candidate_sign_count","candidate_last_point_count"],"input_pin":pin,"support_report_hash":support["report_hash"],"pilot_report_hash":pr["report_hash"],"pilot_exact_parity":True,"lifecycle_and_mtf_coverage_proven":False,"official_supplemental_release_authorized":False,"annual_execution_authorized":False,"group8_modified":False}
        report["report_hash"]=stable(report);atomic_json(A/"report.json",report)
        OUT.mkdir(parents=True,exist_ok=True);h=sha256_file(db);dest=OUT/"catalog.sqlite"
        if not dest.exists():
            tmp=OUT/"catalog.sqlite.copying";shutil.copy2(db,tmp);req(sha256_file(tmp)==h,"VAULT_COPY");os.replace(tmp,dest)
        req(sha256_file(dest)==h,"VAULT_HASH")
        atomic_json(OUT/"report.json",report)
        receipt={"status":"PASS","catalog_sha256":h,"report_hash_ref":report["report_hash"],"annual_execution_authorized":False}
        receipt["report_hash"]=stable(receipt);atomic_json(OUT/"receipt.json",receipt)
        log("CATALOG_COMPLETE",json.dumps(report,sort_keys=True))
if __name__=="__main__":main()
