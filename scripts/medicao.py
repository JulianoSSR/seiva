#!/usr/bin/env python3
# seiva · JulianoSSR · MIT
"""Mede o gasto de cada agente pela conversa dele e, na nuvem, guarda os números onde o commit alcança.

Só lê contagem de tokens. Texto de conversa, pacote e relatório não são copiados. Sem fonte certa, fica sem dado."""
import datetime as dt
import json
import os
from pathlib import Path
import tempfile

PASTA = "medicoes"
CAMPOS = ("attempt_id", "agent", "status", "started_at", "model", "model_real", "model_category", "effort",
          "fora_da_categoria", "tokens_spent", "tokens_measured", "token_ceiling", "resumes", "ambiente")
ENTRADA = ("input_tokens", "cache_creation_input_tokens", "output_tokens")
FOLGA = 120           # segundos: agente aberto logo antes do registro da tentativa
ATRASO = 2 * 86400    # registro feito depois do disparo: até dois dias, e só se o pedido citar a tarefa


def ambiente():
    return "nuvem" if os.environ.get("CLAUDE_CODE_REMOTE") == "true" else "local"


def instante(texto):
    try:
        return dt.datetime.fromisoformat(str(texto).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def ler_conversa(path):
    """(início, pasta, pedido, números) da conversa de um agente."""
    inicio, pasta, pedido, respostas, ultima = None, "", None, {}, None
    with path.open(encoding="utf-8", errors="replace") as f:
        for linha in f:
            try:
                d = json.loads(linha)
            except ValueError:
                continue
            if not isinstance(d, dict):
                continue
            inicio = inicio or instante(d.get("timestamp"))
            pasta = pasta or d.get("cwd") or ""
            m = d.get("message") if isinstance(d.get("message"), dict) else {}
            if d.get("type") == "user" and pedido is None:
                c = m.get("content")
                pedido = c if isinstance(c, str) else " ".join(
                    b.get("text") or "" for b in c or [] if isinstance(b, dict))
            uso = m.get("usage")
            if d.get("type") == "assistant" and isinstance(uso, dict) and m.get("model") != "<synthetic>":
                respostas[m.get("id")] = ultima = uso  # a mesma resposta aparece em várias linhas
    if not ultima:
        return None
    soma = lambda usos, campos: sum(u.get(c) or 0 for u in usos for c in campos)
    cache = ("cache_read_input_tokens",)
    return inicio, pasta, pedido or "", {"final": soma([ultima], ENTRADA + cache),
                                         "novos": soma(respostas.values(), ENTRADA),
                                         "relidos": soma(respostas.values(), cache), "agente": path.stem}


def medir(estado, tentativa, tarefa=""):
    """Números do agente desta tentativa, ou None quando não há uma conversa só que sirva."""
    tarefa = Path(tarefa or estado.get("task_path") or "").name
    inicio, repo = instante(tentativa.get("started_at")), estado.get("repository")
    nomes = {os.path.basename(tentativa.get(c) or "") for c in ("package", "report")} - {""}
    if not inicio or not repo or not nomes:
        return None
    usadas = {(a.get("tokens_measured") or {}).get("agente") for a in estado.get("attempts", {}).values()
              if a.get("attempt_id") != tentativa.get("attempt_id")}
    achadas = []
    for path in Path.home().glob(".claude/projects/*/*/subagents/**/agent-*.jsonl"):
        try:
            if path.stat().st_mtime < inicio - ATRASO or path.stem in usadas:
                continue
            lida = ler_conversa(path)
        except OSError:
            continue
        if not lida or not lida[0] or not any(n in lida[2] for n in nomes) or \
                not (lida[1] == repo or lida[1].startswith(repo + "/")):
            continue
        cita = bool(tarefa) and tarefa in lida[2]
        if lida[0] >= inicio - (ATRASO if cita else FOLGA):
            achadas.append((cita, os.path.basename(tentativa.get("report") or "\0") in lida[2],
                            lida[0] >= inicio - FOLGA, lida[3]))
    # Mais de uma: fica a que cita a tarefa, depois a que cita o relatório, depois a do horário certo.
    for criterio in range(3):
        if len(achadas) > 1:
            achadas = [x for x in achadas if x[criterio]] or achadas
    return achadas[0][3] if len(achadas) == 1 else None


def exportar(tarefa, estado):
    """Na nuvem a máquina some: grava só os números em .seiva-memoria/medicoes/, que vai no commit."""
    repo = estado.get("repository")
    if ambiente() != "nuvem" or not repo:
        return None
    memoria = Path(repo) / ".seiva-memoria"
    try:
        if json.loads((memoria / "config.json").read_text())["visibilidade"] != "privado":
            return None
    except (OSError, ValueError, KeyError, TypeError):
        return None
    linhas = {}
    for nome, a in estado.get("attempts", {}).items():
        linhas[nome] = {c: a[c] for c in CAMPOS if a.get(c) is not None}
        if (a.get("terminal") or {}).get("completed_at"):
            linhas[nome]["terminal"] = {"completed_at": a["terminal"]["completed_at"]}
        if a.get("interruption"):
            motivo = "sem sinal" if "sem sinal" in (a["interruption"].get("reason") or "").lower() else "outro"
            linhas[nome]["interruption"] = {"reason": motivo, "tokens_spent": a["interruption"].get("tokens_spent")}
    destino = memoria / PASTA / (Path(tarefa).name + ".json")
    destino.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=destino.parent, prefix=".tmp-")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({"schema": 1, "attempts": linhas}, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")
    os.chmod(tmp, 0o644)
    os.replace(tmp, destino)
    return destino


def ao_encerrar(tarefa, estado, tentativa, informado):
    """Tokens a cobrar. Falha de medição nunca impede de encerrar a tentativa."""
    try:
        numeros = medir(estado, tentativa, tarefa)
    except Exception:
        numeros = None
    if numeros:
        tentativa["tokens_measured"] = numeros
    if informado is not None:
        return informado
    return numeros["final"] if numeros else None


def avisar(tarefa, estado, tentativa):
    if tentativa.get("tokens_spent") is None:
        print("  tokens: sem dado; repita com o número que a ferramenta mostrou (--tokens) nas próximas")
    else:
        print("  tokens: %d" % tentativa["tokens_spent"])
    try:
        destino = exportar(tarefa, estado)
    except OSError as e:
        print("  medição não guardada para o commit: %s" % e)
        return
    if destino:
        print("  leve no próximo commit: " + destino.relative_to(estado["repository"]).as_posix())
