#!/usr/bin/env python3
"""Frozen-schema, non-release pilot and exact premium/discount source-identity reader."""
import argparse,collections,hashlib,json,os,shutil,sqlite3,subprocess,time,tempfile
from pathlib import Path
from contextlib import closing
from group9_real_root_inventory import stable,load_hashed,sha256_file,atomic_json
from group9_causal_core import setup_id,evidence_id,transition
V=Path("D:/MoeBotVault/Group_9")
A=Path("D:/MoeBotData/group9_scratch/frozen_schema_pilot_20261209")
O=V/"frozen_schema_pilot_20261209"
Z=Path("C:/MoeBotActive/tools/zstd/zstd-v1.5.7-win64/zstd.exe")
I=V/"evidence_integration_20261207";P=V/"premium_discount_index_20261208"
B=V/"candidate_adapter_benchmark_20261208";S=V/"canonical_support_v3_20261202"
Y=V/"wyckoff_lifecycle_20261208";L=V/"supplemental_lifecycle_mtf_20261207"
FST="G9_STRUCTURAL_PULLBACK_CONTINUATION";FWY="G9_WYCKOFF_RANGE_RESOLUTION";FICT="G9_ICT_LIQUIDITY_DELIVERY"
VERSION="G9-SSI-1.0.0"
def req(v,m):
    if not v:raise RuntimeError(m)
def log(*v):print(*v,flush=True)
def disk():
    req(shutil.disk_usage("C:/").free>=120*1024**3,"C_FLOOR")
    req(shutil.disk_usage("D:/").free>=30*1024**3,"D_FLOOR")
def ro(p):
    c=sqlite3.connect(p.resolve().as_uri()+"?mode=ro&immutable=1",uri=True);c.row_factory=sqlite3.Row;return c
def attach(c,a,p):c.execute("ATTACH DATABASE ? AS "+a,(p.resolve().as_uri()+"?mode=ro&immutable=1",))
def verify(folder,name,key="db_sha256"):
    r=load_hashed(folder/"report.json");t=load_hashed(folder/"receipt.json")
    req(t["report_hash_ref"]==r["report_hash"] and t["status"]=="PASS","LINEAGE:"+folder.name)
    p=folder/name;log("VERIFY_START",p.name,folder.name);req(sha256_file(p)==t[key],"HASH:"+folder.name);return r
def ref(group,typ,id,av,event=None,tf=None):
    return {"source_group":group,"source_type":typ,"source_id":str(id),"availability_time":int(av),"event_time":event,"timeframe":tf,"relation_type":"mandatory_evidence","details":{}}
def premium_row(r,b,tf):
    """Reproduce original ICT3.1 identity using exact range/bar tuple, never nearest matching."""
    rid,rav,lower,upper=r
    bar,ev,av,close=b
    midpoint=(lower+upper)/2.0
    label="discount" if close<midpoint else "premium" if close>midpoint else "equilibrium"
    refs=[ref("group8","price_action_pattern_candidate",rid,rav),ref("source","bars",bar,av,ev,tf)]
    creation={"definition_id":"ict_premium_discount_context","school":"ict_smc","symbol":"XAUUSD_","timeframe":tf,"direction":"neutral","event_time":ev,"confirmation_time":ev,"availability_time":max(rav,av),"mandatory_evidence_complete":True,"ambiguous":False,"supporting_evidence_count":2,"conflicting_evidence_count":0,"evidence_strength":{"location":label,"midpoint":midpoint,"close":close},"upstream_refs":refs,"reasons":[label],"engine_version":"0.8.0","schema_version":"8.0.0","config_id":"cfg8_0e5a4dc3394efff2d2d54c20b0a93fba66b6ddd3d8e8a28a70292e6bb5755ded"}
    h=stable(creation)
    return {"subject_id":"g8i_"+h,"row_hash":h,"subject_type":"school_interpretation","definition_id":creation["definition_id"],"symbol":"XAUUSD_","timeframe":tf,"direction":"neutral","event_time":ev,"availability_time":creation["availability_time"],"upstream_refs":refs,"evidence_strength":creation["evidence_strength"],"reasons":[label]}
