"""Materialize immutable Group9 initial-state shards from verified canonical roots.
These are reusable preparation artifacts, not final setup states or annual release.
Only root evidence and exact source identity links are persisted; no candidate MTF,
invalidation, READY, FAILED or MISSING decisions are admitted here.
"""
import argparse,collections,json,os,shutil,sqlite3,tempfile,time
from pathlib import Path
from contextlib import closing
from group9_real_root_inventory import stable,load_hashed,sha256_file,atomic_json,logical_fingerprint
from group9_causal_core import setup_id,evidence_id,transition
V=Path("D:/MoeBotVault/Group_9")
A=Path("C:/MoeBotWork/group9_base_shards_20261216")
O=V/"base_shards_20261216"
I=V/"canonical_inventory_20261128";E=V/"evidence_integration_20261207";S=V/"canonical_support_v3_20261202"
FST="G9_STRUCTURAL_PULLBACK_CONTINUATION";FWY="G9_WYCKOFF_RANGE_RESOLUTION";FICT="G9_ICT_LIQUIDITY_DELIVERY"
EXPECTED={FST:231814,FWY:361422,FICT:27893}
VERSION="G9-SSI-1.0.0"
def req(v,m):
    if not v:raise RuntimeError(m)
def log(*a):print(*a,flush=True)
def ro(p):
    c=sqlite3.connect(p.resolve().as_uri()+"?mode=ro&immutable=1",uri=True);c.row_factory=sqlite3.Row;return c
def attach(c,a,p):c.execute("ATTACH DATABASE ? AS "+a,(p.resolve().as_uri()+"?mode=ro&immutable=1",))
def disk():req(shutil.disk_usage("C:/").free>=120*1024**3+2500000000 and shutil.disk_usage("D:/").free>=30*1024**3+2500000000,"RESOURCE_FLOOR")
def verify():
    ir=load_hashed(I/"report.json");er=load_hashed(E/"report.json");et=load_hashed(E/"receipt.json");sr=load_hashed(S/"report.json");st=load_hashed(S/"transfer_receipt.json")
    req(ir["status"]=="PASS_CANONICAL_ROOT_SELECTION" and er["inventory_report_hash"]==ir["report_hash"]==sr["root_inventory_hash"] and er["support_report_hash"]==sr["report_hash"]==st["intake_report_hash"] and et["report_hash_ref"]==er["report_hash"] and et["status"]==st["status"]=="PASS","PARENTS")
    with closing(ro(I/"canonical_root_inventory.sqlite")) as c:
        req(logical_fingerprint(c)==ir["logical_sha256"],"INVENTORY_LOGICAL_HASH")
    req(sha256_file(E/"integration.sqlite")==et["db_sha256"],"INTEGRATION_HASH")
    sf=next(f for f in st["files"] if f["name"]=="support.sqlite")
    req(sha256_file(S/"support.sqlite")==sf["sha256"],"SUPPORT_HASH")
    log("PARENT_HASHES_PASS")
    return {"inventory":ir["report_hash"],"integration":er["report_hash"],"support":sr["report_hash"]}
