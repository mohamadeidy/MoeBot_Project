#!/usr/bin/env python3
"""Stage15A: exact canonical evidence integration and official lifecycle intake.
Preserves predecessor releases; candidate links are not READY/FAILED decisions.
"""
import argparse,json,sqlite3,shutil,os,sys
from pathlib import Path
from contextlib import closing
from group9_real_root_inventory import load_hashed,stable,atomic_json,sha256_file,logical_fingerprint
W=Path("C:/MoeBotWork");V=Path("D:/MoeBotVault/Group_9")
A=Path("D:/MoeBotData/group9_scratch/evidence_integration_20261207")
OUT=V/"evidence_integration_20261207"
I=V/"canonical_inventory_20261128";S=V/"canonical_support_v3_20261202";B=V/"supplemental_boundary_catalog_20261205"
ST5={2023:Path("D:/MoeBotData/group8_v3_full_surface_recovery/stage5_2023.sqlite"),2024:Path("D:/MoeBotData/group9_scratch/canonical_support_v3_20261202/stage5_2024_verified_cache.sqlite")}
ST5DEFS=("dow_advancing_structure","dow_declining_structure","dow_protected_pullback","pa_structural_pullback","pa_continuation_after_pullback")
def req(v,m):
    if not v:raise RuntimeError(m)
def log(*x):print(*x,flush=True)
def ro(p):return p.resolve().as_uri()+"?mode=ro&immutable=1"
def disk():
    req(shutil.disk_usage("C:/").free>=120*1024**3,"C_FLOOR")
    req(shutil.disk_usage("D:/").free>=30*1024**3,"D_FLOOR")
