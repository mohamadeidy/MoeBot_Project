#!/usr/bin/env python3
"""Read-only closure dependency decision for canonical V3, never an execution grant."""
import argparse, ast, json, sqlite3, subprocess, hashlib
from collections import Counter
from contextlib import closing
from pathlib import Path
from group9_real_root_inventory import load_hashed, stable, atomic_json, logical_fingerprint, sha256_file
from group9_required_evidence_coverage_gate import required_paths
W=Path("C:/MoeBotWork")
V=Path("D:/MoeBotVault/Group_9")
I=V/"canonical_inventory_20261128"
S=V/"canonical_support_v3_20261202"
D=("wyckoff_sign_of_strength","wyckoff_sign_of_weakness","wyckoff_last_point_of_support","wyckoff_last_point_of_supply")
def req(x,msg):
    if not x:raise RuntimeError(msg)
def openro(p):return sqlite3.connect(p.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)
def core_deferred(repo,commit):
    path="MoeBot_Trading_System/Group_8/code/group8_annual_core_driver.py"
    source=subprocess.check_output(["git","-C",str(repo),"show",commit+":"+path])
    node=ast.parse(source.decode("utf-8"))
    constants={}
    for n in node.body:
        if isinstance(n,ast.Assign):
            for t in n.targets:
                if isinstance(t,ast.Name) and t.id in ("CORE_INTERPRETATION_DEFINITIONS","PA7_DERIVED_DEFINITIONS"):
                    constants[t.id]=ast.literal_eval(n.value)
    req(set(D)<=constants["PA7_DERIVED_DEFINITIONS"] and not set(D)&constants["CORE_INTERPRETATION_DEFINITIONS"],"DEFERRED_PROOF_FAIL")
    return {"commit":commit,"source_path":path,"source_sha256":hashlib.sha256(source).hexdigest(),
            "deferred_definitions":sorted(constants["PA7_DERIVED_DEFINITIONS"])}
