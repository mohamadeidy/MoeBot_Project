#!/usr/bin/env python3
"""Stage15B: compact supplemental candidates; never publishes authoritative G8/G9 states."""
import argparse,bisect,collections,hashlib,json,os,shutil,sqlite3,sys
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from group9_real_root_inventory import load_hashed,stable,atomic_json,sha256_file
W=Path("C:/MoeBotWork");V=Path("D:/MoeBotVault/Group_9")
A=Path("D:/MoeBotData/group9_scratch/supplemental_lifecycle_mtf_20261207")
O=V/"supplemental_lifecycle_mtf_20261207"
P=V/"evidence_integration_20261207";S=V/"canonical_support_v3_20261202"
B=V/"supplemental_boundary_catalog_20261205";G3=Path("D:/MoeBotData/migration/full2023staging/MoeBot_Group8_FULL_2023_STAGING_v1.sqlite")
Z=Path("C:/MoeBotActive/tools/zstd/zstd-v1.5.7-win64/zstd.exe")
def req(ok,msg):
    if not ok:raise RuntimeError(msg)
def log(*args):print(*args,flush=True)
def ro(p):return p.resolve().as_uri()+"?mode=ro&immutable=1"
def disk():
    req(shutil.disk_usage("C:/").free>=120*1024**3,"C_FLOOR")
    req(shutil.disk_usage("D:/").free>=30*1024**3,"D_FLOOR")
def identity(p):return [str(p.resolve()),p.stat().st_size,p.stat().st_mtime_ns]
def attach(c,a,p):c.execute("ATTACH DATABASE ? AS "+a,(ro(p),))
def mark(c,k,n):
    c.execute("INSERT INTO checkpoint VALUES(?,?)",(k,n));c.commit();log("CHECKPOINT_PASS",k,n);disk()
def done(c,k):return c.execute("SELECT 1 FROM checkpoint WHERE stage=?",(k,)).fetchone() is not None
def restore(repo):
    from group8_materialize_inputs import restore_record
    reg=load_hashed(repo/"UPSTREAM_ANNUAL_DEPENDENCY_REGISTRY.json")
    mat=load_hashed(W/"group8_v3_oos_2024/materialization_report.json")
    cp=load_hashed(W/"group8_checkpoint3.json")
    cl=load_hashed(W/"group8_v3_oos_2024/group8_closure.json")
    req(cp["officially_closed"] and cl["closure_hash"]==cp["group8_closure_hash"] and mat["status"]=="PASS" and mat["logical_dependency_lineage_id"]==reg["logical_lineage_id"],"FROZEN_LINEAGE")
    os.environ["PATH"]=str(Z.parent)+os.pathsep+os.environ["PATH"]
    paths={}
    for g in ("group3","group2"):
        rec=reg["years"]["2024"]["manifest"]["packages"][g];prev=mat["database_identities"][g]
        req(prev["sha256"]==rec["database_sha256"] and prev["size_bytes"]==rec["database_size_bytes"] and prev["filename"]==rec["database_filename"],"PACKAGE_LINEAGE:"+g)
        folder=A/"sources"/g;folder.mkdir(parents=True,exist_ok=True);p=folder/rec["database_filename"]
        disk()
        if not p.exists():
            tmp=folder/"partial";tmp.mkdir(exist_ok=True);log("RESTORE_START",g)
            raw=restore_record(rec,tmp);os.replace(raw,p)
        req(p.stat().st_size==prev["size_bytes"] and sha256_file(p)==prev["sha256"],"PACKAGE_HASH:"+g)
        paths[g]=p;log("SOURCE_PASS",g,p.stat().st_size)
    return paths
