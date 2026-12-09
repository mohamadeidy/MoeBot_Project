"""Read-only logical Group9 premium evidence paging prototype.
No production release. Explicit MTF membership remains conditional on authorization.
"""
import argparse,json,sqlite3,time
from contextlib import closing
from pathlib import Path
from group9_real_root_inventory import stable,load_hashed,sha256_file,atomic_json
from group9_causal_core import setup_id,evidence_id
from group9_v3_frozen_schema_pilot import premium_row,ro,req
V=Path("D:/MoeBotVault/Group_9")
P=V/"premium_discount_index_20261208"
I=V/"evidence_integration_20261207"
S=V/"premium_schema_sizing_20261209"
O=V/"compact_premium_reader_20261209"
F="G9_ICT_LIQUIDITY_DELIVERY"
def verify(folder,name):
    r=load_hashed(folder/"report.json");t=load_hashed(folder/"receipt.json")
    req(t["report_hash_ref"]==r["report_hash"] and t["status"]=="PASS","LINEAGE")
    req(sha256_file(folder/name)==t["db_sha256"],"HASH")
    return r
def logical_row(root,sid,src):
    ev=src["event_time"];av=src["availability_time"]
    eid=evidence_id(sid=sid,component="location",source_group=8,source_type="school_interpretation",source_id=src["subject_id"])
    body={"evidence_id":eid,"setup_id":sid,"component_name":"location","mandatory":0,"source_group":8,"source_type":"school_interpretation","source_id":src["subject_id"],"source_definition_id":src["definition_id"],"source_direction":"neutral","source_event_time":ev,"source_availability_time":av,"observed_event_time":max(root["event_time"],ev),"observed_availability_time":max(root["availability"],av),"link_method":"EXPLICIT_MTF","details_json":json.dumps({"source_hash":src["row_hash"]},sort_keys=True,separators=(",",":"))}
    return (eid,stable(body),*list(body.values())[1:])
class Reader:
    def __init__(self,idx,integ,rootkey,index_hash,asof=None):
        self.idx=idx;self.root=dict(integ.execute("SELECT * FROM root WHERE root_key=? AND family=?",(rootkey,F)).fetchone())
        self.sid=setup_id(family=F,symbol=self.root["symbol"],timeframe=self.root["tf"],direction=self.root["direction"],root_subject_type="school_interpretation",root_subject_id=self.root["source_id"],definition_version="G9-SSI-1.0.0")
        self.windows=list(idx.execute("SELECT * FROM ict_optional_window WHERE root_key=? ORDER BY support_tf",(rootkey,)))
        self.asof=asof;self.pin=stable([index_hash,rootkey,asof,self.root["row_hash"]])
    def count(self):
        if self.asof is not None and self.root["availability"]>self.asof:return 0
        n=0
        for w in self.windows:
            sql="SELECT coalesce(sum(active_ranges),0) FROM bar_axis WHERE year=? AND tf=? AND ordinal BETWEEN ? AND ?"
            args=[w["year"],w["support_tf"],w["first_ordinal"],w["last_ordinal"]]
            if self.asof is not None:sql+=" AND availability<=?";args.append(self.asof)
            n+=self.idx.execute(sql,args).fetchone()[0]
        return n
    def page(self,cursor=None,limit=2048):
        req(1<=limit<=10000,"PAGE_LIMIT")
        if cursor is not None:req(cursor["pin"]==self.pin,"CURSOR_LINEAGE")
        if self.asof is not None and self.root["availability"]>self.asof:return [],None
        out=[];last=None
        for w in self.windows:
            tf=w["support_tf"]
            if cursor and tf<cursor["tf"]:continue
            start=w["first_ordinal"];end=w["last_ordinal"]
            if cursor and tf==cursor["tf"]:start=max(start,cursor["ordinal"])
            q="SELECT ordinal,bar_id,event_time,availability,close FROM bar_axis WHERE year=? AND tf=? AND ordinal BETWEEN ? AND ?"
            args=[w["year"],tf,start,end]
            if self.asof is not None:q+=" AND availability<=?";args.append(self.asof)
            for b in self.idx.execute(q+" ORDER BY ordinal",args):
                sql="SELECT range_id,range_av,lower,upper FROM range_locator WHERE year=? AND tf=? AND first_ordinal<=? AND last_ordinal>=?"
                a=[w["year"],tf,b["ordinal"],b["ordinal"]]
                if cursor and tf==cursor["tf"] and b["ordinal"]==cursor["ordinal"]:sql+=" AND range_id>?";a.append(cursor["range_id"])
                for r in self.idx.execute(sql+" ORDER BY range_id",a):
                    if len(out)==limit:return out,last
                    src=premium_row(tuple(r),(b["bar_id"],b["event_time"],b["availability"],b["close"]),tf)
                    row=logical_row(self.root,self.sid,src)
                    req(self.asof is None or row[13]<=self.asof,"ASOF")
                    out.append(row);last={"pin":self.pin,"tf":tf,"ordinal":b["ordinal"],"range_id":r["range_id"]}
        return out,None