def evidence(out,sid,root,src,component,method,mandatory=1):
    ev,av=int(src["event_time"]),int(src["availability_time"]);req(ev<=av,"SOURCE_CAUSALITY")
    eid=evidence_id(sid=sid,component=component,source_group=8,source_type=src["subject_type"],source_id=src["subject_id"])
    body={"evidence_id":eid,"setup_id":sid,"component_name":component,"mandatory":mandatory,"source_group":8,"source_type":src["subject_type"],"source_id":src["subject_id"],"source_definition_id":src["definition_id"],"source_direction":src["direction"],"source_event_time":ev,"source_availability_time":av,"observed_event_time":max(root["event_time"],ev),"observed_availability_time":max(root["availability"],av),"link_method":method,"details_json":json.dumps({"source_hash":src["row_hash"]},sort_keys=True,separators=(",",":"))}
    out.execute("INSERT INTO setup_component_evidence VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(eid,stable(body),*list(body.values())[1:]))
    return eid
def emit(out,src,r):
    f=r["family"];typ="narrative_hypothesis" if f==FST else "school_interpretation"
    req(typ==r["source_type"] and r["event_time"]<=r["availability"] and r["row_hash"]==r["source_row_hash"],"ROOT_PARITY")
    sid=setup_id(family=f,symbol=r["symbol"],timeframe=r["tf"],direction=r["direction"],root_subject_type=typ,root_subject_id=r["source_id"],definition_version=VERSION)
    b={"setup_id":sid,"setup_family":f,"root_subject_type":typ,"root_subject_id":r["source_id"],"root_definition_id":r["definition_id"],"symbol":r["symbol"],"timeframe":r["tf"],"direction":r["direction"],"origin_event_time":r["event_time"],"origin_availability_time":r["availability"],"current_state":"FORMING","state_event_time":r["event_time"],"state_availability_time":r["availability"],"definition_version":VERSION,"parent_lineage_hash":r["row_hash"],"features_json":'{"base_stage":"ROOT_INTAKE","terminal_state_unresolved":true}'}
    out.execute("INSERT INTO setup_instance VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(sid,stable(b),*list(b.values())[1:]))
    root={"subject_type":typ,"subject_id":r["source_id"],"definition_id":r["definition_id"],"direction":r["direction"],"event_time":r["event_time"],"availability_time":r["availability"],"row_hash":r["row_hash"]}
    components=["retracement","structure"] if f==FST else ["liquidity"] if f==FWY else ["liquidity","displacement"]
    ids=[evidence(out,sid,r,root,k,"ROOT") for k in components]
    t=transition(sid=sid,ordinal=0,from_state=None,to_state="FORMING",evidence=[{"id":x,"event_time":r["event_time"],"availability_time":r["availability"]} for x in ids],reason_code="ROOT_AVAILABLE")
    out.execute("INSERT INTO setup_transition VALUES(?,?,?,?,?,?,?,?,?,?,?)",(t["transition_id"],t["transition_hash"],sid,0,None,"FORMING",ids[0],t["event_time"],t["availability_time"],"ROOT_AVAILABLE",json.dumps({"evidence_ids":t["evidence_ids"]},separators=(",",":"))))
    if f==FWY:
        x=src.execute("SELECT s.* FROM integ.wyckoff_link w CROSS JOIN sup.subject s ON s.subject_id=w.context_id WHERE w.root_key=?",(r["root_key"],)).fetchone()
        req(x is not None and x["definition_id"]=="wyckoff_range_context" and x["dataset_year"]==r["year"] and x["timeframe"]==r["tf"] and x["symbol"]==r["symbol"],"WY_CONTEXT")
        evidence(out,sid,r,x,"context","DIRECT_REF")
    for x in src.execute("SELECT e.role,e.link_type,e.source_hash,e.availability,s.* FROM integ.evidence_link e CROSS JOIN sup.subject s ON s.subject_id=e.support_id WHERE e.root_key=? ORDER BY e.role,e.support_id",(r["root_key"],)):
        req(f==FST and x["row_hash"]==x["source_hash"] and x["availability"]==x["availability_time"] and x["dataset_year"]==r["year"] and x["timeframe"]==r["tf"] and x["symbol"]==r["symbol"] and x["direction"]==r["direction"],"EXACT_LINK")
        comp={"structure_context":"structure","confirmation":"confirmation"}[x["role"]]
        req(x["link_type"] in ("DIRECT_REF","SHARED_GROUP3_STATE"),"LINK_TYPE")
        evidence(out,sid,r,x,comp,"DIRECT_REF" if x["link_type"]=="DIRECT_REF" else "SHARED_UPSTREAM")
    return f
def rows(src,scope,limit=None):
    y,sym,tf,month=scope
    q="""SELECT r.*,i.source_type,i.source_row_hash FROM root_candidate i CROSS JOIN integ.root r ON r.root_key=i.root_key
         WHERE i.dataset_year=? AND i.symbol=? AND i.timeframe=? AND i.root_month=? ORDER BY i.root_key"""
    if limit:q+=" LIMIT "+str(limit)
    yield from src.execute(q,scope)
def build(src,schema,scope,path,pin,limit=None):
    counts=collections.Counter()
    with closing(sqlite3.connect(path)) as out:
        out.executescript(schema)
        out.execute("INSERT INTO shard_metadata VALUES('release_status','BASE_PREPARATION_ONLY')")
        out.execute("INSERT INTO shard_metadata VALUES('annual_execution_authorized','false')")
        out.execute("INSERT INTO shard_metadata VALUES('input_pin',?)",(pin,))
        out.execute("INSERT INTO shard_metadata VALUES('scope',?)",(json.dumps(scope,separators=(",",":")),))
        for r in rows(src,scope,limit):counts[emit(out,src,r)]+=1
        n=sum(counts.values());ev=out.execute("SELECT count(*) FROM setup_component_evidence").fetchone()[0]
        req(out.execute("SELECT count(*) FROM setup_transition WHERE to_state='FORMING'").fetchone()[0]==n and out.execute("PRAGMA foreign_key_check").fetchone() is None and out.execute("PRAGMA quick_check").fetchone()[0]=="ok","SHARD_INTEGRITY")
        req(out.execute("SELECT count(*) FROM setup_component_evidence WHERE source_event_time>source_availability_time OR observed_event_time>observed_availability_time").fetchone()[0]==0,"EVIDENCE_CAUSALITY")
        out.commit()
    req(path.stat().st_size<=2500000000,"HARD_SHARD_LIMIT")
    return n,ev,dict(counts)
def main():
    p=argparse.ArgumentParser();p.add_argument("--schema",type=Path,required=True);p.add_argument("--pilot",action="store_true");a=p.parse_args();disk();schema=a.schema.read_text(encoding="utf-8-sig");A.mkdir(parents=True,exist_ok=True)
    with closing(ro(I/"canonical_root_inventory.sqlite")) as src:
        attach(src,"integ",E/"integration.sqlite");attach(src,"sup",S/"support.sqlite")
        scopes=list(src.execute("SELECT dataset_year,symbol,timeframe,root_month,count(*) FROM root_candidate GROUP BY 1,2,3,4 ORDER BY 1,2,3,4"))
        req(sum(x[4] for x in scopes)==621129 and len(scopes)==166,"SCOPE_POPULATION")
        if a.pilot:
            with tempfile.TemporaryDirectory(dir=A) as tmp:
                for i,tf in enumerate(("H4","M1","M15")):
                    scope=tuple(next(x for x in scopes if x[2]==tf)[:4]);n,e,c=build(src,schema,scope,Path(tmp)/(str(i)+".sqlite"),"PILOT",100);log("PILOT_PASS",scope,n,e,c)
            return
        O.mkdir(parents=True,exist_ok=True)
        with closing(sqlite3.connect(A/"lock.sqlite",timeout=0)) as lock:
            lock.execute("BEGIN EXCLUSIVE")
            parent=verify();pin=stable([parent,sha256_file(a.schema),sha256_file(Path(__file__)),sha256_file(Path(__file__).with_name("group9_causal_core.py"))])
            receipts=[];total=collections.Counter()
            for row in scopes:
                scope=tuple(row[:4]);expected=row[4];tag=stable(scope)[:24];dest=O/(tag+".sqlite");receipt=O/(tag+".json");disk()
                if receipt.exists():
                    m=load_hashed(receipt);req(m["pin"]==pin and m["scope"]==list(scope) and m["roots"]==expected and dest.stat().st_size==m["bytes"] and sha256_file(dest)==m["sha256"],"RESUME_SHARD")
                else:
                    with tempfile.TemporaryDirectory(dir=A) as tmp:
                        path=Path(tmp)/"shard.sqlite";n,e,counts=build(src,schema,scope,path,pin)
                        req(n==expected,"ROOT_SCOPE_PARITY")
                        h=sha256_file(path);m={"status":"PASS","pin":pin,"scope":list(scope),"roots":n,"evidence_rows":e,"family_counts":counts,"bytes":path.stat().st_size,"sha256":h,"filename":dest.name,"annual_execution_authorized":False}
                        if dest.exists():req(sha256_file(dest)==h,"UNRECEIPTED_DEST_DRIFT")
                        else:
                            copying=O/(tag+".copying")
                            shutil.copy2(path,copying);req(sha256_file(copying)==h,"TRANSFER_HASH");os.replace(copying,dest)
                        m["report_hash"]=stable(m);atomic_json(receipt,m)
                    log("SHARD_PASS",scope,n,e,m["bytes"])
                receipts.append(m);total.update(m["family_counts"])
            req(dict(total)==EXPECTED,"FAMILY_POPULATION")
            report={"status":"PASS_REUSABLE_BASE_SHARDS_ONLY","parent_hashes":parent,"input_pin":pin,"root_count":sum(total.values()),"family_counts":dict(total),"shard_count":len(receipts),"evidence_rows":sum(m["evidence_rows"] for m in receipts),"total_raw_bytes":sum(m["bytes"] for m in receipts),"max_shard_bytes":max(m["bytes"] for m in receipts),"shards":receipts,"state":"FORMING_ONLY","limitations":"Only immutable roots and exact identity-linked evidence. Not final lifecycle, not production sizing, no supplemental MTF/invalidations admitted. Exact context links do not establish active context. C temporary files removed after verified transfer.","annual_execution_authorized":False,"group8_modified":False,"group9_closed":False}
            report["report_hash"]=stable(report);atomic_json(O/"report.json",report)
            rec={"status":"PASS","report_hash_ref":report["report_hash"],"annual_execution_authorized":False};rec["report_hash"]=stable(rec);atomic_json(O/"receipt.json",rec)
            log("BASE_SHARDS_COMPLETE",report["root_count"],report["shard_count"],report["evidence_rows"],report["total_raw_bytes"])
if __name__=="__main__":main()