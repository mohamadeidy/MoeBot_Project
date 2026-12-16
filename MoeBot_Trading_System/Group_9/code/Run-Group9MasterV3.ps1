$ErrorActionPreference='Stop'
$root=$PSScriptRoot
$vault='D:\MoeBotVault\Group_9\base_shards_20261216'
$log='C:\MoeBotWork\group9_master_20261216.log'
$status='C:\MoeBotWork\group9_master_status_20261216.json'
$repo='C:\MoeBotActive\group9-preparation\MoeBot_Trading_System'
$python='C:\Python312\python.exe'
function Publish-State($state,$reason){
  $groups=@()
  foreach($n in 9..15){
    $g=Get-Content "$repo\Group_$n\STATUS.json" -Raw|ConvertFrom-Json
    $groups+=@{group=$n;semantic_freeze_complete=$g.semantic_freeze_complete;real_execution_authorized=$g.real_execution_authorized;remaining_gates=@($g.remaining_gates);execution_command_present=(Test-Path "$repo\Group_$n\EXECUTION_COMMAND.json")}
  }
  $body=@{updated=[DateTimeOffset]::Now.ToString('o');state=$state;reason=$reason;group=9;next_action='GROUP9_SUPPLEMENTAL_EVIDENCE_AND_PHYSICAL_HANDOFF_APPROVAL';annual_execution_authorized=$false;live_execution_authorized=$false;group9_closed=$false;groups=$groups}
  $tmp="$status.tmp";$body|ConvertTo-Json -Depth 7|Set-Content $tmp -Encoding UTF8;Move-Item -LiteralPath $tmp -Destination $status -Force
}
try{
  $m=Get-Content "$root\runtime_manifest.json" -Raw|ConvertFrom-Json
  foreach($f in $m.files){if((Get-FileHash -LiteralPath (Join-Path $root $f.name) -Algorithm SHA256).Hash.ToLowerInvariant() -ne $f.sha256){throw 'RUNTIME_HASH_DRIFT'}}
  if(Test-Path "$root\FAILED.json"){Publish-State 'BLOCKED_ERROR' 'BASE_SHARD_WORKER_FAILED_REVIEW_LOG';exit 1}
  if(Test-Path "$vault\receipt.json"){
    & $python -c "import sys;sys.path.insert(0,r'$root');from group9_real_root_inventory import load_hashed;from pathlib import Path;p=Path(r'$vault');r=load_hashed(p/'receipt.json');m=load_hashed(p/'report.json');assert r['status']=='PASS' and r['report_hash_ref']==m['report_hash'] and m['status']=='PASS_REUSABLE_BASE_SHARDS_ONLY' and m['root_count']==621129 and m['shard_count']==166"
    if($LASTEXITCODE -ne 0){throw 'BASE_RECEIPT_INVALID'}
    Publish-State 'BLOCKED_RELEASE_APPROVAL' 'BASE_SHARDS_COMPLETE; SUPPLEMENTAL_EVIDENCE_ADMISSION_AND_PHYSICAL_HANDOFF_REQUIRED'
    exit 0
  }
  if(Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'"|Where-Object {$_.CommandLine -match 'group9_v3_|group_executor.py'}){Publish-State 'WAITING_EXISTING_WORKER' 'NO_DUPLICATE_WORKER';exit 0}
  if((Get-PSDrive C).Free -lt (120GB+2500000000) -or (Get-PSDrive D).Free -lt (30GB+2500000000)){Publish-State 'BLOCKED_RESOURCE' 'DISK_FLOOR';exit 0}
  Publish-State 'RUNNING' 'BASE_SHARD_MATERIALIZATION'
  Add-Content -LiteralPath $log -Value ("RUN_START="+[DateTimeOffset]::Now.ToString('o')+" COMMIT="+$m.commit)
  $ErrorActionPreference='Continue'
  & $python -u "$root\group9_v3_base_shard_materializer.py" --schema "$root\02_SCHEMA.sql" 2>&1|ForEach-Object{$_.ToString()}|Out-File -LiteralPath $log -Append -Encoding utf8
  $rc=$LASTEXITCODE
  $ErrorActionPreference='Stop'
  Add-Content -LiteralPath $log -Value ("RUN_EXIT="+$rc+" TIME="+[DateTimeOffset]::Now.ToString('o'))
  if($rc -ne 0 -or -not(Test-Path "$vault\receipt.json")){throw "BASE_WORKER_EXIT_$rc"}
  Publish-State 'BLOCKED_RELEASE_APPROVAL' 'BASE_SHARDS_COMPLETE; SUPPLEMENTAL_EVIDENCE_ADMISSION_AND_PHYSICAL_HANDOFF_REQUIRED'
  exit 0
}catch{
  Add-Content -LiteralPath $log -Value ("MASTER_BLOCKED="+$_.Exception.Message)
  @{error=$_.Exception.Message;time=[DateTimeOffset]::Now.ToString('o')}|ConvertTo-Json|Set-Content "$root\FAILED.json" -Encoding UTF8
  Publish-State 'BLOCKED_ERROR' $_.Exception.Message
  exit 1
}