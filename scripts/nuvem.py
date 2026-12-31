#!/usr/bin/env python3
# seiva · JulianoSSR · MIT
"""Leva a tarefa da Seiva para a nuvem e de volta. A pasta de execução é ignorada pelo git e some com a máquina;
a cópia em .seiva-memoria/tarefas/ vai no repositório. Nunca roda commit nem push."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import estado_tarefa as estado
import memoria
from memoria import Invalid

MAX_ARQUIVO = 1_000_000   # bytes: acima disso o arquivo fica de fora, com aviso
MAX_ESTADO = 20_000_000   # o estado.json carrega a foto da base e sem ele nada restaura: limite próprio
DO_TRABALHO = ("perfil.md", "ajustes.json")
ELO = ".copia"             # na tarefa local: impressão da última cópia que ela viu; não viaja

def git(raiz, *args):
    p = subprocess.run(["git", "-C", str(raiz), *args], capture_output=True, text=True)
    return p.stdout.strip() if p.returncode == 0 else None

def arquivos(pasta):
    """Arquivos da tarefa que viajam: sem trava, link, binário ou excesso de tamanho."""
    levar, fora = {}, []
    for path in sorted(pasta.rglob("*")):
        rel = path.relative_to(pasta).as_posix()
        if path.is_symlink():
            fora.append(rel + " (link)")
        elif path.is_file() and not path.name.endswith(".lock") and rel != ELO:
            limite = MAX_ESTADO if rel == "estado.json" else MAX_ARQUIVO
            if path.stat().st_size > limite:
                fora.append("%s (maior que %d MB)" % (rel, limite // 1_000_000))
            else:
                dados = path.read_bytes()
                if b"\0" in dados:  # inclui UTF-16: não dá para procurar segredo
                    fora.append(rel + " (binário)")
                else:
                    levar[rel] = dados
    return levar, fora

def impressao(conteudo):
    h = hashlib.sha256()
    for rel in sorted(conteudo):
        h.update(("%s\0%d\0" % (rel, len(conteudo[rel]))).encode() + conteudo[rel])
    return h.hexdigest()

def digesto(dados):
    return hashlib.sha256(dados).hexdigest()

def lido(elo):
    """Impressões do elo: a da cópia vista e, depois de restaurar, a da tarefa como ficou aqui."""
    return elo.read_text().split() if elo.is_file() else []

def visto(elo, copia):
    return elo.is_file() and elo.read_text().strip() == digesto(copia.read_bytes())

def textos_do_json(valor):
    if isinstance(valor, str):
        yield valor
    elif isinstance(valor, dict):
        for k, v in valor.items():
            yield k
            yield from textos_do_json(v)
    elif isinstance(valor, list):
        for v in valor:
            yield from textos_do_json(v)

def conferir_segredo(nome, dados, revisado):
    textos = [nome, dados.decode("utf-8", errors="replace")]
    if nome == "estado.json":
        # O conteúdo da base vai em base64; sem abrir, um segredo passaria despercebido.
        estado_lido = json.loads(textos[1])
        base = estado_lido.pop("baseline") or {}
        textos.append("\n".join(textos_do_json(estado_lido)))
        textos += [base64.b64decode(f["data"]).decode("utf-8", errors="replace")
                   for f in base.get("files", {}).values() if f.get("data")]
    for texto in textos:
        perigo = memoria.achar_segredo(texto)
        if perigo and (perigo[0] == "credencial" or not revisado.strip()):
            return "%s, linha %d (%s)" % (nome, perigo[1], perigo[0])
    return None

def guardar(raiz, tarefa, revisado="", forcar=False):
    if memoria.configuracao(raiz)["visibilidade"] != "privado":
        raise Invalid("projeto público: plano, relatório e perfil não sobem; na nuvem, guarde só notas")
    tarefa = estado.validate_task(tarefa)
    if not (tarefa / "estado.json").is_file():
        raise Invalid("tarefa sem estado.json: " + str(tarefa))
    destino = raiz / memoria.PASTA / "tarefas" / tarefa.name
    with estado.lock(tarefa / ".estado.lock"):
        local = estado.readstate(tarefa)
        if (destino / "estado.json").is_file():
            guardada = json.loads((destino / "estado.json").read_text())
            if guardada["task_id"] != local["task_id"]:
                raise Invalid("já há outra tarefa guardada com este nome: " + tarefa.name)
            vista = lido(tarefa / ELO)[:1]
            atual = arquivos(destino)[0]
            # Compara conteúdo, não relógio: a nuvem e a máquina local têm fusos e horas diferentes.
            if [impressao(atual)] != vista and atual != arquivos(tarefa)[0] and not forcar:
                raise Invalid("a cópia guardada mudou em outra máquina desde a última vez que esta tarefa a viu; "
                              "compare as duas, e --forcar só se a local for a certa")
        levar, fora = arquivos(tarefa)
        if "estado.json" not in levar:
            raise Invalid("nada foi copiado; sem o estado.json a tarefa não restaura, e ele não pode viajar: " +
                          ", ".join(f for f in fora if f.startswith("estado.json ")))
        extras = {n: (tarefa.parent.parent / n).read_bytes() for n in DO_TRABALHO
                  if (tarefa.parent.parent / n).is_file()}
        elos = {n: tarefa.parent.parent / (ELO + "-" + n) for n in extras}
        for n, dados in extras.items():
            copia = raiz / memoria.PASTA / "trabalho" / n
            if copia.is_file() and not forcar and copia.read_bytes() != dados and not visto(elos[n], copia):
                raise Invalid(n + " guardado mudou em outra máquina; junte as duas versões, e --forcar só se a local for a certa")
        perigos = [p for n, d in [*levar.items(), *extras.items()] if (p := conferir_segredo(n, d, revisado))]
        if perigos:
            raise Invalid("nada foi copiado; parece haver segredo ou dado pessoal em:\n  " + "\n  ".join(perigos) +
                          "\nsuspeita revista e descartada: --revisado 'motivo'. Credencial nunca sobe")
        provisorio = destino.with_name("." + destino.name + ".novo")
        shutil.rmtree(provisorio, ignore_errors=True)
        for rel, dados in levar.items():
            alvo = provisorio / rel
            alvo.parent.mkdir(parents=True, exist_ok=True)
            alvo.write_bytes(dados)
        if destino.exists():
            shutil.rmtree(destino)
        provisorio.rename(destino)
        (tarefa / ELO).write_text(impressao(levar) + "\n")
        for nome, dados in extras.items():
            alvo = raiz / memoria.PASTA / "trabalho" / nome
            alvo.parent.mkdir(parents=True, exist_ok=True)
            alvo.write_bytes(dados)
            elos[nome].write_text(digesto(dados))
    print("GUARDADA %s · %d arquivo(s) · %d KB" % (tarefa.name, len(levar), sum(map(len, levar.values())) // 1024))
    for item in fora:
        print("  ficou de fora: " + item)
    print("Ainda não está salva fora desta máquina: falta commit e push de %s, conforme a regra do projeto" % memoria.PASTA)

def remapear(valor, trocas):
    """Troca o começo de caminho absoluto da outra máquina; texto de evidência fica como foi escrito."""
    if isinstance(valor, dict):
        return {remapear(k, trocas): v if k == "evidence" else remapear(v, trocas) for k, v in valor.items()}
    if isinstance(valor, list):
        return [remapear(v, trocas) for v in valor]
    if isinstance(valor, str):
        for velho, atual in trocas:
            if velho and valor.startswith(velho + "/"):
                return atual + valor[len(velho):]
    return valor

def restaurar(raiz, nome, trabalho):
    memoria.configuracao(raiz)
    origem = raiz / memoria.PASTA / "tarefas" / nome
    if Path(nome).name != nome or not (origem / "estado.json").is_file():
        raise Invalid("tarefa guardada não encontrada: " + nome)
    trabalho = Path(os.path.abspath(trabalho))
    destino = trabalho / "tarefas" / nome
    if destino.exists():
        raise Invalid("já existe tarefa local com este nome; nada foi alterado: " + str(destino))
    if git(raiz, "check-ignore", str(destino)) is None and (raiz == trabalho or raiz in trabalho.parents):
        raise Invalid("a pasta de trabalho precisa ser ignorada pelo git; acrescente ao .git/info/exclude: " +
                      trabalho.relative_to(raiz).as_posix() + "/")
    if any(p.is_symlink() for p in origem.rglob("*")):
        raise Invalid("a cópia guardada tem link simbólico; recusada")
    novo = json.loads((origem / "estado.json").read_text())
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(origem, destino)
    try:
        antigo = novo.get("repository")
        for trecho in ("stages", "attempts"):
            novo[trecho] = remapear(novo[trecho], [(novo.get("task_path"), str(destino.resolve())), (antigo, str(raiz))])
        novo["task_path"], novo["repository"] = str(destino.resolve()), str(raiz)
        novo["artifact_roots"] = [str(raiz / Path(r).relative_to(antigo)) for r in novo.get("artifact_roots", [])
                                  if antigo and Path(r).is_relative_to(antigo)]
        # A reserva de arquivos mora no .git da outra máquina: aqui precisa ser pedida de novo.
        presos, novo["claims"] = sorted(novo.get("claims", {})), {}
        cortadas = [i for i, a in novo["attempts"].items() if a.get("status") == "running" and a.get("terminal") is None]
        for i in cortadas:
            estado.interrupt(novo["attempts"][i], "tarefa restaurada em outra máquina")
        estado.jsonwrite(destino / "estado.json", novo)
        estado.save(destino, estado.readstate(destino))
        (destino / "relatorios").mkdir(exist_ok=True)  # pasta vazia não viaja pelo git
        # Restaurar já muda o estado (caminhos, hora): a segunda impressão diz como a tarefa ficou sem trabalho novo.
        (destino / ELO).write_text("%s\n%s\n" % (impressao(arquivos(origem)[0]), impressao(arquivos(destino)[0])))
    except Exception:
        shutil.rmtree(destino)
        raise
    for n in DO_TRABALHO:
        guardado = raiz / memoria.PASTA / "trabalho" / n
        if not guardado.is_file():
            continue
        if not (trabalho / n).exists():
            shutil.copyfile(guardado, trabalho / n)
        if (trabalho / n).read_bytes() == guardado.read_bytes():
            (trabalho / (ELO + "-" + n)).write_text(digesto(guardado.read_bytes()))
    print("RESTAURADA " + str(destino))
    if cortadas:
        print("  tentativas interrompidas na mudança de máquina: " + ", ".join(cortadas))
    if presos:
        print("  peça de novo o escopo (base-tarefa.sh --exclusive): " + " ".join(presos))
    head = (novo.get("baseline") or {}).get("head")
    if head and git(raiz, "cat-file", "-e", head + "^{commit}") is None:
        print("  o commit da base não está neste clone: git fetch --unshallow antes do diff-tarefa.sh")

def conferir(raiz, trabalho):
    """O que se perde se a máquina sumir agora. Código 1 quando há algo a perder na nuvem."""
    remoto = os.environ.get("CLAUDE_CODE_REMOTE") == "true"
    perdas = []
    print("AMBIENTE " + ("nuvem" if remoto else "local") +
          (" · worktree ligada" if git(raiz, "rev-parse", "--git-dir") != git(raiz, "rev-parse", "--git-common-dir") else ""))
    try:
        print("MEMÓRIA %s · %d nota(s)" % (memoria.configuracao(raiz)["visibilidade"], len(memoria.notas(raiz))))
    except Invalid as e:
        print("MEMÓRIA " + str(e))
    guardadas = raiz / memoria.PASTA / "tarefas"
    locais = {p.parent.name: p.parent for p in Path(trabalho).glob("tarefas/*/estado.json")}
    for nome, pasta in sorted(locais.items()):
        dados = json.loads((pasta / "estado.json").read_text())
        if dados["stages"]["9"]["status"].split(":", 1)[0] in {"feita", "pulada"}:
            continue
        copia = guardadas / nome
        if not copia.is_dir():
            perdas.append("tarefa aberta sem cópia: " + nome)
        elif (arquivos(pasta)[0] != arquivos(copia)[0]
              and lido(pasta / ELO) != [impressao(arquivos(copia)[0]), impressao(arquivos(pasta)[0])]):
            perdas.append("tarefa mudou depois da cópia: " + nome)
        perdas += ["não viaja: %s/%s" % (nome, item) for item in arquivos(pasta)[1]]
    for nome in DO_TRABALHO if locais else ():
        local, copia = Path(trabalho) / nome, raiz / memoria.PASTA / "trabalho" / nome
        if local.is_file() and (not copia.is_file() or local.read_bytes() != copia.read_bytes()):
            perdas.append(nome + " difere da cópia")
    ignorados = git(raiz, "-c", "core.quotepath=off", "ls-files", "-oi", "--exclude-standard", "--", memoria.PASTA)
    if ignorados is None:
        perdas.append("o git não respondeu em %s: não dá para saber o que está salvo" % raiz)
    # O radar fica fora do git de propósito: consentimento vale só na máquina em que a pessoa respondeu.
    radar = memoria.PASTA + "/ferramentas/"
    ignorados = [i for i in (ignorados or "").splitlines() if not i.startswith(radar)]
    if ignorados:
        perdas.append("%d arquivo(s) da cópia que o git ignora (git add -f): %s" % (len(ignorados), ", ".join(ignorados[:5])))
    if guardadas.is_dir():
        for p in sorted(guardadas.iterdir()):
            if p.is_dir() and not p.name.startswith(".") and p.name not in locais:
                print("DISPONÍVEL para restaurar: " + p.name)
    sujo = git(raiz, "status", "--porcelain")
    if sujo:
        perdas.append("%d arquivo(s) sem commit" % len(sujo.splitlines()))
    sem_push = git(raiz, "rev-list", "--count", "HEAD", "--not", "--remotes")
    if sem_push not in (None, "0"):
        perdas.append("%s commit(s) sem push" % sem_push)
    for item in perdas:
        print("PERDE-SE COM A MÁQUINA " + item)
    if not perdas:
        print("nada a perder")
    return int(remoto and bool(perdas))

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raiz", type=Path)
    s = p.add_subparsers(dest="cmd", required=True)
    c = s.add_parser("conferir"); c.add_argument("trabalho")
    c = s.add_parser("guardar"); c.add_argument("tarefa"); c.add_argument("--revisado", default="")
    c.add_argument("--forcar", action="store_true")
    c = s.add_parser("restaurar"); c.add_argument("nome"); c.add_argument("trabalho")
    ns = p.parse_args(argv)
    try:
        raiz = (ns.raiz or memoria.raiz_do_projeto()).resolve()
        if ns.cmd == "conferir": return conferir(raiz, ns.trabalho)
        if ns.cmd == "guardar": guardar(raiz, ns.tarefa, ns.revisado, ns.forcar)
        else: restaurar(raiz, ns.nome, ns.trabalho)
        return 0
    except (Invalid, estado.Invalid, OSError, ValueError, KeyError) as e:
        print("nuvem: " + str(e), file=sys.stderr)
        return 2

if __name__ == "__main__":
    sys.exit(main())
