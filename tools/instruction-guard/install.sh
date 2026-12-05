#!/bin/sh
set -eu

if git config --get core.hooksPath >/dev/null; then
  printf '%s\n' 'Уже настроена папка Git hooks. Попросите владельца подключить проверку к существующим hooks.' >&2
  exit 1
fi

trusted=$(git rev-parse --verify 'refs/remotes/origin/master^{commit}')
hook_dir=$(git rev-parse --git-path hooks)
mkdir -p "$hook_dir"
scratch=$(mktemp -d "$hook_dir/.instruction-guard.XXXXXXXX")
trap 'rm -rf "$scratch"' EXIT
git show "$trusted:tools/instruction-guard/pre-commit" > "$scratch/pre-commit"
chmod 755 "$scratch/pre-commit"
if [ -x "$hook_dir/pre-commit" ] && cmp -s "$scratch/pre-commit" "$hook_dir/pre-commit"; then
  printf '%s\n' 'Проверка уже установлена.'
elif ln "$scratch/pre-commit" "$hook_dir/pre-commit"; then
  printf '%s\n' 'Проверка установлена.'
else
  printf '%s\n' 'Подключите проверку с владельцем. Существующий hook сохранён.' >&2
  exit 1
fi
