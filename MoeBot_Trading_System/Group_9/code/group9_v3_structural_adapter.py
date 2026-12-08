#!/usr/bin/env python3
"""Compact Group9 structural adapter, candidate relations only; never publishes states."""
import argparse,bisect,collections,json,os,shutil,sqlite3,sys
from pathlib import Path
from contextlib import closing
from group9_real_root_inventory import load_hashed,stable,sha256_file,atomic_json
V=Path("D:/MoeBotVault/Group_9");W=Path("C:/MoeBotWork")
A=Path("D:/MoeBotData/group9_scratch/structural_adapter_20261208");O=V/"structural_adapter_20261208"
I=V/"evidence_integration_20261207";S=V/"canonical_support_v3_20261202"
L=V/"supplemental_lifecycle_mtf_20261207";Y=V/"wyckoff_lifecycle_20261208"
TF={"M1":60,"M5":300,"M15":900,"M30":1800,"H1":3600,"H4":14400,"D1":86400}
F="G9_STRUCTURAL_PULLBACK_CONTINUATION"
ROLES={"dow_advancing_structure":"structure_context","dow_declining_structure":"structure_context","dow_protected_pullback":"structure_context","pa_continuation_after_pullback":"confirmation","ict_return_to_imbalance":"optional_retracement","ict_block_delivery_context":"optional_poi"}
def req(v,m):
    if not v:raise RuntimeError(m)
def log(*a):print(*a,flush=True)
def ro(p):return p.resolve().as_uri()+"?mode=ro&immutable=1"
def attach(c,a,p):c.execute("ATTACH DATABASE ? AS "+a,(ro(p),))
def disk():
    req(shutil.disk_usage("C:/").free>=120*1024**3,"C_FLOOR")
    req(shutil.disk_usage("D:/").free>=30*1024**3,"D_FLOOR")