def parity(c,year,tf):
    shards=list(c.execute("SELECT * FROM official_shard WHERE year=? AND tf=? ORDER BY ordinal",(year,tf)))
    sh=min(shards,key=lambda s:Path(s["archive"]).stat().st_size)
    p=Path(sh["archive"]);req(sha256_file(p)==sh["compressed_hash"],"ARCHIVE_HASH")
    rs={r["range_id"]:r for r in c.execute("SELECT * FROM range_locator WHERE year=? AND shard_ordinal=?",(year,sh["ordinal"]))}
    bs={r["bar_id"]:r for r in c.execute("SELECT * FROM bar_axis WHERE year=? AND tf=?",(year,tf))}
    with tempfile.TemporaryDirectory(dir=A) as tmp:
        raw=Path(tmp)/"source.sqlite";subprocess.run([str(Z),"-q","-d","-f",str(p),"-o",str(raw)],check=True)
        req(sha256_file(raw)==sh["raw_hash"],"RAW_HASH")
        n=0
        with closing(ro(raw)) as db:
            for x in db.execute("SELECT * FROM school_interpretation"):
                refs=json.loads(x["upstream_refs_json"]);rr=rs[refs[0]["source_id"]];bb=bs[int(refs[1]["source_id"])]
                req(rr["first_ordinal"]<=bb["ordinal"]<=rr["last_ordinal"],"LOCATOR_MEMBERSHIP")
                calc=premium_row((rr["range_id"],rr["range_av"],rr["lower"],rr["upper"]),(bb["bar_id"],bb["event_time"],bb["availability"],bb["close"]),tf)
                req(calc["subject_id"]==x["interpretation_id"] and calc["row_hash"]==x["interpretation_hash"] and calc["upstream_refs"]==refs and calc["evidence_strength"]==json.loads(x["evidence_strength_json"]) and calc["reasons"]==json.loads(x["reasons_json"]),"EXACT_ID_HASH_PARITY")
                n+=1
        req(n==sh["expected_rows"],"ARCHIVE_COUNT")
    log("PREMIUM_ID_PARITY_PASS",year,tf,n);return [year,tf,n,sh["ordinal"]]
