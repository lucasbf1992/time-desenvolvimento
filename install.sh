#!/usr/bin/env bash
# Instala o time direto em ~/.claude, para o comando ficar exatamente /time-desenvolvimento.
# Uso: ./install.sh [--remover]
set -euo pipefail
ORIGEM="$(cd "$(dirname "$0")" && pwd)"
DESTINO="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"
LISTA="$DESTINO/time-desenvolvimento.instalado"

if [ "${1:-}" = "--remover" ]; then
  [ -f "$LISTA" ] || { echo "Nada instalado por este script."; exit 0; }
  while IFS= read -r item; do
    case "$item" in
      *..*|skills/*/*|agents/*/*) echo "ignorado (caminho inválido): $item" ;;
      skills/?*|agents/?*) rm -rf -- "$DESTINO/$item" ;;
    esac
  done < "$LISTA"
  rm -f -- "$LISTA"
  echo "Removido."
  exit 0
fi

mkdir -p "$DESTINO/skills" "$DESTINO/agents"
touch "$LISTA"
for origem in "$ORIGEM"/skills/* "$ORIGEM"/agents/*.md; do
  item="${origem#"$ORIGEM"/}"
  alvo="$DESTINO/$item"
  if { [ -e "$alvo" ] || [ -L "$alvo" ]; } && ! grep -qxF "$item" "$LISTA"; then
    echo "mantido (já existia): $item"
    continue
  fi
  grep -qxF "$item" "$LISTA" || echo "$item" >> "$LISTA"
  rm -rf -- "$alvo"
  cp -R "$origem" "$alvo"
done
echo "Pronto. Abra o Claude Code e use /time-desenvolvimento"
