#!/usr/bin/env python3
"""Local deterministic Group9 observer and one-time post-intake audit.
Never authorizes annual execution, launches a successor, or restarts a failed worker.
"""
import argparse,datetime,json,os,shutil,sqlite3,subprocess,sys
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
        previous=load_hashed(status_path).get("verified_files",[]) if status_path.exists() else []
        ps=r"""$ErrorActionPreference='Stop'; $t=Get-ScheduledTask -TaskName 'MoeBot-Group9-CanonicalSupportV3'; $i=Get-ScheduledTaskInfo -TaskName $t.TaskName; $p=@(Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object {$_.CommandLine -match 'group9_v3_canonical_support.py|group9_v3_wyckoff_exact_boundary_pilot.py|group9_v3_supplemental_2024_sources.py'} | Select-Object ProcessId,CommandLine); @{task_state=[string]$t.State;task_result=$i.LastTaskResult;workers=$p}|ConvertTo-Json -Compress -Depth 4"""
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
        c=shutil.disk_usage("C:/").free;d=shutil.disk_usage("D:/").free
        if c<120*1024**3:blockers.append("C_FREE_BELOW_FROZEN_FLOOR")
        if d<20*1024**3:blockers.append("D_FREE_BELOW_WORKING_FLOOR")
        report={"status":"BLOCKED_REVIEW_REQUIRED" if blockers else "OBSERVING_ACTIVE_OR_VERIFIED_WORK","observed_at":datetime.datetime.now(datetime.timezone.utc).isoformat(),"task":state["task_state"],"checks":checks,"verified_files":verified,"operational_or_post_intake_blockers":blockers,"known_closure_gate":known["status"],"known_closure_gate_hash":known["report_hash"],"c_free_bytes":c,"d_free_bytes":d,"stage5_archive_lineage_checked":True,"group9_closed":False,"annual_execution_authorized":False,"group10_execution_authorized":False,"automatic_code_repair":False,"automatic_worker_restart":False}
        report["report_hash"]=stable(report);atomic_json(status_path,report)
        print(json.dumps(report,sort_keys=True),flush=True)
    finally:lock.close()
if __name__=="__main__":run()