def add_evidence(c,sid,src,comp,method,mandatory,root):
    ev=int(src["event_time"]);av=int(src["availability_time"])
    req(ev<=av,"EVIDENCE_CAUSALITY")
    eid=evidence_id(sid=sid,component=comp,source_group=8,source_type=src["subject_type"],source_id=src["subject_id"])
    details={"source_hash":src["row_hash"]}
    obs_av=max(root["availability"],av);obs_ev=max(root["event_time"],ev)
    body={"evidence_id":eid,"setup_id":sid,"component_name":comp,"mandatory":int(mandatory),"source_group":8,"source_type":src["subject_type"],"source_id":src["subject_id"],"source_definition_id":src["definition_id"],"source_direction":src["direction"],"source_event_time":ev,"source_availability_time":av,"observed_event_time":obs_ev,"observed_availability_time":obs_av,"link_method":method,"details_json":json.dumps(details,sort_keys=True,separators=(",",":"))}
    c.execute("INSERT OR IGNORE INTO setup_component_evidence VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(eid,stable(body),*list(body.values())[1:]))
    return eid
def emit_root(c,root,sid):
    f=root["family"];typ="narrative_hypothesis" if f==FST else "school_interpretation"
    req(sid==setup_id(family=f,symbol=root["symbol"],timeframe=root["tf"],direction=root["direction"],root_subject_type=typ,root_subject_id=root["source_id"],definition_version=VERSION),"SETUP_ID")
    features=json.dumps({"bounded_pilot":True,"terminal_state_unresolved":True},sort_keys=True,separators=(",",":"))
    b={"setup_id":sid,"setup_family":f,"root_subject_type":typ,"root_subject_id":root["source_id"],"root_definition_id":root["definition_id"],"symbol":root["symbol"],"timeframe":root["tf"],"direction":root["direction"],"origin_event_time":root["event_time"],"origin_availability_time":root["availability"],"current_state":"FORMING","state_event_time":root["event_time"],"state_availability_time":root["availability"],"definition_version":VERSION,"parent_lineage_hash":root["row_hash"],"features_json":features}
    c.execute("INSERT INTO setup_instance VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(sid,stable(b),*list(b.values())[1:]))
    rsrc={"subject_id":root["source_id"],"subject_type":typ,"definition_id":root["definition_id"],"direction":root["direction"],"event_time":root["event_time"],"availability_time":root["availability"],"row_hash":root["row_hash"]}
    comps=["retracement","structure"] if f==FST else ["liquidity"] if f==FWY else ["liquidity","displacement"]
    eids=[add_evidence(c,sid,rsrc,k,"ROOT",1,root) for k in comps]
    t=transition(sid=sid,ordinal=0,from_state=None,to_state="FORMING",evidence=[{"id":eid,"event_time":root["event_time"],"availability_time":root["availability"]} for eid in eids],reason_code="ROOT_AVAILABLE")
    c.execute("INSERT INTO setup_transition VALUES(?,?,?,?,?,?,?,?,?,?,?)",(t["transition_id"],t["transition_hash"],sid,0,None,"FORMING",eids[0],t["event_time"],t["availability_time"],"ROOT_AVAILABLE",json.dumps({"evidence_ids":t["evidence_ids"]},separators=(",",":"))))
def kernel_test():
    e=[{"id":"root","event_time":10,"availability_time":11}]
    t=transition(sid="test",ordinal=0,from_state=None,to_state="FORMING",evidence=e,reason_code="ROOT_AVAILABLE")
    req(t["availability_time"]==11,"ROOT_AV")
    t=transition(sid="test",ordinal=1,from_state="FORMING",to_state="READY",evidence=e+[{"id":"support","event_time":12,"availability_time":15}],reason_code="TEST_ONLY")
    req(t["availability_time"]==15,"MAX_AV")
    try:transition(sid="test",ordinal=2,from_state="MISSING",to_state="READY",evidence=e,reason_code="FORBIDDEN")
    except ValueError:pass
    else:raise RuntimeError("TERMINAL_TRANSITION")
    log("KERNEL_TEST_PASS")
def main():
    ap=argparse.ArgumentParser();ap.add_argument("--schema",type=Path,required=True);ap.add_argument("--pilot",action="store_true");a=ap.parse_args();kernel_test();disk();A.mkdir(parents=True,exist_ok=True)
    if a.pilot:
        with closing(ro(P/"index.sqlite")) as c:parity(c,2024,"H4")
        with closing(sqlite3.connect(":memory:")) as c,closing(ro(I/"integration.sqlite")) as src:
            c.executescript(a.schema.read_text(encoding="utf-8-sig"))
            r=dict(src.execute("SELECT * FROM root LIMIT 1").fetchone())
            typ="narrative_hypothesis" if r["family"]==FST else "school_interpretation"
            sid=setup_id(family=r["family"],symbol=r["symbol"],timeframe=r["tf"],direction=r["direction"],root_subject_type=typ,root_subject_id=r["source_id"],definition_version=VERSION)
            emit_root(c,r,sid);req(c.execute("PRAGMA foreign_key_check").fetchone() is None,"FK")
        log("FROZEN_SCHEMA_PILOT_PASS");return
    with closing(sqlite3.connect(A/"lock.sqlite",timeout=0)) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        if (O/"receipt.json").exists():
            r=load_hashed(O/"receipt.json");req(sha256_file(O/"pilot.sqlite")==r["db_sha256"],"OUTPUT_HASH");log("ALREADY_COMPLETE");return
        p=A/"pilot.sqlite";req(not p.exists(),"PARTIAL_PILOT_REVIEW_REQUIRED");started=time.monotonic()
        pr=verify(P,"index.sqlite");br=verify(B,"sample.sqlite");ir=verify(I,"integration.sqlite");yr=verify(Y,"lifecycle.sqlite");lr=verify(L,"supplemental.sqlite")
        req(pr["benchmark_report_hash"]==br["report_hash"] and br["parent_hashes"]["integ"]==ir["report_hash"] and yr["integration_report_hash"]==lr["integration_report_hash"]==ir["report_hash"],"PARENT_CHAIN")
        sr=load_hashed(S/"report.json");st=load_hashed(S/"transfer_receipt.json");sf=next(x for x in st["files"] if x["name"]=="support.sqlite")
        req(sr["report_hash"]==st["intake_report_hash"]==ir["support_report_hash"] and sha256_file(S/"support.sqlite")==sf["sha256"],"SUPPORT_LINEAGE")
        checks=[]
        with closing(ro(P/"index.sqlite")) as c:
            for y in (2023,2024):
                for tf in ("H4","H1","M15"):checks.append(parity(c,y,tf));disk()
        with closing(sqlite3.connect(p.as_uri(),uri=True)) as c:
            c.row_factory=sqlite3.Row;c.executescript(a.schema.read_text(encoding="utf-8-sig"));attach(c,"integ",I/"integration.sqlite");attach(c,"sample",B/"sample.sqlite");attach(c,"sup",S/"support.sqlite")
            c.execute("INSERT INTO shard_metadata VALUES('release_status','BOUNDED_NON_AUTHORITATIVE_PILOT')")
            c.execute("INSERT INTO shard_metadata VALUES('annual_execution_authorized','false')")
            c.execute("INSERT INTO shard_metadata VALUES('integration_report_hash',?)",(ir["report_hash"],))
            counts=collections.Counter()
            for row in c.execute("SELECT s.setup_id,r.* FROM sample.sample_root s CROSS JOIN integ.root r ON r.root_key=s.root_key WHERE s.materialized=1 ORDER BY s.setup_id"):
                root=dict(row);sid=root.pop("setup_id");emit_root(c,root,sid);counts[root["family"]]+=1
                if root["family"]==FWY:
                    ctx=c.execute("SELECT s.* FROM integ.wyckoff_link w CROSS JOIN sup.subject s ON s.subject_id=w.context_id WHERE w.root_key=?",(root["root_key"],)).fetchone()
                    req(ctx is not None and ctx["definition_id"]=="wyckoff_range_context","EXACT_CONTEXT")
                    add_evidence(c,sid,ctx,"context","DIRECT_REF",1,root)
                for link in c.execute("SELECT e.*,s.* FROM integ.evidence_link e CROSS JOIN sup.subject s ON s.subject_id=e.support_id WHERE e.root_key=?",(root["root_key"],)):
                    req(link["source_hash"]==link["row_hash"] and link["availability"]==link["availability_time"] and link["timeframe"]==root["tf"] and link["dataset_year"]==root["year"],"EXACT_SUPPORT")
                    comp={"structure_context":"structure","confirmation":"confirmation"}.get(link["role"])
                    if comp:add_evidence(c,sid,link,comp,"DIRECT_REF" if link["link_type"]=="DIRECT_REF" else "SHARED_UPSTREAM",1,root)
            req(sum(counts.values())==br["materialized_roots"],"SAMPLE_COVERAGE")
            req(c.execute("PRAGMA foreign_key_check").fetchone() is None and c.execute("PRAGMA main.quick_check").fetchone()[0]=="ok","INTEGRITY")
            req(c.execute("SELECT count(*) FROM setup_component_evidence WHERE source_event_time>source_availability_time OR observed_event_time>observed_availability_time").fetchone()[0]==0,"CAUSALITY")
            n=c.execute("SELECT count(*) FROM setup_component_evidence").fetchone()[0];c.commit()
        # The frozen schema pilot never emits READY/FAILED/MISSING from supplemental candidates.
        h=sha256_file(p);O.mkdir(parents=True,exist_ok=True);dest=O/"pilot.sqlite";tmp=O/"pilot.sqlite.copying";shutil.copy2(p,tmp);req(sha256_file(tmp)==h,"COPY_HASH");os.replace(tmp,dest)
        report={"status":"PASS_BOUNDED_FROZEN_SCHEMA_AND_PREMIUM_IDENTITY_PARITY_ONLY","benchmark_report_hash":br["report_hash"],"premium_index_report_hash":pr["report_hash"],"integration_report_hash":ir["report_hash"],"schema_sha256":sha256_file(a.schema),"premium_archive_checks":checks,"premium_exact_id_hash_rows_verified":sum(x[2] for x in checks),"sample_roots":dict(counts),"sample_component_rows":n,"sample_db_bytes":p.stat().st_size,"elapsed_seconds":round(time.monotonic()-started,3),"states_emitted":"FORMING_ONLY_BOUNDED_PILOT","blockers":["supplemental Group8 invalidations and explicit MTF relations not officially authorized","complete terminal semantics and source identity coverage unproven","full production sizing including optional premium relations outstanding","transition hash convention requires final reconciliation against legacy benchmark"],"annual_execution_authorized":False,"group9_closed":False,"group8_modified":False}
        report["report_hash"]=stable(report);atomic_json(O/"report.json",report)
        rec={"status":"PASS","report_hash_ref":report["report_hash"],"db_sha256":h,"annual_execution_authorized":False};rec["report_hash"]=stable(rec);atomic_json(O/"receipt.json",rec);log("FROZEN_SCHEMA_COMPLETE",json.dumps(report,sort_keys=True))
if __name__=="__main__":main()
