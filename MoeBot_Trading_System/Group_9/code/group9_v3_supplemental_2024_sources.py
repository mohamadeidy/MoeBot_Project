#!/usr/bin/env python3
"""Recover only frozen 2024 source, Group4 and Group6 dependency packages.
Read-only dependency recovery, never runs a predecessor engine.
"""
from pathlib import Path
import json,os,shutil,sys,sqlite3
from contextlib import closing
from group9_real_root_inventory import load_hashed,sha256_file,stable,atomic_json
G8=Path(__file__).resolve().parents[2]/"Group_8"
sys.path.insert(0,str(G8/"code"))
from group8_materialize_inputs import restore_record
W=Path("C:/MoeBotWork")
OUT=Path("D:/MoeBotData/group9_scratch/supplemental_2024_sources_20261202")
Z=Path("C:/MoeBotActive/tools/zstd/zstd-v1.5.7-win64/zstd.exe")
def req(x,msg):
    if not x:raise RuntimeError(msg)
def main():
    cp=load_hashed(W/"group8_checkpoint3.json")
    fr=load_hashed(W/"group8_v3_oos_2024_freeze.json")
    cl=load_hashed(W/"group8_v3_oos_2024/group8_closure.json")
    reg=load_hashed(G8/"UPSTREAM_ANNUAL_DEPENDENCY_REGISTRY.json")
    mat=load_hashed(W/"group8_v3_oos_2024/materialization_report.json")
    req(cp["officially_closed"] and cl["closure_hash"]==cp["group8_closure_hash"] and cl["oos_freeze_manifest_hash"]==fr["manifest_hash"],"CLOSURE")
    req(reg["status"]==mat["status"]=="PASS" and mat["year"]==2024,"SOURCE_STATUS")
    req(mat["logical_dependency_lineage_id"]==reg["logical_lineage_id"],"LINEAGE")
    req(Z.is_file(),"ZSTD")
    os.environ["PATH"]=str(Z.parent)+os.pathsep+os.environ.get("PATH","")
    OUT.mkdir(parents=True,exist_ok=True)
    records={"source":reg["source_databases"]["2024"],**reg["years"]["2024"]["manifest"]["packages"]}
    identities={}
    for name in ("source","group4","group6"):
        rec=records[name];prev=mat["database_identities"][name]
        req(prev["sha256"]==rec["database_sha256"] and prev["size_bytes"]==rec["database_size_bytes"] and prev["filename"]==rec["database_filename"],"SOURCE_IDENTITY:"+name)
        req(shutil.disk_usage("C:/").free>=120*1024**3,"C_FLOOR")
        req(shutil.disk_usage("D:/").free>=20*1024**3+rec["database_size_bytes"]+2*rec["compressed_size_bytes"],"D_FLOOR")
        folder=OUT/name;folder.mkdir(exist_ok=True);final=folder/rec["database_filename"]
        if not final.exists():
            temp=folder/"partial";temp.mkdir(exist_ok=True)
            print("RESTORE_START",name,flush=True)
            raw=restore_record(rec,temp)
            req(raw.stat().st_size==prev["size_bytes"] and sha256_file(raw)==prev["sha256"],"RESTORE_HASH:"+name)
            os.replace(raw,final)
        req(final.stat().st_size==prev["size_bytes"] and sha256_file(final)==prev["sha256"],"RETAINED_HASH:"+name)
        with closing(sqlite3.connect(final.as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
            req(db.execute("PRAGMA quick_check").fetchone()[0]=="ok","QUICK_CHECK:"+name)
        identities[name]={"file":str(final),"bytes":final.stat().st_size,"sha256":prev["sha256"]}
        print("SOURCE_PASS",name,flush=True)
    report={"status":"PASS_SELECTED_2024_SUPPLEMENTAL_DEPENDENCIES_ONLY","checkpoint3_hash":cp["report_hash"],"materialization_report_hash":mat["report_hash"],"registry_hash":reg["registry_hash"],"identities":identities,"group8_modified":False,"full_staging_recovered":False,"annual_execution_authorized":False}
    report["report_hash"]=stable(report);atomic_json(OUT/"report.json",report)
    print("SOURCE_RECOVERY_COMPLETE",report["report_hash"],flush=True)
if __name__=="__main__":main()
