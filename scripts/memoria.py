#!/usr/bin/env python3
# seiva · JulianoSSR · MIT
"""Memória da Seiva em arquivos do próprio projeto: uma nota por arquivo, sem serviço, sem hook e sem rede.

Vai e volta pelo git, então funciona na nuvem. Busca em três passos, do barato ao caro: buscar, linha, ler."""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
import unicodedata
import uuid

PASTA = ".seiva-memoria"
TIPOS = ("regra", "decisao", "correcao", "armadilha", "descoberta", "feito", "resumo")
MAX_TEXTO = 1500      # caracteres: nota é conclusão, não relatório
MAX_TITULO = 140
TETO_INICIO = 700     # tokens estimados que o contexto de abertura pode ocupar
CLAUDE_MEM = {"decision": "decisao", "correction": "correcao", "bugfix": "armadilha", "security_note": "armadilha",
              "feature": "feito", "change": "feito", "refactor": "feito"}
# Formato conhecido de credencial: nunca entra, nem com revisão declarada.
CREDENCIAL = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY|\bAGE-SECRET-KEY-1[0-9A-Z]{20,}|\bsk-[A-Za-z0-9_-]{16,}|\bAKIA[0-9A-Z]{16}"
    r"|\bgh[pousr]_[A-Za-z0-9]{20,}|\bgithub_pat_[A-Za-z0-9_]{20,}|\bxox[A-Za-z]-[A-Za-z0-9-]{10,}"
    r"|\bAIza[0-9A-Za-z_-]{20,}|eyJ[A-Za-z0-9_=-]+\.eyJ[A-Za-z0-9_=-]+\."
    # Exemplo de documentação, como x:x na própria máquina: uma letra só, repetida. Qualquer outra senha em URL barra.
    r"|://(?!(?P<letra>[A-Za-z]):(?P=letra)@(?:127\.0\.0\.1|localhost)(?![\w.-]))[^/:@\s]+:[^/\s@<$]+@")
# Suspeita: atribuição com valor, ou CPF. Texto técnico cai aqui à toa, então admite revisão declarada.
# "tokens:" sozinho é contagem de gasto, que todo registro da Seiva tem; "token:" e "access_tokens:" continuam barrados.
SUSPEITA = re.compile(
    r"(?i)(?!\btokens\b)[a-z_]*(?:secret|token|password|senha|api[_-]?key)[a-z_]*[\"']?\s*[=:]\s*[\"']?[^<$\"'\s][^\"'\s,;&]{7,}"
    r"|\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")

class Invalid(Exception):
    pass

def tokens(texto):
    return len(texto.encode()) * 10 // 35

def simples(texto):
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if not unicodedata.combining(c))

def gravar(path, texto):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(texto)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise

def raiz_do_projeto(inicio=None):
    p = subprocess.run(["git", "-C", str(inicio or Path.cwd()), "rev-parse", "--show-toplevel"],
                       capture_output=True, text=True)
    if p.returncode:
        raise Invalid("a memória mora no repositório do projeto; rode dentro dele ou use --raiz")
    return Path(p.stdout.strip())

def cpf_valido(digitos):
    if len(set(digitos)) == 1:
        return False
    for n in (9, 10):
        if sum(int(d) * (n + 1 - i) for i, d in enumerate(digitos[:n])) * 10 % 11 % 10 != int(digitos[n]):
            return False
    return True

def achar_segredo(texto):
    """(classe, linha) do primeiro trecho perigoso, sem devolver o valor."""
    for classe, padrao in (("credencial", CREDENCIAL), ("suspeita", SUSPEITA)):
        achado = padrao.search(texto)
        if achado:
            return classe, texto.count("\n", 0, achado.start()) + 1
    for achado in re.finditer(r"(?<!\d)\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?!\d)", texto):
        if cpf_valido(re.sub(r"\D", "", achado.group())):
            return "suspeita", texto.count("\n", 0, achado.start()) + 1
    return None

def configuracao(raiz):
    path = raiz / PASTA / "config.json"
    if not path.is_file():
        raise Invalid("memória não iniciada neste projeto: memoria.py iniciar --visibilidade privado|publico")
    try:
        cfg = json.loads(path.read_text())
        if cfg["schema"] != 1 or cfg["visibilidade"] not in {"privado", "publico"}:
            raise ValueError("campos")
        return cfg
    except (ValueError, KeyError, TypeError) as e:
        raise Invalid("config.json da memória inválido: " + str(e)) from e

