"""Build a separate supplemental source layer with immutable new IDs.
Existing interval/axis inputs remain lossless compact backing stores. Not a
Group8 publication, annual execution authorization, or final Group9 state release.
"""
import argparse,collections,hashlib,json,os,shutil,sqlite3,time
from pathlib import Path
from contextlib import closing,ExitStack
from group9_real_root_inventory import stable,load_hashed,sha256_file,atomic_json
from group9_v3_wyckoff_identity_bridge import Q,chain_rows,boundary_ids
from group9_v3_frozen_schema_pilot import premium_row
V=Path("D:/MoeBotVault/Group_9")
A=Path("C:/MoeBotWork/group9_supplemental_source_20261216")
O=V/"supplemental_source_20261216"
INPUTS={
 "integ":("evidence_integration_20261207","integration.sqlite"),
 "life":("supplemental_lifecycle_mtf_20261207","supplemental.sqlite"),
 "st":("structural_adapter_20261208","adapter.sqlite"),
 "pd":("premium_discount_index_20261208","index.sqlite"),
 "cat":("supplemental_boundary_catalog_20261205","catalog.sqlite"),
 "wy":("wyckoff_lifecycle_20261208","lifecycle.sqlite"),
 "bd":("wyckoff_full_boundary_audit_20261215","audit.sqlite"),
 "dow":("dow_context_audit_20261215","dow.sqlite"),
 "ident":("wyckoff_identity_bridge_20261215","identity.sqlite"),
 "ledger":("resolution_ledger_20261214","resolution.sqlite")}
FST="G9_STRUCTURAL_PULLBACK_CONTINUATION";FICT="G9_ICT_LIQUIDITY_DELIVERY";FWY="G9_WYCKOFF_RANGE_RESOLUTION"
TF={"M1":60,"M5":300,"M15":900,"M30":1800,"H1":3600,"H4":14400,"D1":86400}
RULE="G9-SUPPLEMENTAL-SOURCE-1"
def req(v,m):
    if not v:raise RuntimeError(m)
def log(*a):print(*a,flush=True)
def ro(p):
    c=sqlite3.connect(p.resolve().as_uri()+"?mode=ro&immutable=1",uri=True);c.row_factory=sqlite3.Row;return c
def input_path(a):p,n=INPUTS[a];return V/p/n
def disk():req(shutil.disk_usage("C:/").free>=123*1024**3 and shutil.disk_usage("D:/").free>=33*1024**3,"DISK_FLOOR")
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":"))
def identity(prefix,body):return prefix+stable(body)
def subject_type(df):return "narrative_hypothesis" if df.startswith("pa_") else "school_interpretation"
def relation(root,s):
    """Explicit new supplemental relation; never forge original g8mtf ID.
    Orientation is sorted by typed immutable identity, not unpublished rowid order."""
    req(root["year"]==s["year"] and root["symbol"]==s["symbol"] and root["tf"]!=s["tf"],"MTF_SCOPE")
    req(abs(root["event_time"]-s["event_time"])<=2*max(TF[root["tf"]],TF[s["tf"]]),"MTF_WINDOW")
    req(root["event_time"]<=root["availability"] and s["event_time"]<=s["availability"],"MTF_CAUSALITY")
    endpoints=sorted([(subject_type(root["definition_id"]),root["source_id"],root["row_hash"],root["tf"]),(subject_type(s["definition_id"]),s["subject_id"],s["subject_hash"],s["tf"])])
    dirs={root["direction"],s["direction"]}
    rel="same-direction context" if len(dirs)==1 and "neutral" not in dirs else "opposing-direction context" if dirs=={"bullish","bearish"} else "partial overlap"
    body={"rule":RULE,"year":root["year"],"symbol":root["symbol"],"endpoints":endpoints,"relation_type":rel,"event_time":max(root["event_time"],s["event_time"]),"availability_time":max(root["availability"],s["availability"])}
    return {"supplemental_relation_id":identity("g9supmtf_",body),**body}