def schema(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS checkpoint(stage TEXT PRIMARY KEY,rows INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT);
    CREATE TABLE IF NOT EXISTS root(root_key TEXT PRIMARY KEY,year INTEGER,family TEXT,definition_id TEXT,source_id TEXT UNIQUE,symbol TEXT,tf TEXT,direction TEXT,event_time INTEGER,availability INTEGER,row_hash TEXT);
    CREATE INDEX IF NOT EXISTS ix_root_scope ON root(year,family,tf,root_key);
    CREATE TABLE IF NOT EXISTS wyckoff_link(root_key TEXT PRIMARY KEY REFERENCES root(root_key),context_id TEXT,context_hash TEXT,range_id TEXT,direction TEXT,first_candidate_breakout_id TEXT,first_candidate_availability INTEGER,first_candidate_retest_time INTEGER,chain_candidate_count INTEGER,scope_censor INTEGER);
    CREATE TABLE IF NOT EXISTS evidence_link(root_key TEXT REFERENCES root(root_key),role TEXT,support_id TEXT,definition_id TEXT,source_hash TEXT,availability INTEGER,link_type TEXT,PRIMARY KEY(root_key,role,support_id));
    CREATE INDEX IF NOT EXISTS ix_link_support ON evidence_link(support_id);
    CREATE TABLE IF NOT EXISTS official_lifecycle(year INTEGER,record_type TEXT,record_id TEXT,subject_id TEXT,record_hash TEXT,availability INTEGER,payload_json TEXT,PRIMARY KEY(year,record_type,record_id));
    CREATE TABLE IF NOT EXISTS official_coverage(year INTEGER,stage TEXT,record_type TEXT,total_rows INTEGER,selected_rows INTEGER,PRIMARY KEY(year,stage,record_type));
    """)
def mark(c,k,n):
    c.execute("INSERT INTO checkpoint VALUES(?,?)",(k,n));c.commit();log("CHECKPOINT_PASS",k,n);disk()
def done(c,k):return c.execute("SELECT 1 FROM checkpoint WHERE stage=?",(k,)).fetchone() is not None
def attach(c,alias,p):
    c.execute("ATTACH DATABASE ? AS "+alias,(ro(p),))
def verified_receipts(c):
    ir=load_hashed(I/"report.json");sr=load_hashed(S/"report.json");st=load_hashed(S/"transfer_receipt.json");br=load_hashed(B/"report.json");bt=load_hashed(B/"receipt.json")
    req(ir["status"]=="PASS_CANONICAL_ROOT_SELECTION" and ir["root_count"]==621129 and sr["status"]=="PASS_SELECTED_CANONICAL_INTAKE_ONLY" and sr["root_inventory_hash"]==ir["report_hash"],"ROOT_SUPPORT_LINEAGE")
    req(st["status"]=="PASS" and st["intake_report_hash"]==sr["report_hash"] and bt["status"]=="PASS" and bt["report_hash_ref"]==br["report_hash"] and br["support_report_hash"]==sr["report_hash"] and br["pilot_exact_parity"] is True,"CATALOG_LINEAGE")
    pin=stable([ir["report_hash"],sr["report_hash"],br["report_hash"],st["report_hash"],bt["report_hash"],sha256_file(Path(__file__))])
    files=[I/"canonical_root_inventory.sqlite",S/"support.sqlite",B/"catalog.sqlite"]
    identities=stable([(str(p.resolve()),p.stat().st_size,p.stat().st_mtime_ns) for p in files])
    old=c.execute("SELECT value FROM meta WHERE key='pin'").fetchone()
    if old:
        req(old[0]==pin,"INPUT_PIN_DRIFT")
        req(c.execute("SELECT value FROM meta WHERE key='input_file_identity'").fetchone()==(identities,),"INPUT_FILE_DRIFT")
    else:
        for f in st["files"]:
            p=S/f["name"];req(p.stat().st_size==f["bytes"] and sha256_file(p)==f["sha256"],"SUPPORT_HASH")
        req(sha256_file(B/"catalog.sqlite")==bt["catalog_sha256"],"CATALOG_HASH")
        with closing(sqlite3.connect(ro(I/"canonical_root_inventory.sqlite"),uri=True)) as db:
            req(logical_fingerprint(db)==ir["logical_sha256"],"ROOT_LOGICAL_HASH")
        c.execute("INSERT INTO meta VALUES('pin',?)",(pin,))
        c.execute("INSERT INTO meta VALUES('input_file_identity',?)",(identities,));c.commit()
    log("PARENT_ARTIFACT_VERIFICATION_PASS",ir["report_hash"],sr["report_hash"],br["report_hash"])
    return ir,sr,br
def roots(c):
    if done(c,"root_identity"):return
    c.execute("""INSERT INTO root SELECT root_key,dataset_year,setup_family,definition_id,source_id,symbol,timeframe,direction,event_time,availability_time,source_row_hash FROM inv.root_candidate""")
    req(c.execute("""SELECT count(*) FROM root r LEFT JOIN sup.subject s ON s.subject_id=r.source_id WHERE s.subject_id IS NULL OR s.row_hash!=r.row_hash OR s.dataset_year!=r.year OR s.symbol!=r.symbol OR s.timeframe!=r.tf OR s.direction!=r.direction OR s.availability_time!=r.availability OR s.event_time!=r.event_time OR s.definition_id!=r.definition_id""").fetchone()[0]==0,"ROOT_IDENTITY")
    n=c.execute("SELECT count(*) FROM root").fetchone()[0];req(n==621129,"ROOT_COUNT");mark(c,"root_identity",n)
def wyckoff(c):
    if done(c,"wyckoff_exact_context"):return
    # Compute each context/direction's earliest qualifying candidate chain once; retain all intervals in pinned catalog.
    c.execute("""CREATE TEMP TABLE wc AS SELECT b.context_id,b.direction,count(*) n FROM cat.breakout b JOIN cat.chain_interval i ON i.event_id=b.event_id WHERE i.distinct_legs>0 AND i.last_point_candidate=1 GROUP BY 1,2""")
    c.execute("CREATE UNIQUE INDEX temp.ix_wc ON wc(context_id,direction)")
    c.execute("""CREATE TEMP TABLE wf AS SELECT context_id,direction,event_id,availability,retest_time FROM
      (SELECT b.context_id,b.direction,b.event_id,b.availability,b.retest_time,row_number() OVER(PARTITION BY b.context_id,b.direction ORDER BY b.retest_time,b.availability,b.event_id) rn FROM cat.breakout b JOIN cat.chain_interval i ON i.event_id=b.event_id WHERE i.distinct_legs>0 AND i.last_point_candidate=1) WHERE rn=1""")
    c.execute("CREATE UNIQUE INDEX temp.ix_wf ON wf(context_id,direction)")
    c.execute("""INSERT INTO wyckoff_link SELECT r.root_key,x.context_id,x.context_hash,x.range_id,r.direction,f.event_id,f.availability,f.retest_time,coalesce(w.n,0),x.censor
      FROM root r CROSS JOIN sup.support_ref p ON p.subject_id=r.source_id AND p.source_group='group8' AND p.source_type='school_interpretation'
      CROSS JOIN cat.context x ON x.context_id=p.source_id AND x.year=r.year AND x.tf=r.tf AND x.context_av=p.source_availability_time
      CROSS JOIN sup.subject s ON s.subject_id=x.context_id AND s.row_hash=x.context_hash AND s.definition_id='wyckoff_range_context' AND s.symbol=r.symbol
      LEFT JOIN wc w ON w.context_id=x.context_id AND w.direction=r.direction
      LEFT JOIN wf f ON f.context_id=x.context_id AND f.direction=r.direction
      WHERE r.family='G9_WYCKOFF_RANGE_RESOLUTION' AND ((r.definition_id='wyckoff_spring_candidate' AND r.direction='bullish') OR (r.definition_id='wyckoff_upthrust_candidate' AND r.direction='bearish'))""")
    n=c.execute("SELECT count(*) FROM wyckoff_link").fetchone()[0];req(n==361422,"WYCKOFF_ROOT_COVERAGE")
    req(c.execute("SELECT count(*) FROM wyckoff_link WHERE (first_candidate_breakout_id IS NULL)!=(chain_candidate_count=0) OR first_candidate_retest_time<first_candidate_availability").fetchone()[0]==0,"WYCKOFF_CANDIDATE_CAUSALITY")
    c.execute("DROP TABLE wc");c.execute("DROP TABLE wf");mark(c,"wyckoff_exact_context",n)
def link_scope(c,year,tf,family):
    k=f"links_{year}_{tf}_{family}"
    if done(c,k):return
    args=(year,tf,family)
    # Direct parent references and exact shared Group3 state or ICT upstream references.
    if family=="G9_STRUCTURAL_PULLBACK_CONTINUATION":
        c.execute("""INSERT OR IGNORE INTO evidence_link SELECT r.root_key,CASE s.definition_id WHEN 'pa_continuation_after_pullback' THEN 'confirmation' ELSE 'structure_context' END,s.subject_id,s.definition_id,s.row_hash,s.availability_time,'DIRECT_REF'
        FROM root r CROSS CROSS JOIN sup.support_ref e ON e.source_group='group8' AND e.source_type='narrative_hypothesis' AND e.source_id=r.source_id CROSS JOIN sup.subject s ON s.subject_id=e.subject_id
        WHERE r.year=? AND r.tf=? AND r.family=? AND s.dataset_year=r.year AND s.symbol=r.symbol AND s.timeframe=r.tf AND s.direction=r.direction AND s.definition_id IN('dow_protected_pullback','pa_continuation_after_pullback')""",args)
        c.execute("""INSERT OR IGNORE INTO evidence_link SELECT r.root_key,'structure_context',s.subject_id,s.definition_id,s.row_hash,s.availability_time,'SHARED_GROUP3_STATE'
        FROM root r CROSS JOIN sup.support_ref p ON p.subject_id=r.source_id AND p.source_group='group3' AND p.source_type='structure_states'
        CROSS JOIN sup.support_ref e ON e.source_group=p.source_group AND e.source_type=p.source_type AND e.source_id=p.source_id CROSS JOIN sup.subject s ON s.subject_id=e.subject_id
        WHERE r.year=? AND r.tf=? AND r.family=? AND s.dataset_year=r.year AND s.symbol=r.symbol AND s.timeframe=r.tf AND s.direction=r.direction AND s.definition_id IN('dow_advancing_structure','dow_declining_structure')""",args)
    else:
        role="""CASE WHEN s.definition_id='ict_mss_fvg_delivery' THEN 'structure_confirmation' WHEN s.definition_id IN('ict_return_to_imbalance','ict_block_delivery_context') THEN 'poi_or_retracement' ELSE 'optional_liquidity' END"""
        filt="""s.dataset_year=r.year AND s.symbol=r.symbol AND s.timeframe=r.tf AND ((s.definition_id='ict_mss_fvg_delivery' AND s.direction=r.direction) OR (s.definition_id IN('ict_return_to_imbalance','ict_block_delivery_context') AND s.direction IN(r.direction,'neutral')) OR s.definition_id='ict_draw_on_liquidity_context')"""
        c.execute(f"""INSERT OR IGNORE INTO evidence_link SELECT r.root_key,{role},s.subject_id,s.definition_id,s.row_hash,s.availability_time,'DIRECT_REF'
        FROM root r CROSS CROSS JOIN sup.support_ref e ON e.source_group='group8' AND e.source_type='school_interpretation' AND e.source_id=r.source_id CROSS JOIN sup.subject s ON s.subject_id=e.subject_id
        WHERE r.year=? AND r.tf=? AND r.family=? AND {filt}""",args)
        c.execute(f"""INSERT OR IGNORE INTO evidence_link SELECT r.root_key,{role},s.subject_id,s.definition_id,s.row_hash,s.availability_time,'SHARED_UPSTREAM'
        FROM root r CROSS JOIN sup.support_ref p ON p.subject_id=r.source_id CROSS JOIN sup.support_ref e ON e.source_group=p.source_group AND e.source_type=p.source_type AND e.source_id=p.source_id CROSS JOIN sup.subject s ON s.subject_id=e.subject_id
        WHERE r.year=? AND r.tf=? AND r.family=? AND {filt}""",args)
    n=c.execute("SELECT count(*) FROM evidence_link e JOIN root r ON r.root_key=e.root_key WHERE r.year=? AND r.tf=? AND r.family=?",args).fetchone()[0];mark(c,k,n)
def lifecycle(c,year):
    k=f"official_stage5_lifecycle_{year}"
    if done(c,k):return
    path=ST5[year];st=path.stat()
    # Reuse Stage14 verified input file identity. Never assume a changed cache is valid.
    r=c.execute("SELECT bytes,mtime_ns,sha256 FROM cat.input_file WHERE path=?",(str(path.resolve()),)).fetchone()
    req(r is not None and tuple(r[:2])==(st.st_size,st.st_mtime_ns),"STAGE5_CACHE_IDENTITY")
    attach(c,"base",path)
    try:
        c.execute("CREATE TEMP TABLE stage5_subject AS SELECT subject_id,subject_type,timeframe,availability_time FROM sup.subject WHERE dataset_year=? AND definition_id IN (?,?,?,?,?)",(year,*ST5DEFS))
        c.execute("CREATE UNIQUE INDEX temp.ix_s5sub ON stage5_subject(subject_id)")
        for table,idcol,subcol,hcol in (("hypothesis_lifecycle_event","lifecycle_event_id","hypothesis_id","lifecycle_hash"),("invalidation_record","invalidation_id","subject_id","invalidation_hash"),("multi_timeframe_context_relation","relation_id","subject_id","relation_hash")):
            cols=[x[1] for x in c.execute("PRAGMA base.table_info("+table+")")]
            req(bool(cols),"MISSING_LIFECYCLE_TABLE:"+table)
            total=c.execute("SELECT count(*) FROM base."+table).fetchone()[0]
            # Only Stage5 canonical subject IDs; legacy Wyckoff rows cannot leak into this layer.
            payload="json_object("+",".join("'"+x+"',a."+x for x in cols)+")"
            c.execute(f"""INSERT INTO official_lifecycle SELECT ?,?,a.{idcol},a.{subcol},a.{hcol},a.availability_time,{payload} FROM base.{table} a JOIN stage5_subject s ON s.subject_id=a.{subcol}""",(year,table))
            n=c.execute("SELECT changes()").fetchone()[0]
            c.execute("INSERT INTO official_coverage VALUES(?,?,?,?,?)",(year,"stage5",table,total,n))
            log("OFFICIAL_TABLE",year,table,total,n)
        c.execute("DROP TABLE stage5_subject")
        mark(c,k,c.execute("SELECT count(*) FROM official_lifecycle WHERE year=?",(year,)).fetchone()[0])
    finally:
        if c.in_transaction:c.rollback()
        c.execute("DETACH DATABASE base")
def main():
    ap=argparse.ArgumentParser();ap.add_argument("--check-only",action="store_true");a=ap.parse_args()
    for p in (I/"canonical_root_inventory.sqlite",S/"support.sqlite",B/"catalog.sqlite",*ST5.values()):req(p.is_file(),"MISSING:"+str(p))
    if a.check_only:log("STAGE15A_PREFLIGHT_PASS");return
    disk();A.mkdir(parents=True,exist_ok=True);os.environ["TEMP"]=os.environ["TMP"]=os.environ["SQLITE_TMPDIR"]=str(A)
    with closing(sqlite3.connect(A/"lock.sqlite",timeout=0)) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        if (OUT/"receipt.json").exists():
            r=load_hashed(OUT/"receipt.json");req(sha256_file(OUT/"integration.sqlite")==r["db_sha256"],"VAULT_DRIFT");log("ALREADY_COMPLETE");return
        db=A/"integration.sqlite"
        if not db.exists(): sqlite3.connect(db).close()
        with closing(sqlite3.connect(db.as_uri()+"?mode=rw",uri=True)) as c:
            c.execute("PRAGMA journal_mode=DELETE");c.execute("PRAGMA synchronous=FULL");c.execute("PRAGMA foreign_keys=ON");c.execute("PRAGMA temp_store=FILE");schema(c)
            ir,sr,br=verified_receipts(c)
            for alias,p in (("inv",I/"canonical_root_inventory.sqlite"),("sup",S/"support.sqlite"),("cat",B/"catalog.sqlite")):attach(c,alias,p)
            roots(c);wyckoff(c)
            scopes=list(c.execute("SELECT DISTINCT year,tf,family FROM root WHERE family!='G9_WYCKOFF_RANGE_RESOLUTION' ORDER BY 1,2,3"))
            for y,t,f in scopes:link_scope(c,y,t,f)
            for y in (2023,2024):lifecycle(c,y)
            req(c.execute("PRAGMA main.quick_check").fetchone()[0]=="ok" and c.execute("PRAGMA main.foreign_key_check").fetchone() is None,"DB_INTEGRITY")
            report={"status":"PASS_EXACT_LINK_INTEGRATION_AND_STAGE5_LIFECYCLE_INTAKE_ONLY","root_count":621129,"wyckoff_link_count":361422,"wyckoff_roots_with_candidate_chain":c.execute("SELECT count(*) FROM wyckoff_link WHERE chain_candidate_count>0").fetchone()[0],"selected_same_tf_link_counts":list(c.execute("SELECT r.year,r.family,e.role,count(*),count(DISTINCT e.root_key) FROM evidence_link e JOIN root r ON r.root_key=e.root_key GROUP BY 1,2,3 ORDER BY 1,2,3")),"official_stage5_lifecycle_coverage":list(c.execute("SELECT * FROM official_coverage ORDER BY 1,2,3")),"checkpoint_count":c.execute("SELECT count(*) FROM checkpoint").fetchone()[0],"inventory_report_hash":ir["report_hash"],"support_report_hash":sr["report_hash"],"catalog_report_hash":br["report_hash"],"optional_and_cross_tf_complete":False,"supplemental_invalidation_proven":False,"official_supplemental_release_authorized":False,"annual_execution_authorized":False,"group8_modified":False,"group9_closed":False}
        report["report_hash"]=stable(report);atomic_json(A/"report.json",report)
        OUT.mkdir(parents=True,exist_ok=True);h=sha256_file(db);dest=OUT/"integration.sqlite"
        if not dest.exists():
            tmp=OUT/"integration.sqlite.copying";shutil.copy2(db,tmp);req(sha256_file(tmp)==h,"COPY_HASH");os.replace(tmp,dest)
        req(sha256_file(dest)==h,"VAULT_HASH");atomic_json(OUT/"report.json",report)
        rec={"status":"PASS","db_sha256":h,"report_hash_ref":report["report_hash"],"annual_execution_authorized":False};rec["report_hash"]=stable(rec);atomic_json(OUT/"receipt.json",rec)
        log("STAGE15A_COMPLETE",json.dumps(report,sort_keys=True))
if __name__=="__main__":main()
