# ydsz-memory 终端接入（Windows PowerShell）
#
#   .\install.ps1 -Url https://<memory-host>/mcp/ -Token omcp_…
#
# 环境变量等价：ydsz_memory_URL / ydsz_memory_TOKEN / ydsz_TERMINALS / ydsz_PROJECT_DIR
param(
  [string]$Url = $env:ydsz_memory_URL,
  [string]$Token = $env:ydsz_memory_TOKEN,
  [string]$Terminals = $env:ydsz_TERMINALS,
  [string]$Project = $env:ydsz_PROJECT_DIR
)
$ErrorActionPreference = 'Stop'
$Repo = if ($env:ydsz_memory_REPO) { $env:ydsz_memory_REPO } else { 'https://github.com/TencentCloud/ydsz-memory' }
$Ref = if ($env:ydsz_memory_REF) { $env:ydsz_memory_REF } else { 'main' }
$Spec = "git+$Repo@$Ref#subdirectory=plugins/harness"

if (-not $Url) { throw '缺少 -Url（例如 https://memory.example.com/mcp/）' }
if (-not $Token) { throw '缺少 -Token（或在环境中设置 ydsz_memory_TOKEN）' }

$argsList = @('install', '--url', $Url, '--terminals', $Terminals, '--project', $Project)

$previousToken = $env:ydsz_memory_TOKEN
$env:ydsz_memory_TOKEN = $Token
try {
  if (Get-Command uvx -ErrorAction SilentlyContinue) {
    & uvx --from $Spec ydsz-memory-harness @argsList
    exit $LASTEXITCODE
  }
  if (Get-Command pipx -ErrorAction SilentlyContinue) {
    & pipx run --spec $Spec ydsz-memory-harness @argsList
    exit $LASTEXITCODE
  }

  $installKey = python -c "import hashlib,sys;print(hashlib.sha256(sys.argv[1].encode()).hexdigest()[:20])" $Spec
  if ($LASTEXITCODE -ne 0) { throw "Unable to identify the requested installer revision" }
  $venv = Join-Path $env:TEMP "ydsz-memory-harness-venv-$installKey"
  $exe = Join-Path $venv 'Scripts\ydsz-memory-harness.exe'
  if (-not (Test-Path $exe)) {
    Write-Host "· 创建临时虚拟环境: $venv"
    python -m venv $venv
    & (Join-Path $venv 'Scripts\python.exe') -m pip install --quiet --upgrade pip
    & (Join-Path $venv 'Scripts\python.exe') -m pip install --quiet $Spec
  }
  & $exe @argsList
  exit $LASTEXITCODE
} finally {
  $env:ydsz_memory_TOKEN = $previousToken
}
