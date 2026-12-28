#!/usr/bin/env bash
# Instala ou atualiza o Broto da área de trabalho no Windows, a partir do WSL.
# Tudo fica em %LOCALAPPDATA%\Broto; para remover, feche o Broto e apague essa pasta.
set -euo pipefail
aqui="$(cd "$(dirname "$0")" && pwd)"
powershell=/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe
[ -x "$powershell" ] || { echo "Não achei o Windows a partir daqui. Rode dentro do WSL." >&2; exit 1; }
cd /mnt/c
base="$(wslpath "$("$powershell" -NoProfile -Command '$env:LOCALAPPDATA' | tr -d '\r')")/Broto"
mkdir -p "$base/app" "$base/estado"
cp "$aqui"/{package.json,index.html,jogo.js,ponte.cjs,estado.cjs,claude-aberto.cjs,teclas.cjs,sonda.cjs,principal.cjs,icone.png} "$aqui/../hooks"/{sprite,regras}.js "$base/app/"
cd "$base/app"
if [ ! -f node_modules/electron/dist/electron.exe ] || [ "${1:-}" = "--tudo" ]; then
  "$powershell" -NoProfile -Command 'npm.cmd install --no-fund --no-audit; if ($LASTEXITCODE -eq 0) { npx.cmd --no-install install-electron }; exit $LASTEXITCODE'
fi
[ -f node_modules/electron/dist/electron.exe ] || { echo "O Electron não foi baixado. Confira o Node 22 ou mais novo no Windows e a internet." >&2; exit 1; }
echo "Broto instalado em $base"
