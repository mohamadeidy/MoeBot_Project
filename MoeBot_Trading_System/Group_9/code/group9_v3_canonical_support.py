#!/usr/bin/env python3
"""Stage13: read-only official V3 subject/reference intake, resumable per source.
No semantic reconstruction, annual setup execution, or group closure.
"""
from collections import Counter
from contextlib import closing, contextmanager
from pathlib import Path
import argparse, json, sqlite3, shutil, time, os
from group9_real_root_inventory import (
    load_hashed, stable, sha256_file, atomic_json, logical_fingerprint,
    stream_decompress_verified)
from group9_real_setup_benchmark import init_index
W=Path("C:/MoeBotWork")
# Overflow scratch on D preserves the frozen 120 GiB C: safety floor.
A=Path("D:/MoeBotData/group9_scratch/canonical_support_v3_20261202")
V=Path("D:/MoeBotVault/Group_9/canonical_support_v3_20261202")
Z=Path("C:/MoeBotActive/tools/zstd/zstd-v1.5.7-win64/zstd.exe")
I=Path("D:/MoeBotVault/Group_9/canonical_inventory_20261128")
O=Path("D:/MoeBotVault/Group_9/v3_stage6_intake_20261128")
ST5S=("dow_advancing_structure","dow_declining_structure","dow_protected_pullback")
ST5H=("pa_structural_pullback","pa_continuation_after_pullback")
ST7=("ict_liquidity_sweep_displacement","ict_mss_fvg_delivery","ict_return_to_imbalance",
     "ict_block_delivery_context","ict_draw_on_liquidity_context")
DERIVED=("wyckoff_sign_of_strength","wyckoff_sign_of_weakness",
         "wyckoff_last_point_of_support","wyckoff_last_point_of_supply")
ROOTS=("pa_structural_pullback","ict_liquidity_sweep_displacement",
       "wyckoff_spring_candidate","wyckoff_upthrust_candidate")
def req(v,msg):
    if not v: raise RuntimeError(msg)
def log(*x):print(*x,flush=True)
def ro(p):return Path(p).resolve().as_uri()+"?mode=ro&immutable=1"
def disk(required=0):
    req(shutil.disk_usage("C:/").free>=120*1024**3,"C_DISK_FLOOR")
    req(shutil.disk_usage("D:/").free>=required+20*1024**3,"D_DISK_FLOOR")
@contextmanager
def attached(c,p,alias="src"):
    c.execute("ATTACH DATABASE ? AS "+alias,(ro(p),))
    try:yield
    finally:
        if c.in_transaction:c.rollback()
        c.execute("DETACH DATABASE "+alias)
def qmarks(x):return ",".join("?" for _ in x)
def done(c,k,h):
    r=c.execute("SELECT source_hash FROM intake_checkpoint WHERE source_key=?",(k,)).fetchone()
    if r: req(r[0]==h,"CHECKPOINT_IDENTITY_DRIFT:"+k)
    return bool(r)
def mark(c,k,h,n):
    c.execute("INSERT INTO intake_checkpoint VALUES(?,?,?,?)",(k,h,n,int(time.time())))
