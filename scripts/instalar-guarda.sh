#!/usr/bin/env bash
# seiva · JulianoSSR · MIT
# Instala ou remove as barreiras da máquina. Quem roda é a pessoa, com sudo.
# Uso: sudo bash scripts/instalar-guarda.sh <config.json> <pasta de projeto>...
#      sudo bash scripts/instalar-guarda.sh --remover
set -euo pipefail
aqui=$(cd -- "$(dirname -- "$0")" && pwd -P)
raiz=${SEIVA_RAIZ_TESTE:-}
lib=$raiz/usr/local/lib/seiva
bin=$raiz/usr/local/bin/seiva-autorizar
conf=$raiz/etc/claude-code/managed-settings.json

if [ -z "$raiz" ] && { [ "$(id -u)" -ne 0 ] || [ -z "${SUDO_UID:-}" ] || [ "$SUDO_UID" = 0 ]; }; then
  echo "rode com sudo, a partir da sua conta" >&2; exit 2
fi

if [ "${1:-}" = --remover ]; then
  if [ -e "$conf" ] && ! grep -q /usr/local/lib/seiva/guarda.py "$conf"; then
    echo "$conf não é da Seiva; nada foi removido" >&2; exit 1
  fi
  rm -f -- "$conf" "$bin" "$lib/guarda.py" "$lib/memoria.py"
  rm -rf -- "$lib/__pycache__"
  rmdir -- "$lib" 2>/dev/null || true
  echo "Barreiras removidas. O histórico de autorizações ficou em /var/lib/seiva."
  exit 0
fi

[ $# -ge 2 ] || { sed -n '3,6p' "$0" >&2; exit 2; }
origem=$1; shift
python3 -I -c 'import json,sys; json.load(open(sys.argv[1], encoding="utf-8"))["hooks"]["PreToolUse"]' "$origem" ||
  { echo "configuração inválida: $origem" >&2; exit 1; }
if [ -e "$conf" ] && ! grep -q /usr/local/lib/seiva/guarda.py "$conf"; then
  echo "já existe $conf de outra origem; junte os dois à mão" >&2; exit 1
fi

install -d -m 755 "$lib" "$(dirname "$bin")" "$(dirname "$conf")"
install -m 644 "$aqui/guarda.py" "$aqui/memoria.py" "$lib/"
printf '#!/bin/sh\nexec /usr/bin/python3 -I /usr/local/lib/seiva/guarda.py autorizar "$@"\n' > "$bin"
chmod 755 "$bin"

# A barreira tem de recusar e deixar passar antes de a configuração valer.
prova() { printf '{"tool_name":"Bash","tool_input":{"command":"%s"},"cwd":"/"}' "$1" |
  HOME=/nonexistent python3 -I "$lib/guarda.py" saida >/dev/null 2>&1; }
if prova 'git -C . push' || ! prova 'git status'; then
  echo "a barreira não respondeu como devia; a configuração não foi instalada" >&2; exit 1
fi
[ -n "$raiz" ] || python3 -I "$lib/guarda.py" base "$@"
install -m 644 "$origem" "$conf.novo"
mv -- "$conf.novo" "$conf"
echo "Instalado. Abra uma sessão nova do Claude para valer."
echo "Para desfazer: sudo bash $aqui/instalar-guarda.sh --remover"
