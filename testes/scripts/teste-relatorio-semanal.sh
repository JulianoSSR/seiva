#!/usr/bin/env bash
# Relatório semanal embutido: sai sozinho ao abrir tarefa, no máximo um por semana, e nunca atrapalha a tarefa.
set -u
raiz=$(cd "$(dirname "$0")/../.." && pwd -P)
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
export HOME=$t/casa; mkdir -p "$HOME"; unset CLAUDE_CODE_SESSION_ID
falhas=0
confere() { if eval "$2"; then echo "ok: $1"; else echo "FALHA: $1"; falhas=$((falhas+1)); fi; }
nova() { sai=$(cd "$t" && bash "$raiz/scripts/nova-tarefa.sh" "$1" "$2" 2>"$t/err"); rc=$?; err=$(cat "$t/err"); }
agente() { # tarefa com um agente encerrado agora
  mkdir -p "$1"
  python3 - "$1/estado.json" <<'PY'
import datetime as d, json, sys
a = d.datetime.now().astimezone()
json.dump({"attempts": {"impl-r1": {"attempt_id": "impl-r1", "agent": "construtor", "status": "concluido",
    "started_at": (a - d.timedelta(hours=1)).isoformat(), "terminal": {"completed_at": a.isoformat()}}}}, open(sys.argv[1], "w"))
PY
}
w=$t/w
nova "$w" primeira
confere "primeiro uso: calado e sem arquivo" '[ "$rc" = 0 ] && [ -z "$err" ] && [ ! -e "$w/relatorios" ]'
agente "$w/tarefas/2026-01-01-velha"
nova "$w" segunda
arq=$(ls "$w"/relatorios/semana-*.md 2>/dev/null)
confere "com agente na semana: sai sozinho" '[ -f "$arq" ] && case $err in *"Conte à pessoa"*"Registrar os tokens"*) true;; *) false;; esac'
confere "stdout segue só com o caminho da tarefa" '[ "$sai" = "$w/tarefas/$(date +%F)-segunda" ]'
confere "só a pessoa lê" '[ "$(stat -c %a "$arq")" = 600 ]'
confere "sem barreira instalada, não fala dela" '[ -d /var/lib/seiva ] || ! grep -q Barreiras "$arq"'
nova "$w" terceira
confere "na mesma semana: calado" '[ "$rc" = 0 ] && [ -z "$err" ]'
touch -d '8 days ago' "$arq"
nova "$w" quarta
confere "oito dias depois: sai de novo" 'case $err in *"Relatório semanal"*) true;; *) false;; esac'

g=$t/git; mkdir -p "$g"; git -C "$g" init -q; agente "$g/w/tarefas/velha"
nova "$g/w" quinta
confere "pasta que o git não ignora: tarefa abre e nada é gravado" '[ -d "$sai" ] || [ -d "$t/$sai" ]; [ ! -e "$g/w/relatorios" ]'
printf 'w/\n' > "$g/.gitignore"
nova "$g/w" sexta
confere "pasta ignorada: grava" '[ -n "$(ls "$g"/w/relatorios/semana-*.md 2>/dev/null)" ]'
echo '{' > "$w/tarefas/2026-01-01-velha/estado.json"; rm -f "$w"/relatorios/*
nova "$w" setima
confere "registro ilegível não derruba a tarefa" '[ "$rc" = 0 ] && [ -d "$sai" ]'
confere "não deixa sobra" '[ -z "$(ls -A "$w" "$g/w" | grep "^\.relatorio")" ]'
[ "$falhas" -eq 0 ]