def create(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT);
    CREATE TABLE IF NOT EXISTS checkpoint(stage TEXT PRIMARY KEY,rows INTEGER);
    CREATE TABLE IF NOT EXISTS opposite_event(year INTEGER,subject_id TEXT,definition_id TEXT,subject_hash TEXT,subject_av INTEGER,source_type TEXT,source_id TEXT,source_hash TEXT,event_time INTEGER,availability INTEGER,layer TEXT,PRIMARY KEY(year,subject_id));
    CREATE TABLE IF NOT EXISTS structural_lifecycle_candidate(year INTEGER,root_key TEXT PRIMARY KEY,root_id TEXT,root_hash TEXT,continuation_id TEXT,continuation_av INTEGER,opposite_source_id TEXT,opposite_av INTEGER,candidate_terminal TEXT,candidate_terminal_av INTEGER);
    CREATE TABLE IF NOT EXISTS mtf_support(year INTEGER,role TEXT,symbol TEXT,tf TEXT,direction TEXT,ordinal INTEGER,subject_id TEXT,event_time INTEGER,availability INTEGER,subject_hash TEXT,definition_id TEXT,PRIMARY KEY(year,role,symbol,tf,direction,ordinal));
    CREATE TABLE IF NOT EXISTS mtf_interval(year INTEGER,root_key TEXT,role TEXT,symbol TEXT,support_tf TEXT,support_direction TEXT,first_ordinal INTEGER,last_ordinal INTEGER,root_event INTEGER,root_av INTEGER,window_seconds INTEGER,PRIMARY KEY(root_key,role,support_tf,support_direction));
    CREATE TABLE IF NOT EXISTS mtf_coverage(year INTEGER,root_key TEXT PRIMARY KEY,structure_count INTEGER,poi_count INTEGER,optional_draw_count INTEGER);
    """)
def pin(c,paths,repo):
    sr=load_hashed(S/"report.json");pr=load_hashed(P/"report.json");pt=load_hashed(P/"receipt.json");br=load_hashed(B/"report.json")
    req(pr["status"]=="PASS_EXACT_LINK_INTEGRATION_AND_STAGE5_LIFECYCLE_INTAKE_ONLY" and pt["report_hash_ref"]==pr["report_hash"] and pr["support_report_hash"]==sr["report_hash"] and pr["catalog_report_hash"]==br["report_hash"],"PARENT_LINEAGE")
    with closing(sqlite3.connect(ro(P/"integration.sqlite"),uri=True)) as old:
        expected=old.execute("SELECT value FROM meta WHERE key='input_file_identity'").fetchone()[0]
    req(expected==stable([tuple(identity(x)) for x in [V/"canonical_inventory_20261128/canonical_root_inventory.sqlite",S/"support.sqlite",B/"catalog.sqlite"]]),"PARENT_INPUT_DRIFT")
    with closing(sqlite3.connect(ro(B/"catalog.sqlite"),uri=True)) as db:
        raw=db.execute("SELECT bytes,mtime_ns,sha256 FROM input_file WHERE path=?",(str(G3.resolve()),)).fetchone()
    req(raw is not None and list(raw[:2])==identity(G3)[1:],"2023_SOURCE_DRIFT")
    val=stable([pr["report_hash"],pt["report_hash"],sr["report_hash"],br["report_hash"],[identity(p) for p in [P/"integration.sqlite",S/"support.sqlite",G3,*paths.values()]],sha256_file(Path(__file__)),sha256_file(repo/"code/group8_postprocess_v0_8_0.py"),sha256_file(repo/"code/moebot_group8_engine_v0_8_0.py")])
    prev=c.execute("SELECT value FROM meta WHERE key='input_pin'").fetchone()
    if prev:req(prev[0]==val,"RESUME_DRIFT")
    else:
        log("VERIFY_PARENT_START")
        req(sha256_file(P/"integration.sqlite")==pt["db_sha256"],"INTEGRATION_HASH")
        c.execute("INSERT INTO meta VALUES('input_pin',?)",(val,));c.commit()
    log("PARENT_PASS",pr["report_hash"]);return pr
def load_events(path,prefix):
    from group8_postprocess_v0_8_0 import normalize_direction
    idx=collections.defaultdict(list)
    with closing(sqlite3.connect(ro(path),uri=True)) as db:
        for sid,sym,tf,layer,tm,active,seq,h in db.execute("SELECT state_id,symbol,timeframe,layer,close_time,active_bias,sequence_bias,state_hash FROM "+prefix+"structure_states"):
            d=normalize_direction(active if active not in (None,"unknown","transition") else seq)
            if d=="neutral":continue
            e=(tm,"group3_structure_states",sid,tm,h,layer)
            idx[(sym,tf,layer,d)].append(e);idx[(sym,tf,None,d)].append(e)
        for sid,sym,tf,layer,ev,tm,d,h in db.execute("SELECT event_id,symbol,timeframe,layer,candidate_time,resolved_time,direction,feature_hash FROM "+prefix+"break_events WHERE resolved_time IS NOT NULL"):
            d=normalize_direction(d)
            if d=="neutral":continue
            e=(tm,"group3_break_events",sid,ev,h,layer)
            idx[(sym,tf,layer,d)].append(e);idx[(sym,tf,None,d)].append(e)
    for v in idx.values():v.sort()
    return idx
def first(idx,sym,tf,layer,d,at):
    from group8_postprocess_v0_8_0 import opposite_direction
    v=idx.get((sym,tf,layer,opposite_direction(d)),[])
    i=bisect.bisect_right(v,(at,"\uffff"))
    return v[i] if i<len(v) else None
def layer_of(refs,definition):
    refs=json.loads(refs)
    if definition=="pa_structural_pullback":
        ref=next((r for r in refs if r.get("source_group")=="group3" and r.get("source_type")=="structure_states"),None)
        req(ref is not None,"ROOT_G3_REF")
        return (ref.get("details") or {}).get("layer")
    return next((str((r.get("details") or {})["layer"]) for r in refs if (r.get("details") or {}).get("layer") is not None),None)
def mtf_bounds(times,event,tf_seconds,support_seconds):
    win=2*max(tf_seconds,support_seconds)
    return bisect.bisect_left(times,event-win),bisect.bisect_right(times,event+win),win
def frozen_mtf_selftest(repo):
    import ast
    from group8_postprocess_v0_8_0 import canonical_json,stable_hash,deterministic_id
    tree=ast.parse((repo/"code/moebot_group8_engine_v0_8_0.py").read_text(encoding="utf-8-sig"))
    fn=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=="process_cross_school_and_mtf")
    ns={"defaultdict":collections.defaultdict,"json":json,"max_time":max,"canonical_json":canonical_json,"stable_hash":stable_hash,"deterministic_id":deterministic_id,"Any":object}
    exec(compile(ast.fix_missing_locations(ast.Module(body=[fn],type_ignores=[])),"<frozen_mtf>","exec"),ns)
    with closing(sqlite3.connect(":memory:")) as c:
        c.row_factory=sqlite3.Row
        for table,idc in (("school_interpretation","interpretation_id"),("narrative_hypothesis","hypothesis_id")):
            c.execute(f"CREATE TABLE {table}({idc} TEXT,school_id TEXT,symbol TEXT,timeframe TEXT,direction TEXT,event_time INTEGER,availability_time INTEGER,upstream_refs_json TEXT)")
        c.execute("CREATE TABLE group2__timeframe_dictionary(timeframe TEXT,seconds INTEGER)")
        c.executemany("INSERT INTO group2__timeframe_dictionary VALUES(?,?)",[("H1",3600),("M5",300)])
        rows=[("root","ict","X","H1","bullish",10000,10010,"[]"),("outside","ict","X","M5","bullish",2799,2800,"[]"),("left","ict","X","M5","bullish",2800,2801,"[]"),("right","ict","X","M5","bearish",17200,17250,"[]"),("beyond","ict","X","M5","bullish",17201,17201,"[]"),("same","ict","X","H1","bullish",10000,10000,"[]"),("other","ict","Y","M5","bullish",10000,10000,"[]")]
        c.executemany("INSERT INTO school_interpretation VALUES(?,?,?,?,?,?,?,?)",rows)
        results=[]
        stub=SimpleNamespace(out=c,input=c,_insert_immutable=lambda table,idcol,rid,row,**kw:results.append(row) if table=="multi_timeframe_context_relation" else None)
        ns["process_cross_school_and_mtf"](stub)
        actual={r["object_id"]:r for r in results if r["subject_id"]=="root"}
        ts=[2799,2800,17200,17201];lo,hi,win=mtf_bounds(ts,10000,3600,300)
        req((lo,hi,win)==(1,3,7200) and set(actual)=={"left","right"},"FROZEN_MTF_MEMBERSHIP")
        req(actual["left"]["availability_time"]==10010 and actual["right"]["availability_time"]==17250 and actual["right"]["relation_type"]=="opposing-direction context","FROZEN_MTF_CAUSALITY")
    log("FROZEN_MTF_BOUNDARY_PARITY_PASS")
def selftest():
    idx={("X","H1","internal","bearish"):[(10,"group3_break_events","a",9,"x","internal"),(12,"group3_break_events","b",11,"y","internal"),(12,"group3_structure_states","c",12,"z","internal")]}
    req(first(idx,"X","H1","internal","bullish",10)[2]=="b","STRICT_AFTER_AND_TIE")
    req(first(idx,"X","H1","internal","bullish",12) is None,"NO_FUTURE")
    req(first(idx,"X","H1","external","bullish",0) is None,"LAYER")
    req(first(idx,"X","H1","internal","bearish",0) is None,"DIRECTION")
    log("SELFTEST_PASS")
def lifecycle(c,y,path,prefix):
    k=f"structural_lifecycle_{y}"
    if done(c,k):return
    from group8_postprocess_v0_8_0 import _first_opposite_group3_event
    idx=load_events(path,prefix);log("EVENT_INDEX_READY",y,len(idx))
    # Compare the indexed implementation to the original frozen evaluator on a deterministic real-data pilot.
    with closing(sqlite3.connect(":memory:",uri=True)) as pilot:
        pilot.row_factory=sqlite3.Row;attach(pilot,"src",path)
        for table in ("structure_states","break_events"):
            pilot.execute(f"CREATE TABLE group3__{table} AS SELECT * FROM src.{prefix}{table} WHERE timeframe='H1'")
        pilot.execute("CREATE INDEX p1 ON group3__structure_states(timeframe,symbol,layer,close_time)")
        pilot.execute("CREATE INDEX p2 ON group3__break_events(timeframe,symbol,layer,resolved_time)")
        samples=c.execute("SELECT symbol,timeframe,direction,availability_time,definition_id,upstream_refs_json FROM sup.subject WHERE dataset_year=? AND timeframe='H1' AND definition_id IN('pa_structural_pullback','dow_protected_pullback') ORDER BY subject_id LIMIT 24",(y,)).fetchall()
        req(len(samples)==24,"PILOT_COUNT")
        for sym,tf,d,at,definition,refs in samples:
            layer=layer_of(refs,definition);e=first(idx,sym,tf,layer,d,at)
            ref=_first_opposite_group3_event(SimpleNamespace(input=pilot),symbol=sym,timeframe=tf,layer=layer,direction=d,after_time=at)
            req((None if e is None else (e[0],e[1],e[2],e[3]))==(None if ref is None else (ref["availability_time"],ref["source_type"],ref["source_id"],ref["event_time"])),"FROZEN_EVALUATOR_PARITY")
    log("REAL_FROZEN_EVALUATOR_PARITY_PASS",y,24)
    n=0
    for sid,definition,h,av,sym,tf,d,refs in c.execute("SELECT subject_id,definition_id,row_hash,availability_time,symbol,timeframe,direction,upstream_refs_json FROM sup.subject WHERE dataset_year=? AND definition_id IN('pa_structural_pullback','dow_protected_pullback')",(y,)):
        layer=layer_of(refs,definition);e=first(idx,sym,tf,layer,d,av)
        c.execute("INSERT INTO opposite_event VALUES(?,?,?,?,?,?,?,?,?,?,?)",(y,sid,definition,h,av,None if e is None else e[1],None if e is None else e[2],None if e is None else e[4],None if e is None else e[3],None if e is None else e[0],layer))
        n+=1
    req(n==2*{2023:117001,2024:114813}[y],"STRUCTURAL_COVERAGE")
    c.execute("""INSERT INTO structural_lifecycle_candidate
        SELECT r.year,r.root_key,r.source_id,r.row_hash,e.support_id,e.availability,o.source_id,o.availability,
        CASE WHEN e.availability IS NOT NULL AND (o.availability IS NULL OR e.availability<o.availability) THEN 'completed_descriptive_candidate' WHEN o.availability IS NOT NULL THEN 'invalidated_candidate' ELSE 'no_terminal_candidate' END,
        CASE WHEN e.availability IS NOT NULL AND (o.availability IS NULL OR e.availability<o.availability) THEN e.availability ELSE o.availability END
        FROM integ.root r JOIN opposite_event o ON o.year=r.year AND o.subject_id=r.source_id
        LEFT JOIN integ.evidence_link e ON e.root_key=r.root_key AND e.role='confirmation' AND e.availability>=r.availability
        WHERE r.year=? AND r.family='G9_STRUCTURAL_PULLBACK_CONTINUATION'""",(y,))
    req(c.execute("SELECT count(*) FROM structural_lifecycle_candidate WHERE year=?",(y,)).fetchone()[0]==n//2,"ROOT_COVERAGE")
    mark(c,k,n)
def tf_dict(path,table):
    with closing(sqlite3.connect(ro(path),uri=True)) as c:return dict(c.execute(f"SELECT timeframe,seconds FROM {table}"))
ROLES={"ict_mss_fvg_delivery":"structure_confirmation","ict_return_to_imbalance":"poi_or_retracement","ict_block_delivery_context":"poi_or_retracement","ict_draw_on_liquidity_context":"optional_liquidity"}
def mtf(c,y,tfseconds):
    k=f"ict_mtf_intervals_{y}"
    if done(c,k):return
    # Frozen G8 producer uses 2*max(tf seconds), same symbol and distinct tf.
    # Compact intervals retain exact subject identities and availability, not inferred READY states.
    groups=collections.defaultdict(list)
    for sid,df,sym,tf,d,ev,av,h in c.execute("SELECT subject_id,definition_id,symbol,timeframe,direction,event_time,availability_time,row_hash FROM sup.subject WHERE dataset_year=? AND definition_id IN(?,?,?,?)",(y,*ROLES)):
        req(tf in tfseconds,"UNKNOWN_TF");groups[(ROLES[df],sym,tf,d)].append((ev,sid,av,h,df))
    axes={}
    for (role,sym,tf,d),rows in groups.items():
        rows.sort();axes[(role,sym,tf,d)]=[x[0] for x in rows]
        c.executemany("INSERT INTO mtf_support VALUES(?,?,?,?,?,?,?,?,?,?,?)",((y,role,sym,tf,d,i,sid,ev,av,h,df) for i,(ev,sid,av,h,df) in enumerate(rows)))
    log("MTF_SUPPORT_INDEX_READY",y,sum(map(len,axes.values())))
    count=0
    for rk,sym,tf,d,ev,av in c.execute("SELECT root_key,symbol,tf,direction,event_time,availability FROM integ.root WHERE year=? AND family='G9_ICT_LIQUIDITY_DELIVERY'",(y,)):
        totals=collections.Counter()
        for (role,ss,st,sd),times in axes.items():
            if ss!=sym or st==tf:continue
            if role=="structure_confirmation" and sd!=d:continue
            if role=="poi_or_retracement" and sd not in (d,"neutral"):continue
            lo,hi,win=mtf_bounds(times,ev,tfseconds[tf],tfseconds[st])
            if lo==hi:continue
            c.execute("INSERT INTO mtf_interval VALUES(?,?,?,?,?,?,?,?,?,?,?)",(y,rk,role,sym,st,sd,lo,hi-1,ev,av,win))
            totals[role]+=hi-lo
        c.execute("INSERT INTO mtf_coverage VALUES(?,?,?,?,?)",(y,rk,totals["structure_confirmation"],totals["poi_or_retracement"],totals["optional_liquidity"]))
        count+=1
    req(count=={2023:14025,2024:13868}[y],"ICT_ROOT_COVERAGE")
    mark(c,k,count)
def main():
    ap=argparse.ArgumentParser();ap.add_argument("--g8",type=Path,required=True);ap.add_argument("--selftest",action="store_true");a=ap.parse_args()
    sys.path.insert(0,str(a.g8/"code"));selftest();frozen_mtf_selftest(a.g8)
    if a.selftest:return
    disk();A.mkdir(parents=True,exist_ok=True)
    os.environ["TEMP"]=os.environ["TMP"]=os.environ["SQLITE_TMPDIR"]=str(A)
    with closing(sqlite3.connect(A/"lock.sqlite",timeout=0)) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        if (O/"receipt.json").exists():
            rec=load_hashed(O/"receipt.json");req(sha256_file(O/"supplemental.sqlite")==rec["db_sha256"],"OUTPUT_HASH");log("ALREADY_COMPLETE");return
        paths=restore(a.g8)
        tf23=tf_dict(G3,"group2__timeframe_dictionary");tf24=tf_dict(paths["group2"],"timeframe_dictionary")
        req(tf23==tf24 and len(tf23)==7,"TF_DICT_PARITY")
        db=A/"supplemental.sqlite"
        with closing(sqlite3.connect(db.as_uri(),uri=True)) as c:
            c.execute("PRAGMA journal_mode=DELETE");c.execute("PRAGMA synchronous=FULL");c.execute("PRAGMA temp_store=FILE");create(c)
            pr=pin(c,paths,a.g8);attach(c,"sup",S/"support.sqlite");attach(c,"integ",P/"integration.sqlite")
            for y,path,prefix in ((2023,G3,"group3__"),(2024,paths["group3"],"")):
                lifecycle(c,y,path,prefix);mtf(c,y,tf23 if y==2023 else tf24)
            req(c.execute("PRAGMA main.quick_check").fetchone()[0]=="ok","INTEGRITY")
            report={"status":"PASS_SELECTED_SUPPLEMENTAL_STRUCTURAL_AND_ICT_MTF_CANDIDATES_ONLY","integration_report_hash":pr["report_hash"],"candidate_structural_lifecycle_counts":list(c.execute("SELECT year,candidate_terminal,count(*) FROM structural_lifecycle_candidate GROUP BY 1,2 ORDER BY 1,2")),"candidate_opposite_event_counts":list(c.execute("SELECT year,definition_id,count(*),count(source_id) FROM opposite_event GROUP BY 1,2 ORDER BY 1,2")),"ict_mtf_coverage":list(c.execute("SELECT year,count(*),sum(structure_count>0),sum(poi_count>0),sum(structure_count>0 AND poi_count>0),sum(structure_count),sum(poi_count) FROM mtf_coverage GROUP BY 1")),"mtf_interval_count":c.execute("SELECT count(*) FROM mtf_interval").fetchone()[0],"full_mtf_coverage":False,"wyckoff_invalidation_complete":False,"official_supplemental_release_authorized":False,"annual_execution_authorized":False,"group8_modified":False,"group9_closed":False}
        report["report_hash"]=stable(report);atomic_json(A/"report.json",report);O.mkdir(parents=True,exist_ok=True)
        h=sha256_file(db);dest=O/"supplemental.sqlite"
        if not dest.exists():
            tmp=O/"supplemental.sqlite.copying";shutil.copy2(db,tmp);req(sha256_file(tmp)==h,"COPY_HASH");os.replace(tmp,dest)
        req(sha256_file(dest)==h,"VAULT_HASH");atomic_json(O/"report.json",report)
        rec={"status":"PASS","db_sha256":h,"report_hash_ref":report["report_hash"],"annual_execution_authorized":False};rec["report_hash"]=stable(rec);atomic_json(O/"receipt.json",rec)
        log("STAGE15B_COMPLETE",json.dumps(report,sort_keys=True))
if __name__=="__main__":main()
