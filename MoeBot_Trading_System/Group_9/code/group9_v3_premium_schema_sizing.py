#!/usr/bin/env python3
"""Measure actual frozen-schema evidence storage, without publishing candidate MTF as official.
The simulated database is a sizing fixture, not an executable or consumable Group9 release.
"""
import argparse,collections,hashlib,json,math,os,shutil,sqlite3,subprocess,time
from pathlib import Path
from contextlib import closing
from group9_real_root_inventory import stable,load_hashed,atomic_json,sha256_file
from group9_v3_frozen_schema_pilot import premium_row,emit_root,add_evidence,ro,req,disk
from group9_causal_core import setup_id
V=Path("D:/MoeBotVault/Group_9")
A=Path("D:/MoeBotData/group9_scratch/premium_schema_sizing_20261209")
O=V/"premium_schema_sizing_20261209"
P=V/"premium_discount_index_20261208";I=V/"evidence_integration_20261207";F=V/"frozen_schema_pilot_20261209"
Z=Path("C:/MoeBotActive/tools/zstd/zstd-v1.5.7-win64/zstd.exe")
SOFT=1_500_000_000;HARD=2_500_000_000
LIMIT=100_000
def log(*a):print(*a,flush=True)
def verify(p,name):
    r=load_hashed(p/"report.json");t=load_hashed(p/"receipt.json")
    req(t["report_hash_ref"]==r["report_hash"] and t["status"]=="PASS","LINEAGE:"+p.name)
    req(sha256_file(p/name)==t["db_sha256"],"HASH:"+p.name);return r
def axis(c,y,tf,lo,hi):
    # Only source tuples in exact original range intervals; deterministic ordinal/range ID order.
    return c.execute("""SELECT b.ordinal,b.bar_id,b.event_time,b.availability,b.close,
          r.range_id,r.range_av,r.lower,r.upper
          FROM bar_axis b CROSS JOIN range_locator r ON r.year=b.year AND r.tf=b.tf
          AND r.first_ordinal<=b.ordinal AND r.last_ordinal>=b.ordinal
          WHERE b.year=? AND b.tf=? AND b.ordinal BETWEEN ? AND ?
          ORDER BY b.ordinal,r.range_id""",(y,tf,lo,hi))
def selected_bars(c,y,tf,lo,hi,count,budget):
    rows=list(c.execute("SELECT ordinal,active_ranges FROM bar_axis WHERE year=? AND tf=? AND ordinal BETWEEN ? AND ? ORDER BY ordinal",(y,tf,lo,hi)))
    req(sum(r[1] for r in rows)==count,"WINDOW_PARITY")
    if count<=budget:return [(r[0],r[1]) for r in rows if r[1]]
    # Sample whole bar intervals deterministically across the window; no nearest-evidence filter.
    picked=[];n=0
    ranked=sorted((r for r in rows if r[1]),key=lambda r:stable([y,tf,r[0]]))
    for ordinal,k in ranked:
        if n+k<=budget:picked.append((ordinal,k));n+=k
    req(n>0,"SAMPLE_BUDGET_TOO_SMALL");return sorted(picked)
