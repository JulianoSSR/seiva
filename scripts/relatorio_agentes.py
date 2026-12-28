#!/usr/bin/env python3
# seiva · JulianoSSR · MIT
"""Relatório de eficiência dos agentes, lido dos estado.json das tarefas. Só lê; não chama modelo nem rede.

O papel é deduzido do nome do agente. Número ausente aparece como ausente, nunca como zero."""
import argparse
import collections
import datetime as dt
import json
import os
from pathlib import Path
import re
import statistics
import sys

PAPEIS = (("invasor", ("invasor", "resina")), ("verificador", ("verif",)), ("adversário", ("advers", "adv-")),
          ("batedor", ("batedor",)), ("construtor", ("constr", "impl", "corre")),
          ("lente ou revisor", ("lente", "revis", "segur", "design")))
MINIMO = 5  # amostras de cada lado para comparar


def papel(a):
    nome = "%s %s" % (a.get("agent") or "", a.get("attempt_id") or "")
    return next((p for p, chaves in PAPEIS if any(c in nome.lower() for c in chaves)), "outro")


def quando(texto):
    try:
        return dt.datetime.fromisoformat(texto).astimezone()
    except (TypeError, ValueError):
        return None


def gasto(a):
    v = a.get("tokens_spent") or (a.get("interruption") or {}).get("tokens_spent")
    return v if type(v) in (int, float) and v > 0 else None


def minutos(a):
    ini, fim = quando(a.get("started_at")), quando((a.get("terminal") or {}).get("completed_at"))
    return (fim - ini).total_seconds() / 60 if ini and fim and fim > ini else None


def carregar(pasta):
    tentativas, ruins = [], []
    for path in sorted(Path(pasta).glob("*/estado.json")):
        try:
            grupo = json.loads(path.read_text(encoding="utf-8"))["attempts"]
            for a in grupo.values():
                tentativas.append(dict(a, tarefa=path.parent.name))
        except (OSError, ValueError, KeyError, AttributeError, TypeError):
            ruins.append(path.parent.name)
    return tentativas, ruins


def modelo(a):
    """'claude-opus-5-6' e 'opus' são a mesma família."""
    nome = (a.get("model_real") or a.get("model") or "").lower()
    return next((m for m in ("opus", "sonnet", "haiku", "fable") if m in nome), nome or "modelo não registrado")


def mil(v):
    if v is None:
        return "sem dado"
    return "%d mil" % round(v / 1000) if v < 1e6 else ("%.1f milhões" % (v / 1e6)).replace(".", ",")


def mediana(valores):
    valores = [v for v in valores if v is not None]
    return statistics.median(valores) if valores else None


def rodadas(tentativas):
    """Maior rodada por pacote: impl-t7-r3 é a terceira volta do mesmo trabalho."""
    maior = {}
    for a in tentativas:
        achado = re.match(r"^(.*)-r(\d+)$", a.get("attempt_id") or "")
        if achado:
            chave = a["tarefa"], achado.group(1)
            maior[chave] = max(maior.get(chave, 0), int(achado.group(2)))
    return maior


def recomendar(tentativas):
    """Cada recomendação leva o número que a sustenta e diz quando é só hipótese."""
    saida, total = [], len(tentativas)
    com = [a for a in tentativas if gasto(a)]
    encerradas = [a for a in tentativas if a.get("terminal") or a.get("interruption")]
    sem = [a for a in encerradas if not gasto(a)]
    if encerradas and len(sem) / len(encerradas) > 0.1:
        saida.append("Registrar os tokens ao encerrar cada tentativa: faltam em %d de %d. Sem isso, a comparação "
                     "abaixo fala só da parte medida." % (len(sem), len(encerradas)))
    paradas = [a for a in tentativas if a.get("status") == "interrompida"]
    if total and len(paradas) / total > 0.05:
        mudas = sum("sem sinal" in ((a.get("interruption") or {}).get("reason") or "").lower() for a in paradas)
        texto = "Reduzir interrupções: %d de %d tentativas pararam no meio" % (len(paradas), total)
        saida.append(texto + (", %d delas sem sinal do agente. Pacote menor e entrega parcial no meio do caminho "
                              "salvam trabalho." % mudas if mudas else "."))
    por_papel = collections.defaultdict(lambda: collections.defaultdict(list))
    for a in com:
        por_papel[papel(a)][modelo(a)].append(gasto(a))
    for nome, modelos in sorted(por_papel.items()):
        bons = sorted((statistics.median(v), m, len(v)) for m, v in modelos.items() if len(v) >= MINIMO)
        if len(bons) > 1 and bons[-1][0] > 1.3 * bons[0][0]:
            saida.append("Testar %s no lugar de %s para %s de risco baixo: mediana de %s contra %s (%d e %d amostras). "
                         "É hipótese: as tarefas podem ter dificuldade diferente." %
                         (bons[0][1], bons[-1][1], nome, mil(bons[0][0]), mil(bons[-1][0]), bons[0][2], bons[-1][2]))
    longas = sorted(((n, t, p) for (t, p), n in rodadas(tentativas).items() if n >= 3), reverse=True)
    if longas:
        saida.append("Rever o pedido inicial de %d trabalhos que passaram de duas rodadas. O maior foi %s, em %s, com "
                     "%d rodadas." % (len(longas), longas[0][2], longas[0][1], longas[0][0]))
    fora = sum(bool(a.get("fora_da_categoria")) for a in tentativas)
    if total and fora / total > 0.05:
        saida.append("Rever a escolha de modelo: %d de %d tentativas saíram da categoria prevista." % (fora, total))
    return saida


