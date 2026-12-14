"""Full compact-window coverage certificate and worst-root streaming equivalence.
Research only; does not authorize supplemental Group8 relations or annual states.
"""
import argparse,bisect,collections,hashlib,json,shutil,sqlite3,time
from contextlib import closing
from pathlib import Path
from group9_real_root_inventory import stable,load_hashed,sha256_file,atomic_json
from group9_v3_compact_premium_reader import Reader,logical_row
from group9_v3_frozen_schema_pilot import premium_row,ro
V=Path("D:/MoeBotVault/Group_9")
P=V/"premium_discount_index_20261208";I=V/"evidence_integration_20261207"
L=V/"resolution_ledger_20261214";O=V/"compact_handoff_certificate_20261214"
TF={"M1":60,"M5":300,"M15":900,"M30":1800,"H1":3600,"H4":14400,"D1":86400}
F="G9_ICT_LIQUIDITY_DELIVERY"
def req(v,m):
    if not v:raise RuntimeError(m)
def log(*a):print(*a,flush=True)
def verify(p,name):
    r=load_hashed(p/"report.json");t=load_hashed(p/"receipt.json")
    req(t["status"]=="PASS" and t["report_hash_ref"]==r["report_hash"],"LINEAGE")
    req(sha256_file(p/name)==t["db_sha256"],"INPUT_HASH")
    return r,t["db_sha256"]
def scope_axis(idx,y,tf):
    bars=list(idx.execute("SELECT ordinal,event_time,availability,active_ranges FROM bar_axis WHERE year=? AND tf=? ORDER BY ordinal",(y,tf)))
    diff=[0]*(len(bars)+1);ranges=0
    for lo,hi,rav in idx.execute("SELECT first_ordinal,last_ordinal,range_av FROM range_locator WHERE year=? AND tf=?",(y,tf)):
        req(0<=lo<=hi<len(bars) and rav<=bars[lo][2],"RANGE_INTERVAL")
        diff[lo]+=1;diff[hi+1]-=1;ranges+=1
    n=0;ts=[];prefix=[0]
    for i,(ordinal,ev,av,active) in enumerate(bars):
        n+=diff[i];req(ordinal==i and n==active and ev<=av and (not ts or ev>ts[-1]),"BAR_SWEEP_PARITY")
        ts.append(ev);prefix.append(prefix[-1]+n)
    req(n+diff[-1]==0,"RANGE_BALANCE")
    log("AXIS_PARITY",y,tf,ranges,len(bars),prefix[-1]);return ts,prefix,ranges
def window_audit(idx,integ,ledger=None):
    axes={(y,tf):scope_axis(idx,y,tf) for y in (2023,2024) for tf in ("H1","H4","M15")}
    total=0;n=0;nw=0;largest=(0,"");h=hashlib.sha256()
    for r in integ.execute("SELECT root_key,year,tf,event_time FROM root WHERE family=? ORDER BY root_key",(F,)):
        rk,y,tf,ev=r;want={}
        for st in ("H1","H4","M15"):
            if st==tf:continue
            ts,ps,_=axes[y,st];w=2*max(TF[tf],TF[st]);lo=bisect.bisect_left(ts,ev-w);hi=bisect.bisect_right(ts,ev+w);cnt=ps[hi]-ps[lo]
            if cnt:want[st]=(y,lo,hi-1,cnt)
        got={w[0]:tuple(w[1:]) for w in idx.execute("SELECT support_tf,year,first_ordinal,last_ordinal,represented_rows FROM ict_optional_window WHERE root_key=?",(rk,))}
        req(want==got,"WINDOW_MEMBERSHIP:"+rk)
        count=sum(v[-1] for v in want.values())
        if ledger is not None:req(ledger.execute("SELECT optional_premium_count FROM resolution WHERE root_key=?",(rk,)).fetchone()[0]==count,"LEDGER_WEIGHT")
        h.update(json.dumps([rk,sorted(want.items())],separators=(",",":")).encode()+b"\n");total+=count;n+=1;nw+=len(want)
        largest=max(largest,(count,rk))
    req(n==27893 and nw==idx.execute("SELECT count(*) FROM ict_optional_window").fetchone()[0] and total==1401765005,"GLOBAL_COUNTS")
    log("ALL_WINDOWS_PASS",n,nw,total,h.hexdigest())
    return {"roots":n,"windows":nw,"represented_rows":total,"window_fingerprint":h.hexdigest(),"largest_root_rows":largest[0],"largest_root_key":largest[1]}
def independent(idx,rd):
    for w in rd.windows:
        q="""SELECT b.ordinal,b.bar_id,b.event_time,b.availability,b.close,r.range_id,r.range_av,r.lower,r.upper
          FROM bar_axis b CROSS JOIN range_locator r ON r.year=b.year AND r.tf=b.tf AND r.first_ordinal<=b.ordinal AND r.last_ordinal>=b.ordinal
          WHERE b.year=? AND b.tf=? AND b.ordinal BETWEEN ? AND ? ORDER BY b.ordinal,r.range_id"""
        for _,bar,ev,av,close,rid,rav,lower,upper in idx.execute(q,(w["year"],w["support_tf"],w["first_ordinal"],w["last_ordinal"])):
            yield logical_row(rd.root,rd.sid,premium_row((rid,rav,lower,upper),(bar,ev,av,close),w["support_tf"]))
