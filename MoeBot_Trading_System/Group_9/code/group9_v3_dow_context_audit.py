"""Resolve original Dow identity and latest same-layer G3 states at each Wyckoff phase.
Report both frozen binding predicates; never reinterpret or publish a Group8 release.
"""
import argparse,bisect,collections,json,os,shutil,sqlite3,time
from pathlib import Path
from contextlib import closing
from group9_real_root_inventory import stable,load_hashed,sha256_file,atomic_json
V=Path("D:/MoeBotVault/Group_9");A=Path("D:/MoeBotData/group9_scratch/dow_context_audit_20261215");O=V/"dow_context_audit_20261215"
C=V/"supplemental_boundary_catalog_20261205";Y=V/"wyckoff_lifecycle_20261208";B=V/"wyckoff_full_boundary_audit_20261215";L=V/"resolution_ledger_20261214"
SRC=Path("D:/MoeBotData/migration/full2023staging/MoeBot_Group8_FULL_2023_STAGING_v1.sqlite")
G24=Path("D:/MoeBotData/group9_scratch/supplemental_lifecycle_mtf_20261207/sources/group3/MoeBot_Group3_XAUUSD_2024_v0.1.1_rebuilt_dukascopy_v1_corrected_v3_group8_v1.sqlite")
BASE={2023:Path("D:/MoeBotData/group8_v3_full_surface_recovery/stage5_2023.sqlite"),2024:Path("D:/MoeBotData/group9_scratch/canonical_support_v3_20261202/stage5_2024_verified_cache.sqlite")}
def req(v,m):
    if not v:raise RuntimeError(m)
def log(*v):print(*v,flush=True)
def ro(p):
    c=sqlite3.connect(p.resolve().as_uri()+"?mode=ro&immutable=1",uri=True);c.row_factory=sqlite3.Row;return c
def disk():req(shutil.disk_usage("C:/").free>=120*1024**3 and shutil.disk_usage("D:/").free>=30*1024**3,"DISK_FLOOR")
def verify(p,name,key="db_sha256"):
    r=load_hashed(p/"report.json");t=load_hashed(p/"receipt.json")
    req(t["report_hash_ref"]==r["report_hash"],"RECEIPT")
    if name:log("VERIFY",p.name);req(sha256_file(p/name)==t[key],"HASH")
    return r
def classify(row,ind):
    if row is None:return None
    t,sid,h,active,seq,ph,pl=row
    return [t,sid,h,active,seq,int(active in ind or seq in ind),int(active in ind),ph,pl]
def latest(times,states,t):
    i=bisect.bisect_right(times,t)-1
    return states[i] if i>=0 else None
