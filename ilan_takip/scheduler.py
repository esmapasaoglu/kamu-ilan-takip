"""Windows Görev Zamanlayıcı ile günlük çalıştırma."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

GOREV_ADI = "KamuIlanTakip"


def kur(saat: str, proje: Path) -> str:
    python = Path(sys.executable)
    pythonw = python.with_name("pythonw.exe")  # konsol penceresi açılmasın
    calistirici = pythonw if pythonw.exists() else python
    main = proje / "main.py"
    # PowerShell ile: bilgisayar o saatte kapalıysa açılınca çalıştır (StartWhenAvailable)
    ps = f"""
$a = New-ScheduledTaskAction -Execute '{calistirici}' -Argument '"{main}" calistir' -WorkingDirectory '{proje}'
$t = New-ScheduledTaskTrigger -Daily -At '{saat}'
$s = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 30)
Register-ScheduledTask -TaskName '{GOREV_ADI}' -Action $a -Trigger $t -Settings $s -Description 'Kamu ilanlarini tarar ve telefona bildirir' -Force | Out-Null
'ok'
"""
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, errors="replace",
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or r.stdout.strip())
    return f"'{GOREV_ADI}' görevi her gün {saat} için kuruldu."


def kaldir() -> str:
    r = subprocess.run(["schtasks", "/Delete", "/TN", GOREV_ADI, "/F"], capture_output=True, text=True, errors="replace",
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return r.stdout.strip() or r.stderr.strip()


def durum() -> str | None:
    """Kurulu görevin günlük saatini ('09:00') döndürür; görev yoksa None."""
    ps = (f"$t = Get-ScheduledTask -TaskName '{GOREV_ADI}' -ErrorAction SilentlyContinue; "
          "if ($t) { ([datetime]$t.Triggers[0].StartBoundary).ToString('HH:mm') }")
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, errors="replace",
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    cikti = r.stdout.strip()
    return cikti or None