def main():
    p=argparse.ArgumentParser();p.add_argument("--repo",type=Path,required=True);p.add_argument("--after-intake",action="store_true");a=p.parse_args()
    cp=load_hashed(W/"group8_checkpoint3.json")
    closure=load_hashed(W/"group8_v3_oos_2024/group8_closure.json")
    req(cp["status"]=="PASS" and cp["officially_closed"] and closure["closure_hash"]==cp["group8_closure_hash"] and closure["consumption_policy"]["do_not_rebuild_group8_semantics"],"FROZEN_CLOSURE")
    proof=core_deferred(a.repo,cp["validated_commit"])
    reg=load_hashed(a.repo/"MoeBot_Trading_System/Group_9/01_DEFINITION_REGISTRY.json")
    inv=load_hashed(I/"report.json")
    req(inv["status"]=="PASS_CANONICAL_ROOT_SELECTION","INVENTORY_STATUS")
    with closing(openro(I/"canonical_root_inventory.sqlite")) as c:
        req(logical_fingerprint(c)==inv["logical_sha256"],"INVENTORY_LOGICAL_DRIFT")
        roots=list(c.execute("SELECT dataset_year,setup_family,definition_id,count(*) FROM root_candidate GROUP BY 1,2,3 ORDER BY 1,2,3"))
        scopes=list(c.execute("SELECT dataset_year,symbol,timeframe,root_month,count(*) FROM root_candidate GROUP BY 1,2,3,4 ORDER BY 1,2,3,4"))
    req(sum(x[3] for x in roots)==inv["root_count"],"INVENTORY_TOTAL")
    source={}
    for year,base,a6,a7,annual in (
        (2023,W,"group8_v3_stage6_release.json","group8_v3_stage7_union_report.json","group8_v3_annual_2023_manifest.json"),
        (2024,W/"group8_v3_oos_2024","stage6_release.json","stage7_union.json","annual_2024_oos_manifest.json")):
        am=load_hashed(base/annual);rel=load_hashed(base/a6);u7=load_hashed(base/a7)
        req(am["manifest_hash"]==cp["annual_2023_manifest_hash" if year==2023 else "annual_2024_oos_manifest_hash"],"ANNUAL_LINEAGE")
        req(rel["release_hash"]==am["stage6"]["release_hash"] and u7["report_hash"]==cp["union_report_hashes"][f"stage7_{year}"],"STAGE_LINEAGE")
        req(rel["status"]==u7["status"]=="PASS","STAGE_STATUS")
        counts=Counter()
        for sh in rel["shards"]:
            m=load_hashed(Path(sh["manifest"]))
            req(m["manifest_hash"]==sh["manifest_hash"] and m["sha256"]==sh["sha256"] and m["year"]==year,"ST6_MANIFEST")
            counts.update(m["definition_coverage"])
        req(sum(counts.values())==am["stage6"]["table_row_counts"]["school_interpretation"],"ST6_COVERAGE")
        cov7=u7["definition_coverage"]
        req(not any(counts[x] or cov7.get(x,0) for x in D),"DEFERRED_OUTPUT_PRESENT_REVIEW")
        source[str(year)]={"annual_manifest_hash":am["manifest_hash"],"stage6_counts":dict(counts),"stage7_counts":cov7,
            "stage5_role":am["stage5"].get("role","stage5_annual_manifest_boundary"),"derived_rows_in_stage6_stage7":{x:0 for x in D}}
    failures=[]
    for year,family,definition,n in roots:
        for role,names in required_paths(reg["setup_families"][family])[definition]:
            if set(names)<=set(D):
                failures.append({"year":year,"family":family,"root_definition":definition,"root_count":n,"required_role":role,"deferred_definitions":names})
    affected=sum(n for y,f,d,n in roots if f=="G9_WYCKOFF_RANGE_RESOLUTION")
    report={"status":"BLOCKED_CANONICAL_RELEASE_DEFERRED_REQUIRED_EVIDENCE",
        "checkpoint3_hash":cp["report_hash"],"group8_closure_hash":closure["closure_hash"],
        "canonical_inventory_hash":inv["report_hash"],"registry_hash":reg["registry_hash"],"root_count":inv["root_count"],
        "affected_wyckoff_roots":affected,"root_counts":roots,"scope_count":len(scopes),"largest_scope_roots":max(x[4] for x in scopes),
        "source_coverage":source,"deferred_core_source_proof":proof,"mandatory_role_failures":failures,
        "other_required_lifecycle_and_mtf_coverage_unverified":True,
        "semantic_or_predecessor_amendment_required_before_derived_reconstruction":True,
        "annual_execution_authorized":False,"group9_closed":False,"group10_execution_authorized":False,
        "group8_modified":False,"outcome_data_accessed":False}
    if a.after_intake:
        receipt=load_hashed(S/"transfer_receipt.json");sr=load_hashed(S/"report.json")
        req(receipt["status"]=="PASS" and receipt["intake_report_hash"]==sr["report_hash"] and sr["root_inventory_hash"]==inv["report_hash"],"SUPPORT_RECEIPT_LINEAGE")
        for f in receipt["files"]:
            q=S/f["name"];req(q.stat().st_size==f["bytes"] and sha256_file(q)==f["sha256"],"SUPPORT_FILE_DRIFT")
        report["verified_selected_support_report_hash"]=sr["report_hash"]
        report["verified_selected_support_receipt_hash"]=receipt["report_hash"]
        report["selected_support_counts"]=sr["counts"]
    report["report_hash"]=stable(report)
    out=W/("group9_canonical_post_intake_gate_20261202.json" if a.after_intake else "group9_canonical_release_gap_20261202.json")
    atomic_json(out,report)
    print("GATE="+report["status"],flush=True);print("AFFECTED_ROOTS="+str(affected),flush=True);print("SCOPE_COUNT="+str(len(scopes)),flush=True);print("REPORT="+str(out),flush=True)
if __name__=="__main__":main()
