"""Full frozen-year locked-boundary invalidation audit; read-only upstream.
Explicitly distinguishes strict close-through from rearmed crossing, including after
range catalog cutoff. No invented Group8 interpretation/invalidation IDs.
"""
import argparse,bisect,collections,json,math,os,random,shutil,sqlite3,time
from contextlib import closing
from pathlib import Path
from group9_real_root_inventory import stable,load_hashed,sha256_file,atomic_json
V=Path("D:/MoeBotVault/Group_9");A=Path("D:/MoeBotData/group9_scratch/wyckoff_full_boundary_audit_20261215");O=V/"wyckoff_full_boundary_audit_20261215"
Y=V/"wyckoff_lifecycle_20261208";C=V/"supplemental_boundary_catalog_20261205";L=V/"resolution_ledger_20261214";H=V/"compact_handoff_certificate_20261214"
SRC23=Path("D:/MoeBotData/migration/full2023staging/MoeBot_Group8_FULL_2023_STAGING_v1.sqlite")
SRC24_REPORT=Path("D:/MoeBotData/group9_scratch/supplemental_2024_sources_20261202/report.json")
EXPECTED={2023:217430,2024:143992}
def req(v,m):
    if not v:raise RuntimeError(m)
def log(*a):print(*a,flush=True)
def disk():
    req(shutil.disk_usage("C:/").free>=120*1024**3 and shutil.disk_usage("D:/").free>=30*1024**3,"DISK_FLOOR")
def ro(p):return sqlite3.connect(p.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)
def verify(folder,name=None,key="db_sha256"):
    r=load_hashed(folder/"report.json");t=load_hashed(folder/"receipt.json")
    req(t["report_hash_ref"]==r["report_hash"],"RECEIPT:"+folder.name)
    if name:log("VERIFY",name,folder.name);req(sha256_file(folder/name)==t[key],"HASH:"+folder.name)
    return r
class Axis:
    def __init__(self,bars):
        self.bars=bars;self.t=[b[2] for b in bars];self.x=[b[3] for b in bars];self.n=len(bars)
        req(all(a<b for a,b in zip(self.t,self.t[1:])) and all(b[1]==b[2] and math.isfinite(b[3]) for b in bars),"BAR_AXIS")
        size=1
        while size<self.n:size*=2
        self.size=size;self.mn=[math.inf]*(2*size);self.mx=[-math.inf]*(2*size)
        self.mn[size:size+self.n]=self.x;self.mx[size:size+self.n]=self.x
        for i in range(size-1,0,-1):self.mn[i]=min(self.mn[2*i],self.mn[2*i+1]);self.mx[i]=max(self.mx[2*i],self.mx[2*i+1])
    def first(self,start,end,level,mode):
        def find(i,l,r):
            if r<=start or l>=end:return None
            if mode=="lt" and self.mn[i]>=level:return None
            if mode=="gt" and self.mx[i]<=level:return None
            if mode=="ge" and self.mx[i]<level:return None
            if mode=="le" and self.mn[i]>level:return None
            if r-l==1:return l
            m=(l+r)//2;v=find(2*i,l,m)
            return v if v is not None else find(2*i+1,m,r)
        if start>=end:return None
        return find(1,0,self.size)
    def hits(self,at,censor,level,d):
        lo=bisect.bisect_right(self.t,at);hi=bisect.bisect_right(self.t,censor)
        mode="lt" if d=="bullish" else "gt";back="ge" if d=="bullish" else "le"
        strict=self.first(lo,hi,level,mode)
        beyond=lambda x:x<level if d=="bullish" else x>level
        prior=lo>0 and beyond(self.x[lo-1])
        if strict is None:return None,None,prior
        start=lo
        if lo==0 or prior:
            reset=self.first(lo,hi,level,back)
            if reset is None:return strict,None,prior
            start=reset+1
        return strict,self.first(start,hi,level,mode),prior
    def ref(self,i):
        return (None,None,None,None) if i is None else (self.bars[i][0],self.t[i],self.x[i],self.bars[i][4])
def brute(bars,at,censor,level,d):
    beyond=lambda x:x<level if d=="bullish" else x>level
    prior=None;strict=cross=None
    for i,b in enumerate(bars):
        if b[2]>censor:break
        x=beyond(b[3])
        if b[2]>at and x:
            if strict is None:strict=i
            if prior is False and cross is None:cross=i
        prior=x
    return strict,cross
def selftest():
    rng=random.Random(814)
    for _ in range(300):
        b=[(i,i,i,rng.randrange(10),"test") for i in range(40)];a=Axis(b)
        for d in ("bullish","bearish"):
            at=rng.randrange(-1,40);end=rng.randrange(at,41);level=rng.randrange(10)
            req(a.hits(at,end,level,d)[:2]==brute(b,at,end,level,d),"TREE_PARITY")
    log("SELFTEST_PASS",600)