def compare(reader,fixture,limit):
    started=time.monotonic();n=0;cursor=None
    with closing(ro(fixture)) as ref,closing(sqlite3.connect(":memory:")) as seen:
        seen.execute("CREATE TABLE ids(id TEXT PRIMARY KEY)")
        while True:
            page,cursor=reader.page(cursor,limit)
            for row in page:
                expected=ref.execute("SELECT * FROM setup_component_evidence WHERE evidence_id=?",(row[0],)).fetchone()
                req(expected is not None and tuple(expected)==row,"ROW_PARITY")
                seen.execute("INSERT INTO ids VALUES(?)",(row[0],));n+=1
            if cursor is None:break
        q="SELECT count(*) FROM setup_component_evidence WHERE component_name='location'"
        args=[]
        if reader.asof is not None:q+=" AND observed_availability_time<=?";args.append(reader.asof)
        req(n==reader.count()==ref.execute(q,args).fetchone()[0],"COUNT_PARITY")
    result={"rows":n,"seconds":round(time.monotonic()-started,3),"page_size":limit,"asof":reader.asof}
    print("ROW_PARITY_PASS",result,flush=True);return result
def main():
    a=argparse.ArgumentParser();a.add_argument("--pilot",action="store_true");a=a.parse_args()
    pr=verify(P,"index.sqlite");ir=verify(I,"integration.sqlite")
    sr=load_hashed(S/"report.json");st=load_hashed(S/"receipt.json")
    req(st["status"]=="PASS" and st["report_hash_ref"]==sr["report_hash"] and sr["premium_index_hash"]==pr["report_hash"] and sr["integration_hash"]==ir["report_hash"],"PARENT")
    pin=load_hashed(P/"receipt.json")["db_sha256"];results=[]
    with closing(ro(P/"index.sqlite")) as idx,closing(ro(I/"integration.sqlite")) as integ:
        for f in sr["fixtures"]:
            if not f["complete_root"]:continue
            p=S/(f["tag"]+".sqlite");req(sha256_file(p)==f["db_sha256"],"FIXTURE_HASH")
            rd=Reader(idx,integ,f["root_key"],pin);req(rd.count()==f["potential_root_rows"],"ROOT_COUNT")
            results.append(compare(rd,p,2048))
            with closing(ro(p)) as c:
                times=[r[0] for r in c.execute("SELECT DISTINCT observed_availability_time FROM setup_component_evidence WHERE component_name='location' ORDER BY 1")]
            cut=times[len(times)//2]
            results.append(compare(Reader(idx,integ,f["root_key"],pin,cut),p,137))
            req(Reader(idx,integ,f["root_key"],pin,rd.root["availability"]-1).count()==0,"PRE_ROOT")
        big=max(sr["fixtures"],key=lambda f:f["potential_root_rows"])
        rd=Reader(idx,integ,big["root_key"],pin);req(rd.count()==big["potential_root_rows"],"HEAVY_COUNT")
        p1,c1=rd.page(limit=2048);p2,c2=rd.page(c1,2048)
        req(len(p1)==len(p2)==2048 and not ({r[0] for r in p1}&{r[0] for r in p2}),"HEAVY_CURSOR")
        req(rd.page(c1,2048)==(p2,c2),"DETERMINISTIC_CURSOR")
        try:Reader(idx,integ,big["root_key"],pin,rd.root["availability"]).page(c1,2048)
        except RuntimeError:pass
        else:raise RuntimeError("CURSOR_ASOF_DRIFT")
        total=idx.execute("SELECT sum(represented_rows) FROM ict_optional_window").fetchone()[0]
        req(total==sr["potential_premium_relations"],"POPULATION")
    report={"status":"PASS_COMPACT_OPTIONAL_PREMIUM_LOGICAL_READER_PROTOTYPE_ONLY","index_hash":pin,"sizing_report_hash":sr["report_hash"],"parity_tests":results,"largest_root_count":big["potential_root_rows"],"largest_root_paged_rows":4096,"represented_candidate_rows":total,"index_bytes":(P/"index.sqlite").stat().st_size,"physical_storage_proposal":"Read-only indexed intervals, deterministic paged logical evidence rows, point-in-time cutoff; preserve exact IDs and logical frozen columns. No truncation of production evidence authorized.","limitations":"Complete row parity on two median roots and their as-of subsets; only two pages of largest root. Candidate MTF only. Full union/fingerprint, other evidence, terminal lifecycle, formal physical handoff approval and annual preflight outstanding.","annual_execution_authorized":False,"group9_closed":False,"group8_modified":False}
    report["report_hash"]=stable(report)
    O.mkdir(parents=True,exist_ok=True);req(not (O/"report.json").exists(),"REPORT_EXISTS");atomic_json(O/"report.json",report)
    print("COMPACT_READER_COMPLETE",json.dumps(report,sort_keys=True),flush=True)
if __name__=="__main__":main()