def montar(tentativas, ruins, dias, agora):
    corte = agora - dt.timedelta(days=dias)
    antes = corte - dt.timedelta(days=dias)
    com_data = [(quando(a.get("started_at")), a) for a in tentativas]
    atual = [a for d, a in com_data if d and d >= corte]
    anterior = [a for d, a in com_data if d and antes <= d < corte]
    linhas = ["# Relatório dos agentes", "", "Período: %s a %s." % (corte.strftime("%d/%m/%Y"), agora.strftime("%d/%m/%Y")), ""]
    if not atual:
        return "\n".join(linhas + ["Nenhuma tentativa no período."]) + "\n"
    medidos = [gasto(a) for a in atual if gasto(a)]
    linhas += ["%d tentativas em %d tarefas (período anterior: %d). Tokens medidos em %d delas, somando %s." %
               (len(atual), len({a["tarefa"] for a in atual}), len(anterior), len(medidos), mil(sum(medidos))), "",
               "| Papel | Tentativas | Concluídas | Tempo mediano | Tokens (mediana) | Medidas | Período anterior |",
               "|---|---|---|---|---|---|---|"]
    grupos, velhos = collections.defaultdict(list), collections.defaultdict(list)
    for a in atual:
        grupos[papel(a)].append(a)
    for a in anterior:
        velhos[papel(a)].append(a)
    for nome, lista in sorted(grupos.items(), key=lambda g: -len(g[1])):
        tempo = mediana(map(minutos, lista))
        linhas.append("| %s | %d | %d | %s | %s | %d | %s |" % (
            nome, len(lista), sum(a.get("status") == "concluido" for a in lista),
            "sem dado" if tempo is None else ("%.1f min" % tempo).replace(".", ","), mil(mediana(map(gasto, lista))),
            sum(gasto(a) is not None for a in lista), mil(mediana(map(gasto, velhos[nome])))))
    caras = sorted((a for a in atual if gasto(a)), key=gasto, reverse=True)[:5]
    if caras:
        linhas += ["", "## Tentativas mais caras", ""]
        linhas += ["- %s, %s: %s tokens com %s" % (a["tarefa"], a.get("attempt_id"), mil(gasto(a)), modelo(a))
                   for a in caras]
    dicas = recomendar(atual)
    linhas += ["", "## Recomendações", ""] + (["%d. %s" % (i, d) for i, d in enumerate(dicas, 1)] or
                                              ["Nenhuma: nada passou dos limites observados."])
    linhas += ["", "## O que este relatório não mede", "",
               "- A qualidade do que cada agente achou: os registros não dizem quantos achados eram alarme falso.",
               "- O papel vem do nome do agente e pode errar em nome fora do padrão."]
    if ruins:
        linhas.append("- Tarefas com registro ilegível, fora da conta: %s." % ", ".join(ruins))
    return "\n".join(linhas) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tarefas", help="pasta com uma subpasta por tarefa")
    ap.add_argument("--dias", type=int, default=7)
    ap.add_argument("--saida", help="arquivo a gravar; sem ele, sai na tela")
    a = ap.parse_args(argv)
    if a.dias < 1 or not Path(a.tarefas).is_dir():
        print("pasta de tarefas ou número de dias inválido", file=sys.stderr)
        return 2
    texto = montar(*carregar(a.tarefas), a.dias, dt.datetime.now().astimezone())
    if not a.saida:
        print(texto, end="")
        return 0
    destino = Path(a.saida)
    destino.parent.mkdir(parents=True, exist_ok=True)
    with open(os.open(destino, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        f.write(texto)
    print(destino)
    return 0


if __name__ == "__main__":
    sys.exit(main())