def columns(c,table):return [r[1] for r in c.execute("PRAGMA src.table_info("+table+")")]
def extract(c,raw,year,key,digest,school,hyp=(),tf=None,expected=None):
    if done(c,key,digest):return
    disk()
    with attached(c,raw):
        c.execute("DROP TABLE IF EXISTS temp.selected")
        c.execute("CREATE TEMP TABLE selected AS SELECT * FROM subject WHERE 0")
        for table,defs,typ,ident,hcol in (
            ("school_interpretation",school,"school_interpretation","interpretation_id","interpretation_hash"),
            ("narrative_hypothesis",hyp,"narrative_hypothesis","hypothesis_id","hypothesis_hash")):
            if not defs:continue
            where="definition_id IN ("+qmarks(defs)+")"
            args=[typ,year,*defs]
            if tf is not None:
                where+=" AND symbol='XAUUSD_' AND timeframe=?";args.append(tf)
            c.execute("INSERT INTO selected SELECT "+ident+",?,?,definition_id,symbol,timeframe,direction,event_time,availability_time,"+hcol+",upstream_refs_json,0 FROM src."+table+" WHERE "+where,args)
        counts=dict(c.execute("SELECT definition_id,count(*) FROM selected GROUP BY definition_id"))
        if expected is not None:req(counts=={k:v for k,v in expected.items() if v},"SOURCE_COUNT_MISMATCH:"+key+str(counts))
        req(c.execute("SELECT count(*) FROM selected WHERE event_time>availability_time OR json_valid(upstream_refs_json)!=1 OR symbol!='XAUUSD_'").fetchone()[0]==0,"SOURCE_ROW_INVALID:"+key)
        req(c.execute("SELECT count(*) FROM selected WHERE json_type(upstream_refs_json)!='array'").fetchone()[0]==0,"REF_JSON_INVALID:"+key)
        c.execute("INSERT INTO subject SELECT * FROM selected")
        c.execute("""INSERT INTO support_ref SELECT s.subject_id,s.subject_type,s.definition_id,
          COALESCE(CAST(json_extract(j.value,'$.source_group') AS TEXT),'group8'),
          COALESCE(CAST(json_extract(j.value,'$.source_type') AS TEXT),'unknown'),
          COALESCE(CAST(json_extract(j.value,'$.source_id') AS TEXT),''),
          CAST(json_extract(j.value,'$.event_time') AS INTEGER),
          COALESCE(CAST(json_extract(j.value,'$.availability_time') AS INTEGER),0),
          CAST(json_extract(j.value,'$.timeframe') AS TEXT),
          COALESCE(CAST(json_extract(j.value,'$.relation_type') AS TEXT),'mandatory_evidence'),
          CAST(j.key AS INTEGER)
          FROM selected s,json_each(s.upstream_refs_json) j""")
        req(c.execute("""SELECT count(*) FROM selected s JOIN support_ref r ON r.subject_id=s.subject_id
             WHERE r.source_id='' OR r.source_availability_time>s.availability_time""").fetchone()[0]==0,"REF_CAUSALITY:"+key)
        if columns(c,"invalidation_record"):
            c.execute("""INSERT INTO invalidation SELECT i.invalidation_id,i.subject_type,i.subject_id,i.rule_id,i.source_type,i.source_id,i.event_time,i.availability_time,i.invalidation_hash
              FROM src.invalidation_record i JOIN selected s ON s.subject_id=i.subject_id AND s.subject_type=i.subject_type""")
        n=sum(counts.values());mark(c,key,digest,n);c.commit()
        c.execute("DROP TABLE selected")
    log("CHECKPOINT_PASS",key,n,counts)
def overlay(c,cp):
    r=load_hashed(O/"intake_report.json");t=load_hashed(O/"transfer_receipt.json")
    req(t["status"]=="PASS" and t["report_hash_ref"]==r["report_hash"] and r["checkpoint3_hash"]==cp["report_hash"],"ST6_RECEIPT")
    f=next(f for f in t["files"] if f["name"]=="stage6_support_overlay.sqlite")
    p=O/f["name"];h=f["sha256"]
    if done(c,"stage6_overlay",h):return
    req(p.stat().st_size==f["bytes"] and sha256_file(p)==h,"ST6_OVERLAY_HASH")
    with attached(c,p):
        for table in ("subject","support_ref","invalidation"):
            c.execute("INSERT INTO "+table+" SELECT * FROM src."+table)
        n=c.execute("SELECT count(*) FROM subject").fetchone()[0]
        req(n==492179,"ST6_SUBJECT_COUNT")
        mark(c,"stage6_overlay",h,n);c.commit()
    log("CHECKPOINT_PASS","stage6_overlay",n)
