#!/usr/bin/env bash
# Instala o time direto em ~/.claude, para o comando ficar exatamente /time-desenvolvimento.
# Uso: ./install.sh                     instala ou atualiza
#      ./install.sh --hook <projeto>    recusa commits com dados do modelo naquele projeto
#      ./install.sh --remover
set -euo pipefail
ORIGEM="$(cd "$(dirname "$0")" && pwd)"
DESTINO="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"
LISTA="$DESTINO/time-desenvolvimento.instalado"
SCRIPTS="$ORIGEM/skills/time-desenvolvimento/scripts"

if [ "${1:-}" = "--remover" ]; then
  [ -f "$LISTA" ] || { echo "Nada instalado por este script."; exit 0; }
  while IFS= read -r item; do
    case "$item" in
      *..*|skills/*/*|agents/*/*) echo "ignorado (caminho inválido): $item" ;;
      skills/?*|agents/?*) rm -rf -- "$DESTINO/$item" ;;
    esac
  done < "$LISTA"
  rm -f -- "$LISTA"
  echo "Removido. A assinatura do modelo continua desligada em $DESTINO/settings.json (chave attribution)."
  exit 0
fi

if [ "${1:-}" = "--hook" ]; then
  projeto="${2:-}"
  [ -n "$projeto" ] || { echo "Informe o projeto: ./install.sh --hook /caminho/do/projeto"; exit 1; }
  pasta="$(cd "$projeto" && cd "$(git rev-parse --show-toplevel)" && mkdir -p "$(git rev-parse --git-path hooks)" && cd "$(git rev-parse --git-path hooks)" && pwd)"
  alvo="$pasta/commit-msg"
  if [ -e "$alvo" ] && ! grep -q "time-desenvolvimento:" "$alvo"; then
    echo "O projeto já tem um hook commit-msg, e ele foi mantido: $alvo"
    echo "Para somar a regra, inclua nele esta linha:"
    echo "  bash \"$DESTINO/skills/time-desenvolvimento/scripts/commit-msg\" \"\$1\" || exit 1"
    exit 1
  fi
  cp "$SCRIPTS/commit-msg" "$alvo"
  chmod +x "$alvo"
  echo "Hook instalado: $alvo"
  exit 0
fi

[ $# -eq 0 ] || { echo "Opção desconhecida: $1"; exit 1; }

mkdir -p "$DESTINO/skills" "$DESTINO/agents"
touch "$LISTA"
diferentes=()
for origem in "$ORIGEM"/skills/* "$ORIGEM"/agents/*.md; do
  item="${origem#"$ORIGEM"/}"
  alvo="$DESTINO/$item"
  if { [ -e "$alvo" ] || [ -L "$alvo" ]; } && ! grep -qxF "$item" "$LISTA"; then
    if diff -rq -x .skill-meta.json -x __pycache__ "$origem" "$alvo" >/dev/null 2>&1; then
      echo "mantido (já existia, igual): $item"
    else
      echo "mantido (já existia, DIFERENTE): $item"
      diferentes+=("$item")
    fi
    continue
  fi
  grep -qxF "$item" "$LISTA" || echo "$item" >> "$LISTA"
  rm -rf -- "$alvo"
  cp -R "$origem" "$alvo"
done

if command -v python3 >/dev/null; then
  python3 "$SCRIPTS/atribuicao.py" "$DESTINO/settings.json" || true
else
  echo "ATENÇÃO: sem python3, o red_check.py e os scripts das skills tlc não funcionam."
fi

if [ ${#diferentes[@]} -gt 0 ]; then
  echo
  echo "ATENÇÃO: o Claude Code vai usar as suas versões destes itens, não as testadas com o time:"
  printf '  %s\n' "${diferentes[@]}"
  echo "Para usar as do time, mova as suas para outro lugar e rode ./install.sh de novo."
fi
echo "Pronto. Abra o Claude Code e use /time-desenvolvimento"
echo "Em cada projeto, rode uma vez: ./install.sh --hook /caminho/do/projeto"
