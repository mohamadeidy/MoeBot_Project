#!/usr/bin/env python3
"""Local deterministic Group9 observer and one-time post-intake audit.
Never authorizes annual execution, launches a successor, or restarts a failed worker.
"""
import argparse,datetime,json,os,shutil,sqlite3,subprocess,sys,time
from pathlib import Path
from group9_real_root_inventory import load_hashed,stable,atomic_json,sha256_file

W=Path("C:/MoeBotWork")
S=Path("D:/MoeBotData/group9_scratch")
V=Path("D:/MoeBotVault/Group_9")
R=W/"group9_workflow_watch_20261202"
SUP=V/"canonical_support_v3_20261202"
PILOT=V/"supplemental_exact_boundary_pilot_20261202"
SRC=S/"supplemental_2024_sources_20261202"
TASK="MoeBot-Group9-CanonicalSupportV3"
def req(x,msg):
    if not x:raise RuntimeError(msg)
def file_identity(p):
    st=p.stat()
    return {"bytes":st.st_size,"mtime_ns":st.st_mtime_ns}
def verify_cached(p,expected,previous):
    identity=file_identity(p)
    token={"path":str(p),"sha256":expected,**identity}
    if token not in previous:
        req(sha256_file(p)==expected,"ARTIFACT_HASH_DRIFT:"+str(p))
        req(file_identity(p)==identity,"ARTIFACT_CHANGED_DURING_HASH")
    return token
def readlog(p):
    return p.read_text(encoding="utf-8-sig",errors="replace") if p.exists() else ""
