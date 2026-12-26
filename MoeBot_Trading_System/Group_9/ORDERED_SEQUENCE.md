# Ordered Group 9 to 15 processing

The Windows task MoeBot-OfficialSequence-9-15 runs under Local Service. It checks at boot and every three minutes, ignores duplicate starts and holds an exclusive SQLite lock. Outputs and events are in D:\MoeBotVault\Group_9\sequence_20261226. The earlier V5 output remains unchanged.

Group 9 uses the pinned Group 8 checkpoint, V5 receipts and linkage comparison 0e722eda. The preview stores a row per setup, split by year, family and timeframe. Verified completed files are skipped on restart. Interrupted units resume at the scope boundary. A data integrity failure requires inspection of last_error.txt and integrity_hold.txt before clearing the hold. Temporary resource failures can resume on a subsequent invocation.

Each structural or ICT mandatory role has an independently linked set of valid intervals. Intersect their unions. A link ceases to support at its invalidation time. A distinct link available at that instant can preserve coverage. An authoritative root stop wins a tie. The first coverage gap after completion is terminal. The descriptive root lifecycle and the raw opposite event are distinct. Exact and conditional MTF results are separate. For Wyckoff, each sign stays with its own retest. Retain alternative clocks and unresolved cases. Never use the retrospective preview as a trading feature, closure or certificate.

## Official transition boundary

Only the current group can run. A future group is never prepared ahead of closure. The trusted administrator-installed release directory is C:\Program Files\MoeBotSequence\approved\Group_N. The supervisor never downloads or authorizes workers. This adapter uses normalized release documents. A hash alone is not authorization. Keep this directory outside worker write access.

* closure.json requires group, officially_closed true, status OFFICIALLY_CLOSED, predecessor_closure_hash, release_hash, handoff_hash and closure_hash. Group 14 also requires robustness_edge_pass true.
* union.json and release.json must report PASS for that group, with a complete positive shard count in the union. The release self-hash and predecessor closure must match. handoff.json follows group_handoff.py with both complete document digests and its manifest_hash.
* Without closure, only an authorized FULL_ANNUAL_SHARDS preflight can dispatch that same group. The bundle requires STATUS.json with semantic freeze and authorization, plan.json, preflight.json, EXECUTION_COMMAND.json and a frozen Python worker. The preflight must attest the plan, command digest, resource gate and exact predecessor. Group 14 binds a frozen untouched holdout.json. Check the validators in group9_sequence.py for the fields. The existing shard executor owns progress. Shard completion never closes a group.
* These production bundles are absent from the current project snapshot. An official authority must supply them. Missing files cause a wait, invalid ones block. No automatic approval or live trading. Group 15 stops at integration review after official Group 14 closure and robustness PASS.

Run the installer with administrator Python 3.12 from the fixed server checkout after fetching the reviewed Git commit. Pass its full SHA as the sole argument. No checkout changes are required. Inspect status.json for the current scope, saved count or missing prerequisite. Check review/preview.json for aggregate results.