def schema(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT);
    CREATE TABLE IF NOT EXISTS checkpoint(year INTEGER,tf TEXT,n INTEGER,PRIMARY KEY(year,tf));
    CREATE TABLE IF NOT EXISTS boundary_audit(root_key TEXT PRIMARY KEY,year INTEGER,tf TEXT,direction TEXT,range_id TEXT,root_av INTEGER,censor INTEGER,cutoff INTEGER,locked_level REAL,
      strict_bar INTEGER,strict_av INTEGER,strict_close REAL,strict_hash TEXT,
      crossing_bar INTEGER,crossing_av INTEGER,crossing_close REAL,crossing_hash TEXT,already_beyond_at_root INTEGER,
      catalog_invalidator_av INTEGER,sign_av INTEGER,sign_level REAL,sign_failure_bar INTEGER,sign_failure_av INTEGER,sign_failure_close REAL,sign_failure_hash TEXT,
      catalog_sign_fail_av INTEGER,completion_candidate_av INTEGER,strict_precompletion INTEGER,crossing_precompletion INTEGER,sign_precompletion INTEGER);
    CREATE INDEX IF NOT EXISTS ix_scope ON boundary_audit(year,tf);
    """)
def load_axis(path,prefix,tf):
    with closing(ro(path)) as c:
        bars=list(c.execute(f"SELECT id,close_time,available_at,close,hex(content_hash) FROM {prefix}bars WHERE symbol='XAUUSD_' AND timeframe=? ORDER BY close_time,id",(tf,)))
    req(bars and all(b[4] for b in bars),"SOURCE_BARS")
    return Axis(bars)
def scope(c,y,tf,source,prefix,limit=None):
    if limit is None and c.execute("SELECT 1 FROM checkpoint WHERE year=? AND tf=?",(y,tf)).fetchone():return
    a=load_axis(source,prefix,tf)
    q="""SELECT w.root_key,w.direction,w.range_id,w.root_av,w.censor,w.range_cutoff,w.root_invalidator_av,w.sign_av,w.sign_fail_av,w.candidate_completion_av,k.lower,k.upper
      FROM wy.lifecycle_candidate w CROSS JOIN cat.context k ON w.context_id=k.context_id
      WHERE w.year=? AND w.tf=? ORDER BY w.root_key"""
    if limit:q+=" LIMIT "+str(limit)
    n=0
    for rk,d,rid,av,censor,cut,old,sign,oldfail,completion,lower,upper in c.execute(q,(y,tf)):
        req(lower<upper and av<=censor,"ROOT_BOUNDARY")
        level=lower if d=="bullish" else upper
        si,ci,prior=a.hits(av,censor,level,d);sr=a.ref(si);cr=a.ref(ci)
        if n<20:req((si,ci)==brute(a.bars,av,censor,level,d),"REAL_BRUTE_PARITY")
        # Sign failure is a strict later close on the pre-breakout side of its own boundary.
        sl=upper if d=="bullish" else lower
        fi=None if sign is None else a.hits(sign,censor,sl,d)[0]
        fr=a.ref(fi)
        if old is not None:req(old>av and old<=censor and sr[1] is not None and sr[1]<=old,"CATALOG_INVALIDATOR_NOT_FOUND")
        if oldfail is not None:req(sign is not None and fr[1] is not None and fr[1]<=oldfail,"CATALOG_SIGN_FAILURE_NOT_FOUND")
        flags=[int(t is not None and completion is not None and t<=completion) for t in (sr[1],cr[1],fr[1])]
        row=(rk,y,tf,d,rid,av,censor,cut,level,*sr,*cr,int(prior),old,sign,sl if sign is not None else None,*fr,oldfail,completion,*flags)
        c.execute("INSERT INTO boundary_audit VALUES("+",".join("?" for _ in row)+")",row);n+=1
        if n%20000==0:log("ROOT_PROGRESS",y,tf,n)
    if limit is None:
        req(n==c.execute("SELECT count(*) FROM wy.lifecycle_candidate WHERE year=? AND tf=?",(y,tf)).fetchone()[0],"SCOPE_COUNT")
        c.execute("INSERT INTO checkpoint VALUES(?,?,?)",(y,tf,n))
    c.commit();log("SCOPE_PASS",y,tf,n)
def main():
    ap=argparse.ArgumentParser();ap.add_argument("--pilot",action="store_true");a=ap.parse_args();selftest();disk();sr=load_hashed(SRC24_REPORT);p24=Path(sr["identities"]["source"]["file"])
    paths={2023:(SRC23,"source__"),2024:(p24,"")}
    A.mkdir(parents=True,exist_ok=True)
    if a.pilot:
        with closing(sqlite3.connect(":memory:",uri=True)) as c:
            schema(c)
            for alias,p in (("wy",Y/"lifecycle.sqlite"),("cat",C/"catalog.sqlite")):c.execute("ATTACH DATABASE ? AS "+alias,(p.as_uri()+"?mode=ro&immutable=1",))
            for y in (2023,2024):scope(c,y,"H4",*paths[y],30)
        log("PILOT_PASS");return
    with closing(sqlite3.connect(A/"lock.sqlite",timeout=0)) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        if (O/"receipt.json").exists():
            t=load_hashed(O/"receipt.json");req(sha256_file(O/"audit.sqlite")==t["db_sha256"],"OUTPUT_HASH");log("ALREADY_COMPLETE");return
        start=time.monotonic();p=A/"audit.sqlite"
        yr=verify(Y,"lifecycle.sqlite");cr=verify(C,"catalog.sqlite","catalog_sha256");lr=verify(L,"resolution.sqlite");hr=verify(H)
        req(yr["catalog_report_hash"]==cr["report_hash"] and lr["parent_hashes"]["wy"]==yr["report_hash"] and hr["resolution_report_hash"]==lr["report_hash"],"PARENTS")
        req(sha256_file(SRC23)=="edada1e9bf01eae8a960be44caa3ab1e119957a785eab8614ab723c3d5a9ce77","2023_SOURCE_HASH")
        req(sha256_file(p24)==sr["identities"]["source"]["sha256"],"2024_SOURCE_HASH")
        pin=stable([sha256_file(Path(__file__)),yr["report_hash"],cr["report_hash"],lr["report_hash"],hr["report_hash"],sr["report_hash"]])
        with closing(sqlite3.connect(p.as_uri(),uri=True)) as c:
            schema(c);old=c.execute("SELECT value FROM meta WHERE key='pin'").fetchone()
            if old:req(old[0]==pin,"RESUME_PIN")
            else:c.execute("INSERT INTO meta VALUES('pin',?)",(pin,));c.commit()
            for alias,db in (("wy",Y/"lifecycle.sqlite"),("cat",C/"catalog.sqlite")):c.execute("ATTACH DATABASE ? AS "+alias,(db.as_uri()+"?mode=ro&immutable=1",))
            for y in (2023,2024):
                for tf in ("H4","H1","M15"):scope(c,y,tf,*paths[y]);disk()
            req(dict(c.execute("SELECT year,count(*) FROM boundary_audit GROUP BY year"))==EXPECTED,"ROOT_TOTAL")
            req(c.execute("SELECT count(*) FROM boundary_audit WHERE strict_av<=root_av OR crossing_av<=root_av OR sign_failure_av<=sign_av OR strict_av>censor OR crossing_av>censor OR sign_failure_av>censor").fetchone()[0]==0,"CAUSALITY")
            req(c.execute("PRAGMA main.quick_check").fetchone()[0]=="ok","INTEGRITY")
            cols=["year","tf","roots","strict_hits","crossing_hits","strict_without_catalog","crossing_without_catalog","strict_after_cutoff","crossing_after_cutoff","already_beyond","candidate_completions","strict_precompletion","crossing_precompletion","sign_precompletion","sign_failure_missing_catalog"]
            counts=list(c.execute("""SELECT year,tf,count(*),sum(strict_av IS NOT NULL),sum(crossing_av IS NOT NULL),sum(strict_av IS NOT NULL AND catalog_invalidator_av IS NULL),sum(crossing_av IS NOT NULL AND catalog_invalidator_av IS NULL),sum(strict_av>=cutoff AND cutoff IS NOT NULL),sum(crossing_av>=cutoff AND cutoff IS NOT NULL),sum(already_beyond_at_root),sum(completion_candidate_av IS NOT NULL),sum(strict_precompletion),sum(crossing_precompletion),sum(sign_precompletion),sum(sign_failure_av IS NOT NULL AND catalog_sign_fail_av IS NULL) FROM boundary_audit GROUP BY 1,2"""))
        report={"status":"PASS_FULL_YEAR_EXACT_LOCKED_BOUNDARY_AUDIT_NON_RELEASE","root_count":sum(EXPECTED.values()),"columns":cols,"counts":counts,"ledger_hash":lr["report_hash"],"compact_certificate_hash":hr["report_hash"],"catalog_hash":cr["report_hash"],"lifecycle_hash":yr["report_hash"],"elapsed_seconds":round(time.monotonic()-start,3),"scope":"All Wyckoff roots, source bars through frozen per-scope censor, both strict close-through and rearmed crossing retained. Includes post-catalog-cutoff evidence; no fabricated official IDs.","remaining_blockers":["Authorize supplemental evidence and resolve exact close-through versus rearmed-crossing interpretation where outcomes differ; active Dow and exact sign/last-point identities outstanding","Explicit MTF relations and mandatory linked invalidation policy","Formal compact physical handoff and production resolver/sizing"],"annual_execution_authorized":False,"group8_modified":False,"group9_closed":False}
        report["report_hash"]=stable(report);O.mkdir(parents=True,exist_ok=True);h=sha256_file(p);dst=O/"audit.sqlite"
        if not dst.exists():
            tmp=O/"audit.sqlite.copying";shutil.copy2(p,tmp);req(sha256_file(tmp)==h,"COPY_HASH");os.replace(tmp,dst)
        req(sha256_file(dst)==h,"VAULT_HASH");atomic_json(O/"report.json",report)
        t={"status":"PASS","report_hash_ref":report["report_hash"],"db_sha256":h,"annual_execution_authorized":False};t["report_hash"]=stable(t);atomic_json(O/"receipt.json",t);log("AUDIT_COMPLETE",json.dumps(report,sort_keys=True))
if __name__=="__main__":main()