def stage7(c,cp,year):
    root=W/("group8_v3_stage7_output" if year==2023 else "group8_v3_oos_2024/stage7_output")
    r=load_hashed(W/("group8_v3_stage7_release.json" if year==2023 else "group8_v3_oos_2024/stage7_release.json"))
    u=load_hashed(W/("group8_v3_stage7_union_report.json" if year==2023 else "group8_v3_oos_2024/stage7_union.json"))
    req(r["status"]==u["status"]=="PASS" and u["report_hash"]==cp["union_report_hashes"][f"stage7_{year}"] and r["release_hash"]==u["stage7_release_hash"],"ST7_LINEAGE")
    cover=Counter();range_cover=Counter();n=0
    for s in r["shards"]:
        m=load_hashed(root/s["manifest_path"])
        req(m["manifest_hash"]==s["manifest_hash"] and m["sha256"]==s["raw_sha256"] and m["year"]==year and m["status"]=="PASS","ST7_MANIFEST")
        cov=m.get("definition_coverage",{})
        if s["spec"]["family"]=="range_chain":
            req(set(cov)<={"ict_premium_discount_context"},"UNEXPECTED_RANGE_DEF")
            range_cover.update(cov);continue
        req(s["spec"]["family"]=="school_core" and set(cov)<=set(ST7),"UNEXPECTED_SCHOOL_DEF")
        cover.update(cov);n+=1
        key=f"s7_{year}_{s['ordinal']:04d}";h=s["raw_sha256"]
        raw=A/(key+".sqlite")
        if done(c,key,h):
            if raw.exists():
                req(sha256_file(raw)==h,"COMMITTED_RAW_CACHE_DRIFT")
                raw.unlink()
            continue
        arc=root/s["archive_path"]
        disk(int(m["file_size_bytes"]))
        req(arc.stat().st_size==s["compressed_size_bytes"] and sha256_file(arc)==s["compressed_sha256"],"ST7_ARCHIVE_DRIFT:"+key)
        if not raw.exists() or raw.stat().st_size!=m["file_size_bytes"] or sha256_file(raw)!=h:
            nbytes,_=stream_decompress_verified(Z,arc,raw,h)
            req(nbytes==m["file_size_bytes"],"ST7_RAW_SIZE:"+key)
        extract(c,raw,year,key,h,ST7,expected=cov)
        raw.unlink()
    req(n==r["school_core_shard_count"],"ST7_SHARD_COUNT")
    req(dict(cover+range_cover)=={k:v for k,v in u["definition_coverage"].items() if v},"ST7_UNION_COVERAGE")
    log("ST7_SCHOOL_CORE_COMPLETE",year,n,dict(cover))
    return dict(cover),dict(range_cover)
def verify_stage5_archive(r,cp,year):
    req(year in (2023,2024),"ST5_YEAR")
    field="annual_2023_manifest_hash" if year==2023 else "annual_2024_oos_manifest_hash"
    req(r["status"]=="PASS" and r["year"]==year and r["lossless_roundtrip_verified"] is True
        and r["annual_manifest_hash"]==cp[field] and r["raw_sha256"]==r["roundtrip_sha256"],"ST5_LINEAGE")
