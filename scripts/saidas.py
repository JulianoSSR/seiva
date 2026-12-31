#!/usr/bin/env python3
# seiva · JulianoSSR · MIT
"""Consulta o que ficou fora da conversa: busca nas saídas guardadas pelo enxugar.sh, retrato de JSON e CSV, e a conta do ganho.

O retrato não mostra texto de célula: diz tipo, vazios, distintos, faixa numérica e a linha do que foge dela. Assim, senha
ou documento numa coluna não chega à conversa. Sem rede e sem modelo."""
import argparse
import csv
import json
from pathlib import Path
import re
import statistics
import subprocess
import sys
import unicodedata

MAX_BUSCA, MAX_BLOCOS, VOLTA = 4000, 5, 3
MAX_RETRATO, MAX_ARQUIVO = 2500, 64 * 1024 * 1024
SENSIVEL = re.compile(r"senha|pass|token|secret|segredo|chave|key|cpf|cnpj|doc|rg\b|mail|fone|cel|phone|nome|name|ender|address|cep|pix|conta|cart|card|nasc|birth|salario|cookie|auth|cred")

class Recusa(Exception):
    pass

def simples(t):
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if not unicodedata.combining(c))

def mascarar(texto):
    p = subprocess.run(["bash", str(Path(__file__).with_name("segredos.sh")), "--mascarar"], input=texto, capture_output=True, text=True)
    if p.returncode:
        raise Recusa("a máscara de segredo não funciona aqui; nada foi mostrado")
    return p.stdout

def guardadas(tarefa):
    pasta = Path(tarefa) / "saidas"
    if pasta.is_symlink() or not pasta.is_dir():
        raise Recusa("esta tarefa não tem saidas/: o enxugar.sh ainda não guardou nada")
    return sorted((p for p in pasta.iterdir() if p.is_file() and not p.is_symlink() and p.name != ".ganho.tsv"), reverse=True)

def buscar(tarefa, termos):
    """Os blocos com mais termos diferentes, do arquivo mais novo para o mais velho."""
    alvos = [simples(t) for t in termos if t.strip()]
    if not alvos:
        raise Recusa("diga o que procurar")
    achados = []
    for ordem, path in enumerate(guardadas(tarefa)):
        if path.stat().st_size > MAX_ARQUIVO:
            print("pulado, grande demais: " + path.name, file=sys.stderr)
            continue
        linhas = path.read_text(encoding="utf-8", errors="replace").splitlines()
        limpas, ate = [simples(l) for l in linhas], -1
        for i, l in enumerate(limpas):
            if i <= ate or not any(t in l for t in alvos):
                continue
            ini, ate = max(0, i - VOLTA), min(len(linhas) - 1, i + VOLTA)
            trecho = " ".join(limpas[ini:ate + 1])
            achados.append((-sum(t in trecho for t in alvos), ordem, ini, ate, path.name, linhas))
    achados.sort(key=lambda a: a[:3])
    if not achados:
        return "nada com esses termos em saidas/"
    partes, usado = ["%d trecho(s); mostrando até %d" % (len(achados), MAX_BLOCOS)], 0
    for _, _, ini, ate, nome, linhas in achados[:MAX_BLOCOS]:
        bloco = "\n".join(["== %s:%d-%d" % (nome, ini + 1, ate + 1)] + ["  " + l[:200] for l in linhas[ini:ate + 1]])
        if usado + len(bloco) > MAX_BUSCA:
            partes.append("cortado: o resto está nos arquivos")
            break
        partes.append(bloco)
        usado += len(bloco)
    return mascarar("\n".join(partes))

def numero(v):
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    t = str(v).strip()
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})+,\d+|-?\d+,\d+", t):
        t = t.replace(".", "").replace(",", ".")
    return float(t) if re.fullmatch(r"-?\d{1,15}(\.\d+)?", t) else None

# Só nome de campo conhecido aparece. "maria" repetido em todo registro parece campo e pode ser gente.
CAMPOS = frozenset("""id cod codigo num numero n qtd qtde quantidade quant valor preco total subtotal data dt status tipo nome name user usuario
login email mail cpf cnpj rg senha password pin desc descricao description obs observacao peso cidade uf estado bairro cep endereco
address rua telefone fone celular phone whatsapp date time hora amount price value type code item itens produto product cliente customer
category categoria count matricula turma nota mes ano dia unidade medida taxa aliquota base desconto frete saldo credito debito
inicio fim criado atualizado created updated at em de do da por deleted ativo active flag token key chave secret title titulo url link
path arquivo file size tamanho empresa fornecedor motorista placa rota coleta material ncm cfop cst serie order pedido qty sum media
min max avg version versao level nivel message mensagem error erro r duration duracao score rank idade age""".split())

def conhecido(nome):
    palavras = re.findall(r"[a-z]+", simples(re.sub(r"(?<=[a-z])(?=[A-Z])", " ", nome)))
    return bool(palavras) and len(nome) <= 40 and not re.search(r"\d{3}|@", nome) and all(p in CAMPOS for p in palavras)

def eh_cabecalho(linhas):
    """Primeira linha sem número. É cabeçalho se a maioria dos nomes é conhecida ou se há texto em cima de coluna numérica."""
    campos = [c.strip() for c in linhas[0]]
    if len(set(campos)) != len(campos) or any(numero(c) is not None for c in campos):
        return False
    abaixo = [l for l in linhas[1:] if len(l) == len(campos)]
    coluna_numerica = any(abaixo and all(numero(l[i]) is not None for l in abaixo) for i in range(len(campos)))
    return coluna_numerica or 2 * sum(map(conhecido, campos)) > len(campos)

