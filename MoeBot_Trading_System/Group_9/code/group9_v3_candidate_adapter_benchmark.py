#!/usr/bin/env python3
"""Read-only selected evidence adapter and measured candidate benchmark; never authorizes annual states."""
import argparse,collections,datetime,hashlib,json,os,shutil,sqlite3,subprocess,time
from pathlib import Path
from contextlib import closing
from group9_real_root_inventory import load_hashed,stable,sha256_file,atomic_json
from group9_causal_core import setup_id
V=Path("D:/MoeBotVault/Group_9");A=Path("D:/MoeBotData/group9_scratch/candidate_adapter_benchmark_20261208")
O=V/"candidate_adapter_benchmark_20261208";Z=Path("C:/MoeBotActive/tools/zstd/zstd-v1.5.7-win64/zstd.exe")
INPUTS={"integ":("evidence_integration_20261207","integration.sqlite","db_sha256"),"cat":("supplemental_boundary_catalog_20261205","catalog.sqlite","catalog_sha256"),"ict":("supplemental_lifecycle_mtf_20261207","supplemental.sqlite","db_sha256"),"wy":("wyckoff_lifecycle_20261208","lifecycle.sqlite","db_sha256"),"st":("structural_adapter_20261208","adapter.sqlite","db_sha256")}
FST="G9_STRUCTURAL_PULLBACK_CONTINUATION";FWY="G9_WYCKOFF_RANGE_RESOLUTION";FICT="G9_ICT_LIQUIDITY_DELIVERY"
MAX_SAMPLE_ROWS=50000
def req(v,m):
    if not v:raise RuntimeError(m)
def log(*a):print(*a,flush=True)
def ro(p):return p.resolve().as_uri()+"?mode=ro&immutable=1"
def attach(c,alias,p):c.execute("ATTACH DATABASE ? AS "+alias,(ro(p),))
def disk():
    req(shutil.disk_usage("C:/").free>=120*1024**3,"C_FLOOR")
    req(shutil.disk_usage("D:/").free>=30*1024**3,"D_FLOOR")
def verify(c,aliases=None,hashes=True):
    reports={}
    for alias,(folder,name,hkey) in INPUTS.items():
        if aliases and alias not in aliases:continue
        p=V/folder;rep=load_hashed(p/"report.json");rec=load_hashed(p/"receipt.json")
        req(rec["report_hash_ref"]==rep["report_hash"] and rec["status"]=="PASS","LINEAGE:"+alias)
        db=p/name
        if hashes:
            log("VERIFY_START",alias,db.stat().st_size);st=db.stat()
            req(sha256_file(db)==rec[hkey] and (db.stat().st_size,db.stat().st_mtime_ns)==(st.st_size,st.st_mtime_ns),"HASH:"+alias)
            log("VERIFY_PASS",alias)
        attach(c,alias,db);reports[alias]=rep
    if not aliases:
        h=reports["integ"]["report_hash"]
        req(reports["integ"]["catalog_report_hash"]==reports["cat"]["report_hash"],"CATALOG_LINEAGE")
        req(all(reports[a]["integration_report_hash"]==h for a in ("ict","wy","st")),"INTEGRATION_LINEAGE")
        req(reports["st"]["stage15c_report_hash"]==reports["wy"]["report_hash"] and reports["st"]["stage15b_report_hash"]==reports["ict"]["report_hash"],"SUCCESSOR_LINEAGE")
    return reports
def scope_key(root):
    return (root["year"],root["family"],root["tf"],datetime.datetime.fromtimestamp(root["availability"],datetime.timezone.utc).strftime("%Y-%m"))
def root_id(root):
    return setup_id(family=root["family"],symbol=root["symbol"],timeframe=root["tf"],direction=root["direction"],root_subject_type="narrative_hypothesis" if root["family"]==FST else "school_interpretation",root_subject_id=root["source_id"],definition_version="G9-SSI-1.0.0")
def rows(c,q,args):
    yield from (dict(x) for x in c.execute(q,args))