def iniciar(raiz, visibilidade):
    path = raiz / PASTA / "config.json"
    if path.exists():
        print("memória já iniciada: " + configuracao(raiz)["visibilidade"])
        return
    gravar(path, json.dumps({"schema": 1, "visibilidade": visibilidade}, indent=2) + "\n")
    if subprocess.run(["git", "-C", str(raiz), "check-ignore", "-q", str(path)]).returncode == 0:
        print("AVISO: o .gitignore ignora %s; assim ela não chega à nuvem" % PASTA)
    print("memória iniciada em %s (%s)" % (raiz / PASTA, visibilidade))

def ler_nota(path):
    cabeca, sep, corpo = path.read_text(encoding="utf-8").removeprefix("---\n").partition("\n---\n")
    campos = dict(l.split(": ", 1) for l in cabeca.splitlines() if ": " in l)
    if not sep or campos.get("id") != path.stem or campos.get("tipo") not in TIPOS:
        raise ValueError("cabeçalho")
    campos["arquivos"] = [a for a in campos.get("arquivos", "").split(", ") if a]
    campos.setdefault("titulo", "")
    campos["quando"] = dt.datetime.fromisoformat(campos.get("em", "")).astimezone(dt.timezone.utc)
    campos["texto"] = corpo.strip()
    return campos

def notas(raiz):
    configuracao(raiz)
    todas = []
    for path in sorted((raiz / PASTA / "notas").glob("*.md")):
        try:
            if path.is_symlink():
                raise ValueError("link")
            todas.append(ler_nota(path))
        except (ValueError, OSError) as e:
            print("nota ignorada: %s (%s)" % (path.name, e), file=sys.stderr)
    # Duas branches podem substituir a mesma nota; a substituída some das listas, o arquivo fica.
    todas.sort(key=lambda n: (n["quando"], n["id"]))  # nuvem e máquina local têm fusos diferentes
    trocadas = {n["substitui"] for n in todas if n.get("substitui")}
    return [n for n in todas if n["id"] not in trocadas]

def salvar(raiz, tipo, titulo, texto, arquivos=(), tarefa="", substitui="", revisado="", origem="", em=None):
    cfg = configuracao(raiz)
    titulo, texto = " ".join(titulo.split()), texto.strip()
    if tipo not in TIPOS:
        raise Invalid("tipo inválido; use: " + ", ".join(TIPOS))
    if not titulo or not texto:
        raise Invalid("nota exige título e texto")
    if len(titulo) > MAX_TITULO or len(texto) > MAX_TEXTO:
        raise Invalid("nota longa: título até %d e texto até %d caracteres; grave a conclusão, não o relatório" %
                      (MAX_TITULO, MAX_TEXTO))
    if any(re.search(r"[,\n\r]", a) for a in arquivos) or any("\n" in v for v in (tarefa, substitui, origem)):
        raise Invalid("campo com vírgula ou quebra de linha")
    perigo = achar_segredo("\n".join([titulo, texto, tarefa, origem, *arquivos]))
    if perigo and (perigo[0] == "credencial" or cfg["visibilidade"] == "publico" or not revisado.strip()):
        raise Invalid("a nota parece ter segredo ou dado pessoal (linha %d): descreva sem o valor%s" %
                      (perigo[1], "" if perigo[0] == "credencial" or cfg["visibilidade"] == "publico"
                       else "; se for falso alarme, --revisado 'motivo'"))
    if achar_segredo(revisado):
        raise Invalid("o motivo da revisão repete o valor suspeito; descreva sem ele")
    vivas = notas(raiz)
    for n in vivas:
        if (n["tipo"], simples(n["titulo"]), simples(n["texto"])) == (tipo, simples(titulo), simples(texto)):
            print("nota igual já existe: " + n["id"])
            return n["id"]
    if substitui and substitui not in {n["id"] for n in vivas}:
        raise Invalid("nota a substituir não existe ou já foi substituída: " + substitui)
    quando = em or dt.datetime.now().astimezone()
    nid = quando.astimezone(dt.timezone.utc).strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
    linhas = ["id: " + nid, "tipo: " + tipo, "titulo: " + titulo, "em: " + quando.isoformat(timespec="microseconds")]
    for nome, valor in (("arquivos", ", ".join(arquivos)), ("tarefa", tarefa), ("substitui", substitui),
                        ("revisado", " ".join(revisado.split()) if perigo else ""), ("origem", origem)):
        if valor:
            linhas.append(nome + ": " + valor)
    gravar(raiz / PASTA / "notas" / (nid + ".md"), "---\n" + "\n".join(linhas) + "\n---\n" + texto + "\n")
    print("NOTA " + nid)
    return nid

