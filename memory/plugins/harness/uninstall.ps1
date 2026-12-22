# 卸载 ydsz-memory 终端接入：.\uninstall.ps1 [-Terminals a,b] [-Project <dir>]
param(
  [string]$Terminals = $env:ydsz_TERMINALS,
  [string]$Project = $env:ydsz_PROJECT_DIR
)
$ErrorActionPreference = 'Stop'
$Repo = if ($env:ydsz_memory_REPO) { $env:ydsz_memory_REPO } else { 'https://github.com/TencentCloud/ydsz-memory' }
$Ref = if ($env:ydsz_memory_REF) { $env:ydsz_memory_REF } else { 'main' }
$Spec = "git+$Repo@$Ref#subdirectory=plugins/harness"
$argsList = @('uninstall', '--terminals', $Terminals, '--project', $Project)
if (Get-Command uvx -ErrorAction SilentlyContinue) { & uvx --from $Spec ydsz-memory-harness @argsList; exit $LASTEXITCODE }
if (Get-Command pipx -ErrorAction SilentlyContinue) { & pipx run --spec $Spec ydsz-memory-harness @argsList; exit $LASTEXITCODE }
$venv = Join-Path $env:TEMP 'ydsz-memory-harness-venv'
if (Get-Command python -ErrorAction SilentlyContinue) {
  $installKey = python -c "import hashlib,sys;print(hashlib.sha256(sys.argv[1].encode()).hexdigest()[:20])" $Spec
  if ($LASTEXITCODE -eq 0 -and (Test-Path (Join-Path "$venv-$installKey" 'Scripts\ydsz-memory-harness.exe'))) {
    $venv = "$venv-$installKey"
  }
}
$exe = Join-Path $venv 'Scripts\ydsz-memory-harness.exe'
if (-not (Test-Path $exe)) { throw '先运行 install.ps1' }
& $exe @argsList
exit $LASTEXITCODE
