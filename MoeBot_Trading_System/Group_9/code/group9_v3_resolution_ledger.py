"""Group9 full root evidence-resolution ledger (non-release).
Separates exact published identity links, derived MTF candidates, and invalidation
coverage. Does not emit production setup states or change frozen semantics.
"""
import argparse,collections,json,os,shutil,sqlite3,time
from pathlib import Path
from contextlib import closing
from group9_real_root_inventory import stable,load_hashed,sha256_file,atomic_json
from group9_causal_core import setup_id
V=Path("D:/MoeBotVault/Group_9")
A=Path("D:/MoeBotData/group9_scratch/resolution_ledger_20261214")
O=V/"resolution_ledger_20261214"
I=V/"evidence_integration_20261207";L=V/"supplemental_lifecycle_mtf_20261207";Y=V/"wyckoff_lifecycle_20261208";S=V/"structural_adapter_20261208";P=V/"premium_discount_index_20261208";F=V/"frozen_schema_pilot_20261209"
FST="G9_STRUCTURAL_PULLBACK_CONTINUATION";FWY="G9_WYCKOFF_RANGE_RESOLUTION";FICT="G9_ICT_LIQUIDITY_DELIVERY"
EXPECTED={FST:231814,FWY:361422,FICT:27893}
TF={"M1":60,"M5":300,"M15":900,"M30":1800,"H1":3600,"H4":14400,"D1":86400}
INF=2**62
def req(v,m):
    if not v:raise RuntimeError(m)
def log(*x):print(*x,flush=True)
def disk():
    req(shutil.disk_usage("C:/").free>=120*1024**3,"C_FLOOR")
    req(shutil.disk_usage("D:/").free>=30*1024**3,"D_FLOOR")
def attach(c,a,p):c.execute("ATTACH DATABASE ? AS "+a,(p.resolve().as_uri()+"?mode=ro&immutable=1",))
def parents(c,verify):
    out={}
    for a,p,n in (("integ",I,"integration.sqlite"),("life",L,"supplemental.sqlite"),("wy",Y,"lifecycle.sqlite"),("st",S,"adapter.sqlite"),("pd",P,"index.sqlite"),("pilot",F,"pilot.sqlite")):
        r=load_hashed(p/"report.json");t=load_hashed(p/"receipt.json");db=p/n
        req(t["status"]=="PASS" and t["report_hash_ref"]==r["report_hash"],"LINEAGE:"+a)
        out[a]=(r,t["db_sha256"],db,db.stat().st_size,db.stat().st_mtime_ns)
        attach(c,a,db)
    h=out["integ"][0]["report_hash"]
    req(all(out[a][0]["integration_report_hash"]==h for a in ("life","wy","st","pd","pilot")),"PARENT_CHAIN")
    req(out["st"][0]["stage15c_report_hash"]==out["wy"][0]["report_hash"] and out["st"][0]["stage15b_report_hash"]==out["life"][0]["report_hash"] and out["pilot"][0]["premium_index_report_hash"]==out["pd"][0]["report_hash"],"PARENT_SUCCESSOR")
    pin=stable([sha256_file(Path(__file__)),[(a,x[0]["report_hash"],x[1],x[3],x[4]) for a,x in out.items()]])
    old=c.execute("SELECT value FROM meta WHERE key='pin'").fetchone()
    if old:req(old[0]==pin,"PIN_DRIFT")
    else:
        if verify:
            for a,(r,h,p,size,mt) in out.items():
                log("VERIFY_START",a,size);req(sha256_file(p)==h and p.stat().st_size==size and p.stat().st_mtime_ns==mt,"HASH:"+a);log("VERIFY_PASS",a)
        c.execute("INSERT INTO meta VALUES('pin',?)",(pin,));c.commit()
    return {a:x[0]["report_hash"] for a,x in out.items()}
def schema(c):
    c.executescript("""
      CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT);
      CREATE TABLE IF NOT EXISTS checkpoint(year INTEGER,tf TEXT,family TEXT,n INTEGER,PRIMARY KEY(year,tf,family));
      CREATE TABLE IF NOT EXISTS resolution(root_key TEXT PRIMARY KEY,setup_id TEXT UNIQUE,year INTEGER,tf TEXT,family TEXT,root_av INTEGER,root_hash TEXT,
         exact_pair_av INTEGER,exact_pair_json TEXT,derived_pair_av INTEGER,derived_pair_json TEXT,root_invalidator_av INTEGER,root_invalidator_id TEXT,
         earliest_linked_invalidator_av INTEGER,earliest_linked_invalidator_id TEXT,official_lifecycle_av INTEGER,official_lifecycle_state TEXT,
         selected_path_later_invalidator_av INTEGER,selected_path_later_invalidator_id TEXT,role1_count INTEGER,role2_count INTEGER,optional_premium_count INTEGER,
         wyckoff_context_expired INTEGER,wyckoff_strict_postroot_av INTEGER,classification TEXT,unresolved_reason TEXT);
      CREATE INDEX IF NOT EXISTS ix_resolution_scope ON resolution(year,family,tf);
    """)
