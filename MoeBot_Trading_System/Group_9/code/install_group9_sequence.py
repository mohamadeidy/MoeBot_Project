"""Install from a reviewed, pinned Git commit. Run with elevated Windows Python."""
from pathlib import Path
import ctypes
import json
import os
import re
import subprocess
import sys
import time

ROOT = Path("C:/Program Files/MoeBotSequence")
OUT = Path("D:/MoeBotVault/Group_9/sequence_20261226")
REPO = Path("C:/MoeBotActive/group9-preparation")
FILES = ("Group_9/code/group9_sequence.py", "Group_9/code/group9_all_paths.py",
         "Group_9/code/group9_linkage_policy_comparison.py", "groups9_15_shared/group_executor.py")
TASK = "MoeBot-OfficialSequence-9-15"


def install(sha):
    if not re.fullmatch("[0-9a-f]{40}", sha) or not ctypes.windll.shell32.IsUserAnAdmin():
        raise SystemExit("Administrator PowerShell and full commit SHA required")
    blobs = {}
    for path in FILES:
        b = subprocess.check_output(["git", "-C", str(REPO), "show", sha + ":MoeBot_Trading_System/" + path])
        compile(b, path, "exec")
        blobs[Path(path).name] = b
    if ROOT.exists():
        if ROOT.is_junction() or ROOT.is_symlink() or not (ROOT / "commit.txt").is_file() or (ROOT / "commit.txt").read_text() != sha:
            raise SystemExit("Existing runtime requires review")
        for file, data in blobs.items():
            if (ROOT / file).read_bytes() != data:
                raise SystemExit("Runtime drift")
    else:
        if OUT.exists():
            raise SystemExit("Existing output requires review")
        probe = OUT.parent / "linkage_policy_20261226/report.json"
        if not probe.is_file():
            raise SystemExit("Missing linkage comparison")
        ROOT.mkdir()
        OUT.mkdir()
        for path, access in [(ROOT, "RX"), (OUT, "M")]:
            subprocess.run(["icacls.exe", str(path), "/inheritance:r", "/grant:r",
                            "*S-1-5-32-544:(OI)(CI)F", "*S-1-5-18:(OI)(CI)F",
                            "*S-1-5-19:(OI)(CI)" + access], check=True)
        (ROOT / "approved").mkdir()
        for file, data in blobs.items():
            (ROOT / file).write_bytes(data)
        (ROOT / "commit.txt").write_text(sha)
    ps = r"""
$ErrorActionPreference='Stop'
$name='MoeBot-OfficialSequence-9-15'
$python='C:\Python312\python.exe'
$arg='-I -B -S -u "C:\Program Files\MoeBotSequence\group9_sequence.py"'
$task=Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
if($task){
    if($task.Actions.Execute -ne $python -or $task.Actions.Arguments -ne $arg -or $task.Principal.UserId -notin @('LOCAL SERVICE','S-1-5-19','NT AUTHORITY\LOCAL SERVICE')){throw 'Task conflict'}
}else{
    $a=New-ScheduledTaskAction -Execute $python -Argument $arg -WorkingDirectory 'D:\MoeBotVault\Group_9\sequence_20261226'
    $t=@((New-ScheduledTaskTrigger -AtStartup),(New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(3) -RepetitionInterval (New-TimeSpan -Minutes 3)))
    $s=New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
    $p=New-ScheduledTaskPrincipal -UserId 'S-1-5-19' -LogonType ServiceAccount -RunLevel Limited
    Register-ScheduledTask -TaskName $name -Action $a -Trigger $t -Settings $s -Principal $p | Out-Null
}
if($task.State -ne 'Running'){Start-ScheduledTask -TaskName $name}
Start-Sleep -Seconds 3
Get-ScheduledTask -TaskName $name | Select-Object TaskName,State
"""
    subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps], check=True)
    status = OUT / "status.json"
    for _ in range(12):
        if status.exists():
            print(status.read_text())
            return
        time.sleep(1)
    raise SystemExit("Task registered but no reported progress. Check Windows Task Scheduler.")


if __name__ == "__main__":
    install(sys.argv[1])
