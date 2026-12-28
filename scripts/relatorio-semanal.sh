#!/usr/bin/env bash
# seiva · JulianoSSR · MIT
# Relatório semanal dos agentes, e das barreiras onde elas estão instaladas. Não chama modelo nem rede.
# O nova-tarefa.sh chama com --se-vencido: quem usa a Seiva recebe o relatório sem agendar nada.
#
# Uso: relatorio-semanal.sh [--se-vencido] <pasta-de-trabalho>
#   --se-vencido  só gera se o último tem 7 dias ou mais e houve agente na semana; senão, sai calado.
# Grava em <pasta-de-trabalho>/relatorios/, e só se o git ignorar a pasta.
set -euo pipefail
aqui=$(cd -- "$(dirname -- "$0")" && pwd -P)
vencido=0
[ "${1:-}" != --se-vencido ] || { vencido=1; shift; }
[ "$#" -eq 1 ] && [ -d "$1/tarefas" ] || { echo "uso: $0 [--se-vencido] <pasta que contém tarefas/>" >&2; exit 2; }
base=$(cd -- "$1" && pwd -P)
saida=$base/relatorios

if [ "$vencido" = 1 ] && [ -n "$(find "$saida" -maxdepth 1 -name 'semana-*.md' -mtime -7 2>/dev/null | head -1)" ]; then
  exit 0
fi
# shellcheck source=segredos.sh
. "$aqui/segredos.sh"
pasta_ignorada "$base" || { echo "relatório semanal não gravado: o git não ignora $base" >&2; exit 1; }

umask 077
parte=$(mktemp "$base/.relatorio-XXXXXX")
trap 'rm -f -- "$parte"' EXIT
fontes=("$base/tarefas")
# O que as sessões da nuvem mediram chega pelo repositório.
if repo=$(git -C "$base" rev-parse --show-toplevel 2>/dev/null); then
  for d in "$repo/.seiva-memoria/medicoes" "$repo/.seiva-memoria/tarefas"; do [ ! -d "$d" ] || fontes+=("$d"); done
fi
python3 "$aqui/relatorio_agentes.py" "${fontes[@]}" --dias 7 > "$parte"
if [ "$vencido" = 1 ] && grep -qx 'Nenhuma tentativa no período.' "$parte"; then
  exit 0
fi
if [ -d "$HOME/.claude/seiva-guarda" ] || [ -d /var/lib/seiva ]; then
  { echo; python3 "$aqui/guarda.py" relatorio --dias 7; } >> "$parte"
fi
mkdir -p "$saida"
arquivo=$saida/semana-$(date +%F).md
mv -- "$parte" "$arquivo"
echo "Relatório semanal dos agentes: $arquivo"
if [ "$vencido" = 1 ]; then
  echo "Conte à pessoa, em poucas linhas, o que ele recomenda. Nada aqui se aplica sem o aceite dela."
  sed -n '/^## Recomendações/,/^## O que/{/^[0-9]/p;}; /^Barrados:/p; /^Regras alteradas fora da trava/p' "$arquivo"
fi