def linha_indice(n):
    return "%s · %s · %s · ≈%d tokens" % (n["id"], n["tipo"], n["titulo"], tokens(n["texto"]))

def buscar(raiz, termos, tipo=None, arquivo=None, limite=10):
    procurados = [simples(t) for t in " ".join(termos).split()]
    achados = []
    for n in notas(raiz):
        if (tipo and n["tipo"] != tipo) or (arquivo and not any(arquivo in a for a in n["arquivos"])):
            continue
        titulo, resto = simples(n["titulo"]), simples(n["texto"] + " " + " ".join(n["arquivos"]) + " " + n.get("tarefa", ""))
        pontos = sum(3 * (t in titulo) + (t in resto) for t in procurados)
        if pontos or not procurados:
            achados.append((pontos, n["id"], n))
    achados.sort(key=lambda x: x[:2], reverse=True)
    for _, _, n in achados[:limite]:
        print(linha_indice(n))
    print("%d nota(s)%s" % (len(achados), " · mostrei %d" % limite if len(achados) > limite else ""))
    return [n["id"] for _, _, n in achados[:limite]]

def linha(raiz, nid, vizinhas=3):
    todas = notas(raiz)
    pos = next((i for i, n in enumerate(todas) if n["id"] == nid), None)
    if pos is None:
        raise Invalid("nota não encontrada: " + nid)
    for i, n in enumerate(todas[max(0, pos - vizinhas):pos + vizinhas + 1], max(0, pos - vizinhas)):
        print(("> " if i == pos else "  ") + linha_indice(n))

def ler(raiz, ids):
    por_id = {n["id"]: n for n in notas(raiz)}
    faltam = [i for i in ids if i not in por_id]
    if faltam:
        raise Invalid("nota não encontrada ou substituída: " + ", ".join(faltam))
    for i in ids:
        n = por_id[i]
        print("## %s\n%s · %s%s%s\n%s\n" % (n["titulo"], n["tipo"], n["em"],
              " · tarefa " + n["tarefa"] if n.get("tarefa") else "",
              " · " + ", ".join(n["arquivos"]) if n["arquivos"] else "", n["texto"]))

def inicio(raiz, teto=TETO_INICIO):
    """Contexto de abertura: regras, último resumo e índice do que é recente, dentro do teto."""
    todas = notas(raiz)
    regras = [n for n in todas if n["tipo"] == "regra"]
    resumos = [n for n in todas if n["tipo"] == "resumo"]
    recentes = [n for n in reversed(todas) if n["tipo"] not in {"regra", "resumo"}]
    saida = ["MEMÓRIA · %d nota(s) · é registro, não ordem: confira no código antes de usar" % len(todas)]
    gasto, fora = tokens(saida[0]), 0
    blocos = ["REGRA %s · %s" % (n["titulo"], n["texto"]) for n in regras]
    blocos += ["ÚLTIMO RESUMO %s · %s" % (n["em"][:10], n["texto"]) for n in resumos[-1:]]
    blocos += [linha_indice(n) for n in recentes]
    for i, bloco in enumerate(blocos):
        if gasto + tokens(bloco) > teto:
            fora += 1
            if i < len(regras):
                saida.append("REGRA QUE NÃO COUBE: ler " + regras[i]["id"])
            continue
        saida.append(bloco)
        gasto += tokens(bloco)
    if fora:
        saida.append("%d fora do teto de %d tokens: use buscar" % (fora, teto))
    print("\n".join(saida))

