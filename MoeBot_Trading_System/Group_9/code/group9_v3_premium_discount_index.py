#!/usr/bin/env python3
"""Read-only compact range/bar locators to official Stage7 shards. No regenerated official IDs."""
import argparse,bisect,collections,datetime,hashlib,json,os,shutil,sqlite3,subprocess,tempfile
from contextlib import closing
from pathlib import Path
from group9_real_root_inventory import load_hashed,stable,sha256_file,atomic_json
W=Path("C:/MoeBotWork");V=Path("D:/MoeBotVault/Group_9");S=Path("D:/MoeBotData/group9_scratch")
A=S/"premium_discount_index_20261208";O=V/"premium_discount_index_20261208"
CAT=V/"supplemental_boundary_catalog_20261205";I=V/"evidence_integration_20261207";BM=V/"candidate_adapter_benchmark_20261208"
G3=Path("D:/MoeBotData/migration/full2023staging/MoeBot_Group8_FULL_2023_STAGING_v1.sqlite")
BASE={2023:Path("D:/MoeBotData/group8_v3_full_surface_recovery/stage5_2023.sqlite"),2024:S/"canonical_support_v3_20261202/stage5_2024_verified_cache.sqlite"}
Z=Path("C:/MoeBotActive/tools/zstd/zstd-v1.5.7-win64/zstd.exe")
TF={"M1":60,"M5":300,"M15":900,"M30":1800,"H1":3600,"H4":14400,"D1":86400}
EXPECTED={2023:138615637,2024:138340127}
def req(v,m):
    if not v:raise RuntimeError(m)
def log(*a):print(*a,flush=True)
def ro(p):return sqlite3.connect(p.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)
def disk():
    req(shutil.disk_usage("C:/").free>=120*1024**3,"C_FLOOR")
    req(shutil.disk_usage("D:/").free>=30*1024**3,"D_FLOOR")
