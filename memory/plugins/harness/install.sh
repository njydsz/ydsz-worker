#!/usr/bin/env sh
# ydsz-memory 终端接入（macOS / Linux）
#
#   ./install.sh --url https://<memory-host>/mcp/ --token omcp_…
#
# 也支持环境变量：ydsz_memory_URL / ydsz_memory_TOKEN / ydsz_TERMINALS / ydsz_PROJECT_DIR
# 脚本只负责把安装器拉起来；token 不会写进仓库，保存在用户目录。
set -eu

REPO="${ydsz_memory_REPO:-https://github.com/TencentCloud/ydsz-memory}"
REF="${ydsz_memory_REF:-main}"
SPEC="git+${REPO}@${REF}#subdirectory=plugins/harness"

URL="${ydsz_memory_URL:-}"
TOKEN="${ydsz_memory_TOKEN:-}"
TERMINALS="${ydsz_TERMINALS:-}"
PROJECT="${ydsz_PROJECT_DIR:-}"

usage() {
  cat <<'USAGE'
用法: install.sh --url <MCP 地址> [--token <omcp_…>] [--terminals codex] [--project <dir>]

  --url       必填，例如 https://memory.example.com/mcp/
  --token     该接入端专用的空间 token；也可用环境变量 ydsz_memory_TOKEN
  --terminals 单选：claude-code、codex、cursor、kiro、dsh 或 antigravity（默认交互选择）
  --project   只装到这个项目目录（默认全局）
USAGE
}

while [ $# -gt 0 ]; do
  case "$1" in
    --url) URL="$2"; shift 2 ;;
    --token) TOKEN="$2"; shift 2 ;;
    --terminals) TERMINALS="$2"; shift 2 ;;
    --project) PROJECT="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "未知参数: $1" >&2; usage; exit 1 ;;
  esac
done

if [ -z "$URL" ]; then echo "缺少 --url" >&2; usage; exit 1; fi
if [ -z "$TOKEN" ]; then echo "缺少 --token（或用 ydsz_memory_TOKEN）" >&2; usage; exit 1; fi

run_installer() {
  ydsz_memory_TOKEN="$TOKEN" "$@" install \
    --url "$URL" --terminals "$TERMINALS" --project "$PROJECT"
}

if command -v uvx >/dev/null 2>&1; then
  run_installer uvx --from "$SPEC" ydsz-memory-harness
  exit 0
fi
if command -v pipx >/dev/null 2>&1; then
  run_installer pipx run --spec "$SPEC" ydsz-memory-harness
  exit 0
fi

PYTHON="${PYTHON:-python3}"
if ! command -v "$PYTHON" >/dev/null 2>&1; then
  echo "需要 python3（或安装 uv: https://docs.astral.sh/uv/）" >&2
  exit 1
fi

# Isolate the fallback install by repository and revision, just as uvx/pipx do.
INSTALL_KEY=$("$PYTHON" -c 'import hashlib,sys; print(hashlib.sha256(sys.argv[1].encode()).hexdigest()[:20])' "$SPEC")
VENV="${TMPDIR:-/tmp}/ydsz-memory-harness-venv-$INSTALL_KEY"
if [ ! -x "$VENV/bin/ydsz-memory-harness" ]; then
  echo "· 创建临时虚拟环境: $VENV"
  "$PYTHON" -m venv "$VENV"
  "$VENV/bin/python" -m pip install --quiet --upgrade pip
  "$VENV/bin/python" -m pip install --quiet "git+${REPO}@${REF}#subdirectory=plugins/harness"
fi
run_installer "$VENV/bin/ydsz-memory-harness"