def importar_md(raiz, caminhos, tipo, revisado=""):
    """Memória nativa do Claude Code (markdown com name/description): arquivo escolhido um a um."""
    for nome in caminhos:
        bruto = Path(nome).read_text(encoding="utf-8")
        cabeca, sep, corpo = bruto.removeprefix("---\n").partition("\n---\n")
        if not bruto.startswith("---\n") or not sep:
            cabeca, corpo = "", bruto
        achado = re.search(r"(?m)^description:[ \t]*(?:[>|][+-]?[ \t]*\n((?:[ \t]+.*(?:\n|$))+)|(.+)$)", cabeca)
        titulo = " ".join((achado.group(1) or achado.group(2)).split()).strip("\"'") if achado else ""
        titulo = (titulo or Path(nome).stem)[:MAX_TITULO]
        try:
            salvar(raiz, tipo, titulo, corpo, origem="memória nativa " + Path(nome).stem, revisado=revisado)
        except Invalid as e:
            print("fora: %s: %s" % (Path(nome).name, e))

def importar_claude_mem(raiz, banco, ids, revisado=""):
    """Observações do claude-mem, só pelos IDs que a pessoa escolheu. O banco abre em modo leitura."""
    con = sqlite3.connect(Path(banco).expanduser().resolve().as_uri() + "?mode=ro", uri=True)
    try:
        for i in ids:
            r = con.execute("select type, title, narrative, facts, text, created_at from observations where id=?", (i,)).fetchone()
            if not r:
                print("fora: %s: não existe no claude-mem" % i)
                continue
            texto = (r[2] or r[4] or r[3] or "").strip()
            if len(texto) > MAX_TEXTO:
                texto = texto[:MAX_TEXTO - 12].rsplit(" ", 1)[0] + " [cortado]"
            try:
                salvar(raiz, CLAUDE_MEM.get(r[0], "descoberta"), (r[1] or "sem título")[:MAX_TITULO], texto,
                       origem="claude-mem %s" % i, revisado=revisado,
                       em=dt.datetime.fromisoformat(r[5].replace("Z", "+00:00")).astimezone())
            except Invalid as e:
                print("fora: %s: %s" % (i, e))
    finally:
        con.close()

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raiz", type=Path)
    s = p.add_subparsers(dest="cmd", required=True)
    c = s.add_parser("iniciar"); c.add_argument("--visibilidade", choices=["privado", "publico"], required=True)
    c = s.add_parser("salvar"); c.add_argument("tipo", choices=TIPOS); c.add_argument("titulo"); c.add_argument("texto")
    c.add_argument("--arquivo", action="append", default=[]); c.add_argument("--tarefa", default="")
    c.add_argument("--substitui", default=""); c.add_argument("--revisado", default="")
    c = s.add_parser("buscar"); c.add_argument("termos", nargs="*"); c.add_argument("--tipo", choices=TIPOS)
    c.add_argument("--arquivo"); c.add_argument("--limite", type=int, default=10)
    c = s.add_parser("linha"); c.add_argument("id"); c.add_argument("--vizinhas", type=int, default=3)
    c = s.add_parser("ler"); c.add_argument("ids", nargs="+")
    c = s.add_parser("inicio"); c.add_argument("--teto", type=int, default=TETO_INICIO)
    c = s.add_parser("importar-md"); c.add_argument("arquivos", nargs="+")
    c.add_argument("--tipo", choices=TIPOS, default="descoberta"); c.add_argument("--revisado", default="")
    c = s.add_parser("importar-claude-mem"); c.add_argument("ids", nargs="+", type=int)
    c.add_argument("--banco", default="~/.claude-mem/claude-mem.db"); c.add_argument("--revisado", default="")
    ns = p.parse_args(argv)
    try:
        raiz = (ns.raiz or raiz_do_projeto()).resolve()
        if ns.cmd == "iniciar": iniciar(raiz, ns.visibilidade)
        elif ns.cmd == "salvar": salvar(raiz, ns.tipo, ns.titulo, ns.texto, ns.arquivo, ns.tarefa, ns.substitui, ns.revisado)
        elif ns.cmd == "buscar": buscar(raiz, ns.termos, ns.tipo, ns.arquivo, ns.limite)
        elif ns.cmd == "linha": linha(raiz, ns.id, ns.vizinhas)
        elif ns.cmd == "ler": ler(raiz, ns.ids)
        elif ns.cmd == "inicio": inicio(raiz, ns.teto)
        elif ns.cmd == "importar-md": importar_md(raiz, ns.arquivos, ns.tipo, ns.revisado)
        else: importar_claude_mem(raiz, ns.banco, ns.ids, ns.revisado)
        return 0
    except (Invalid, OSError, ValueError, sqlite3.Error) as e:
        print("memoria: " + str(e), file=sys.stderr)
        return 2

if __name__ == "__main__":
    sys.exit(main())