def mtf_rows(db,root_key,asof=None,role_filter=None):
    root=dict(db["integ"].execute("SELECT * FROM root WHERE root_key=?",(root_key,)).fetchone())
    if asof is not None and root["availability"]>asof:return
    if root["family"] not in (FST,FICT):return
    a,it,axis=("st","structural_interval","support_axis") if root["family"]==FST else ("life","mtf_interval","mtf_support")
    for w in db[a].execute(f"SELECT * FROM {it} WHERE root_key=? ORDER BY role,support_tf,support_direction",(root_key,)):
        if role_filter is not None and w["role"] not in role_filter:continue
        q=f"SELECT * FROM {axis} WHERE year=? AND role=? AND symbol=? AND tf=? AND direction=? AND ordinal BETWEEN ? AND ?"
        args=[w["year"],w["role"],w["symbol"],w["support_tf"],w["support_direction"],w["first_ordinal"],w["last_ordinal"]]
        if asof is not None:q+=" AND availability<=?";args.append(asof)
        n=0
        for s in db[a].execute(q+" ORDER BY ordinal",args):
            n+=1
            yield w["role"],dict(s),relation(root,s)
        if asof is None:req(n==w["last_ordinal"]-w["first_ordinal"]+1,"MTF_INTERVAL_COUNT")
def premium_relations(db,root_key,asof=None):
    root=dict(db["integ"].execute("SELECT * FROM root WHERE root_key=?",(root_key,)).fetchone())
    if asof is not None and root["availability"]>asof:return
    for w in db["pd"].execute("SELECT * FROM ict_optional_window WHERE root_key=? ORDER BY support_tf",(root_key,)):
        q="""SELECT b.bar_id,b.event_time,b.availability,b.close,r.range_id,r.range_av,r.lower,r.upper
          FROM bar_axis b CROSS JOIN range_locator r ON r.year=b.year AND r.tf=b.tf AND r.first_ordinal<=b.ordinal AND r.last_ordinal>=b.ordinal
          WHERE b.year=? AND b.tf=? AND b.ordinal BETWEEN ? AND ?"""
        args=[w["year"],w["support_tf"],w["first_ordinal"],w["last_ordinal"]]
        if asof is not None:q+=" AND b.availability<=?";args.append(asof)
        n=0
        for bar,ev,av,close,rid,rav,lo,hi in db["pd"].execute(q+" ORDER BY b.ordinal,r.range_id",args):
            p=premium_row((rid,rav,lo,hi),(bar,ev,av,close),w["support_tf"])
            s={"year":w["year"],"symbol":root["symbol"],"tf":w["support_tf"],"subject_id":p["subject_id"],"subject_hash":p["row_hash"],"event_time":p["event_time"],"availability":p["availability_time"],"definition_id":p["definition_id"],"direction":p["direction"]}
            n+=1;yield "optional_location",s,relation(root,s)
        if asof is None:req(n==w["represented_rows"],"PREMIUM_COUNT")
def invalidation(subject_id,subject_hash,year,rule,source_type,source_id,source_hash,event,av,subject_av,details):
    req(subject_av<av and event<=av and source_hash,"INVALIDATION_CAUSALITY")
    body={"rule_version":RULE,"year":year,"subject_id":subject_id,"subject_hash":subject_hash,"rule":rule,"source_type":source_type,"source_id":str(source_id),"source_hash":source_hash,"event_time":event,"availability":av,"subject_availability":subject_av,"details":details}
    return (identity("g9supinv_",body),subject_id,year,av,canon(body))
def verify_inputs():
    pins={}
    for a,(folder,name) in INPUTS.items():
        p=V/folder;r=load_hashed(p/"report.json");t=load_hashed(p/"receipt.json");req(t["status"]=="PASS" and r["report_hash"]==t["report_hash_ref"],"RECEIPT:"+a)
        h=t["catalog_sha256" if a=="cat" else "db_sha256"];req(sha256_file(p/name)==h,"HASH:"+a)
        pins[a]={"path":str(p/name),"report_hash":r["report_hash"],"sha256":h}
        log("INPUT_VERIFIED",a)
    b=V/"base_shards_20261216";br=load_hashed(b/"report.json");bt=load_hashed(b/"receipt.json")
    req(bt["status"]=="PASS" and bt["report_hash_ref"]==br["report_hash"] and br["root_count"]==621129 and br["shard_count"]==166,"BASE_RECEIPT")
    for s in br["shards"]:
        req(sha256_file(b/s["filename"])==s["sha256"],"BASE_SHARD_HASH")
    return pins,br["report_hash"]
