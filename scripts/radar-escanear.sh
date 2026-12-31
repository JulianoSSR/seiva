#!/usr/bin/env bash
# seiva · JulianoSSR · MIT
# Cataloga as ferramentas do harness ativo em .seiva-memoria/ferramentas/<harness>.json e avisa do que é novo.
# Uso: radar-escanear.sh [--hook] [--harness claude|codex|gemini|generico] [--raiz <projeto>] [--manifesto <json>]
# Só lê configuração local: não chama modelo, não usa rede e não aciona nem executa ferramenta nenhuma.
# --hook (SessionStart): mudo sem novidade ou em projeto sem .seiva-memoria/, e nunca derruba a sessão.
aqui=$(cd -- "$(dirname -- "$0")" && pwd -P)
case " $* " in
  *" --hook "*) command -v python3 >/dev/null 2>&1 || exit 0; python3 "$aqui/radar.py" escanear "$@"; exit 0 ;;
esac
exec python3 "$aqui/radar.py" escanear "$@"