def stage5(c,cp,year):
    if year==2023:
        rep=W/"group8_v3_stage5_2023_archive_report.json"
        raw=Path("D:/MoeBotData/group8_v3_full_surface_recovery/stage5_2023.sqlite")
        arc=W/"group8_v3_stage5_2023.sqlite.zst"
    else:
        rep=W/"group8_v3_oos_2024/stage5_2024_archive_report.json"
        raw=A/"stage5_2024_verified_cache.sqlite"
        arc=W/"group8_v3_oos_2024/stage5_2024.sqlite.zst"
    r=load_hashed(rep);h=r["raw_sha256"]
    verify_stage5_archive(r,cp,year)
    final=f"s5_{year}_complete"
    if done(c,final,h):
        return
    if not raw.exists():
        req(year==2024,"VERIFIED_2023_READ_ONLY_CACHE_NOT_FOUND")
        disk(r["raw_size_bytes"])
        req(arc.stat().st_size==r["archive_size_bytes"] and sha256_file(arc)==r["archive_sha256"],"ST5_ARCHIVE_DRIFT")
        part=raw.with_suffix(".sqlite.part")
        n,_=stream_decompress_verified(Z,arc,part,h);req(n==r["raw_size_bytes"],"ST5_RAW_SIZE")
        os.replace(part,raw)
    else:
        req(raw.stat().st_size==r["raw_size_bytes"] and sha256_file(raw)==h,"ST5_CACHE_DRIFT")
    log("ST5_RAW_HASH_PASS",year)
    with closing(sqlite3.connect(ro(raw),uri=True)) as db:
        tfs=[x[0] for x in db.execute("SELECT DISTINCT timeframe FROM processing_checkpoint WHERE symbol='XAUUSD_' AND stage='structural_narratives_fast' ORDER BY timeframe")]
        req(tfs,"ST5_TIMEFRAME_EMPTY")
        censor=db.execute("SELECT MAX(last_time) FROM processing_checkpoint").fetchone()[0]
        req(censor is not None,"ST5_CENSOR_MISSING")
    for tf in tfs:extract(c,raw,year,f"s5_{year}_{tf}",h,ST5S,ST5H,tf=tf)
    c.execute("INSERT INTO annual_boundary VALUES(?,?)",(year,int(censor)))
    mark(c,final,h,0);c.commit()
    log("ST5_COMPLETE",year,tfs)
def verify_roots(c):
    r=load_hashed(I/"report.json")
    req(r["status"]=="PASS_CANONICAL_ROOT_SELECTION" and r["root_count"]==621129,"ROOT_REPORT")
    with attached(c,I/"canonical_root_inventory.sqlite","inv"):
        h=logical_fingerprint_proxy(c)
        req(h==r["logical_sha256"],"ROOT_LOGICAL_HASH")
        n=c.execute("SELECT count(*) FROM inv.root_candidate").fetchone()[0]
        bad=c.execute("""SELECT count(*) FROM inv.root_candidate r LEFT JOIN subject s ON s.subject_id=r.source_id
          WHERE s.subject_id IS NULL OR s.subject_type!=r.source_type OR s.dataset_year!=r.dataset_year
          OR s.definition_id!=r.definition_id OR s.symbol!=r.symbol OR s.timeframe!=r.timeframe
          OR s.direction!=r.direction OR s.event_time!=r.event_time OR s.availability_time!=r.availability_time
          OR s.row_hash!=r.source_row_hash""").fetchone()[0]
        actual=c.execute("SELECT count(*) FROM subject WHERE definition_id IN ("+qmarks(ROOTS)+")",ROOTS).fetchone()[0]
        req(n==actual==r["root_count"] and bad==0,"ROOT_PARITY_FAIL:"+str((n,actual,bad)))
    return r
def logical_fingerprint_proxy(c):
    import hashlib
    h=hashlib.sha256()
    for x in c.execute("""SELECT root_key,dataset_year,setup_family,source_type,source_id,definition_id,
       symbol,timeframe,direction,event_time,availability_time,root_month,source_row_hash FROM inv.root_candidate ORDER BY root_key"""):
        h.update(json.dumps(list(x),separators=(",",":"),ensure_ascii=False).encode());h.update(b"\n")
    return h.hexdigest()