def schema(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT);
    CREATE TABLE IF NOT EXISTS checkpoint(year INTEGER,tf TEXT,roots INTEGER,contexts INTEGER,original_dow_ids INTEGER,PRIMARY KEY(year,tf));
    CREATE TABLE IF NOT EXISTS context_dow(context_id TEXT PRIMARY KEY,year INTEGER,tf TEXT,dow_id TEXT,dow_hash TEXT,original_state_id TEXT,original_state_hash TEXT,layer TEXT,origin_av INTEGER,context_av INTEGER,context_state_json TEXT,original_state_is_latest INTEGER,context_binding_indeterminate INTEGER);
    CREATE TABLE IF NOT EXISTS root_dow(root_key TEXT PRIMARY KEY,year INTEGER,tf TEXT,context_id TEXT,root_av INTEGER,sign_av INTEGER,retest_av INTEGER,root_state_json TEXT,sign_state_json TEXT,retest_state_json TEXT,root_indeterminate INTEGER,sign_indeterminate INTEGER,retest_indeterminate INTEGER,root_active_indeterminate INTEGER,sign_active_indeterminate INTEGER,retest_active_indeterminate INTEGER,original_state_is_latest_at_root INTEGER,candidate_completion INTEGER,strict_precompletion INTEGER);
    CREATE INDEX IF NOT EXISTS ix_rd ON root_dow(year,tf);
    """)
def scope(c,y,tf,cat,wy,bd,ind,limit=None):
    if limit is None and c.execute("SELECT 1 FROM checkpoint WHERE year=? AND tf=?",(y,tf)).fetchone():return
    source,prefix=(SRC,"group3__") if y==2023 else (G24,"")
    axes=collections.defaultdict(list);lookup={}
    with closing(ro(source)) as g:
        for x in g.execute(f"SELECT layer,close_time,state_id,state_hash,active_bias,sequence_bias,protected_high_id,protected_low_id FROM {prefix}structure_states WHERE symbol='XAUUSD_' AND timeframe=? ORDER BY layer,close_time,state_id",(tf,)):
            layer=x[0];s=tuple(x[1:]);a=axes[layer]
            req(not a or a[-1][0]<s[0],"AMBIGUOUS_SAME_LAYER_STATE_TIME")
            a.append(s);lookup[s[1]]=(layer,s)
    times={k:[s[0] for s in a] for k,a in axes.items()};dows={};contexts={}
    q="SELECT context_id,dow_id,context_av FROM context WHERE year=? AND tf=? ORDER BY context_id"
    if limit:q+=" LIMIT "+str(limit)
    with closing(ro(BASE[y])) as stage:
        for cid,did,cav in cat.execute(q,(y,tf)):
            if did not in dows:
                r=stage.execute("SELECT * FROM school_interpretation WHERE interpretation_id=?",(did,)).fetchone()
                req(r is not None and r["definition_id"]=="dow_indeterminate_structure" and r["timeframe"]==tf and r["symbol"]=="XAUUSD_","ORIGINAL_DOW")
                refs=json.loads(r["upstream_refs_json"]);req(len(refs)==1,"DOW_REF")
                ref=refs[0];req(ref["source_group"]=="group3" and ref["source_type"]=="structure_states","DOW_REF_TYPE")
                layer,s=lookup[ref["source_id"]]
                req(layer==ref["details"]["layer"] and s[0]==r["availability_time"]==ref["availability_time"] and s[5]==ref["details"]["protected_high_id"] and s[6]==ref["details"]["protected_low_id"],"DOW_SOURCE_PARITY")
                req(s[3] in ind or s[4] in ind,"DOW_BINDING_PARITY")
                body={k:r[k] for k in ("definition_id","symbol","timeframe","direction","event_time","confirmation_time","availability_time","supporting_evidence_count","conflicting_evidence_count")}
                body.update(school="dow_theory",mandatory_evidence_complete=bool(r["mandatory_evidence_complete"]),ambiguous=bool(r["ambiguous"]),evidence_strength=json.loads(r["evidence_strength_json"]),upstream_refs=refs,reasons=json.loads(r["reasons_json"]),engine_version="0.8.0",schema_version="8.0.0",config_id="cfg8_0e5a4dc3394efff2d2d54c20b0a93fba66b6ddd3d8e8a28a70292e6bb5755ded")
                h=stable(body);req(did=="g8i_"+h and r["interpretation_hash"]==h,"DOW_ID_HASH")
                dows[did]=(h,layer,s)
            h,layer,s=dows[did];req(s[0]<=cav,"CONTEXT_CAUSALITY")
            cur=classify(latest(times[layer],axes[layer],cav),ind);req(cur is not None,"CONTEXT_STATE")
            contexts[cid]=(layer,s[1])
            c.execute("INSERT INTO context_dow VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",(cid,y,tf,did,h,s[1],s[2],layer,s[0],cav,json.dumps(cur,separators=(",",":")),int(cur[1]==s[1]),cur[5]))
    n=0
    for w in wy.execute("SELECT root_key,context_id,root_av,sign_av,retest_av,candidate_completion_av FROM lifecycle_candidate WHERE year=? AND tf=? ORDER BY root_key",(y,tf)):
        rk,cid,rav,sav,tav,complete=w
        if cid not in contexts:
            if limit:continue
            raise RuntimeError("MISSING_CONTEXT")
        layer,orig=contexts[cid];states=[classify(latest(times[layer],axes[layer],t),ind) if t is not None else None for t in (rav,sav,tav)]
        req(states[0] is not None and all(s is None or s[0]<=t for s,t in zip(states,(rav,sav,tav))),"ROOT_STATE_CAUSALITY")
        strict=bd.execute("SELECT strict_precompletion FROM boundary_audit WHERE root_key=?",(rk,)).fetchone()
        req(strict is not None,"BOUNDARY_ROOT")
        row=(rk,y,tf,cid,rav,sav,tav,*[json.dumps(s,separators=(",",":")) if s else None for s in states],*[s[5] if s else None for s in states],*[s[6] if s else None for s in states],int(states[0][1]==orig),int(complete is not None),strict[0])
        c.execute("INSERT INTO root_dow VALUES("+",".join("?" for _ in row)+")",row);n+=1
    if limit is None:
        req(n==wy.execute("SELECT count(*) FROM lifecycle_candidate WHERE year=? AND tf=?",(y,tf)).fetchone()[0],"ROOT_COVERAGE")
        c.execute("INSERT INTO checkpoint VALUES(?,?,?,?,?)",(y,tf,n,len(contexts),len(dows)))
    c.commit();log("SCOPE_PASS",y,tf,n,len(contexts),len(dows))
def main():
    p=argparse.ArgumentParser();p.add_argument("--bindings",type=Path,required=True);p.add_argument("--pilot",action="store_true");a=p.parse_args();disk()
    j=load_hashed(a.bindings,("binding_hash",));req(j["binding_hash"]=="c25b0c279e104c9e2034dca549d0bbfb9b624009ea1671927223ae8767a2d39b","BINDINGS");ind=set(j["bindings"]["group3"]["indeterminate_bias_values"])
    A.mkdir(parents=True,exist_ok=True)
    with closing(ro(C/"catalog.sqlite")) as cat,closing(ro(Y/"lifecycle.sqlite")) as wy,closing(ro(B/"audit.sqlite")) as bd:
        if a.pilot:
            with closing(sqlite3.connect(":memory:")) as c:
                schema(c);scope(c,2023,"H4",cat,wy,bd,ind,30);scope(c,2024,"H4",cat,wy,bd,ind,30)
            log("PILOT_PASS");return
        with closing(sqlite3.connect(A/"lock.sqlite",timeout=0)) as lock:
            lock.execute("BEGIN EXCLUSIVE")
            if (O/"receipt.json").exists():
                t=load_hashed(O/"receipt.json");req(sha256_file(O/"dow.sqlite")==t["db_sha256"],"OUTPUT_HASH");log("ALREADY_COMPLETE");return
            start=time.monotonic();cr=verify(C,"catalog.sqlite","catalog_sha256");yr=verify(Y,"lifecycle.sqlite");br=verify(B,"audit.sqlite");lr=verify(L,"resolution.sqlite")
            req(br["catalog_hash"]==cr["report_hash"]==yr["catalog_report_hash"] and br["ledger_hash"]==lr["report_hash"],"PARENTS")
            # The prior catalog pinned full Stage5 hashes. Recheck file identities, and
            # independently recompute every selected Dow interpretation ID/hash from its exact row.
            for f in [SRC,*BASE.values()]:
                q=cat.execute("SELECT bytes,mtime_ns,sha256 FROM input_file WHERE path=?",(str(f.resolve()),)).fetchone();st=f.stat()
                req(q is not None and tuple(q[:2])==(st.st_size,st.st_mtime_ns),"SOURCE_DRIFT")
            req(sha256_file(SRC)=="edada1e9bf01eae8a960be44caa3ab1e119957a785eab8614ab723c3d5a9ce77" and sha256_file(G24)=="50f20a48c3adc7da8f56290388b5147c4c0560840bcea5b12af1db188d000cd9","GROUP3_HASH")
            db=A/"dow.sqlite"
            with closing(sqlite3.connect(db)) as c:
                schema(c);pin=stable([sha256_file(Path(__file__)),cr["report_hash"],yr["report_hash"],br["report_hash"],lr["report_hash"],j["binding_hash"],[(str(f),f.stat().st_size,f.stat().st_mtime_ns) for f in [SRC,G24,*BASE.values()]]])
                old=c.execute("SELECT value FROM meta WHERE key='pin'").fetchone()
                if old:req(old[0]==pin,"RESUME_DRIFT")
                else:c.execute("INSERT INTO meta VALUES('pin',?)",(pin,));c.commit()
                for y in (2023,2024):
                    for tf in ("H4","H1","M15"):scope(c,y,tf,cat,wy,bd,ind);disk()
                req(c.execute("SELECT count(*) FROM context_dow").fetchone()[0]==130757 and c.execute("SELECT count(*) FROM root_dow").fetchone()[0]==361422,"COVERAGE")
                req(c.execute("PRAGMA quick_check").fetchone()[0]=="ok","INTEGRITY")
                cols=["year","tf","roots","root_either_indeterminate","root_active_indeterminate","original_latest_at_root","completion_candidates","completion_root_either_indeterminate","completion_sign_either_indeterminate","completion_retest_either_indeterminate","completion_strict_preinvalidated"]
                counts=list(c.execute("""SELECT year,tf,count(*),sum(root_indeterminate),sum(root_active_indeterminate),sum(original_state_is_latest_at_root),sum(candidate_completion),sum(candidate_completion*root_indeterminate),sum(candidate_completion*coalesce(sign_indeterminate,0)),sum(candidate_completion*coalesce(retest_indeterminate,0)),sum(strict_precompletion) FROM root_dow GROUP BY 1,2"""))
                ctx=list(c.execute("SELECT year,tf,count(*),sum(original_state_is_latest),sum(context_binding_indeterminate) FROM context_dow GROUP BY 1,2"))
                distinct=c.execute("SELECT count(DISTINCT dow_id) FROM context_dow").fetchone()[0]
            report={"status":"PASS_FULL_SCOPE_DOW_IDENTITY_AND_CAUSAL_CONTEXT_AUDIT_NON_RELEASE","boundary_report_hash":br["report_hash"],"ledger_hash":lr["report_hash"],"bindings_hash":j["binding_hash"],"root_count":361422,"context_count":130757,"exact_dow_ids_verified":distinct,"root_columns":cols,"root_counts":counts,"context_columns":["year","tf","contexts","original_dow_state_still_latest_at_context","latest_state_either_bias_indeterminate"],"context_counts":ctx,"elapsed_seconds":round(time.monotonic()-start,3),"limitations":"Latest-state observations do not select an active-range expiry rule. Stage5 full database hashes inherited from verified catalog, current file identities checked, all selected original Dow row IDs/hashes independently verified, both G3 source databases rehashed. No official sign/last-point or MTF release. No state publication.","annual_execution_authorized":False,"group8_modified":False,"group9_closed":False}
            report["report_hash"]=stable(report);O.mkdir(parents=True,exist_ok=True);h=sha256_file(db);dst=O/"dow.sqlite"
            if not dst.exists():
                tmp=O/"dow.sqlite.copying";shutil.copy2(db,tmp);req(sha256_file(tmp)==h,"COPY_HASH");os.replace(tmp,dst)
            req(sha256_file(dst)==h,"VAULT_HASH");atomic_json(O/"report.json",report)
            t={"status":"PASS","report_hash_ref":report["report_hash"],"db_sha256":h,"annual_execution_authorized":False};t["report_hash"]=stable(t);atomic_json(O/"receipt.json",t);log("DOW_CONTEXT_COMPLETE",json.dumps(report,sort_keys=True))
if __name__=="__main__":main()