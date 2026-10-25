#!/bin/sh
# 安装 git hooks 到 .git/hooks/
set -e
ROOT=$(git rev-parse --show-toplevel)
cp "$ROOT/tools/git-hooks/pre-commit" "$ROOT/.git/hooks/pre-commit"
chmod +x "$ROOT/.git/hooks/pre-commit"
echo "[install] ✓ 已装 pre-commit 到 $ROOT/.git/hooks/pre-commit"
echo "[install]   它会在每次提交前跑 preflight --strict / 死链 / 表述一致性"