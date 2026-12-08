#!/usr/bin/env python3
"""Stage15C. Derive bounded exact-range lifecycle candidates from verified catalogs.
No authoritative Group8 amendments or Group9 state transitions are emitted.
"""
import argparse,bisect,collections,json,os,random,shutil,sqlite3
from contextlib import closing
from pathlib import Path
from group9_real_root_inventory import load_hashed,stable,sha256_file,atomic_json
V=Path("D:/MoeBotVault/Group_9");W=Path("C:/MoeBotWork")
A=Path("D:/MoeBotData/group9_scratch/wyckoff_lifecycle_20261208")
O=V/"wyckoff_lifecycle_20261208"
B=V/"supplemental_boundary_catalog_20261205";I=V/"evidence_integration_20261207";L=V/"supplemental_lifecycle_mtf_20261207"
SCOPES=[(y,t) for y in (2023,2024) for t in ("H1","H4","M15")]
def req(v,m):
    if not v:raise RuntimeError(m)
def log(*a):print(*a,flush=True)
def ro(p):return p.resolve().as_uri()+"?mode=ro&immutable=1"
def attach(c,a,p):c.execute("ATTACH DATABASE ? AS "+a,(ro(p),))
def disk():
    req(shutil.disk_usage("C:/").free>=120*1024**3,"C_FLOOR")
    req(shutil.disk_usage("D:/").free>=30*1024**3,"D_FLOOR")
def identity(p):
    st=p.stat();return [str(p.resolve()),st.st_size,st.st_mtime_ns]