def schema(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY,v TEXT);
    CREATE TABLE IF NOT EXISTS checkpoint(stage TEXT PRIMARY KEY,n INTEGER);
    CREATE TABLE IF NOT EXISTS invalidation_candidate(id TEXT PRIMARY KEY,subject_id TEXT NOT NULL,year INTEGER,availability INTEGER,body_json TEXT);
    CREATE INDEX IF NOT EXISTS ix_inv ON invalidation_candidate(year,subject_id,availability);
    CREATE TABLE IF NOT EXISTS wy_chain(sign_id TEXT PRIMARY KEY,event_id TEXT,context_id TEXT,range_id TEXT,leg_id TEXT,pa7_id TEXT,last_point_id TEXT,pa9_id TEXT,pa8_id TEXT,fail_av INTEGER,sign_av INTEGER,last_point_av INTEGER);
    CREATE INDEX IF NOT EXISTS ix_chain_event ON wy_chain(event_id,sign_id);
    CREATE TABLE IF NOT EXISTS completion_witness(root_key TEXT,role TEXT,source_id TEXT,relation_id TEXT,relation_json TEXT,PRIMARY KEY(root_key,role,source_id));
    """)
def inv_stage(c,db):
    if c.execute("SELECT 1 FROM checkpoint WHERE stage='invalidations'").fetchone():return
    n=0
    for x in db["life"].execute("SELECT * FROM opposite_event WHERE availability IS NOT NULL ORDER BY year,subject_id"):
        row=invalidation(x["subject_id"],x["subject_hash"],x["year"],x["definition_id"]+".opposite_group3",x["source_type"],x["source_id"],x["source_hash"],x["event_time"],x["availability"],x["subject_av"],{"layer":x["layer"]})
        c.execute("INSERT INTO invalidation_candidate VALUES(?,?,?,?,?)",row);n+=1
    for b in db["bd"].execute("SELECT * FROM boundary_audit WHERE strict_av IS NOT NULL ORDER BY root_key"):
        root=db["integ"].execute("SELECT * FROM root WHERE root_key=?",(b["root_key"],)).fetchone()
        req(root["availability"]==b["root_av"] and root["year"]==b["year"],"WY_ROOT")
        row=invalidation(root["source_id"],root["row_hash"],root["year"],root["definition_id"]+".locked_boundary_strict_close","source:bars",b["strict_bar"],b["strict_hash"].lower(),b["strict_av"],b["strict_av"],b["root_av"],{"range_id":b["range_id"],"locked_level":b["locked_level"],"close":b["strict_close"],"rearmed_crossing_av":b["crossing_av"]})
        c.execute("INSERT INTO invalidation_candidate VALUES(?,?,?,?,?)",row);n+=1
        if n%100000==0:log("INVALIDATION_PROGRESS",n)
    c.execute("INSERT INTO checkpoint VALUES('invalidations',?)",(n,));c.commit();log("INVALIDATION_SOURCE_COMPLETE",n)
def wy_stage(c,db):
    if c.execute("SELECT 1 FROM checkpoint WHERE stage='wyckoff'").fetchone():return
    n=0
    for e in db["ident"].execute("SELECT * FROM selected_chain_certificate ORDER BY event_id"):
        r=db["cat"].execute(Q+" WHERE b.event_id=?",(e["event_id"],)).fetchone()
        z=db["ident"].execute("SELECT pa7_id,pa8_id,pa9_id FROM boundary_identity WHERE event_id=?",(e["event_id"],)).fetchone()
        h=hashlib.sha256();k=0
        for x in chain_rows(db["cat"],r,tuple(z)):
            h.update(json.dumps(x,separators=(",",":")).encode()+b"\n")
            sign,cid,rg,leg,br,lp,ret,fail,fa=x
            req(lp is not None and (fa is None or fa>r["retest_time"]),"LP_VALID")
            c.execute("INSERT INTO wy_chain VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",(sign,e["event_id"],cid,rg,leg,br,lp,ret,fail,fa,r["availability"],r["retest_time"]))
            k+=1;n+=1
        req(k==e["chain_count"] and h.hexdigest()==e["stream_sha256"],"CHAIN_CERTIFICATE")
        if n//100000!=(n-k)//100000:log("CHAIN_PROGRESS",n)
    req(n==632886,"CHAIN_TOTAL")
    c.execute("INSERT INTO checkpoint VALUES('wyckoff',?)",(n,));c.commit();log("WY_CHAIN_COMPLETE",n)
def witnesses(c,db):
    if c.execute("SELECT 1 FROM checkpoint WHERE stage='witnesses'").fetchone():return
    n=0;roots=0
    for x in db["ledger"].execute("SELECT root_key,family,derived_pair_json FROM resolution WHERE family!=? AND derived_pair_av IS NOT NULL ORDER BY root_key",(FWY,)):
        want={e[1] for e in json.loads(x["derived_pair_json"]) if e[4]=="DERIVED_MTF_NOT_RELEASED"}
        if not want:continue
        roles={"structure_context","confirmation"} if x["family"]==FST else {"structure_confirmation","poi_or_retracement"}
        found=set()
        for role,s,rel in mtf_rows(db,x["root_key"],role_filter=roles):
            if s["subject_id"] not in want:continue
            c.execute("INSERT INTO completion_witness VALUES(?,?,?,?,?)",(x["root_key"],role,s["subject_id"],rel["supplemental_relation_id"],canon(rel)));found.add(s["subject_id"]);n+=1
            if found==want:break
        req(found==want,"WITNESS_NOT_FOUND");roots+=1
        if roots%10000==0:log("WITNESS_PROGRESS",roots,n)
    c.execute("INSERT INTO checkpoint VALUES('witnesses',?)",(n,));c.commit();log("WITNESS_COMPLETE",roots,n)
def pilot(db):
    with closing(sqlite3.connect(":memory:")) as c:
        schema(c)
        for a,it in (("life","mtf_interval"),("st","structural_interval")):
            root=db[a].execute(f"SELECT root_key FROM {it} GROUP BY root_key HAVING sum(last_ordinal-first_ordinal+1) BETWEEN 20 AND 500 ORDER BY root_key LIMIT 1").fetchone()[0]
            rows=list(mtf_rows(db,root));req(rows and len({(r[0],r[2]["supplemental_relation_id"]) for r in rows})==len(rows),"MTF_ID_UNIQUE")
            cutoff=sorted(r[2]["availability_time"] for r in rows)[len(rows)//2]
            req(list(mtf_rows(db,root,cutoff))==[r for r in rows if r[2]["availability_time"]<=cutoff],"MTF_ASOF")
            log("MTF_PILOT_PASS",a,len(rows))
        k=db["pd"].execute("SELECT root_key FROM ict_optional_window GROUP BY root_key HAVING sum(represented_rows) BETWEEN 20 AND 500 ORDER BY root_key LIMIT 1").fetchone()[0]
        rr=list(premium_relations(db,k));req(rr and len({r[2]["supplemental_relation_id"] for r in rr})==len(rr),"PREMIUM_ID")
        log("PREMIUM_PILOT_PASS",len(rr))
        e=db["ident"].execute("SELECT * FROM selected_chain_certificate ORDER BY chain_count LIMIT 1").fetchone()
        r=db["cat"].execute(Q+" WHERE b.event_id=?",(e["event_id"],)).fetchone();z=db["ident"].execute("SELECT pa7_id,pa8_id,pa9_id FROM boundary_identity WHERE event_id=?",(e["event_id"],)).fetchone()
        req(len(list(chain_rows(db["cat"],r,tuple(z))))==e["chain_count"],"CHAIN_PILOT")
        log("CHAIN_PILOT_PASS",e["chain_count"])
def main():
    a=argparse.ArgumentParser();a.add_argument("--pilot",action="store_true");a=a.parse_args();disk()
    with ExitStack() as stack:
        db={k:stack.enter_context(closing(ro(input_path(k)))) for k in INPUTS}
        if a.pilot:pilot(db);return
        A.mkdir(parents=True,exist_ok=True);O.mkdir(parents=True,exist_ok=True)
        lock=stack.enter_context(closing(sqlite3.connect(A/"lock.sqlite",timeout=0)));lock.execute("BEGIN EXCLUSIVE")
        if (O/"receipt.json").exists():
            t=load_hashed(O/"receipt.json");req(sha256_file(O/"overlay.sqlite")==t["db_sha256"],"OUTPUT_HASH");log("ALREADY_COMPLETE");return
        start=time.monotonic();pins,base=verify_inputs()
        pin=stable([RULE,pins,base,sha256_file(Path(__file__))])
        path=A/"overlay.sqlite"
        with closing(sqlite3.connect(path)) as c:
            schema(c);old=c.execute("SELECT v FROM meta WHERE k='pin'").fetchone()
            if old:req(old[0]==pin,"RESUME_DRIFT")
            else:c.execute("INSERT INTO meta VALUES('pin',?)",(pin,));c.commit()
            inv_stage(c,db);disk();wy_stage(c,db);disk();witnesses(c,db);disk()
            req(c.execute("PRAGMA quick_check").fetchone()[0]=="ok","INTEGRITY")
            counts=dict(c.execute("SELECT stage,n FROM checkpoint"))
            nroots=c.execute("SELECT count(DISTINCT root_key) FROM completion_witness").fetchone()[0]
        windows={}
        for a,t in (("life","mtf_interval"),("st","structural_interval")):
            windows[a]=[list(x) for x in db[a].execute(f"SELECT role,count(*),sum(last_ordinal-first_ordinal+1) FROM {t} GROUP BY 1")]
        premium=list(db["pd"].execute("SELECT count(*),sum(represented_rows) FROM ict_optional_window").fetchone())
        req(path.stat().st_size<=2500000000,"HARD_SHARD_LIMIT")
        h=sha256_file(path);dst=O/"overlay.sqlite"
        if not dst.exists():
            tmp=O/"overlay.copying";shutil.copy2(path,tmp);req(sha256_file(tmp)==h,"COPY_HASH");os.replace(tmp,dst)
        req(sha256_file(dst)==h,"VAULT_HASH")
        report={"status":"PASS_SUPPLEMENTAL_SOURCE_OVERLAY_NON_RELEASE","rule_version":RULE,"input_pins":pins,"base_report_hash":base,"pin":pin,"materialized_counts":counts,"mtf_witness_root_count":nroots,"compact_mtf_windows":windows,"compact_premium_windows_and_relations":premium,"elapsed_seconds":round(time.monotonic()-start,3),"storage":"Full root invalidation candidates, selected Wyckoff chain identities, explicit MTF completion witness IDs; full MTF/other sign population remains losslessly queryable by pinned interval inputs. New supplemental relation IDs, not unpublished Group8 IDs.","blockers":["Authority approval of independent supplemental release and physical representation","Active range/Dow overlap and all mandatory linked invalidation policy; selected chains do not prove all active paths","Final state resolver, resource preflight and annual authorization"],"annual_execution_authorized":False,"group8_modified":False,"group9_closed":False}
        report["report_hash"]=stable(report);atomic_json(O/"report.json",report);t={"status":"PASS","report_hash_ref":report["report_hash"],"db_sha256":h,"annual_execution_authorized":False};t["report_hash"]=stable(t);atomic_json(O/"receipt.json",t);log("OVERLAY_COMPLETE",json.dumps({"counts":counts,"roots":nroots,"bytes":dst.stat().st_size,"report_hash":report["report_hash"]}))
if __name__=="__main__":main()