def main():
    p=argparse.ArgumentParser();p.add_argument("--check-only",action="store_true");a=p.parse_args()
    cp=load_hashed(W/"group8_checkpoint3.json")
    req(cp["status"]=="PASS" and cp["officially_closed"] and cp["real_group9_dependency_intake_authorized"],"CP3")
    req(Z.is_file(),"ZSTD_NOT_FOUND")
    if a.check_only:log("STAGE13_PREFLIGHT_PASS");return
    A.mkdir(parents=True,exist_ok=True);disk()
    temp=A/"sqlite_temp";temp.mkdir(exist_ok=True)
    os.environ["TEMP"]=os.environ["TMP"]=os.environ["SQLITE_TMPDIR"]=str(temp)
    path=A/"support.sqlite"
    with closing(sqlite3.connect(A/"worker_lock.sqlite",timeout=0)) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        if (V/"transfer_receipt.json").exists():
            receipt=load_hashed(V/"transfer_receipt.json")
            for f in receipt["files"]:
                q=V/f["name"];req(q.stat().st_size==f["bytes"] and sha256_file(q)==f["sha256"],"VAULT_DRIFT")
            log("ALREADY_COMPLETE",receipt["report_hash"]);return
        new=not path.exists()
        if new: init_index(path).close()
        with closing(sqlite3.connect(path.as_uri()+"?mode=rw",uri=True)) as c:
            c.execute("PRAGMA journal_mode=DELETE");c.execute("PRAGMA synchronous=FULL");c.execute("PRAGMA temp_store=FILE")
            c.execute("CREATE TABLE IF NOT EXISTS intake_checkpoint(source_key TEXT PRIMARY KEY,source_hash TEXT NOT NULL,subject_count INTEGER NOT NULL,completed_at INTEGER NOT NULL)")
            c.commit()
            overlay(c,cp)
            coverage={};ranges={}
            for y in (2023,2024):coverage[y],ranges[y]=stage7(c,cp,y)
            for y in (2023,2024):stage5(c,cp,y)
            inv=verify_roots(c)
            counts=[list(x) for x in c.execute("SELECT dataset_year,definition_id,count(*) FROM subject GROUP BY dataset_year,definition_id")]
            req(c.execute("PRAGMA quick_check").fetchone()[0]=="ok","SUPPORT_DB_CHECK")
            types=[list(x) for x in c.execute("""SELECT DISTINCT r.source_group,r.source_type FROM support_ref r JOIN subject s ON s.subject_id=r.subject_id WHERE s.definition_id='ict_liquidity_sweep_displacement' ORDER BY 1,2""")]
            missing={str(y):[d for d in DERIVED if not any(x[0]==y and x[1]==d for x in counts)] for y in (2023,2024)}
            report={"status":"PASS_SELECTED_CANONICAL_INTAKE_ONLY","root_count":621129,
                "root_inventory_hash":inv["report_hash"],"checkpoint3_hash":cp["report_hash"],
                "counts":counts,"school_core_coverage":coverage,"range_chain_not_materialized":ranges,
                "ict_root_reference_types":types,"missing_wyckoff_definitions":missing,
                "checkpoint_count":c.execute("SELECT count(*) FROM intake_checkpoint").fetchone()[0],
                "invalidation_rows":c.execute("SELECT count(*) FROM invalidation").fetchone()[0],
                "range_optional_linkage_verified":False,"mandatory_derived_evidence_resolved":False,
                "annual_execution_authorized":False,"group8_modified":False}
        report["report_hash"]=stable(report);atomic_json(A/"report.json",report)
        V.mkdir(parents=True,exist_ok=True);files=[]
        for q in (path,A/"report.json"):
            h=sha256_file(q);dst=V/q.name
            if dst.exists():req(dst.stat().st_size==q.stat().st_size and sha256_file(dst)==h,"VAULT_PARTIAL_DRIFT")
            else:
                tmp=V/(q.name+".copying")
                with q.open("rb") as f,tmp.open("wb") as g:shutil.copyfileobj(f,g,8*1024*1024);g.flush();os.fsync(g.fileno())
                req(tmp.stat().st_size==q.stat().st_size and sha256_file(tmp)==h,"VAULT_COPY_HASH")
                os.replace(tmp,dst)
            files.append({"name":q.name,"bytes":q.stat().st_size,"sha256":h})
        receipt={"status":"PASS","files":files,"intake_report_hash":report["report_hash"],"annual_execution_authorized":False}
        receipt["report_hash"]=stable(receipt);atomic_json(V/"transfer_receipt.json",receipt)
        for q in (path,A/"report.json"):q.unlink()
        log("STAGE13_SELECTED_INTAKE_COMPLETE",str(V),report["report_hash"])
if __name__=="__main__":main()