def registros(path):
    if path.stat().st_size > MAX_ARQUIVO:
        raise Recusa("arquivo acima de 64 MB")
    texto = path.read_text(encoding="utf-8-sig", errors="replace")
    if path.suffix.lower() == ".csv":
        primeira = texto.split("\n", 1)[0]
        sep = max(",;\t|", key=primeira.count)
        linhas = list(csv.reader(texto.splitlines(), delimiter=sep))
        if len(linhas) < 2:
            raise Recusa("CSV sem linhas")
        largura = len(linhas[0])
        cabeca = linhas[0] if eh_cabecalho(linhas) else ["coluna %d" % (i + 1) for i in range(largura)]
        corpo = linhas[1:] if cabeca is linhas[0] else linhas
        tortas = [n for n, l in enumerate(corpo, 2) if l and len(l) != largura]
        return [dict(zip(cabeca, l)) for l in corpo if l], tortas
    dados = json.loads(texto)
    if isinstance(dados, dict):
        valores = list(dados.values())
        listas = [v for v in valores if isinstance(v, list) and v and isinstance(v[0], dict)]
        # Objeto só de objetos é lista indexada por alguém: a chave é dado e não aparece.
        dados = max(listas, key=len) if listas else valores if valores and all(isinstance(v, dict) for v in valores) else [dados]
    if not isinstance(dados, list) or not all(isinstance(d, dict) for d in dados) or not dados:
        raise Recusa("o retrato é de lista de registros; para outro JSON, use enxugar.sh ou jq")
    return dados, []

def dados(arquivo):
    linhas, tortas = registros(Path(arquivo))
    colunas = list(dict.fromkeys(k for l in linhas for k in l))
    saida = ["%d registros · %d colunas" % (len(linhas), len(colunas))]
    if tortas:
        saida.append("linhas com número de colunas diferente: %d (%s)" % (len(tortas), ", ".join(map(str, tortas[:10]))))
    for n, coluna in enumerate(colunas, 1):
        nome = str(coluna) if conhecido(str(coluna)) else "coluna %d" % n
        valores = [l.get(coluna) for l in linhas]
        cheios = [v for v in valores if v not in (None, "")]
        nums = [(i, numero(v)) for i, v in enumerate(valores, 1) if v not in (None, "") and numero(v) is not None]
        distintos = len({json.dumps(v, sort_keys=True, default=str) for v in cheios})
        texto = "%s · vazios %d · distintos %d" % (nome, len(valores) - len(cheios), distintos)
        if SENSIVEL.search(simples(str(coluna))):
            texto += " · valor não mostrado"
        elif cheios and len(nums) == len(cheios):
            v = [x for _, x in nums]
            # Faixa só quando há gente bastante para o extremo não ser o valor de alguém, e com dois algarismos.
            if len(v) >= 8 and distintos >= 5:
                texto += " · número, cerca de %.2g a %.2g · mediana %.2g" % (min(v), max(v), statistics.median(v))
            else:
                texto += " · número · poucos valores, faixa não mostrada"
            if len(v) >= 8:
                q1, _, q3 = statistics.quantiles(v, n=4)
                fora = [i for i, x in nums if x < q1 - 3 * (q3 - q1) or x > q3 + 3 * (q3 - q1)] if q3 > q1 else [i for i, x in nums if x != q1]
                if fora:
                    texto += " · fora do padrão: %d (registros %s)" % (len(fora), ", ".join(map(str, fora[:8])))
        elif cheios:
            texto += " · " + ("misto: %d números e %d textos" % (len(nums), len(cheios) - len(nums)) if nums else "texto")
        saida.append(texto)
    if any(l.startswith("coluna ") for l in saida):
        saida.insert(1, "\"coluna n\": nome fora da lista conhecida, não mostrado; confira no arquivo")
    corpo, usado = [], 0
    for i, l in enumerate(saida):
        if usado + len(l) > MAX_RETRATO:
            corpo.append("e mais %d colunas" % (len(saida) - i))
            break
        corpo.append(l)
        usado += len(l)
    return mascarar("\n".join(corpo))

def ganho(tarefa):
    path = Path(tarefa) / "saidas" / ".ganho.tsv"
    pares = [tuple(map(int, l.split("\t")[:2])) for l in path.read_text().splitlines() if re.match(r"^\d+\t\d+", l)] if path.is_file() else []
    if not pares:
        raise Recusa("sem registro de ganho nesta tarefa")
    guardado, devolvido = sum(a for a, _ in pares), sum(b for _, b in pares)
    return "%d comando(s): %d bytes guardados, %d devolvidos à conversa, diferença de %d (%.0f%%). São bytes, não tokens da conta." % (
        len(pares), guardado, devolvido, guardado - devolvido, 100 * (guardado - devolvido) / guardado if guardado else 0)

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("comando", choices=["buscar", "dados", "ganho"])
    p.add_argument("alvo", help="pasta da tarefa, ou o arquivo em dados")
    p.add_argument("termos", nargs="*")
    a = p.parse_args(argv)
    try:
        print({"buscar": lambda: buscar(a.alvo, a.termos), "dados": lambda: dados(a.alvo), "ganho": lambda: ganho(a.alvo)}[a.comando]().rstrip("\n"))
        return 0
    except (Recusa, OSError, ValueError, csv.Error, RecursionError) as e:
        print("saidas: " + (str(e) if isinstance(e, Recusa) else "arquivo ilegível (%s)" % type(e).__name__), file=sys.stderr)
        return 2

if __name__ == "__main__":
    sys.exit(main())
