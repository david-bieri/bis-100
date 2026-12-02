# fetch_list.ps1 - download a corpus fetch list on the user's own machine.
#
# Use when the agent's sandbox cannot reach the source site. The list is a CSV with
# columns: local_path,url[,fallback_url][,expected_pages]
#   local_path      path relative to -Root where the file should land
#   url             primary URL
#   fallback_url    optional second URL, typically an Internet Archive capture:
#                   https://web.archive.org/web/<YYYY>id_/<retired-url>
#   expected_pages  optional; not checked here (see check_pdfs.py)
#
# Files already on disk are skipped, so the script is safe to re-run.
# A download that does not start with %PDF- (an HTML error or redirect page saved
# under a .pdf name) is deleted and counted as a failure.
#
# PowerShell:  powershell -ExecutionPolicy Bypass -File scripts\fetch_list.ps1 -ListPath corpus\download_gaps.csv -Root corpus
# Git Bash:    powershell.exe -ExecutionPolicy Bypass -File scripts/fetch_list.ps1 -ListPath corpus/download_gaps.csv -Root corpus
#
# Note for maintainers: PowerShell variable names ignore case. Never give a local
# variable the same name as a parameter in another case ($ListPath vs $listpath):
# a typed parameter would silently coerce the CSV rows to one string and the loop
# would process nothing.

param(
  [Parameter(Mandatory = $true)][string]$ListPath,
  [string]$Root = ".",
  [string]$UserAgent = "corpus-fetch/1.0",
  [int]$DelaySeconds = 2
)

$rows = @(Import-Csv $ListPath)
"reading $($rows.Count) rows from $ListPath"
if ($rows.Count -eq 0) { throw "no rows read from $ListPath - check the file and its header" }

function Get-Pdf([string]$Url, [string]$Dest) {
  Invoke-WebRequest -Uri $Url -OutFile $Dest -UserAgent $UserAgent -UseBasicParsing
  $magic = [System.IO.File]::ReadAllBytes($Dest)[0..4] -join ","
  if ($magic -ne "37,80,68,70,45") { Remove-Item $Dest; throw "not a PDF (HTML page?)" }
}

$okCount = 0; $failCount = 0; $skipCount = 0
foreach ($row in $rows) {
  $dest = Join-Path $Root $row.local_path
  if (Test-Path $dest) { $skipCount++; continue }
  New-Item -ItemType Directory -Force (Split-Path $dest) | Out-Null
  $sources = @($row.url)
  if ($row.PSObject.Properties.Name -contains "fallback_url" -and $row.fallback_url) { $sources += $row.fallback_url }
  $done = $false; $lastError = ""
  foreach ($src in $sources) {
    try {
      Get-Pdf $src $dest
      "ok   $($row.local_path)  $((Get-Item $dest).Length)  $src"
      $okCount++; $done = $true; break
    } catch {
      $lastError = "$src : $($_.Exception.Message.Split("`n")[0])"
      if (Test-Path $dest) { Remove-Item $dest }
    }
    Start-Sleep -Seconds $DelaySeconds
  }
  if (-not $done) { "FAIL $($row.local_path)  $lastError"; $failCount++ }
  Start-Sleep -Seconds $DelaySeconds
}
"done: $okCount downloaded, $skipCount already present, $failCount failed"