def run():
    p=argparse.ArgumentParser();p.add_argument("--repo",type=Path,required=True);a=p.parse_args()
    R.mkdir(parents=True,exist_ok=True)
    lock=sqlite3.connect(R/"watch_lock.sqlite",timeout=0)
    lock.execute("BEGIN EXCLUSIVE")
    try:
        status_path=R/"status.json"
        prior=load_hashed(status_path) if status_path.exists() else {}
        previous=prior.get("verified_files",[])
        ps=r"""$ErrorActionPreference='Stop'; $t=Get-ScheduledTask -TaskName 'MoeBot-Group9-CanonicalSupportV3'; $i=Get-ScheduledTaskInfo -TaskName $t.TaskName; $p=@(Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object {$_.CommandLine -match 'group9_v3_canonical_support.py|group9_v3_wyckoff_exact_boundary_pilot.py|group9_v3_supplemental_2024_sources.py|group9_v3_supplemental_boundary_catalog.py'} | Select-Object ProcessId,CommandLine,ReadTransferCount,WriteTransferCount); $bt=Get-ScheduledTask -TaskName 'MoeBot-Group9-SupplementalBoundaryCatalogV3' -ErrorAction SilentlyContinue; $bi=if($bt){Get-ScheduledTaskInfo -TaskName $bt.TaskName}; @{catalog_task_state=[string]$bt.State;catalog_task_result=$bi.LastTaskResult;task_state=[string]$t.State;task_result=$i.LastTaskResult;workers=$p}|ConvertTo-Json -Compress -Depth 4"""
        state=json.loads(subprocess.check_output(["powershell.exe","-NoProfile","-NonInteractive","-Command",ps],text=True))
        log=readlog(W/"group9_canonical_support_20261202.log")
        school=set(line.split()[1] for line in log.splitlines() if line.startswith("CHECKPOINT_PASS s7_"))
        cp=load_hashed(W/"group8_checkpoint3.json")
        for year,f,key in [(2023,"group8_v3_stage5_2023_archive_report.json","annual_2023_manifest_hash"),(2024,"group8_v3_oos_2024/stage5_2024_archive_report.json","annual_2024_oos_manifest_hash")]:
            r=load_hashed(W/f)
            req(r["status"]=="PASS" and r["year"]==year and r["annual_manifest_hash"]==cp[key] and r["raw_sha256"]==r["roundtrip_sha256"] and r["lossless_roundtrip_verified"] is True,"STAGE5_LINEAGE")
        known=load_hashed(W/"group9_canonical_release_gap_20261202.json")
        req(known["checkpoint3_hash"]==cp["report_hash"],"KNOWN_GAP_LINEAGE")
        verified=[];checks={};blockers=[]
        workers=state["workers"]
        def active(name):
            return [w["ProcessId"] for w in workers if name in w["CommandLine"]]
        for key,report_path,expected,worker,stderr in (
            ("supplemental_pilot",PILOT/"report.json","PASS_BOUNDED_SUPPLEMENTAL_CANDIDATE_ONLY","group9_v3_wyckoff_exact_boundary_pilot.py",W/"group9_supplemental_pilot_20261202.stderr.log"),
            ("sources_2024",SRC/"report.json","PASS_SELECTED_2024_SUPPLEMENTAL_DEPENDENCIES_ONLY","group9_v3_supplemental_2024_sources.py",W/"group9_supplemental_2024_sources_20261202.stderr.log")):
            running=active(worker)
            if report_path.exists() and not running:
                r=load_hashed(report_path);req(r["status"]==expected,"REPORT_STATUS:"+key)
                if key=="supplemental_pilot":
                    verified.append(verify_cached(PILOT/"candidate_evidence.sqlite",r["db_sha256"],previous))
                else:
                    for f in r["identities"].values():
                        q=Path(f["file"]);req(q.resolve().is_relative_to(SRC.resolve()) and q.stat().st_size==f["bytes"],"SOURCE_PATH_OR_SIZE")
                        verified.append(verify_cached(q,f["sha256"],previous))
                checks[key]={"state":"VERIFIED_BOUNDED_RESULT","report_hash":r["report_hash"]}
            elif running:
                checks[key]={"state":"RUNNING","pids":running}
            else:
                checks[key]={"state":"BLOCKED_NO_RUNNING_WORKER_OR_REPORT","stderr_tail":readlog(stderr)[-3000:]}
                blockers.append(key)
        receipt=SUP/"transfer_receipt.json"
        if receipt.exists() and state["task_state"]!="Running":
            r=load_hashed(receipt);sr=load_hashed(SUP/"report.json")
            req(r["status"]=="PASS" and r["intake_report_hash"]==sr["report_hash"],"SUPPORT_RECEIPT_LINEAGE")
            for f in r["files"]:
                q=SUP/f["name"];req(q.resolve().is_relative_to(SUP.resolve()) and q.stat().st_size==f["bytes"],"SUPPORT_SIZE")
                verified.append(verify_cached(q,f["sha256"],previous))
            gap_path=W/"group9_canonical_post_intake_gate_20261202.json"
            if not gap_path.exists():
                result=subprocess.run([sys.executable,str(Path(__file__).with_name("group9_v3_release_gap_gate.py")),"--repo",str(a.repo),"--after-intake"],capture_output=True,text=True)
                (R/"post_intake_audit.log").write_text(result.stdout+"\n"+result.stderr,encoding="utf-8")
                req(result.returncode==0,"POST_INTAKE_AUDIT_FAILED")
            gap=load_hashed(gap_path)
            req(gap["verified_selected_support_report_hash"]==sr["report_hash"] and gap["verified_selected_support_receipt_hash"]==r["report_hash"],"POST_INTAKE_REPORT_DRIFT")
            checks["support"]={"state":"VERIFIED_SELECTED_INTAKE","report_hash":sr["report_hash"],"closure_gate":gap["status"],"closure_report_hash":gap["report_hash"]}
            blockers.append(gap["status"])
        elif state["task_state"]=="Running":
            checks["support"]={"state":"RUNNING","school_core_shards_complete":len(school),"school_core_shards_total":169,"pids":active("group9_v3_canonical_support.py"),"log_tail":log.splitlines()[-3:]}
        else:
            checks["support"]={"state":"BLOCKED_NO_COMPLETED_RECEIPT","task_result":state["task_result"],"log_tail":log.splitlines()[-10:]}
            blockers.append("canonical_support")
        catalog=V/"supplemental_boundary_catalog_20261205"
        catalog_log=W/"group9_supplemental_boundary_catalog_20261205.log"
        expected={(2023,"H1"):12503,(2023,"H4"):2747,(2023,"M15"):50221,(2024,"H1"):12467,(2024,"H4"):2705,(2024,"M15"):50114}
        counts={}
        lines=readlog(catalog_log).splitlines()
        phase="NOT_STARTED"
        for line in lines:
            if line.startswith("HASH_START "):phase="VERIFYING_INPUT"
            elif line.startswith("HASH_PASS "):phase="INPUT_VERIFIED"
            elif line.startswith(("CONTEXT_CHECKPOINT ","SCOPE_COMPLETE ")):
                fields=line.split();k=(int(fields[1]),fields[2]);n=int(fields[3])
                req(k in expected and 0<=n<=expected[k],"CATALOG_PROGRESS_SCOPE")
                counts[k]=max(counts.get(k,0),n);phase="PROCESSING_CONTEXTS"
            elif line.startswith("CATALOG_COMPLETE "):phase="RESULT_WRITTEN"
        total=sum(counts.values())
        old=prior.get("checks",{}).get("boundary_catalog",{})
        progress={"state":"NOT_STARTED","phase":phase,"contexts_confirmed":total,"contexts_total":sum(expected.values()),"scopes":[{"year":k[0],"timeframe":k[1],"complete":counts.get(k,0),"total":n} for k,n in expected.items()],"pilot_parity_pass_logged":"PILOT_12_CONTEXT_EXACT_PARITY=PASS" in lines,"task_state":state.get("catalog_task_state"),"task_result":state.get("catalog_task_result"),"log_tail":lines[-5:]}
        active_catalog=[w for w in workers if "group9_v3_supplemental_boundary_catalog.py" in w["CommandLine"]]
        if (catalog/"receipt.json").exists() and not active_catalog:
            rec=load_hashed(catalog/"receipt.json");cr=load_hashed(catalog/"report.json")
            req(rec["status"]=="PASS" and rec["report_hash_ref"]==cr["report_hash"] and cr["status"]=="PASS_FULL_SCOPE_COMPACT_CANDIDATE_BOUNDARY_CATALOG_ONLY" and cr["context_count"]==sum(expected.values()) and cr["pilot_exact_parity"] is True,"CATALOG_RECEIPT_LINEAGE")
            req(cr["support_report_hash"]==checks["support"]["report_hash"] and cr["pilot_report_hash"]==checks["supplemental_pilot"]["report_hash"],"CATALOG_PARENT_DRIFT")
            verified.append(verify_cached(catalog/"catalog.sqlite",rec["catalog_sha256"],previous))
            progress.update(state="VERIFIED_FULL_SCOPE_CANDIDATE",contexts_confirmed=cr["context_count"],report_hash=cr["report_hash"],receipt_hash=rec["report_hash"])
        elif active_catalog:
            progress["state"]="RUNNING";progress["workers"]=active_catalog
            age=max(0,int(time.time()-catalog_log.stat().st_mtime)) if catalog_log.exists() else None
            progress["seconds_since_log_update"]=age
            if prior.get("observed_at") and "contexts_confirmed" in old:
                elapsed=(datetime.datetime.now(datetime.timezone.utc)-datetime.datetime.fromisoformat(prior["observed_at"])).total_seconds()
                if elapsed>0:progress["contexts_per_minute_since_last_sample"]=round(max(0,total-old.get("contexts_confirmed",total))*60/elapsed,2)
            old_workers={w["ProcessId"]:w for w in old.get("workers",[])}
            deltas=[int(w["ReadTransferCount"])+int(w["WriteTransferCount"])-int(old_workers[w["ProcessId"]]["ReadTransferCount"])-int(old_workers[w["ProcessId"]]["WriteTransferCount"]) for w in active_catalog if w["ProcessId"] in old_workers]
            progress["io_bytes_since_previous_sample"]=sum(deltas) if deltas else None
            if age is not None and age>1800:
                progress["warning"]="NO_RECENT_CHECKPOINT_IO_STILL_ACTIVE" if any(x>0 for x in deltas) else "NO_RECENT_CHECKPOINT_REVIEW_REQUIRED"
        elif catalog_log.exists():
            progress["state"]="BLOCKED_NO_RUNNING_WORKER_OR_RECEIPT";blockers.append("boundary_catalog")
        checks["boundary_catalog"]=progress
        c=shutil.disk_usage("C:/").free;d=shutil.disk_usage("D:/").free
        if c<120*1024**3:blockers.append("C_FREE_BELOW_FROZEN_FLOOR")
        if d<20*1024**3:blockers.append("D_FREE_BELOW_WORKING_FLOOR")
        report={"status":"BLOCKED_REVIEW_REQUIRED" if blockers else "OBSERVING_ACTIVE_OR_VERIFIED_WORK","observed_at":datetime.datetime.now(datetime.timezone.utc).isoformat(),"task":state["task_state"],"checks":checks,"verified_files":verified,"operational_or_post_intake_blockers":blockers,"known_closure_gate":known["status"],"known_closure_gate_hash":known["report_hash"],"c_free_bytes":c,"d_free_bytes":d,"stage5_archive_lineage_checked":True,"group9_closed":False,"annual_execution_authorized":False,"group10_execution_authorized":False,"automatic_code_repair":False,"automatic_worker_restart":False}
        report["report_hash"]=stable(report);atomic_json(status_path,report)
        print(json.dumps(report,sort_keys=True),flush=True)
    finally:lock.close()
if __name__=="__main__":run()