def schema(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT);
    CREATE TABLE IF NOT EXISTS checkpoint(year INTEGER,tf TEXT,roots INTEGER,contexts INTEGER,validation_samples INTEGER,PRIMARY KEY(year,tf));
    CREATE TABLE IF NOT EXISTS lifecycle_candidate(
      root_key TEXT PRIMARY KEY,year INTEGER,tf TEXT,root_id TEXT,root_hash TEXT,root_av INTEGER,
      context_id TEXT,context_hash TEXT,range_id TEXT,direction TEXT,context_av INTEGER,censor INTEGER,
      range_cutoff INTEGER,range_cutoff_type TEXT,range_cutoff_id TEXT,
      root_invalidator_id TEXT,root_invalidator_bar INTEGER,root_invalidator_av INTEGER,
      sign_id TEXT,sign_av INTEGER,sign_fail_bar INTEGER,sign_fail_av INTEGER,retest_bar INTEGER,retest_av INTEGER,
      validation_after_exclusive INTEGER,validation_through_inclusive INTEGER,distinct_legs INTEGER,
      candidate_completion_av INTEGER,postroot_sign_id TEXT,postroot_completion_av INTEGER,
      stage15a_first_id TEXT,chain_count INTEGER,eligible_chain_count INTEGER,postroot_chain_count INTEGER,
      candidate_status TEXT,context_expired_at_root INTEGER);
    CREATE INDEX IF NOT EXISTS ix_scope ON lifecycle_candidate(year,tf);
    """)
def verify(c):
    br=load_hashed(B/"report.json");bt=load_hashed(B/"receipt.json")
    ir=load_hashed(I/"report.json");it=load_hashed(I/"receipt.json")
    lr=load_hashed(L/"report.json");lt=load_hashed(L/"receipt.json")
    req(br["status"]=="PASS_FULL_SCOPE_COMPACT_CANDIDATE_BOUNDARY_CATALOG_ONLY" and bt["report_hash_ref"]==br["report_hash"],"CATALOG_LINEAGE")
    req(ir["status"]=="PASS_EXACT_LINK_INTEGRATION_AND_STAGE5_LIFECYCLE_INTAKE_ONLY" and it["report_hash_ref"]==ir["report_hash"] and ir["catalog_report_hash"]==br["report_hash"],"INTEGRATION_LINEAGE")
    req(lr["status"]=="PASS_SELECTED_SUPPLEMENTAL_STRUCTURAL_AND_ICT_MTF_CANDIDATES_ONLY" and lt["report_hash_ref"]==lr["report_hash"] and lr["integration_report_hash"]==ir["report_hash"],"LIFECYCLE_LINEAGE")
    files=[(B/"catalog.sqlite",bt["catalog_sha256"]),(I/"integration.sqlite",it["db_sha256"]),(L/"supplemental.sqlite",lt["db_sha256"])]
    pin=stable([br["report_hash"],ir["report_hash"],lr["report_hash"],sha256_file(Path(__file__)),[(identity(p),h) for p,h in files]])
    old=c.execute("SELECT value FROM meta WHERE key='pin'").fetchone()
    if old:req(old[0]==pin,"INPUT_PIN_DRIFT")
    else:
        for p,h in files:
            log("VERIFY_START",p,p.stat().st_size);before=identity(p)
            req(sha256_file(p)==h and before==identity(p),"FILE_HASH_DRIFT");log("VERIFY_PASS",p.name)
        c.execute("INSERT INTO meta VALUES('pin',?)",(pin,));c.commit()
    return br,ir,lr
def resolve(root_av,context_av,cut,censor,direction,events):
    # Each event tuple: identity,direction,level,bar,time,failed bar/time,retest bar/time,side,interval start/end,count,last-point.
    opposite="bearish" if direction=="bullish" else "bullish"
    want="above" if direction=="bullish" else "below"
    invalid=min((e for e in events if e[1]==opposite and e[4]>root_av),key=lambda e:(e[4],e[0]),default=None)
    cutoff_at_root=cut is not None and cut<=root_av
    chain=[];valid=[];post=[]
    for e in events:
        if e[1]!=direction or e[12] is None or e[12]<=0 or e[13]!=1:continue
        eid,d,level,bar,t,fb,ft,rb,rt,side,lo,hi,n,last=e
        req(t>=context_av and rt is not None and rt>t and side==want and (ft is None or ft>rt) and hi==t,"CHAIN_INVARIANT")
        chain.append(e)
        complete=max(root_av,context_av,rt)
        # Conservative candidate screen. Preserve pre-root sign possibilities; never infer a final state.
        if cutoff_at_root or complete>censor or (cut is not None and complete>=cut) or (invalid is not None and invalid[4]<=complete) or (ft is not None and ft<=complete):continue
        v=(complete,t,eid,e);valid.append(v)
        if t>root_av:post.append(v)
    best=min(valid,default=None);later=min(post,default=None)
    status="CONTEXT_EXPIRED_AT_ROOT" if cutoff_at_root else "CHAIN_CANDIDATE" if best else "ROOT_INVALIDATOR_CANDIDATE" if invalid else "NO_CHAIN_IN_CATALOG"
    return invalid,best,later,len(chain),len(valid),len(post),status,int(cutoff_at_root)
def selftest():
    def ev(i,d,t,rt=None,ft=None):
        return (i,d,100,1,t,2 if ft else None,ft,3 if rt else None,rt,("above" if d=="bullish" else "below") if rt else None,None,t,1 if rt else None,1 if rt else None)
    s=ev("sign","bullish",10,15,20);o=ev("opp","bearish",17)
    a=resolve(12,1,30,40,"bullish",[s,o])
    req(a[1][0]==15 and a[2] is None and a[0][0]=="opp","PRE_ROOT_ACTIVE_SIGN")
    req(resolve(20,1,30,40,"bullish",[s,o])[1] is None,"SIGN_FAILED_AT_ROOT")
    req(resolve(12,1,15,40,"bullish",[s,o])[1] is None,"CUTOFF_TIE")
    req(resolve(12,1,30,40,"bullish",[s,ev("opp","bearish",15)])[1] is None,"ROOT_INVALIDATION_TIE")
    req(resolve(9,1,30,40,"bullish",[s,o])[2][0]==15,"POSTROOT_SIGN")
    req(resolve(12,1,30,14,"bullish",[s,o])[1] is None,"CENSOR")
    log("SELFTEST_PASS")
def scope(c,y,tf):
    if c.execute("SELECT 1 FROM checkpoint WHERE year=? AND tf=?",(y,tf)).fetchone():return
    contexts={}
    for r in c.execute("SELECT context_id,context_hash,range_id,context_av,cutoff,cutoff_type,cutoff_id,censor,lower,upper FROM cat.context WHERE year=? AND tf=?",(y,tf)):
        contexts[r[0]]=r[1:]
    expected=c.execute("SELECT contexts FROM cat.scope_checkpoint WHERE year=? AND tf=?",(y,tf)).fetchone()
    req(expected is not None and len(contexts)==expected[0],"CONTEXT_COUNT")
    events=collections.defaultdict(list);samples=[]
    for r in c.execute("""SELECT b.context_id,b.event_id,b.direction,b.level,b.bar_id,b.availability,b.failed_bar_id,b.failed_time,b.retest_bar_id,b.retest_time,b.retest_side,i.validation_after_exclusive,i.validation_through_inclusive,i.distinct_legs,i.last_point_candidate
      FROM cat.context x CROSS JOIN cat.breakout b ON b.context_id=x.context_id LEFT JOIN cat.chain_interval i ON i.event_id=b.event_id WHERE x.year=? AND x.tf=?""",(y,tf)):
        cid,*e=r;e=tuple(e);ctx=contexts[cid]
        req(e[1] in ("bullish","bearish") and e[2]==ctx[8 if e[1]=="bullish" else 7],"BOUNDARY_IDENTITY")
        req(e[4]<=ctx[6] and (ctx[3] is None or e[4]<ctx[3]),"BREAKOUT_SCOPE")
        if e[6] is not None:req(e[6]>e[4] and e[6]<=ctx[6],"FAILED_TIME")
        if e[8] is not None:req(e[8]>e[4] and e[8]<=ctx[6],"RETEST_TIME")
        events[cid].append(e)
        if e[12] is not None:samples.append((e[0],e[1],e[10],e[11],e[12]))
    # Check actual leg identity counts against raw validation records, on deterministic real samples.
    rng=random.Random(y*100+len(tf));rng.shuffle(samples);checked=0
    for eid,d,lo,hi,n in samples[:48]:
        q="SELECT count(DISTINCT leg_id) FROM cat.validation WHERE year=? AND tf=? AND direction=? AND validation_av<=?"
        args=[y,tf,d,hi]
        if lo is not None:q+=" AND validation_av>?";args.append(lo)
        req(c.execute(q,args).fetchone()[0]==n,"VALIDATION_INTERVAL_PARITY:"+eid);checked+=1
    log("VALIDATION_COUNT_PARITY_PASS",y,tf,checked)
    n=0;used=set()
    for rk,rid,rh,rav,d,cid,ch,rngid,prior in c.execute("""SELECT r.root_key,r.source_id,r.row_hash,r.availability,r.direction,w.context_id,w.context_hash,w.range_id,w.first_candidate_breakout_id
      FROM integ.root r CROSS JOIN integ.wyckoff_link w ON w.root_key=r.root_key
      WHERE r.year=? AND r.tf=? AND r.family='G9_WYCKOFF_RANGE_RESOLUTION'""",(y,tf)):
        ctx=contexts[cid];ctxhash,rangeid,cav,cut,ct,ci,censor,lower,upper=ctx
        req(ch==ctxhash and rngid==rangeid and rav>=cav and rav<=censor,"ROOT_CONTEXT_LINEAGE")
        invalid,best,later,total,eligible,post,status,expired=resolve(rav,cav,cut,censor,d,events[cid])
        e=best[3] if best else None
        row=(rk,y,tf,rid,rh,rav,cid,ch,rangeid,d,cav,censor,cut,ct,ci,
            invalid[0] if invalid else None,invalid[3] if invalid else None,invalid[4] if invalid else None,
            e[0] if e else None,e[4] if e else None,e[5] if e else None,e[6] if e else None,e[7] if e else None,e[8] if e else None,
            e[10] if e else None,e[11] if e else None,e[12] if e else None,
            best[0] if best else None,later[2] if later else None,later[0] if later else None,prior,total,eligible,post,status,expired)
        c.execute("INSERT INTO lifecycle_candidate VALUES("+",".join("?" for _ in row)+")",row);used.add(cid);n+=1
        if n%10000==0:log("ROOT_PROGRESS",y,tf,n)
    expected=c.execute("SELECT count(*) FROM integ.root WHERE year=? AND tf=? AND family='G9_WYCKOFF_RANGE_RESOLUTION'",(y,tf)).fetchone()[0]
    req(n==expected,"ROOT_SCOPE_COUNT")
    c.execute("INSERT INTO checkpoint VALUES(?,?,?,?,?)",(y,tf,n,len(contexts),checked));c.commit();log("CHECKPOINT_PASS",y,tf,n,len(used));disk()
def final_checks(c):
    req(c.execute("SELECT count(*) FROM lifecycle_candidate").fetchone()[0]==361422,"ROOT_TOTAL")
    req(c.execute("SELECT count(*) FROM checkpoint").fetchone()[0]==6,"SCOPE_TOTAL")
    req(c.execute("""SELECT count(*) FROM lifecycle_candidate WHERE (root_invalidator_av IS NOT NULL AND root_invalidator_av<=root_av) OR
      (candidate_completion_av IS NOT NULL AND (candidate_completion_av<root_av OR candidate_completion_av<retest_av OR candidate_completion_av>censor OR (range_cutoff IS NOT NULL AND candidate_completion_av>=range_cutoff) OR (root_invalidator_av IS NOT NULL AND candidate_completion_av>=root_invalidator_av) OR (sign_fail_av IS NOT NULL AND candidate_completion_av>=sign_fail_av)))""").fetchone()[0]==0,"FINAL_CAUSAL_AUDIT")
    req(c.execute("PRAGMA main.quick_check").fetchone()[0]=="ok","SQLITE_INTEGRITY")
    log("FINAL_CAUSAL_AUDIT_PASS")
def main():
    ap=argparse.ArgumentParser();ap.add_argument("--selftest",action="store_true");a=ap.parse_args();selftest()
    if a.selftest:return
    disk();A.mkdir(parents=True,exist_ok=True);os.environ["TEMP"]=os.environ["TMP"]=os.environ["SQLITE_TMPDIR"]=str(A)
    with closing(sqlite3.connect(A/"lock.sqlite",timeout=0)) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        if (O/"receipt.json").exists():
            r=load_hashed(O/"receipt.json");req(sha256_file(O/"lifecycle.sqlite")==r["db_sha256"],"OUTPUT_HASH");log("ALREADY_COMPLETE");return
        p=A/"lifecycle.sqlite"
        with closing(sqlite3.connect(p.as_uri(),uri=True)) as c:
            c.execute("PRAGMA journal_mode=DELETE");c.execute("PRAGMA synchronous=FULL");c.execute("PRAGMA temp_store=FILE");schema(c)
            br,ir,lr=verify(c);attach(c,"cat",B/"catalog.sqlite");attach(c,"integ",I/"integration.sqlite")
            for y,tf in SCOPES:scope(c,y,tf)
            final_checks(c)
            report={"status":"PASS_EXACT_RANGE_WYCKOFF_LIFECYCLE_CANDIDATES_ONLY","catalog_report_hash":br["report_hash"],"integration_report_hash":ir["report_hash"],"stage15b_report_hash":lr["report_hash"],"root_count":361422,"scopes":list(c.execute("SELECT * FROM checkpoint ORDER BY 1,2")),"candidate_counts":list(c.execute("SELECT year,candidate_status,count(*) FROM lifecycle_candidate GROUP BY 1,2 ORDER BY 1,2")),"root_invalidation_candidates":c.execute("SELECT count(*) FROM lifecycle_candidate WHERE root_invalidator_av IS NOT NULL").fetchone()[0],"completion_candidates":c.execute("SELECT count(*) FROM lifecycle_candidate WHERE candidate_completion_av IS NOT NULL").fetchone()[0],"strict_postroot_completion_candidates":c.execute("SELECT count(*) FROM lifecycle_candidate WHERE postroot_completion_av IS NOT NULL").fetchone()[0],"scope_limitation":"exact-range catalog only; no authoritative invalidations beyond catalog lifetime; active Dow and full MTF not certified; pre-root and strictly post-root chains retained separately; cutoff screen conservative","full_invalidation_coverage":False,"official_supplemental_release_authorized":False,"annual_execution_authorized":False,"group8_modified":False,"group9_closed":False}
        report["report_hash"]=stable(report);atomic_json(A/"report.json",report);O.mkdir(parents=True,exist_ok=True)
        h=sha256_file(p);dest=O/"lifecycle.sqlite"
        if not dest.exists():
            tmp=O/"lifecycle.sqlite.copying";shutil.copy2(p,tmp);req(sha256_file(tmp)==h,"COPY_HASH");os.replace(tmp,dest)
        req(sha256_file(dest)==h,"VAULT_HASH");atomic_json(O/"report.json",report)
        r={"status":"PASS","db_sha256":h,"report_hash_ref":report["report_hash"],"annual_execution_authorized":False};r["report_hash"]=stable(r);atomic_json(O/"receipt.json",r)
        log("STAGE15C_COMPLETE",json.dumps(report,sort_keys=True))
if __name__=="__main__":main()