def build(idx,integ,schema,rootkey,tag,budget):
    root=dict(integ.execute("SELECT * FROM root WHERE root_key=?",(rootkey,)).fetchone())
    windows=list(idx.execute("SELECT * FROM ict_optional_window WHERE root_key=? ORDER BY support_tf",(rootkey,)))
    total=sum(r["represented_rows"] for r in windows);req(total>0,"EMPTY_ROOT")
    p=A/(tag+".sqlite");z=A/(tag+".sqlite.zst");req(not p.exists(),"PARTIAL_FIXTURE_EXISTS")
    sid=setup_id(family=root["family"],symbol=root["symbol"],timeframe=root["tf"],direction=root["direction"],root_subject_type="school_interpretation",root_subject_id=root["source_id"],definition_version="G9-SSI-1.0.0")
    n=0;scope=[];started=time.monotonic()
    with closing(sqlite3.connect(p)) as out:
        out.executescript(schema);out.execute("INSERT INTO shard_metadata VALUES('release_status','NON_AUTHORITATIVE_SIZING_FIXTURE')")
        out.execute("INSERT INTO shard_metadata VALUES('annual_execution_authorized','false')")
        emit_root(out,root,sid);out.commit();base=p.stat().st_size
        for w in windows:
            y,tf,lo,hi,k=(w[x] for x in ("year","support_tf","first_ordinal","last_ordinal","represented_rows"))
            allot=min(k,max(1,math.floor(budget*k/total))) if total>budget else k
            # Ensure at least one bar can fit for a very small proportional allocation.
            maxbar=idx.execute("SELECT max(active_ranges) FROM bar_axis WHERE year=? AND tf=? AND ordinal BETWEEN ? AND ?",(y,tf,lo,hi)).fetchone()[0]
            allot=min(k,max(allot,maxbar));selected=selected_bars(idx,y,tf,lo,hi,k,allot)
            m=0
            for ordinal,expected in selected:
                q=axis(idx,y,tf,ordinal,ordinal);actual=0
                for row in q:
                    _,bar,ev,av,close,rid,rav,lower,upper=row
                    src=premium_row((rid,rav,lower,upper),(bar,ev,av,close),tf)
                    req(tf!=root["tf"] and src["availability_time"]>=ev,"CAUSAL_WINDOW")
                    # EXPLICIT_MTF is the actual target column width; this is strictly a
                    # non-authoritative fixture, not proof of a published relation.
                    add_evidence(out,sid,src,"location","EXPLICIT_MTF",0,root);actual+=1
                req(actual==expected,"BAR_RANGE_COUNT")
                m+=actual
            scope.append([tf,k,m,len(selected)]);n+=m;out.commit()
        req(n==out.execute("SELECT count(*) FROM setup_component_evidence WHERE component_name='location'").fetchone()[0],"UNIQUE_SOURCE_ID_COUNT")
        req(out.execute("PRAGMA foreign_key_check").fetchone() is None and out.execute("PRAGMA quick_check").fetchone()[0]=="ok","INTEGRITY")
    disk()
    subprocess.run([str(Z),"-q","-3","-f",str(p),"-o",str(z)],check=True)
    raw=p.stat().st_size;compressed=z.stat().st_size
    req(n>0,"EMPTY_FIXTURE");seconds=time.monotonic()-started
    report={"tag":tag,"root_key":rootkey,"year":root["year"],"timeframe":root["tf"],"potential_root_rows":total,"materialized_fixture_rows":n,"complete_root":n==total,"windows":scope,"raw_bytes":raw,"baseline_bytes":base,"compressed_bytes":compressed,"incremental_raw_bytes_per_row":(raw-base)/n,"compressed_bytes_per_row":compressed/n,"elapsed_seconds":seconds,"db_sha256":sha256_file(p),"compressed_sha256":sha256_file(z)}
    log("FIXTURE_PASS",json.dumps(report,sort_keys=True));return report
