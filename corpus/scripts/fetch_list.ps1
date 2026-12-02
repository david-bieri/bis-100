# Download every row of corpus\download_list.csv into corpus\<local_path>, skipping files already present.
# Run from the repo root:  powershell -ExecutionPolicy Bypass -File corpus\scripts\fetch_list.ps1 [-ListPath corpus/download_gaps.csv]
param([string]$ListPath = "corpus/download_list.csv")
$rows = @(Import-Csv $ListPath)
"reading $($rows.Count) rows from $ListPath"
$ok = 0; $fail = 0
foreach ($row in $rows) {
  $dest = Join-Path "corpus" $row.local_path
  if (Test-Path $dest) { continue }
  New-Item -ItemType Directory -Force (Split-Path $dest) | Out-Null
  try {
    Invoke-WebRequest -Uri $row.url -OutFile $dest -UserAgent "bis-corpus-pilot/0.1"
    $bytes = (Get-Item $dest).Length
    $head = [System.IO.File]::ReadAllBytes($dest)[0..4] -join ","
    if ($head -ne "37,80,68,70,45") { Remove-Item $dest; throw "not a PDF (got HTML?)" }   # %PDF-
    "ok   $($row.local_path)  $bytes"; $ok++
  } catch {
    "FAIL $($row.local_path)  $($row.url) : $($_.Exception.Message.Split("`n")[0])"; $fail++
  }
  Start-Sleep -Seconds 2
}
"done: $ok downloaded, $fail failed"