# support record: (availability, source ID, source hash, definition, method, invalidation time, invalidator ID).
def choose(a,b,root_av,root_inv=None):
    """Earliest simultaneous active pair, with invalidation winning at equal time.
    Diagnostic only: this is not an assertion that every other linked path is valid.
    """
    a=sorted(a);b=sorted(b);i=j=0
    while i<len(a) and j<len(b):
        t=max(root_av,a[i][0],b[j][0])
        if root_inv is not None and root_inv<=t:return None
        if a[i][5] is not None and a[i][5]<=t:i+=1;continue
        if b[j][5] is not None and b[j][5]<=t:j+=1;continue
        return (t,a[i],b[j])
    return None
def selftest():
    def e(t,id,inv=None):return (t,id,id,"def","EXACT",inv,None)
    req(choose([e(2,"a",5),e(4,"b")],[e(5,"c")],1)[0]==5,"TIE")
    req(choose([e(2,"a",5)],[e(5,"c")],1) is None,"INVALID_AT_COMPLETION")
    req(choose([e(2,"a")],[e(5,"b")],1,5) is None,"ROOT_TIE")
    req(choose([e(2,"a")],[e(3,"b")],10)[0]==10,"PRE_ROOT")
    req(choose([], [e(3,"b")],1) is None,"MISSING")
    log("SELFTEST_PASS")
def load_year(c,y,kind):
    opposite={sid:(av,src) for sid,av,src in c.execute("SELECT subject_id,availability,source_id FROM life.opposite_event WHERE year=? AND availability IS NOT NULL",(y,))}
    official={}
    for sid,av,state in c.execute("SELECT subject_id,availability,json_extract(payload_json,'$.lifecycle_state') FROM integ.official_lifecycle WHERE year=? AND record_type='hypothesis_lifecycle_event' AND json_extract(payload_json,'$.lifecycle_ordinal')>0",(y,)):
        if sid not in official or av<official[sid][0]:official[sid]=(av,state)
    alias,table,roles=("st","support_axis",("structure_context","confirmation")) if kind==FST else ("life","mtf_support",("structure_confirmation","poi_or_retracement"))
    axes=collections.defaultdict(list)
    for role,sym,tf,d,i,sid,ev,av,h,df in c.execute(f"SELECT role,symbol,tf,direction,ordinal,subject_id,event_time,availability,subject_hash,definition_id FROM {alias}.{table} WHERE year=? AND role IN (?,?) ORDER BY role,symbol,tf,direction,ordinal",(y,*roles)):
        axis=axes[(role,sym,tf,d)]
        req(i==len(axis) and av>=ev and (not axis or ev>=axis[-1][0]),"AXIS_ORDER")
        iv,ii=opposite.get(sid,(None,None)) if df=="dow_protected_pullback" else (None,None)
        axis.append((ev,(av,sid,h,df,"DERIVED_MTF_NOT_RELEASED",iv,ii)))
    log("AXES_READY",y,kind,sum(map(len,axes.values())),len(official))
    return opposite,official,axes,roles
def pair_json(p):return None if p is None else json.dumps([list(p[1]),list(p[2])],separators=(",",":"))
def selected_later(p,root_inv):
    if p is None:return (None,None)
    xs=[(e[5],e[6]) for e in p[1:] if e[5] is not None and e[5]>p[0]]
    if root_inv[0] is not None and root_inv[0]>p[0]:xs.append(root_inv)
    return min(xs,default=(None,None),key=lambda x:(x[0],str(x[1])))