def schema(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT);
    CREATE TABLE IF NOT EXISTS checkpoint(year INTEGER,tf TEXT,root_count INTEGER,interval_count INTEGER,optional_count INTEGER,PRIMARY KEY(year,tf));
    CREATE TABLE IF NOT EXISTS support_axis(year INTEGER,role TEXT,symbol TEXT,tf TEXT,direction TEXT,ordinal INTEGER,subject_id TEXT,event_time INTEGER,availability INTEGER,subject_hash TEXT,definition_id TEXT,PRIMARY KEY(year,role,symbol,tf,direction,ordinal));
    CREATE TABLE IF NOT EXISTS axis_checkpoint(year INTEGER PRIMARY KEY,rows INTEGER);
    CREATE TABLE IF NOT EXISTS structural_interval(year INTEGER,root_key TEXT,role TEXT,symbol TEXT,support_tf TEXT,support_direction TEXT,first_ordinal INTEGER,last_ordinal INTEGER,root_event INTEGER,root_av INTEGER,window_seconds INTEGER,PRIMARY KEY(root_key,role,support_tf,support_direction));
    CREATE TABLE IF NOT EXISTS optional_identity(root_key TEXT,role TEXT,support_id TEXT,source_hash TEXT,availability INTEGER,link_type TEXT,PRIMARY KEY(root_key,role,support_id,link_type));
    CREATE TABLE IF NOT EXISTS structural_coverage(year INTEGER,root_key TEXT PRIMARY KEY,structure_count INTEGER,confirmation_count INTEGER,optional_mtf_count INTEGER,optional_same_tf_count INTEGER);
    """)
def verify(c):
    ir=load_hashed(I/"report.json");it=load_hashed(I/"receipt.json")
    sr=load_hashed(S/"report.json");st=load_hashed(S/"transfer_receipt.json")
    lr=load_hashed(L/"report.json");lt=load_hashed(L/"receipt.json")
    yr=load_hashed(Y/"report.json");yt=load_hashed(Y/"receipt.json")
    req(ir["status"]=="PASS_EXACT_LINK_INTEGRATION_AND_STAGE5_LIFECYCLE_INTAKE_ONLY" and it["report_hash_ref"]==ir["report_hash"] and ir["support_report_hash"]==sr["report_hash"],"INTEGRATION_LINEAGE")
    req(st["status"]=="PASS" and st["intake_report_hash"]==sr["report_hash"],"SUPPORT_LINEAGE")
    req(lr["integration_report_hash"]==ir["report_hash"] and lt["report_hash_ref"]==lr["report_hash"],"STAGE15B_LINEAGE")
    req(yr["status"]=="PASS_EXACT_RANGE_WYCKOFF_LIFECYCLE_CANDIDATES_ONLY" and yr["integration_report_hash"]==ir["report_hash"] and yr["stage15b_report_hash"]==lr["report_hash"] and yt["report_hash_ref"]==yr["report_hash"] and yt["status"]=="PASS","STAGE15C_LINEAGE")
    sf=next(f for f in st["files"] if f["name"]=="support.sqlite")
    files=[(I/"integration.sqlite",it["db_sha256"]),(S/"support.sqlite",sf["sha256"]),(L/"supplemental.sqlite",lt["db_sha256"]),(Y/"lifecycle.sqlite",yt["db_sha256"])]
    def ident(p):return [str(p.resolve()),p.stat().st_size,p.stat().st_mtime_ns]
    pin=stable([ir["report_hash"],sr["report_hash"],lr["report_hash"],yr["report_hash"],sha256_file(Path(__file__)),[(ident(p),h) for p,h in files]])
    old=c.execute("SELECT value FROM meta WHERE key='pin'").fetchone()
    if old:req(old[0]==pin,"PIN_DRIFT")
    else:
        for p,h in files:
            before=ident(p);log("VERIFY_START",p)
            req(sha256_file(p)==h and before==ident(p),"INPUT_HASH:"+p.name);log("VERIFY_PASS",p.name)
        c.execute("INSERT INTO meta VALUES('pin',?)",(pin,));c.commit()
    return ir,lr,yr
def bounds(times,ev,tf,st):
    w=2*max(TF[tf],TF[st]);return bisect.bisect_left(times,ev-w),bisect.bisect_right(times,ev+w),w
def selftest():
    req(bounds([2799,2800,10000,17200,17201],10000,"H1","M5")== (1,4,7200),"BOUNDARY")
    req(bounds([0,1,2],10000,"M1","M5")==(3,3,600),"EMPTY")
    log("SELFTEST_PASS")
def make_axis(c,y):
    if c.execute("SELECT 1 FROM axis_checkpoint WHERE year=?",(y,)).fetchone():return
    groups=collections.defaultdict(list)
    for sid,df,sym,tf,d,ev,av,h in c.execute("SELECT subject_id,definition_id,symbol,timeframe,direction,event_time,availability_time,row_hash FROM sup.subject WHERE dataset_year=? AND definition_id IN(?,?,?,?,?,?)",(y,*ROLES)):
        req(tf in TF and av>=ev,"SUPPORT_CAUSALITY");groups[(ROLES[df],sym,tf,d)].append((ev,sid,av,h,df))
    n=0
    for (role,sym,tf,d),rows in groups.items():
        rows.sort()
        c.executemany("INSERT INTO support_axis VALUES(?,?,?,?,?,?,?,?,?,?,?)",((y,role,sym,tf,d,i,sid,ev,av,h,df) for i,(ev,sid,av,h,df) in enumerate(rows)))
        n+=len(rows)
    c.execute("INSERT INTO axis_checkpoint VALUES(?,?)",(y,n));c.commit();log("AXIS_PASS",y,n);disk()
def load_axes(c,y):
    axes=collections.defaultdict(list)
    for role,sym,tf,d,i,t in c.execute("SELECT role,symbol,tf,direction,ordinal,event_time FROM support_axis WHERE year=? ORDER BY role,symbol,tf,direction,ordinal",(y,)):
        a=axes[(role,sym,tf,d)];req(i==len(a) and (not a or t>=a[-1]),"AXIS_ORDER");a.append(t)
    return axes
def optional(c,y,tf,limit=None):
    # Root-driven exact typed reference joins. No time/price-only same-TF links.
    f="r.year=? AND r.tf=? AND r.family=?"
    args=(y,tf,F)
    if limit is not None:f+=" AND r.root_key IN (SELECT root_key FROM integ.root WHERE year=? AND tf=? AND family=? LIMIT ?)";args+=(y,tf,F,limit)
    role="CASE s.definition_id WHEN 'ict_return_to_imbalance' THEN 'optional_retracement' ELSE 'optional_poi' END"
    common="s.dataset_year=r.year AND s.symbol=r.symbol AND s.timeframe=r.tf AND s.definition_id IN('ict_return_to_imbalance','ict_block_delivery_context')"
    for method,join in [
        ("DIRECT_REF","CROSS JOIN sup.support_ref e ON e.source_group='group8' AND e.source_type='narrative_hypothesis' AND e.source_id=r.source_id CROSS JOIN sup.subject s ON s.subject_id=e.subject_id"),
        ("DIRECT_REF","CROSS JOIN sup.support_ref p ON p.subject_id=r.source_id AND p.source_group='group8' CROSS JOIN sup.subject s ON s.subject_id=p.source_id AND s.subject_type=p.source_type"),
        ("SHARED_UPSTREAM","CROSS JOIN sup.support_ref p ON p.subject_id=r.source_id CROSS JOIN sup.support_ref e ON e.source_group=p.source_group AND e.source_type=p.source_type AND e.source_id=p.source_id CROSS JOIN sup.subject s ON s.subject_id=e.subject_id")]:
        c.execute(f"INSERT OR IGNORE INTO optional_identity SELECT r.root_key,{role},s.subject_id,s.row_hash,s.availability_time,? FROM integ.root r {join} WHERE {f} AND {common}",(method,*args))
def scope(c,y,tf,axes):
    if c.execute("SELECT 1 FROM checkpoint WHERE year=? AND tf=?",(y,tf)).fetchone():return
    optional(c,y,tf)
    n=ni=no=0
    for rk,sym,d,ev,av in c.execute("SELECT root_key,symbol,direction,event_time,availability FROM integ.root WHERE year=? AND tf=? AND family=?",(y,tf,F)):
        counts=collections.Counter()
        for (role,ss,st,sd),times in axes.items():
            if ss!=sym or st==tf or (role in ("structure_context","confirmation") and sd!=d):continue
            lo,hi,w=bounds(times,ev,tf,st)
            if lo==hi:continue
            c.execute("INSERT INTO structural_interval VALUES(?,?,?,?,?,?,?,?,?,?,?)",(y,rk,role,sym,st,sd,lo,hi-1,ev,av,w))
            counts[role]+=hi-lo;ni+=1
        k=c.execute("SELECT count(DISTINCT support_id) FROM optional_identity WHERE root_key=?",(rk,)).fetchone()[0];no+=k
        c.execute("INSERT INTO structural_coverage VALUES(?,?,?,?,?,?)",(y,rk,counts["structure_context"],counts["confirmation"],counts["optional_retracement"]+counts["optional_poi"],k))
        n+=1
        if n%10000==0:log("ROOT_PROGRESS",y,tf,n)
    expected=c.execute("SELECT count(*) FROM integ.root WHERE year=? AND tf=? AND family=?",(y,tf,F)).fetchone()[0]
    req(n==expected,"SCOPE_COVERAGE")
    c.execute("INSERT INTO checkpoint VALUES(?,?,?,?,?)",(y,tf,n,ni,no));c.commit();log("CHECKPOINT_PASS",y,tf,n,ni,no);disk()
def pilot(c):
    selftest()
    optional(c,2023,"H1",20)
    n=c.execute("SELECT count(*) FROM optional_identity").fetchone()[0]
    root=c.execute("SELECT root_key,symbol,direction,event_time,availability FROM integ.root WHERE year=2023 AND tf='H1' AND family=? LIMIT 1",(F,)).fetchone()
    rk,sym,d,ev,av=root;rows=c.execute("SELECT event_time FROM sup.subject WHERE dataset_year=2023 AND definition_id='dow_protected_pullback' AND symbol=? AND timeframe='H4' AND direction=? ORDER BY event_time",(sym,d)).fetchall()
    ts=[r[0] for r in rows];lo,hi,w=bounds(ts,ev,"H1","H4")
    exact=c.execute("SELECT count(*) FROM sup.subject WHERE dataset_year=2023 AND definition_id='dow_protected_pullback' AND symbol=? AND timeframe='H4' AND direction=? AND event_time BETWEEN ? AND ?",(sym,d,ev-w,ev+w)).fetchone()[0]
    req(hi-lo==exact,"REAL_INTERVAL_PARITY");log("REAL_PILOT_PASS",20,n,exact)
def main():
    ap=argparse.ArgumentParser();ap.add_argument("--pilot",action="store_true");a=ap.parse_args();selftest()
    if a.pilot:
        with closing(sqlite3.connect(":memory:",uri=True)) as c:
            schema(c);attach(c,"integ",I/"integration.sqlite");attach(c,"sup",S/"support.sqlite");pilot(c)
        return
    disk();A.mkdir(parents=True,exist_ok=True);os.environ["TEMP"]=os.environ["TMP"]=os.environ["SQLITE_TMPDIR"]=str(A)
    with closing(sqlite3.connect(A/"lock.sqlite",timeout=0)) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        if (O/"receipt.json").exists():
            r=load_hashed(O/"receipt.json");req(sha256_file(O/"adapter.sqlite")==r["db_sha256"],"OUTPUT_HASH");log("ALREADY_COMPLETE");return
        p=A/"adapter.sqlite"
        with closing(sqlite3.connect(p.as_uri(),uri=True)) as c:
            c.execute("PRAGMA journal_mode=DELETE");c.execute("PRAGMA synchronous=FULL");c.execute("PRAGMA temp_store=FILE");schema(c)
            ir,lr,yr=verify(c);attach(c,"integ",I/"integration.sqlite");attach(c,"sup",S/"support.sqlite")
            for y in (2023,2024):
                make_axis(c,y);axes=load_axes(c,y)
                for tf in TF:scope(c,y,tf,axes)
                del axes
            req(c.execute("SELECT count(*) FROM structural_coverage").fetchone()[0]==231814,"ROOT_COUNT")
            req(c.execute("SELECT count(*) FROM checkpoint").fetchone()[0]==14,"SCOPE_COUNT")
            req(c.execute("PRAGMA main.quick_check").fetchone()[0]=="ok","SQLITE_INTEGRITY")
            report={"status":"PASS_SELECTED_STRUCTURAL_ADAPTER_CANDIDATES_ONLY","integration_report_hash":ir["report_hash"],"stage15b_report_hash":lr["report_hash"],"stage15c_report_hash":yr["report_hash"],"root_count":231814,"scope_counts":list(c.execute("SELECT * FROM checkpoint ORDER BY 1,2")),"coverage":list(c.execute("SELECT year,count(*),sum(structure_count>0),sum(confirmation_count>0),sum(structure_count>0 AND confirmation_count>0),sum(optional_mtf_count>0),sum(optional_same_tf_count>0) FROM structural_coverage GROUP BY 1")),"full_mtf_coverage":False,"official_supplemental_release_authorized":False,"annual_execution_authorized":False,"group8_modified":False,"group9_closed":False,"note":"Selected exact same-TF optional and cross-TF interval candidates; no official Group8 relations or Group9 state transitions emitted; ICT premium discount coverage remains separate."}
        report["report_hash"]=stable(report);atomic_json(A/"report.json",report);O.mkdir(parents=True,exist_ok=True)
        h=sha256_file(p);dest=O/"adapter.sqlite"
        if not dest.exists():
            tmp=O/"adapter.sqlite.copying";shutil.copy2(p,tmp);req(sha256_file(tmp)==h,"COPY_HASH");os.replace(tmp,dest)
        req(sha256_file(dest)==h,"VAULT_HASH");atomic_json(O/"report.json",report)
        r={"status":"PASS","db_sha256":h,"report_hash_ref":report["report_hash"],"annual_execution_authorized":False};r["report_hash"]=stable(r);atomic_json(O/"receipt.json",r);log("STAGE16A_COMPLETE",json.dumps(report,sort_keys=True))
if __name__=="__main__":main()