def candidate_graph(c,r):
    k=r["root_key"];f=r["family"]
    yield "root",r
    for x in rows(c,"SELECT * FROM integ.evidence_link WHERE root_key=? ORDER BY role,support_id",(k,)):yield "exact_identity",x
    if f==FWY:
        w=c.execute("SELECT * FROM wy.lifecycle_candidate WHERE root_key=?",(k,)).fetchone();req(w is not None,"WY_ROOT")
        yield "wyckoff_lifecycle",dict(w)
        for x in rows(c,"SELECT b.*,i.validation_after_exclusive,i.validation_through_inclusive,i.distinct_legs,i.last_point_candidate FROM cat.breakout b LEFT JOIN cat.chain_interval i ON i.event_id=b.event_id WHERE b.context_id=? ORDER BY b.direction,b.availability,b.event_id",(w["context_id"],)):
            yield "exact_boundary",x
    else:
        alias,axis,interval=("ict","mtf_support","mtf_interval") if f==FICT else ("st","support_axis","structural_interval")
        if f==FST:
            life=c.execute("SELECT * FROM ict.structural_lifecycle_candidate WHERE root_key=?",(k,)).fetchone();req(life is not None,"STRUCTURAL_ROOT")
            yield "structural_lifecycle",dict(life)
            for x in rows(c,"SELECT * FROM st.optional_identity WHERE root_key=? ORDER BY role,support_id,link_type",(k,)):yield "optional_identity",x
        for iv in rows(c,f"SELECT * FROM {alias}.{interval} WHERE root_key=? ORDER BY role,support_tf,support_direction",(k,)):
            yield "compact_interval",iv
            n=0
            for x in rows(c,f"SELECT * FROM {alias}.{axis} WHERE year=? AND role=? AND symbol=? AND tf=? AND direction=? AND ordinal BETWEEN ? AND ? ORDER BY ordinal",(iv["year"],iv["role"],iv["symbol"],iv["support_tf"],iv["support_direction"],iv["first_ordinal"],iv["last_ordinal"])):
                req(x["availability"]>=x["event_time"] and abs(x["event_time"]-r["event_time"])<=iv["window_seconds"] and x["tf"]!=r["tf"],"MTF_WINDOW_PARITY")
                x["observed_availability"]=max(x["availability"],r["availability"])
                yield "expanded_mtf_candidate",x;n+=1
            req(n==iv["last_ordinal"]-iv["first_ordinal"]+1,"INTERVAL_EXPANSION_COUNT")
def pilot():
    with closing(sqlite3.connect(":memory:",uri=True)) as c:
        c.row_factory=sqlite3.Row;verify(c,("integ","cat","ict","wy"),False)
        for f in (FWY,FICT):
            r=dict(c.execute("SELECT * FROM integ.root WHERE family=? AND tf='H4' LIMIT 1",(f,)).fetchone())
            n=collections.Counter(k for k,x in candidate_graph(c,r));req(n["root"]==1,"ROOT")
            log("PILOT_PASS",f,dict(n))