def resolve(c,r,opposite,official,axes,roles):
    rk,y,f,df,rid,sym,tf,d,ev,av,h=r
    sid=setup_id(family=f,symbol=sym,timeframe=tf,direction=d,root_subject_type="narrative_hypothesis" if f==FST else "school_interpretation",root_subject_id=rid,definition_version="G9-SSI-1.0.0")
    base=(rk,sid,y,tf,f,av,h)
    if f==FWY:
        w=c.execute("SELECT root_hash,root_av,context_expired_at_root,candidate_completion_av,postroot_completion_av,root_invalidator_av,root_invalidator_id,sign_id,sign_av,sign_fail_av,retest_av,sign_fail_bar,context_id,eligible_chain_count FROM wy.lifecycle_candidate WHERE root_key=?",(rk,)).fetchone()
        req(w is not None and w[0]==h and w[1]==av,"WY_LINEAGE")
        _,_,expired,ready,strict,inv,ii,sign,sav,fail,ret,fb,ctx,n=w
        later=min([(t,s) for t,s in ((inv,ii),(fail,str(fb))) if ready is not None and t is not None and t>ready],default=(None,None))
        label="WY_EXPIRED_CONTEXT_REVIEW" if expired else "WY_CHAIN_CANDIDATE" if ready is not None else "WY_NO_COMPLETE_CHAIN"
        return base+(None,None,ready,json.dumps({"context":ctx,"sign_breakout_candidate":sign,"sign_av":sav,"retest_av":ret},separators=(",",":")) if ready is not None else None,inv,ii,fail,str(fb) if fb is not None else None,None,None,*later,1,n,0,expired,strict,label,"NO_OFFICIAL_SIGN_LAST_POINT_AND_INVALIDATION_RELEASE")
    first,second=roles
    exact={first:[],second:[]}
    for role,s,h_,definition,t in c.execute("SELECT role,support_id,source_hash,definition_id,availability FROM integ.evidence_link WHERE root_key=?",(rk,)):
        if role not in exact:continue
        iv,ii=opposite.get(s,(None,None)) if definition=="dow_protected_pullback" else (None,None)
        exact[role].append((t,s,h_,definition,"EXACT_IDENTITY",iv,ii))
    all_={k:list(v) for k,v in exact.items()}
    alias,tab=("st","structural_interval") if f==FST else ("life","mtf_interval")
    for role,ss,st,sd,lo,hi,rev,rav,w in c.execute(f"SELECT role,symbol,support_tf,support_direction,first_ordinal,last_ordinal,root_event,root_av,window_seconds FROM {alias}.{tab} WHERE root_key=?",(rk,)):
        if role not in all_:continue
        req(ss==sym and st!=tf and rev==ev and rav==av and w==2*max(TF[tf],TF[st]),"MTF_WINDOW")
        rows=axes[(role,ss,st,sd)]
        req(0<=lo<=hi<len(rows) and abs(rows[lo][0]-ev)<=w and abs(rows[hi][0]-ev)<=w,"MTF_INTERVAL")
        req((lo==0 or rows[lo-1][0]<ev-w) and (hi==len(rows)-1 or rows[hi+1][0]>ev+w),"MTF_COMPLETE_INTERVAL")
        req(sd==d or (role=="poi_or_retracement" and sd=="neutral"),"MTF_DIRECTION")
        all_[role].extend(x[1] for x in rows[lo:hi+1])
    root_inv=opposite.get(rid,(None,None))
    oa,ost=official.get(rid,(None,None))
    # Preserve official lifecycle facts separately; descriptive completion is not a READY state.
    if ost=="invalidated" and (root_inv[0] is None or oa<root_inv[0]):root_inv=(oa,"OFFICIAL_HYPOTHESIS_LIFECYCLE")
    ex=choose(exact[first],exact[second],av,root_inv[0])
    allp=choose(all_[first],all_[second],av,root_inv[0])
    if ex is not None:req(allp is not None and allp[0]<=ex[0],"EXACT_SUBSET")
    li=min(((x[5],x[6]) for k in roles for x in all_[k] if x[5] is not None),default=(None,None),key=lambda x:(x[0],str(x[1])))
    later=selected_later(allp,root_inv)
    premium=c.execute("SELECT coalesce(sum(represented_rows),0) FROM pd.ict_optional_window WHERE root_key=?",(rk,)).fetchone()[0] if f==FICT else 0
    label="EXACT_LINK_PAIR_CANDIDATE" if ex is not None else "MTF_REQUIRED_PAIR_CANDIDATE" if allp is not None else "NO_ACTIVE_PAIR_IN_SELECTED_EVIDENCE"
    reason="FULL_INVALIDATION_AND_MTF_RELEASE_UNVERIFIED" if f==FST else "EXPLICIT_MTF_RELEASE_UNVERIFIED"
    return base+(ex[0] if ex else None,pair_json(ex),allp[0] if allp else None,pair_json(allp),*root_inv,*li,oa,ost,*later,len(all_[first]),len(all_[second]),premium,None,None,label,reason)
def scope(c,y,tf,f,dep=None,limit=None):
    if limit is None and c.execute("SELECT 1 FROM checkpoint WHERE year=? AND tf=? AND family=?",(y,tf,f)).fetchone():return
    q="SELECT * FROM integ.root WHERE year=? AND tf=? AND family=? ORDER BY root_key";args=[y,tf,f]
    if limit:q+=" LIMIT ?";args.append(limit)
    n=0
    for r in c.execute(q,args):
        row=resolve(c,r,*(dep or ({},{},{},())))
        c.execute("INSERT INTO resolution VALUES("+",".join("?" for _ in row)+")",row);n+=1
        if n%10000==0:log("ROOT_PROGRESS",y,tf,f,n)
    if limit is None:
        req(n==c.execute("SELECT count(*) FROM integ.root WHERE year=? AND tf=? AND family=?",(y,tf,f)).fetchone()[0],"SCOPE_COUNT")
        c.execute("INSERT INTO checkpoint VALUES(?,?,?,?)",(y,tf,f,n))
    c.commit();log("SCOPE_PASS",y,tf,f,n)
