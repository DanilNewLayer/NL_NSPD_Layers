"""Установка корневых сертификатов Минцифры в хранилище пользователя Windows.

Сертификаты кладутся в CurrentUser\\Root (корневые) и CurrentUser\\CA
(промежуточные) — именно это хранилище читает Qt/OpenSSL в QGIS,
права администратора не нужны.
"""

from __future__ import annotations

import glob
import os
import subprocess
import tempfile

_PS = r"""
$ErrorActionPreference = 'Stop'
$out = @()
$files = Get-Content -LiteralPath '{list}' -Encoding UTF8
foreach ($f in $files) {{
  if (-not (Test-Path -LiteralPath $f)) {{ continue }}
  try {{
    $c = Get-PfxCertificate -FilePath $f
    $store = if ($c.Subject -eq $c.Issuer) {{ 'Root' }} else {{ 'CA' }}
    $s = New-Object System.Security.Cryptography.X509Certificates.X509Store($store, 'CurrentUser')
    $s.Open([System.Security.Cryptography.X509Certificates.OpenFlags]::ReadWrite)
    $s.Add($c)
    $s.Close()
    $out += ("OK`t{{0}}`t{{1}}" -f $store, $c.Subject)
  }} catch {{
    $out += ("ERR`t{{0}}`t{{1}}" -f (Split-Path $f -Leaf), $_.Exception.Message)
  }}
}}
$out | Out-File -LiteralPath '{result}' -Encoding UTF8
"""


def _powershell() -> str:
    """Путь к powershell.exe (в окружении QGIS PATH может быть урезан)."""
    import shutil

    for name in ("powershell.exe", "powershell", "pwsh.exe", "pwsh"):
        path = shutil.which(name)
        if path:
            return path
    fallback = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                            r"System32\WindowsPowerShell\v1.0\powershell.exe")
    return fallback if os.path.exists(fallback) else "powershell"


def find_certificates(folder: str) -> list[str]:
    """Ищет .cer/.crt/.pem в папке (без рекурсии)."""
    found = []
    for pattern in ("*.cer", "*.crt", "*.pem", "*.der"):
        found.extend(glob.glob(os.path.join(folder, pattern)))
    return sorted(found)


def install_certificates(files: list[str]) -> list[str]:
    """Устанавливает сертификаты в хранилище текущего пользователя.

    Возвращает список строк-отчётов вида ``OK  Root  CN=...``.
    """
    if not files:
        return ["нет файлов сертификатов"]

    tmpdir = tempfile.mkdtemp(prefix="nspd-certs-")
    list_file = os.path.join(tmpdir, "files.txt")
    result_file = os.path.join(tmpdir, "result.txt")
    with open(list_file, "w", encoding="utf-8") as fh:
        fh.write("\n".join(files))

    script = _PS.format(list=list_file.replace("'", "''"),
                        result=result_file.replace("'", "''"))
    # argv фиксирован, shell=False, скрипт передаётся одним аргументом,
    # а пути в нём экранированы — пользовательский ввод не исполняется.
    completed = subprocess.run(  # nosec B603
        [_powershell(), "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True, text=True, timeout=120,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if os.path.exists(result_file):
        with open(result_file, encoding="utf-8-sig") as fh:
            return [line.strip() for line in fh if line.strip()]
    return [f"ошибка установки: {completed.stderr.strip()[:400]}"]