def schema(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT);
    CREATE TABLE IF NOT EXISTS checkpoint(year INTEGER,tf TEXT,ranges INTEGER,represented_rows INTEGER,shards INTEGER,pilot_rows INTEGER,PRIMARY KEY(year,tf));
    CREATE TABLE IF NOT EXISTS official_shard(year INTEGER,ordinal INTEGER,tf TEXT,root_month TEXT,buckets INTEGER,bucket INTEGER,archive TEXT,compressed_hash TEXT,raw_hash TEXT,manifest_hash TEXT,expected_rows INTEGER,PRIMARY KEY(year,ordinal));
    CREATE TABLE IF NOT EXISTS bar_axis(year INTEGER,tf TEXT,ordinal INTEGER,bar_id INTEGER,event_time INTEGER,availability INTEGER,close REAL,active_ranges INTEGER,PRIMARY KEY(year,tf,ordinal));
    CREATE TABLE IF NOT EXISTS range_locator(year INTEGER,tf TEXT,range_id TEXT PRIMARY KEY,range_hash TEXT,range_av INTEGER,lower REAL,upper REAL,first_ordinal INTEGER,last_ordinal INTEGER,cutoff INTEGER,shard_ordinal INTEGER);
    CREATE INDEX IF NOT EXISTS ix_locator_scope ON range_locator(year,tf,first_ordinal,last_ordinal);
    CREATE INDEX IF NOT EXISTS ix_locator_shard ON range_locator(year,shard_ordinal);
    CREATE TABLE IF NOT EXISTS ict_optional_window(root_key TEXT,year INTEGER,support_tf TEXT,first_ordinal INTEGER,last_ordinal INTEGER,represented_rows INTEGER,PRIMARY KEY(root_key,support_tf));
    """)
def lineage():
    cp=load_hashed(W/"group8_checkpoint3.json");cl=load_hashed(W/"group8_v3_oos_2024/group8_closure.json")
    req(cp["officially_closed"] and cl["closure_hash"]==cp["group8_closure_hash"],"CLOSURE")
    br=load_hashed(CAT/"report.json");bt=load_hashed(CAT/"receipt.json")
    req(bt["report_hash_ref"]==br["report_hash"] and sha256_file(CAT/"catalog.sqlite")==bt["catalog_sha256"],"CATALOG")
    sr=load_hashed(S/"supplemental_2024_sources_20261202/report.json")
    req(sr["checkpoint3_hash"]==cp["report_hash"],"SOURCE_LINEAGE")
    paths={2023:(G3,G3,"source__","group4__"),2024:(Path(sr["identities"]["source"]["file"]),Path(sr["identities"]["group4"]["file"]),"","")}
    releases={}
    with closing(ro(CAT/"catalog.sqlite")) as cat:
        for y in (2023,2024):
            for p in set([BASE[y],*paths[y][:2]]):
                st=p.stat();r=cat.execute("SELECT bytes,mtime_ns,sha256 FROM input_file WHERE path=?",(str(p.resolve()),)).fetchone()
                req(r is not None and tuple(r[:2])==(st.st_size,st.st_mtime_ns),"VERIFIED_INPUT_DRIFT:"+str(p))
            am=load_hashed(W/("group8_v3_annual_2023_manifest.json" if y==2023 else "group8_v3_oos_2024/annual_2024_oos_manifest.json"))
            req(am["manifest_hash"]==cl["annual_2023_manifest_hash" if y==2023 else "annual_2024_oos_manifest_hash"],"ANNUAL_LINEAGE")
            r=load_hashed(W/("group8_v3_stage7_release.json" if y==2023 else "group8_v3_oos_2024/stage7_release.json"))
            req(r["release_hash"]==am["stage7"]["release_hash"],"STAGE7_RELEASE")
            shards=[s for s in r["shards"] if s["spec"]["family"]=="range_chain"]
            req(sum(s["table_row_counts"]["school_interpretation"] for s in shards)==EXPECTED[y],"OFFICIAL_COUNT")
            releases[y]=(r,shards)
    return cp,br,paths,releases
def archive_root(y):return W/("group8_v3_stage7_output" if y==2023 else "group8_v3_oos_2024/stage7_output")
def month(t):return datetime.datetime.fromtimestamp(t,datetime.timezone.utc).strftime("%Y-%m")
def bucket(r,n):
    req(n>0 and n&(n-1)==0,"BUCKET")
    return int(hashlib.sha256(r.encode()).hexdigest()[:16],16)%n
def cutoff_index(db,pre):
    inv=collections.defaultdict(list)
    for table,tm,status in (("zone_transitions","transition_time","to_status"),("zone_interactions","interaction_time","status_after")):
        for zid,t,s in db.execute(f"SELECT zone_id,{tm},{status} FROM {pre}{table}"):
            if any(x in str(s or "").lower() for x in ("invalid","expired","broken","deleted","inactive")):inv[zid].append(t)
    for v in inv.values():v.sort()
    return inv
def interval(times,idx,av,cut):
    lo=max(idx,bisect.bisect_left(times,av));hi=len(times) if cut is None else bisect.bisect_left(times,cut)
    return lo,max(lo,hi)
def scope(c,y,tf,paths,shards):
    if c.execute("SELECT 1 FROM checkpoint WHERE year=? AND tf=?",(y,tf)).fetchone():return
    sh=[s for s in shards if s["spec"]["timeframe"]==tf];mapping={};counts=collections.Counter()
    for s in sh:
        q=s["spec"];mapping.setdefault(q["root_month"],{})[q["bucket_index"]]=s
        c.execute("INSERT INTO official_shard VALUES(?,?,?,?,?,?,?,?,?,?,?)",(y,s["ordinal"],tf,q["root_month"],q["bucket_count"],q["bucket_index"],str(archive_root(y)/s["archive_path"]),s["compressed_sha256"],s["raw_sha256"],s["manifest_hash"],s["table_row_counts"]["school_interpretation"]))
    for m,x in mapping.items():req(len(x)==next(iter(x.values()))["spec"]["bucket_count"],"BUCKET_COVERAGE")
    bp,zp,pre,zpre=paths
    with closing(ro(bp)) as db,closing(ro(zp)) as zd,closing(ro(BASE[y])) as base:
        bars=list(db.execute(f"SELECT id,close_time,available_at,close FROM {pre}bars WHERE symbol='XAUUSD_' AND timeframe=? ORDER BY close_time,id",(tf,)))
        ids={r[0]:i for i,r in enumerate(bars)};times=[r[2] for r in bars]
        req(len(ids)==len(bars) and all(b[1]==b[2] for b in bars) and all(a<b for a,b in zip(times,times[1:])),"BAR_AXIS")
        inv=cutoff_index(zd,zpre);delta=[0]*(len(bars)+1);n=0
        q="SELECT candidate_id,candidate_hash,source_bar_id,event_time,availability_time,lower,upper,features_json FROM price_action_pattern_candidate WHERE definition_id='pa_bounded_range_context' AND symbol='XAUUSD_' AND timeframe=?"
        for rid,h,bar,ev,av,lower,upper,features in base.execute(q,(tf,)):
            f=json.loads(features);cuts=[]
            for zid in (f.get("lower_zone_id"),f.get("upper_zone_id")):
                v=inv.get(zid,[]);i=bisect.bisect_right(v,av)
                if i<len(v):cuts.append(v[i])
            cut=min(cuts,default=None);lo,hi=interval(times,ids[bar],av,cut)
            if hi==lo:continue
            m=month(ev);req(m in mapping,"OFFICIAL_MONTH_MISSING:"+m)
            bs=mapping[m];s=bs[bucket(rid,len(bs))];ord_=s["ordinal"]
            req(lower<upper,"RANGE_BOUNDS");counts[ord_]+=hi-lo;delta[lo]+=1;delta[hi]-=1
            c.execute("INSERT INTO range_locator VALUES(?,?,?,?,?,?,?,?,?,?,?)",(y,tf,rid,h,av,lower,upper,lo,hi-1,cut,ord_));n+=1
        for s in sh:req(counts[s["ordinal"]]==s["table_row_counts"]["school_interpretation"],f"OFFICIAL_SHARD_COUNT:{y}:{s['ordinal']}:{counts[s['ordinal']]}:{s['table_row_counts']['school_interpretation']}")
        active=0
        for i,(bar,ev,av,close) in enumerate(bars):
            active+=delta[i];c.execute("INSERT INTO bar_axis VALUES(?,?,?,?,?,?,?,?)",(y,tf,i,bar,ev,av,close,active))
        req(active+delta[-1]==0,"DELTA_BALANCE")
    # Complete row membership and location parity against smallest original archive in this scope.
    sample=min(sh,key=lambda s:s["compressed_size_bytes"]);p=archive_root(y)/sample["archive_path"]
    req(p.stat().st_size==sample["compressed_size_bytes"] and sha256_file(p)==sample["compressed_sha256"],"SAMPLE_ARCHIVE_HASH")
    with tempfile.TemporaryDirectory(dir=A) as tmp:
        raw=Path(tmp)/"sample.sqlite";subprocess.run([str(Z),"-q","-d","-f",str(p),"-o",str(raw)],check=True)
        req(sha256_file(raw)==sample["raw_sha256"],"SAMPLE_RAW_HASH")
        loc={r[0]:r[1:] for r in c.execute("SELECT range_id,range_av,lower,upper,first_ordinal,last_ordinal FROM range_locator WHERE year=? AND shard_ordinal=?",(y,sample["ordinal"]))}
        seen=set()
        with closing(ro(raw)) as db:
            for sid,df,d,ev,av,refs,reasons,h in db.execute("SELECT interpretation_id,definition_id,direction,event_time,availability_time,upstream_refs_json,reasons_json,interpretation_hash FROM school_interpretation"):
                rs=json.loads(refs);rr=[r for r in rs if r["source_group"]=="group8" and r["source_type"]=="price_action_pattern_candidate"];bb=[r for r in rs if r["source_group"]=="source" and r["source_type"]=="bars"]
                req(len(rr)==len(bb)==1 and df=="ict_premium_discount_context" and d=="neutral","SAMPLE_REF")
                rid=rr[0]["source_id"];bar=int(bb[0]["source_id"]);rav,lower,upper,lo,hi=loc[rid];i=ids[bar]
                mid=(lower+upper)/2;close=bars[i][3];label="discount" if close<mid else "premium" if close>mid else "equilibrium"
                req(lo<=i<=hi and ev==bars[i][1] and av==max(rav,bars[i][2]) and label in json.loads(reasons) and (rid,bar) not in seen,"SAMPLE_ROW_PARITY")
                seen.add((rid,bar))
        req(len(seen)==counts[sample["ordinal"]],"SAMPLE_COMPLETE")
    c.execute("INSERT INTO checkpoint VALUES(?,?,?,?,?,?)",(y,tf,n,sum(counts.values()),len(sh),len(seen)));c.commit();log("SCOPE_PASS",y,tf,n,sum(counts.values()),len(sh),"ARCHIVE_ROWS",len(seen));disk()
def windows(c):
    if c.execute("SELECT 1 FROM meta WHERE key='windows_done'").fetchone():return
    with closing(ro(I/"integration.sqlite")) as i:
        axes={}
        for y in (2023,2024):
            for tf in ("H1","H4","M15"):
                ts=[];ps=[0]
                for t,n in c.execute("SELECT event_time,active_ranges FROM bar_axis WHERE year=? AND tf=? ORDER BY ordinal",(y,tf)):
                    ts.append(t);ps.append(ps[-1]+n)
                axes[(y,tf)]=(ts,ps)
        for rk,y,tf,ev in i.execute("SELECT root_key,year,tf,event_time FROM root WHERE family='G9_ICT_LIQUIDITY_DELIVERY'"):
            for st in ("H1","H4","M15"):
                if st==tf:continue
                ts,ps=axes[(y,st)];w=2*max(TF[tf],TF[st]);lo=bisect.bisect_left(ts,ev-w);hi=bisect.bisect_right(ts,ev+w);n=ps[hi]-ps[lo]
                if n:c.execute("INSERT INTO ict_optional_window VALUES(?,?,?,?,?,?)",(rk,y,st,lo,hi-1,n))
    c.execute("INSERT INTO meta VALUES('windows_done','1')");c.commit()
def main():
    ap=argparse.ArgumentParser();ap.add_argument("--pilot",action="store_true");a=ap.parse_args();disk();A.mkdir(parents=True,exist_ok=True)
    cp,br,paths,releases=lineage()
    if a.pilot:
        with closing(sqlite3.connect(":memory:")) as c:
            schema(c);scope(c,2024,"H4",paths[2024],releases[2024][1])
        return
    bm=load_hashed(BM/"report.json");bt=load_hashed(BM/"receipt.json");req(bt["report_hash_ref"]==bm["report_hash"] and bt["status"]=="PASS","BENCHMARK_RECEIPT")
    ir=load_hashed(I/"report.json");it=load_hashed(I/"receipt.json");req(it["report_hash_ref"]==ir["report_hash"] and bm["parent_hashes"]["integ"]==ir["report_hash"] and sha256_file(I/"integration.sqlite")==it["db_sha256"],"INTEGRATION_LINEAGE")
    with closing(sqlite3.connect(A/"lock.sqlite",timeout=0)) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        p=A/"index.sqlite"
        with closing(sqlite3.connect(p)) as c:
            schema(c);pin=stable([cp["report_hash"],br["report_hash"],bm["report_hash"],ir["report_hash"],[releases[y][0]["release_hash"] for y in (2023,2024)],sha256_file(Path(__file__))])
            old=c.execute("SELECT value FROM meta WHERE key='pin'").fetchone()
            if old:req(old[0]==pin,"RESUME_PIN")
            else:c.execute("INSERT INTO meta VALUES('pin',?)",(pin,));c.commit()
            for y in (2023,2024):
                for tf in ("H1","H4","M15"):scope(c,y,tf,paths[y],releases[y][1])
            windows(c);req(c.execute("SELECT count(*) FROM official_shard").fetchone()[0]==981,"SHARD_TOTAL")
            req(dict(c.execute("SELECT year,sum(represented_rows) FROM checkpoint GROUP BY year"))==EXPECTED,"TOTAL_PARITY")
            req(c.execute("PRAGMA quick_check").fetchone()[0]=="ok","INTEGRITY")
            report={"status":"PASS_OFFICIAL_PREMIUM_DISCOUNT_LOCATOR_COUNT_PARITY_ONLY","checkpoint3_hash":cp["report_hash"],"catalog_report_hash":br["report_hash"],"benchmark_report_hash":bm["report_hash"],"integration_report_hash":ir["report_hash"],"scope_counts":list(c.execute("SELECT * FROM checkpoint ORDER BY 1,2")),"represented_official_rows":sum(EXPECTED.values()),"ict_optional_mtf_candidate_counts":list(c.execute("SELECT year,count(DISTINCT root_key),sum(represented_rows) FROM ict_optional_window GROUP BY year")),"official_row_ids_preserved_in_original_shards":True,"all_row_hashes_independently_verified":False,"official_mtf_relation_release":False,"annual_execution_authorized":False,"group8_modified":False,"group9_closed":False}
        report["report_hash"]=stable(report);atomic_json(A/"report.json",report);O.mkdir(parents=True,exist_ok=True);h=sha256_file(p)
        dest=O/"index.sqlite";tmp=O/"index.sqlite.copying";shutil.copy2(p,tmp);req(sha256_file(tmp)==h,"COPY_HASH");os.replace(tmp,dest);atomic_json(O/"report.json",report)
        r={"status":"PASS","db_sha256":h,"report_hash_ref":report["report_hash"],"annual_execution_authorized":False};r["report_hash"]=stable(r);atomic_json(O/"receipt.json",r)
        log("PREMIUM_INDEX_COMPLETE",json.dumps(report,sort_keys=True))
if __name__=="__main__":main()