def main():
    ap=argparse.ArgumentParser();ap.add_argument("--schema",type=Path,required=True);ap.add_argument("--pilot",action="store_true");a=ap.parse_args()
    disk();A.mkdir(parents=True,exist_ok=True)
    schema=a.schema.read_text(encoding="utf-8-sig")
    with closing(ro(P/"index.sqlite")) as idx,closing(ro(I/"integration.sqlite")) as integ:
        if a.pilot:
            key=idx.execute("SELECT root_key FROM ict_optional_window GROUP BY root_key HAVING sum(represented_rows) BETWEEN 20 AND 500 ORDER BY sum(represented_rows),root_key LIMIT 1").fetchone()[0]
            result=build(idx,integ,schema,key,"small_pilot",500)
            req(result["complete_root"],"PILOT_COMPLETE");return
        with closing(sqlite3.connect(A/"lock.sqlite",timeout=0)) as lock:
            lock.execute("BEGIN EXCLUSIVE")
            req(not (O/"receipt.json").exists(),"ALREADY_COMPLETE")
            pr=verify(P,"index.sqlite");ir=verify(I,"integration.sqlite");fr=verify(F,"pilot.sqlite")
            req(fr["premium_index_report_hash"]==pr["report_hash"] and fr["integration_report_hash"]==pr["integration_report_hash"]==ir["report_hash"],"PARENT_LINEAGE")
            req(fr["schema_sha256"]==sha256_file(a.schema),"SCHEMA_DRIFT")
            totals=list(idx.execute("SELECT year,root_key,sum(represented_rows) n FROM ict_optional_window GROUP BY year,root_key ORDER BY year,n,root_key"))
            req(sum(r["n"] for r in totals)==sum(r[2] for r in pr["ict_optional_mtf_candidate_counts"]),"GLOBAL_COUNT")
            chosen=[]
            for year in (2023,2024):
                rr=[r for r in totals if r["year"]==year]
                for tag,i in (("median",len(rr)//2),("p95",int((len(rr)-1)*.95)),("max",len(rr)-1)):
                    chosen.append((f"{year}_{tag}",rr[i]["root_key"]))
            # Recover completed verified fixture records, not partial databases.
            results=[]
            for tag,key in chosen:
                rpt=A/(tag+".json")
                if rpt.exists():
                    r=load_hashed(rpt);req(r["root_key"]==key and sha256_file(A/(tag+".sqlite"))==r["db_sha256"] and sha256_file(A/(tag+".sqlite.zst"))==r["compressed_sha256"],"FIXTURE_RESUME")
                else:
                    r=build(idx,integ,schema,key,tag,LIMIT);r["report_hash"]=stable(r);atomic_json(rpt,r)
                results.append(r)
            perrow=max(r["incremental_raw_bytes_per_row"] for r in results);cp=max(r["compressed_bytes_per_row"] for r in results);total=sum(r["n"] for r in totals);largest=max(r["n"] for r in totals)
            raw=math.ceil(total*perrow*1.25);compressed=math.ceil(total*cp*1.25);largest_bytes=math.ceil(largest*perrow*1.25)
            free=shutil.disk_usage("D:/").free
            report={"status":"PASS_MEASURED_NONAUTHORITATIVE_PREMIUM_STORAGE_FIXTURES_ONLY","premium_index_hash":pr["report_hash"],"schema_pilot_hash":fr["report_hash"],"integration_hash":ir["report_hash"],"schema_sha256":sha256_file(a.schema),"fixtures":results,"potential_premium_relations":total,"largest_root_relations":largest,"measured_max_incremental_raw_bytes_per_row":perrow,"measured_max_compressed_bytes_per_row":cp,"estimated_raw_bytes_with_25pct_reserve":raw,"estimated_compressed_bytes_with_25pct_reserve":compressed,"estimated_largest_root_raw_bytes_with_reserve":largest_bytes,"available_d_bytes":free,"largest_root_within_hard_shard_estimate":largest_bytes<=HARD,"compressed_within_d_floor_estimate":compressed+30*1024**3<=free,"production_sizing_pass":False,"limitations":"Conditional sizing if every potential optional MTF pair were authorized; six nonrandom fixtures; extrapolation not a proven upper bound. No final states or MTF release. Other evidence excluded. No changes to frozen schema.","annual_execution_authorized":False,"group9_closed":False,"group8_modified":False}
            report["report_hash"]=stable(report);O.mkdir(parents=True,exist_ok=True)
            for r in results:
                for suffix,h in ((".sqlite",r["db_sha256"]),(".sqlite.zst",r["compressed_sha256"])):
                    p=A/(r["tag"]+suffix);dest=O/p.name;tmp=O/(p.name+".copying");shutil.copy2(p,tmp);req(sha256_file(tmp)==h,"COPY_HASH");os.replace(tmp,dest)
            atomic_json(O/"report.json",report)
            rec={"status":"PASS","report_hash_ref":report["report_hash"],"annual_execution_authorized":False};rec["report_hash"]=stable(rec);atomic_json(O/"receipt.json",rec);log("SIZING_COMPLETE",json.dumps({k:v for k,v in report.items() if k!="fixtures"},sort_keys=True))
if __name__=="__main__":main()