def main():
    ap=argparse.ArgumentParser();ap.add_argument("--pilot",action="store_true");a=ap.parse_args();selftest();disk()
    if a.pilot:
        with closing(sqlite3.connect(":memory:",uri=True)) as c:
            schema(c);parents(c,False)
            for f in (FWY,FST,FICT):
                dep=None if f==FWY else load_year(c,2023,f)
                scope(c,2023,"H4",f,dep,20)
            req(c.execute("SELECT count(*) FROM resolution").fetchone()[0]==60,"PILOT_COUNT")
        log("REAL_PILOT_PASS");return
    A.mkdir(parents=True,exist_ok=True);os.environ["TEMP"]=os.environ["TMP"]=os.environ["SQLITE_TMPDIR"]=str(A)
    with closing(sqlite3.connect(A/"lock.sqlite",timeout=0)) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        if (O/"receipt.json").exists():
            r=load_hashed(O/"receipt.json");req(sha256_file(O/"resolution.sqlite")==r["db_sha256"],"OUTPUT_HASH");log("ALREADY_COMPLETE");return
        p=A/"resolution.sqlite";start=time.monotonic()
        with closing(sqlite3.connect(p.as_uri(),uri=True)) as c:
            c.execute("PRAGMA journal_mode=DELETE");c.execute("PRAGMA synchronous=FULL");schema(c);hs=parents(c,True)
            for y in (2023,2024):
                for f in (FWY,FST,FICT):
                    dep=None if f==FWY else load_year(c,y,f)
                    for tf in TF:scope(c,y,tf,f,dep);disk()
                    del dep
            req(dict(c.execute("SELECT family,count(*) FROM resolution GROUP BY family"))==EXPECTED,"POPULATION")
            req(c.execute("SELECT count(*) FROM resolution WHERE (exact_pair_av<root_av OR derived_pair_av<root_av) OR (derived_pair_av IS NOT NULL AND root_invalidator_av<=derived_pair_av)").fetchone()[0]==0,"CAUSALITY")
            req(c.execute("SELECT count(*) FROM resolution WHERE family!=? AND exact_pair_av IS NOT NULL AND (derived_pair_av IS NULL OR derived_pair_av>exact_pair_av)",(FWY,)).fetchone()[0]==0,"EXACT_SUBSET")
            req(c.execute("PRAGMA main.quick_check").fetchone()[0]=="ok","INTEGRITY")
            counts=list(c.execute("SELECT year,family,classification,count(*),sum(exact_pair_av IS NOT NULL),sum(derived_pair_av IS NOT NULL),sum(selected_path_later_invalidator_av IS NOT NULL) FROM resolution GROUP BY 1,2,3"))
            report={"status":"PASS_FULL_ROOT_RESOLUTION_LEDGER_NON_RELEASE","parent_hashes":hs,"root_count":sum(EXPECTED.values()),"counts":counts,"count_columns":["year","family","classification","roots","exact_identity_pair","selected_candidate_pair","candidate_later_invalidator"],"optional_premium_count":c.execute("SELECT sum(optional_premium_count) FROM resolution").fetchone()[0],"elapsed_seconds":round(time.monotonic()-start,3),"limitations":"Earliest selected active candidate pair, not final Group9 states. Mandatory linked invalidation policy and Wyckoff source identities require official evidence release. Selected MTF candidates cannot be used as explicit Group8 relations before authorization. No outcome data used.","annual_execution_authorized":False,"group9_closed":False,"group8_modified":False,"next_gate":"SUPPLEMENTAL_EVIDENCE_AND_COMPACT_HANDOFF_APPROVAL_REQUIRED"}
        report["report_hash"]=stable(report);O.mkdir(parents=True,exist_ok=True);h=sha256_file(p);dst=O/"resolution.sqlite"
        if not dst.exists():
            tmp=O/"resolution.sqlite.copying";shutil.copy2(p,tmp);req(sha256_file(tmp)==h,"COPY_HASH");os.replace(tmp,dst)
        req(sha256_file(dst)==h,"VAULT_HASH");atomic_json(O/"report.json",report)
        rec={"status":"PASS","report_hash_ref":report["report_hash"],"db_sha256":h,"annual_execution_authorized":False};rec["report_hash"]=stable(rec);atomic_json(O/"receipt.json",rec)
        log("RESOLUTION_LEDGER_COMPLETE",json.dumps(report,sort_keys=True))
if __name__=="__main__":main()