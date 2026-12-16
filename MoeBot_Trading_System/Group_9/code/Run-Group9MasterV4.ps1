$ErrorActionPreference='Stop'
$root=$PSScriptRoot
$base='D:\MoeBotVault\Group_9\base_shards_20261216'
$vault='D:\MoeBotVault\Group_9\supplemental_source_20261216'
$log='C:\MoeBotWork\group9_master_v4_20261216.log'
$status='C:\MoeBotWork\group9_master_status_20261216.json'
$python='C:\Python312\python.exe'
function Publish-State($state,$reason){
  $body=@{updated=[DateTimeOffset]::Now.ToString('o');state=$state;reason=$reason;group=9;next_action='SUPPLEMENTAL_RELEASE_ADMISSION_AND_FINAL_RESOLVER';annual_execution_authorized=$false;live_execution_authorized=$false;group9_closed=$false;base_shards_complete=$true;master_version=4}
  $tmp="$status.tmp";$body|ConvertTo-Json -Depth 5|Set-Content $tmp -Encoding UTF8;Move-Item -LiteralPath $tmp -Destination $status -Force
}
try{
  $m=Get-Content "$root\runtime_manifest.json" -Raw|ConvertFrom-Json
  foreach($f in $m.files){if((Get-FileHash -LiteralPath (Join-Path $root $f.name) -Algorithm SHA256).Hash.ToLowerInvariant() -ne $f.sha256){throw 'RUNTIME_HASH_DRIFT'}}
  if(Test-Path "$root\FAILED.json"){Publish-State 'BLOCKED_ERROR' 'SUPPLEMENTAL_WORKER_FAILED_REVIEW_LOG';exit 1}
  if(-not(Test-Path "$base\receipt.json")){Publish-State 'BLOCKED_DEPENDENCY' 'BASE_RECEIPT_REQUIRED';exit 0}
  if(Test-Path "$vault\receipt.json"){
    & $python -c "import sys;sys.path.insert(0,r'$root');from group9_real_root_inventory import load_hashed;from pathlib import Path;p=Path(r'$vault');r=load_hashed(p/'receipt.json');m=load_hashed(p/'report.json');assert r['status']=='PASS' and r['report_hash_ref']==m['report_hash'] and m['status']=='PASS_SUPPLEMENTAL_SOURCE_OVERLAY_NON_RELEASE'"
    if($LASTEXITCODE -ne 0){throw 'OVERLAY_RECEIPT_INVALID'}
    Publish-State 'BLOCKED_RELEASE_APPROVAL' 'SUPPLEMENTAL_SOURCE_COMPLETE; FINAL_ADMISSION_AND_RESOLVER_REQUIRED'
    exit 0
  }
  if(Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'"|Where-Object {$_.CommandLine -match 'group9_v3_|group_executor.py'}){Publish-State 'WAITING_EXISTING_WORKER' 'NO_DUPLICATE_WORKER';exit 0}
  if((Get-PSDrive C).Free -lt 123GB -or (Get-PSDrive D).Free -lt 33GB){Publish-State 'BLOCKED_RESOURCE' 'DISK_FLOOR';exit 0}
  Publish-State 'RUNNING' 'SUPPLEMENTAL_SOURCE_OVERLAY'
  Add-Content -LiteralPath $log -Value ("RUN_START="+[DateTimeOffset]::Now.ToString('o')+" COMMIT="+$m.commit)
  $ErrorActionPreference='Continue'
  & $python -u "$root\group9_v3_supplemental_source_overlay.py" 2>&1|ForEach-Object{$_.ToString()}|Out-File -LiteralPath $log -Append -Encoding utf8
  $rc=$LASTEXITCODE
  $ErrorActionPreference='Stop'
  Add-Content -LiteralPath $log -Value ("RUN_EXIT="+$rc+" TIME="+[DateTimeOffset]::Now.ToString('o'))
  if($rc -ne 0 -or -not(Test-Path "$vault\receipt.json")){throw "OVERLAY_WORKER_EXIT_$rc"}
  Publish-State 'BLOCKED_RELEASE_APPROVAL' 'SUPPLEMENTAL_SOURCE_COMPLETE; FINAL_ADMISSION_AND_RESOLVER_REQUIRED'
  exit 0
}catch{
  Add-Content -LiteralPath $log -Value ("MASTER_BLOCKED="+$_.Exception.Message)
  @{error=$_.Exception.Message;time=[DateTimeOffset]::Now.ToString('o')}|ConvertTo-Json|Set-Content "$root\FAILED.json" -Encoding UTF8
  Publish-State 'BLOCKED_ERROR' $_.Exception.Message
  exit 1
}