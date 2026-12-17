#!/usr/bin/env bash
# Calcula a próxima versão (SemVer) a partir dos commits desde a última tag vX.Y.Z:
#   "feat: ..."                         -> minor (0.2.0 -> 0.3.0)
#   "feat!: ..." ou "BREAKING CHANGE"   -> major (0.3.0 -> 1.0.0)
#   qualquer outro commit               -> patch (0.3.0 -> 0.3.1)
# Sem tag ainda: parte da versão do pyproject.toml. Sem commits novos: não imprime nada.
set -euo pipefail

last_tag="$(git describe --tags --abbrev=0 --match 'v[0-9]*.[0-9]*.[0-9]*' 2>/dev/null || true)"
if [[ -n "$last_tag" ]]; then
  base="${last_tag#v}"
  range="${last_tag}..HEAD"
else
  base="$(sed -n 's/^version = "\([0-9]*\.[0-9]*\.[0-9]*\)".*/\1/p' pyproject.toml | head -n1)"
  base="${base:-0.0.0}"
  range="HEAD"
fi

log="$(git log --format='%s%n%b%n---' "$range")"
if [[ -z "${log//[$'\n-']/}" ]]; then
  exit 0
fi

IFS=. read -r major minor patch <<<"$base"
if grep -Eq '^[a-zA-Z]+(\([^)]*\))?!:|BREAKING CHANGE' <<<"$log"; then
  major=$((major + 1)); minor=0; patch=0
elif grep -Eq '^feat(\([^)]*\))?:' <<<"$log"; then
  minor=$((minor + 1)); patch=0
else
  patch=$((patch + 1))
fi
echo "${major}.${minor}.${patch}"
