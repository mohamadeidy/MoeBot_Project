# Group 9 admission queue

The Windows task `MoeBot-Group9-MasterV5` runs on WIN-P83J153122Q as Local Service. The server can finish this preparation queue without an interactive login, a running chat, a model API or a GitHub runner. The server must be powered on and both local volumes available.

## What the numbers mean

| Stage | Check | Complete population |
| --- | --- | ---: |
| sources | Frozen dependencies, original base shard hashes and overlay database | 177 files |
| admission | Reconcile every setup ID, record candidate evidence and disagreements | 621,129 roots |
| linkage | Generate explicit supplemental relation IDs, check roles and directions, replay exact and derived pairs, compare witnesses and alternative invalidations | 46,901,249 relations |
| chains | Reproduce PA boundary IDs, verify selected certificates and fingerprint all compact sign and last-point chains | 145,254,364 signs and 42,451,377 last points |
| locations | Stream compact optional evidence in root, timeframe, bar ordinal and range ID order and hash every candidate evidence ID, row hash and relation ID | 1,401,765,005 rows |

All outcomes are diagnostics on a fixed snapshot. Candidate links are supplemental and retain their own identity. The location stream uses the existing conditional logical-row representation. The per-stage digest binds the ordered partition keys, counts and digests. Its definition includes the fixed partition plan. Timings and worker interleaving are excluded.

The admission report includes alternative invalidation times and two boundary interpretations. Some fields describe observations made after a proposed completion time. Keep them out of trading features, setup construction and official transitions. The linkage report separates alternatives that had expired before formation from invalidations during formation. A simultaneous invalidation counts in the latter category. It does not settle the authority of any alternative or resolve incomplete coverage of other subjects.

## Inspect progress

Run this read-only check from the matching checkout on the server. It verifies committed partitions and finished-stage receipts against the deployed snapshot. Compare the last committed time and the counters across checks. Task Scheduler can ignore overlapping triggers while one instance is running.

```powershell
& 'C:\Python312\python.exe' -I -B -S 'C:\MoeBotActive\group9-preparation\MoeBot_Trading_System\Group_9\code\group9_master_v5_status.py'
```

The active record is in `D:\MoeBotVault\Group_9\admission_20261219\status.json`. The adjacent files include the SQLite journal of committed units, stage reports, event log, and a final receipt only after all stages pass. On error, inspect `errors.log`. The previous master status records the changeover and points to the active file.

## Recovery and limits

A startup trigger and a repeating two-minute trigger invoke the pinned Python entry point. IgnoreNew and an exclusive SQLite lock prevent duplicate writers. A process restart verifies each completed partition and resumes outstanding work. An interrupted partition can run again. Disk or memory pressure defers work. Transient exceptions use bounded retries. Integrity errors require diagnosis. A process that is alive but hung needs investigation if checkpoints stop advancing.

The runtime copy and V4 rollback files are in `C:\MoeBotWork\group9_runtime\master_v5_20261219`. The task binds the runtime manifest SHA-256. The code directory grants Local Service read and execute access. Only the separate output directory grants it modify access for this workflow. Preserve the deployed snapshot, including its checkpoint database. A changed input identity, code hash or checkpoint must be investigated before creating a new snapshot.

The final state is `REVIEW_REQUIRED`. It preserves the Group 8 closure and Group 9 freeze. Approval of supplemental evidence, a decision on range expiry, Dow context and linked invalidations, final resolver, production sizing, resource checks and separate annual authorization remain outstanding. This task has no annual executor or broker path.
