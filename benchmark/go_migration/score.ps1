<#
.SYNOPSIS
  Puntua la solucion Go de una LLM contra los golden fixtures de Python.

.EXAMPLE
  .\score.ps1 -Model "qwen2.5-coder-14b" -Tier 3 -Solution .\mi_solucion.go -Variant B
  .\score.ps1 -Model reference -Tier all -Solution .\harness\reference\solution.go

Tier: 1 | 2 | 3 | 4 | all.  El tier 4 corre TODOS los tests contra un unico .go
(el modulo completo). Los tiers 1-3 aislan solo su test file: un modelo que solo
migro la tarea 2 no se rompe por no tener las funciones de la tarea 3.
Appendea una linea a results\results.jsonl.
#>
param(
  [Parameter(Mandatory)][string]$Model,
  [Parameter(Mandatory)][string]$Solution,
  [ValidateSet("1","2","3","4","all")][string]$Tier = "all",
  [string]$Variant = "A",      # A = prompt crudo, B = prompt con spec
  [int]$Attempt = 1,
  [string]$Notes = ""
)
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$h = Join-Path $root "harness"
$golden = Join-Path $h "golden.json"
if (-not (Test-Path $golden)) { throw "Falta golden.json: corre python harness/gen_golden.py" }
$Solution = (Resolve-Path $Solution).Path

function Run-Tier($t) {
  $tmp = Join-Path ([IO.Path]::GetTempPath()) ("gobench_" + [guid]::NewGuid().ToString("N"))
  New-Item -ItemType Directory $tmp, "$tmp\testdata" | Out-Null
  try {
    Copy-Item $golden "$tmp\testdata\golden.json"
    Copy-Item "$h\common_test.go" $tmp
    # Se fuerza el nombre de paquete: no se penaliza que la LLM elija otro.
    $code = (Get-Content $Solution -Raw -Encoding UTF8) -replace '(?m)^\s*package\s+\w+', 'package helpers'
    [IO.File]::WriteAllText("$tmp\solution.go", $code, (New-Object Text.UTF8Encoding $false))
    "module bench`n`ngo 1.21" | Set-Content "$tmp\go.mod" -Encoding ascii
    $tests = if ($t -eq "4") { 1,2,3 } else { @([int]$t) }
    foreach ($n in $tests) { Copy-Item "$h\t${n}_test.go" $tmp }
    Push-Location $tmp
    $vet = (go vet ./... 2>&1 | Out-String)
    $build = (go build ./... 2>&1 | Out-String)
    $compiled = ($LASTEXITCODE -eq 0)
    $pass = 0; $fail = 0; $hardPass = 0; $hardTotal = 0; $err = ""
    if ($compiled) {
      $events = go test -json -timeout 60s ./... 2>&1 | ForEach-Object { try { $_ | ConvertFrom-Json } catch {} }
      foreach ($e in $events) {
        if ($e.Test -and $e.Test -like "*/*" -and $e.Action -in "pass","fail") {
          $isHard = $e.Test -like "*inner_nan*"
          if ($isHard) { $hardTotal++ }
          if ($e.Action -eq "pass") { $pass++; if ($isHard) { $hardPass++ } } else { $fail++ }
        }
        if ($e.Test -and $e.Test -notlike "*/*" -and $e.Action -eq "fail") { $err += "$($e.Test) " }
      }
      if (($pass + $fail) -eq 0) { $err += "sin tests ejecutados (panic/timeout?)" }
    } else { $err = ($build -split "`n" | Select-Object -First 5) -join " | " }
    Pop-Location
    $total = $pass + $fail
    [pscustomobject]@{
      ts = (Get-Date).ToString("s"); model = $Model; variant = $Variant; attempt = $Attempt
      tier = $t; compiled = $compiled; vet_clean = [string]::IsNullOrWhiteSpace($vet)
      cases_pass = $pass; cases_total = $total
      pass_rate = if ($total) { [math]::Round($pass / $total, 3) } else { 0 }
      hard_pass = $hardPass; hard_total = $hardTotal
      failed_funcs = $err.Trim(); notes = $Notes
    }
  } finally { Set-Location $root; Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue }
}

$tiers = if ($Tier -eq "all") { "1","2","3","4" } else { @($Tier) }
$out = Join-Path $root "results\results.jsonl"
foreach ($t in $tiers) {
  $r = Run-Tier $t
  ($r | ConvertTo-Json -Compress) | Add-Content $out -Encoding UTF8
  "{0,-22} tier {1}  compiled={2}  {3}/{4} ({5})  hard {6}/{7}  {8}" -f $r.model, $r.tier, $r.compiled, $r.cases_pass, $r.cases_total, $r.pass_rate, $r.hard_pass, $r.hard_total, $r.failed_funcs
}