def main():
    ap=argparse.ArgumentParser();ap.add_argument("--pilot",action="store_true");a=ap.parse_args()
    if a.pilot:pilot();return
    disk();A.mkdir(parents=True,exist_ok=True)
    with closing(sqlite3.connect(A/"lock.sqlite",timeout=0)) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        if (O/"receipt.json").exists():log("ALREADY_COMPLETE");return
        p=A/"sample.sqlite";req(not p.exists(),"PARTIAL_BENCHMARK_REVIEW_REQUIRED")
        started=time.monotonic()
        with closing(sqlite3.connect(p.as_uri(),uri=True)) as c:
            c.row_factory=sqlite3.Row;reports=verify(c)
            c.executescript("CREATE TABLE sample_root(setup_id TEXT PRIMARY KEY,root_key TEXT,scope TEXT,selection TEXT,weight INTEGER,materialized INTEGER);CREATE TABLE sample_record(setup_id TEXT,ordinal INTEGER,kind TEXT,payload_json TEXT,PRIMARY KEY(setup_id,ordinal));")
            populations=collections.Counter();weights=collections.Counter();chosen={};maxweight={};minimal={};rootcounts=collections.Counter()
            # Exact selected candidate relation weights from compact interval coverage, not final schema forecasts.
            q="""SELECT r.*,coalesce(i.structure_count+i.poi_count+i.optional_draw_count,0)+coalesce(s.structure_count+s.confirmation_count+s.optional_mtf_count+s.optional_same_tf_count,0)+coalesce(w.chain_count,0) AS weight
              FROM integ.root r LEFT JOIN ict.mtf_coverage i ON i.root_key=r.root_key LEFT JOIN st.structural_coverage s ON s.root_key=r.root_key LEFT JOIN wy.lifecycle_candidate w ON w.root_key=r.root_key"""
            for rr in c.execute(q):
                r=dict(rr);key=scope_key(r);weight=r.pop("weight");sid=root_id(r)
                req(r["availability"]>=r["event_time"],"ROOT_CAUSALITY");populations[key]+=1;weights[key]+=weight;rootcounts[r["family"]]+=1
                if key not in minimal or sid<minimal[key][0]:minimal[key]=(sid,r,weight)
                if key not in maxweight or (weight,sid)>(maxweight[key][2],maxweight[key][0]):maxweight[key]=(sid,r,weight)
            req(sum(populations.values())==621129 and rootcounts=={FWY:361422,FST:231814,FICT:27893},"ROOT_POPULATION")
            for key in sorted(populations):
                for tag,source in (("hash_min",minimal),("high_weight",maxweight)):
                    sid,r,w=source[key];chosen.setdefault(sid,(r,key,w,tag))
            log("POPULATION_PASS",len(populations),len(chosen),sum(weights.values()))
            omitted=[];stats=collections.Counter();families=collections.Counter();materialized=0
            for sid,(r,key,w,tag) in chosen.items():
                # Do not partially materialize a large root and represent it as complete.
                if w>MAX_SAMPLE_ROWS:
                    omitted.append([sid,list(key),w]);c.execute("INSERT INTO sample_root VALUES(?,?,?,?,?,0)",(sid,r["root_key"],json.dumps(key),tag,w));continue
                n=0;bytes_=0;c.execute("SAVEPOINT root_sample")
                for k,obj in candidate_graph(c,r):
                    if n>=MAX_SAMPLE_ROWS:break
                    data=json.dumps(obj,sort_keys=True,separators=(",",":"));c.execute("INSERT INTO sample_record VALUES(?,?,?,?)",(sid,n,k,data));n+=1;bytes_+=len(data.encode())
                if n>=MAX_SAMPLE_ROWS:
                    c.execute("ROLLBACK TO root_sample");c.execute("RELEASE root_sample");omitted.append([sid,list(key),w]);c.execute("INSERT INTO sample_root VALUES(?,?,?,?,?,0)",(sid,r["root_key"],json.dumps(key),tag,w));continue
                c.execute("RELEASE root_sample");c.execute("INSERT INTO sample_root VALUES(?,?,?,?,?,1)",(sid,r["root_key"],json.dumps(key),tag,w));stats[r["family"]]+=bytes_;families[r["family"]]+=n;materialized+=1
                if materialized%20==0:c.commit();disk();log("SAMPLE_PROGRESS",materialized,sum(families.values()))
            c.commit();req(c.execute("PRAGMA main.quick_check").fetchone()[0]=="ok","INTEGRITY")
            exp=c.execute("SELECT count(*),sum(range_cutoff<root_av),sum(range_cutoff=root_av) FROM wy.lifecycle_candidate").fetchone()
            report={"status":"PASS_SELECTED_CANDIDATE_ADAPTER_BENCHMARK_ONLY","parent_hashes":{k:r["report_hash"] for k,r in reports.items()},"population":dict(rootcounts),"scope_metrics":[{"scope":list(k),"roots":populations[k],"selected_candidate_weight":weights[k]} for k in sorted(populations)],"sample_roots":len(chosen),"materialized_roots":materialized,"oversized_roots_not_materialized":omitted,"sample_json_bytes":dict(stats),"sample_records":dict(families),"wyckoff_cutoff_strictly_before_root":exp[1],"wyckoff_cutoff_tied_with_root":exp[2],"note":"Candidate benchmark only. Counts are selected relation weights, not deduplicated final component rows. No annual sizing projection, Group9 states, full MTF/premium discount or supplemental approval.","annual_execution_authorized":False,"group9_closed":False,"group8_modified":False}
        disk();z=A/"sample.sqlite.zst";subprocess.run([str(Z),"-q","-3","-f",str(p),"-o",str(z)],check=True)
        h=sha256_file(p);zh=sha256_file(z);report.update({"sample_db_bytes":p.stat().st_size,"sample_compressed_bytes":z.stat().st_size,"sample_db_sha256":h,"sample_compressed_sha256":zh,"elapsed_seconds":round(time.monotonic()-started,3)})
        report["report_hash"]=stable(report);atomic_json(A/"report.json",report);O.mkdir(parents=True,exist_ok=True)
        for src,expected in ((p,h),(z,zh)):
            dst=O/src.name;tmp=O/(src.name+".copying");shutil.copy2(src,tmp);req(sha256_file(tmp)==expected,"COPY_HASH");os.replace(tmp,dst)
        atomic_json(O/"report.json",report)
        r={"status":"PASS","report_hash_ref":report["report_hash"],"db_sha256":h,"compressed_sha256":zh,"annual_execution_authorized":False};r["report_hash"]=stable(r);atomic_json(O/"receipt.json",r)
        log("BENCHMARK_COMPLETE",materialized,len(chosen),report["sample_db_bytes"],report["sample_compressed_bytes"],report["report_hash"])
if __name__=="__main__":main()