def stream(idx,integ,rk,pin,limit,cap=None):
    rd=Reader(idx,integ,rk,pin);expected=independent(idx,rd);h=hashlib.sha256();cursor=None;n=0;started=time.monotonic()
    while True:
        page,cursor=rd.page(cursor,limit)
        for row in page:
            req(row==next(expected,None),"STREAM_ROW_PARITY")
            h.update(json.dumps(row,separators=(",",":")).encode()+b"\n");n+=1
            if n%250000==0:log("STREAM_PROGRESS",n,rd.count())
            if cap is not None and n>=cap:return {"rows":n,"bounded":True}
        if cursor is None:break
    req(next(expected,None) is None and n==rd.count(),"STREAM_COMPLETE")
    return {"rows":n,"page_size":limit,"logical_stream_sha256":h.hexdigest(),"elapsed_seconds":round(time.monotonic()-started,3),"bounded":False}
def main():
    a=argparse.ArgumentParser();a.add_argument("--pilot",action="store_true");a.add_argument("--g10-contract",type=Path,required=True);a.parse_args()
    a=a.parse_args()
    req(shutil.disk_usage("C:/").free>=120*1024**3 and shutil.disk_usage("D:/").free>=30*1024**3,"DISK_FLOOR")
    g=json.loads(a.g10_contract.read_text(encoding="utf-8-sig"))
    req("GROUP9_OFFICIALLY_CLOSED" in g["required_gates"] and "Group9 setup_instance" in g["required_inputs"] and "Group9 setup_transition" in g["required_inputs"],"GROUP10_INPUT_CONTRACT")
    req(not any("setup_component_evidence" in x for x in g["required_inputs"]),"GROUP10_OPTIONAL_TABLE_REQUIRED")
    with closing(ro(P/"index.sqlite")) as idx,closing(ro(I/"integration.sqlite")) as integ:
        if a.pilot:
            pin=load_hashed(P/"receipt.json")["db_sha256"]
            k=idx.execute("SELECT root_key FROM ict_optional_window GROUP BY root_key HAVING sum(represented_rows) BETWEEN 20 AND 500 ORDER BY root_key LIMIT 1").fetchone()[0]
            log("PILOT_PASS",stream(idx,integ,k,pin,17));return
        if (O/"receipt.json").exists():
            r=load_hashed(O/"receipt.json");req(r["report_hash_ref"]==load_hashed(O/"report.json")["report_hash"],"ALREADY_COMPLETE_HASH");log("ALREADY_COMPLETE");return
        pr,pin=verify(P,"index.sqlite");ir,ih=verify(I,"integration.sqlite");lr,lh=verify(L,"resolution.sqlite")
        req(pr["integration_report_hash"]==ir["report_hash"]==lr["parent_hashes"]["integ"] and lr["parent_hashes"]["pd"]==pr["report_hash"],"PARENT_LINEAGE")
        with closing(ro(L/"resolution.sqlite")) as ledger:
            wa=window_audit(idx,integ,ledger)
        result=stream(idx,integ,wa["largest_root_key"],pin,8192)
        req(result["rows"]==wa["largest_root_rows"],"HEAVY_ROOT_PARITY")
    report={"status":"PASS_COMPACT_PHYSICAL_CERTIFICATE_NON_RELEASE","resolution_report_hash":lr["report_hash"],"premium_index_report_hash":pr["report_hash"],"group10_draft_contract_sha256":sha256_file(a.g10_contract),"all_window_audit":wa,"largest_root_stream":result,"group10_required_inputs_compatible_at_contract_level":True,"group10_runtime_integration_tested":False,"formal_physical_handoff_authorized":False,"official_supplemental_release_authorized":False,"annual_execution_authorized":False,"group9_closed":False,"group8_modified":False,"blockers":["Official supplemental evidence admission, especially exact Wyckoff sign/last-point identities and authoritative invalidations","Formal physical handoff approval and global logical fingerprint convention","Production resolver finalization, sizing and annual execution preflight"],"limitation":"Full structural window parity and complete streaming parity for largest root, not a full global row hash. Candidate MTF relations only. Group10 compatibility checked against its draft required inputs, not execution."}
    report["report_hash"]=stable(report);O.mkdir(parents=True,exist_ok=True);atomic_json(O/"report.json",report)
    t={"status":"PASS","report_hash_ref":report["report_hash"],"annual_execution_authorized":False};t["report_hash"]=stable(t);atomic_json(O/"receipt.json",t);log("CERTIFICATE_COMPLETE",json.dumps(report,sort_keys=True))
if __name__=="__main__":main()