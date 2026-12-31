#!/usr/bin/env python3
# seiva · JulianoSSR · MIT
"""Livro-razão da tarefa: cada achado é uma dívida com peso, e só outra instância dá a baixa.

Quem ataca abre a conta. Quem conserta lança o conserto, e o peso continua. Quem confere, sem ter consertado, baixa ou
reabre. O próximo agente recebe só o saldo, em contexto limpo. O arquivo só cresce, e cada linha leva o hash da anterior.
O hash acusa descuido e edição; não segura quem reescreve o arquivo e o estado.json juntos."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import sys

ARQUIVO = "razao.jsonl"
PESO = {"CRÍTICO": 8, "ALTO": 5, "MÉDIO": 2, "BAIXO": 1}
GRAVES = {"CRÍTICO", "ALTO"}
CONFERENTES = ("verificador", "revisor", "adversari", "lente", "invasor", "resina", "mestre invasor")
MAX_CONTEXTO = 4000

class Recusa(Exception):
    pass

ACHADO = re.compile(r"(?m)^- (A-\d+) · (CRÍTICO|ALTO|MÉDIO|BAIXO) · (.*?) · c(\S*) · (.*?) · (?:—|G\S*|[^·]*) · (.*) · origem (.*)$")
TITULO = re.compile(r"(?i)^[\s*_#>-]*(?:refer[êe]ncias|contas(?: recebidas)?)[\s*_]*:?[\s*_]*")
VOTO = re.compile(r"(?i)^[\s*_|>`-]*([AP]-\d+)[\s*_|`]*(?:\([^()]*\)|·[^→>]*)?[\s*_|`]*(?:→|->)[\s*_`]*"
                  r"(?:(mitigad[oa])\s+em[\s*_`]+(\S+:\d+.*)|((?:re)?abert[oa])\b[\s*_`:.,-]*(.*)|(fals[oa])[\s*_`]*:[\s*_`]*(\S.*))$")
# Mitigado só com o lugar, sem mais nada: qualquer ressalva depois dele é voto que precisa ser lido por gente.
LUGARES = re.compile(r"[\s*_|`]*[^\s,;`]+:\d+(?:-\d+)?`?(?:(?:\s*[,;]\s*|\s+e\s+)`?(?:[^\s,;`]+)?:\d+(?:-\d+)?`?)*[\s*_|`.]*")

def votos_de(texto):
    """({conta: [(voto, prova)]}, contas com linha de voto que não deu para entender).

    Bloco cercado e citação são texto de fora. Conta com voto ilegível em qualquer lugar não ganha baixa."""
    ditos, ruins, cerca, final = {}, set(), None, False
    comentario = set()  # linhas tocadas por comentário HTML: ali só o voto de "aberto" conta, porque ele não solta nada
    for m in re.finditer(r"(?s)<!--.*?(?:-->|\Z)", texto):
        comentario.update(range(texto.count("\n", 0, m.start()), texto.count("\n", 0, m.end()) + 1))
    for n, linha in enumerate(texto.split("\n")):
        m = re.match(r"^\s*(`{3,}|~{3,})", linha)
        if m and (cerca is None or (m[1][0] == cerca[0] and len(m[1]) >= len(cerca) and not linha.strip().strip(m[1][0]))):
            cerca = None if cerca else m[1]
            continue
        # Linha com cara de voto: ID, seta e palavra de veredito. "A-3 → trocar o filtro", do plano de correção, não é.
        if not re.search(r"(?i)[AP]-\d+\b[^→]*?(?:→|->).*(?:mitig|abert|fals|continua|persiste|resolvid|corrigid|fechad)", linha):
            continue
        fora = bool(cerca) or linha.lstrip().startswith(">") or linha.startswith(("    ", "\t"))
        v = VOTO.match(TITULO.sub("", linha))
        if fora:
            continue
        if v and (v[4] or (n not in comentario and not (v[2] and not LUGARES.fullmatch(v[3])))):
            tipo, prova = ("mitigado", v[3]) if v[2] else ("aberto", v[5]) if v[4] else ("falso", v[7])
            ditos.setdefault(v[1].upper(), []).append((tipo, prova.strip(" *_|`")[:300] or "sem motivo escrito"))
        else:
            ruins.update(re.findall(r"[AP]-\d+", linha))
    return ditos, ruins

def et():
    import estado_tarefa  # só quem grava precisa; o estado_tarefa importa este arquivo no portão
    return estado_tarefa

def simples(texto):
    return texto.lower().translate(str.maketrans("áàâãéêíóôõúç", "aaaaeeiooouc"))

def elo(linha):
    return hashlib.sha256(json.dumps({k: v for k, v in linha.items() if k != "hash"}, ensure_ascii=False,
                                     sort_keys=True).encode()).hexdigest()

def ler(task):
    """(linhas válidas, defeito ou None). Para na primeira linha que não fecha."""
    path, linhas, antes = Path(task) / ARQUIVO, [], ""
    if path.is_symlink():
        return [], "razao.jsonl é link simbólico"
    if not path.exists():
        return [], None
    for n, texto in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        try:
            linha = json.loads(texto)
            certo = linha["anterior"] == antes and linha["hash"] == elo(linha)
        except (ValueError, KeyError, TypeError):
            certo = False
        if not certo:
            return linhas, "linha %d não fecha com a anterior" % n
        linhas.append(linha)
        antes = linha["hash"]
    return linhas, None

def defeito(task, estado, linhas, erro):
    marca = estado.get("razao")
    if erro:
        return "razão quebrada: " + erro
    if marca and (len(linhas) != marca["linhas"] or linhas[-1]["hash"] != marca["hash"]):
        return "o razao.jsonl não é o que o estado.json registrou"
    if linhas and not marca:
        return "há razao.jsonl que o estado.json não registrou"
    return None

def contas(linhas):
    c = {}
    for l in linhas:
        k, ato = l["conta"], l["ato"]
        if ato == "abrir":
            c[k] = {**l, "situacao": "aberta"}
        elif ato == "agrupar":
            c[k]["principal"] = l["principal"]
        elif ato == "consertar":
            c[k].update(situacao="a conferir", conserto=l, autores=c[k].get("autores", []) + [(l["por"], l.get("agente"))])
        elif ato == "reabrir":  # quem conferiu disse que esta segue viva: deixa de depender da principal
            antes = c.get(c[k].get("principal")) or {}  # quem consertou a principal consertou esta também
            c[k].update(situacao="aberta", reaberta=l["prova"], principal=None, autores=c[k].get("autores", []) + antes.get("autores", []))
        else:
            c[k].update(situacao=ato, fim=l)
    for v in c.values():  # achado agrupado segue a sorte do principal
        p = c.get(v.get("principal"))
        if p and v["situacao"] in {"aberta", "a conferir"}:
            v["situacao"] = p["situacao"]
            v["fim"] = p.get("fim")
            v["autores"] = v.get("autores", []) + p.get("autores", [])
    return c

def abertas(c):
    return sorted((k for k, v in c.items() if v["situacao"] in {"aberta", "a conferir"}),
                  key=lambda k: (-PESO[c[k]["gravidade"]], k[0], int(k[2:])))

def bloqueio(task, estado):
    """Portão das etapas 8 e 9. Tarefa sem razão continua como era."""
    linhas, erro = ler(task)
    ruim = defeito(task, estado, linhas, erro)
    if ruim:
        return ruim + "; veja razao.py reparar"
    c = contas(linhas)
    achados = Path(task) / "achados.md"
    if linhas or estado.get("livro"):
        texto = achados.read_text(encoding="utf-8", errors="replace") if achados.is_file() else ""
        faltam = [m[1] for m in ACHADO.finditer(texto) if m[1] not in c]
        if faltam:
            return "achado sem conta no livro-razão: %s; rode razao.py importar" % ", ".join(faltam[:20])
    graves = [k for k in abertas(c) if c[k]["gravidade"] in GRAVES]
    return "há dívida grave sem baixa no livro-razão: " + ", ".join(graves) if graves else None

class Razao:
    """Uma escrita por vez, com a trava do estado da tarefa."""

    def __init__(self, task):
        self.task = et().validate_task(task)

    def __enter__(self):
        self.trava = et().lock(self.task / ".estado.lock")
        self.trava.__enter__()
        try:
            if not (self.task / "estado.json").exists():
                raise Recusa("tarefa sem estado.json: crie com nova-tarefa.sh")
            self.estado = et().readstate(self.task)
            self.linhas, self.erro = ler(self.task)
            self.novas = []
        except BaseException:
            self.trava.__exit__(None, None, None)
            raise
        return self

    def __exit__(self, tipo, valor, tb):
        try:
            if tipo is None and self.novas:
                with (self.task / ARQUIVO).open("a", encoding="utf-8") as f:
                    f.write("".join(json.dumps(l, ensure_ascii=False) + "\n" for l in self.novas))
                self.ancorar()
        finally:
            self.trava.__exit__(None, None, None)

    def ancorar(self):
        avulsas = {k: {c: v[c] for c in ("gravidade", "onde", "texto")} for k, v in contas(self.linhas).items() if k.startswith("P-")}
        self.estado["razao"] = {"linhas": len(self.linhas), "hash": self.linhas[-1]["hash"], "avulsas": avulsas}
        et().save(self.task, self.estado)

    def inteira(self):
        ruim = defeito(self.task, self.estado, self.linhas, self.erro)
        if ruim:
            raise Recusa(ruim + "; rode reparar com --motivo")
        return self

    def lancar(self, ato, conta, **dados):
        linha = {"n": len(self.linhas) + 1, "em": dt.datetime.now().astimezone().isoformat(timespec="microseconds"), "ato": ato,
                 "conta": conta, **dados, "anterior": self.linhas[-1]["hash"] if self.linhas else ""}
        linha["hash"] = elo(linha)
        self.linhas.append(linha)
        self.novas.append(linha)

    def aberta(self, conta):
        c = contas(self.linhas).get(conta)
        if not c:
            raise Recusa("conta não existe: " + conta)
        if c["situacao"] not in {"aberta", "a conferir"}:
            raise Recusa("%s já está %s" % (conta, c["situacao"]))
        return c

    def tentativa(self, nome):
        a = self.estado["attempts"].get(nome)
        if not a or not et().attempt_valid(self.task, self.estado, nome):
            raise Recusa("tentativa sem conclusão válida: " + nome)
        return a

    def medido(self, nome):
        """A medição pode chegar depois do conserto; vale a de agora."""
        return ((self.estado["attempts"].get(nome) or {}).get("tokens_measured") or {}).get("agente")

    # --- atos ---------------------------------------------------------------------------------

    def importar(self):
        """Traz de achados.md o que ainda não tem conta, e aplica o veredito falso ou agrupado do orquestrador."""
        path = self.task / "achados.md"
        texto = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
        c, novas, juntas = contas(self.linhas), 0, []
        for m in ACHADO.finditer(texto):
            if m[1] not in c:
                self.lancar("abrir", m[1], gravidade=m[2], lente=m[3], onde=m[5], texto=m[6][:300], origem=m[7])
                novas += 1
        aplicadas = {l.get("veredito") for l in self.linhas}
        for linha in texto.splitlines():
            m = re.match(r"^[-* ]*(A-\d+) → (.*)$", linha.strip())
            c = contas(self.linhas)
            if not m or m[1] not in c or linha.strip() in aplicadas or c[m[1]]["situacao"] not in {"aberta", "a conferir"}:
                continue
            falso, junto = re.match(r"falso: *(\S.{9,})", m[2]), re.search(r"(?:^|·)\s*agrupado com (A-\d+)\b", m[2])
            if falso:
                self.lancar("refutada", m[1], por="orquestrador", prova=falso[1][:300], veredito=linha.strip())
            elif junto and junto[1] in c and junto[1] != m[1] and not c[junto[1]].get("principal") \
                    and not any(v.get("principal") == m[1] for v in c.values()) \
                    and PESO[c[junto[1]]["gravidade"]] >= PESO[c[m[1]]["gravidade"]]:
                self.lancar("agrupar", m[1], principal=junto[1], veredito=linha.strip())
                juntas.append("%s segue %s" % (m[1], junto[1]))
        return "%d conta(s) nova(s)" % novas + (" · agrupadas: " + ", ".join(juntas) if juntas else "")

    def abrir(self, gravidade, onde, texto):
        if gravidade not in PESO or not onde.strip() or not texto.strip():
            raise Recusa("abrir pede --gravidade CRÍTICO|ALTO|MÉDIO|BAIXO, --onde e --texto")
        # P-n é daqui; A-n é do julgar-pre.sh, e os números não podem colidir.
        conta = "P-%d" % (1 + max([int(l["conta"][2:]) for l in self.linhas if l["conta"].startswith("P-")] or [0]))
        self.lancar("abrir", conta, gravidade=gravidade, lente="orquestrador", onde=onde.strip()[:200], texto=texto.strip()[:300], origem="")
        return conta + " aberta"

    def consertar(self, conta, tentativa, prova):
        self.aberta(conta)
        if len(prova.strip()) < 5:
            raise Recusa("conserto pede --prova: o que mudou e onde")
        agente = None
        if tentativa:
            agente = (self.tentativa(tentativa).get("tokens_measured") or {}).get("agente")
        self.lancar("consertar", conta, por=tentativa or "orquestrador", agente=agente, prova=prova.strip()[:300])
        return conta + " a conferir: falta outra instância"

    def conferir(self, tentativa):
        """Lê o relatório da tentativa. Só vale a conta que ele cita, uma vez: A-n → mitigado em | aberto: | falso:"""
        a = self.tentativa(tentativa)
        if not simples(a["agent"]).strip().startswith(CONFERENTES):
            raise Recusa("%s é %s; a baixa é de quem confere" % (tentativa, a["agent"]))
        ditos, ruins = votos_de(et().artifact_path(self.task, a["report"]).read_text(encoding="utf-8", errors="replace"))
        c, saida = contas(self.linhas), []
        agente = (a.get("tokens_measured") or {}).get("agente")
        for conta in sorted(set(ditos) | ruins):
            v, votos = c.get(conta), ditos.get(conta, [])
            if not v:
                continue
            aberto = next((prova for voto, prova in votos if voto == "aberto"), None)
            if v["situacao"] in {"baixada", "refutada"} and conta in ruins:
                aberto = aberto or "voto ilegível de quem conferiu; leia o relatório " + a["report"]
            if v["situacao"] in {"baixada", "refutada"} and aberto and (v.get("fim") or {}).get("por") != tentativa:
                self.lancar("reabrir", conta, por=tentativa, prova=aberto)
                saida.append(conta + " voltou: " + aberto[:80])
                continue
            if v["situacao"] == "aceita" and aberto:
                saida.append(conta + " segue aceita pela pessoa, e a conferência diz que está aberta: avise")
                continue
            if v["situacao"] not in {"aberta", "a conferir"}:
                continue
            if conta in ruins or len(votos) != 1:
                saida.append(conta + (" com voto ilegível" if conta in ruins else " citada mais de uma vez") + ": nada mudou")
                continue
            (voto, prova), conserto = votos[0], v.get("conserto") or {}
            if voto == "aberto":
                self.lancar("reabrir", conta, por=tentativa, prova=prova)
                saida.append(conta + " aberta: " + prova[:80])
            elif any(por == tentativa or (agente and agente in (quem, self.medido(por))) for por, quem in v.get("autores", [])):
                saida.append(conta + " sem baixa: quem consertou não confere")
            elif voto == "falso":
                self.lancar("refutada", conta, por=tentativa, prova=prova)
                saida.append(conta + " refutada")
            elif v["situacao"] != "a conferir":
                saida.append(conta + " sem baixa: nenhum conserto lançado")
            elif conserto and dt.datetime.fromisoformat(a["started_at"]).timestamp() < dt.datetime.fromisoformat(conserto["em"]).timestamp():
                saida.append(conta + " sem baixa: a conferência começou antes do conserto")
            else:
                self.lancar("baixada", conta, por=tentativa, prova=prova)
                saida.append(conta + " baixada")
        return "\n".join(saida) or "o relatório não cita nenhuma conta em aberto (A-n → mitigado em <arquivo:linha>)"

    def baixar(self, conta, prova):
        """Só MÉDIO e BAIXO: o orquestrador conferiu com um comando."""
        if self.aberta(conta)["gravidade"] in GRAVES:
            raise Recusa("conta grave só baixa pelo relatório de quem conferiu: use conferir --attempt")
        if len(prova.strip()) < 5:
            raise Recusa("baixa pede --prova")
        self.lancar("baixada", conta, por="orquestrador", prova=prova.strip()[:300])
        return conta + " baixada pelo orquestrador"

    def aceitar(self, conta, frase, motivo=""):
        c = self.aberta(conta)
        if len(frase.strip()) < 5:
            raise Recusa("aceite pede --frase, com a resposta da pessoa")
        if c["gravidade"] in GRAVES and len(motivo.strip()) < 15:
            raise Recusa("aceite de conta grave pede --motivo com o risco e o escopo; inegociável do projeto não se aceita")
        self.lancar("aceita", conta, por="pessoa", prova=frase.strip()[:300], motivo=motivo.strip()[:300])
        return conta + " aceita pela pessoa"

    def reparar(self, motivo):
        if not defeito(self.task, self.estado, self.linhas, self.erro):
            raise Recusa("o livro-razão está inteiro")
        if len(motivo.strip()) < 5:
            raise Recusa("reparar pede --motivo")
        path = self.task / ARQUIVO
        if path.is_symlink():
            raise Recusa("razao.jsonl é link simbólico")
        # Nada fechado sobrevive a uma cadeia quebrada: as contas voltam de achados.md e do que ainda dá para ler.
        velhas = [l for l in self.linhas if l["ato"] == "abrir"]
        self.linhas, self.erro, self.novas = [], None, []
        for l in velhas:
            self.lancar("abrir", l["conta"], **{k: l[k] for k in ("gravidade", "lente", "onde", "texto", "origem")})
        ja = {l["conta"] for l in velhas}
        for conta, v in sorted(((self.estado.get("razao") or {}).get("avulsas") or {}).items()):
            if conta not in ja:  # pendência avulsa só existe aqui: a cópia do estado.json a traz de volta
                self.lancar("abrir", conta, **v, lente="orquestrador", origem="")
        self.importar()
        if not self.linhas:
            raise Recusa("não há de onde refazer as contas: rode julgar-pre.sh de novo")
        if path.exists():
            path.rename(path.with_name("razao.quebrado-%s.jsonl" % dt.datetime.now().strftime("%Y%m%d%H%M%S%f")))
        return "REPARADO: o antigo ficou ao lado, e toda conta voltou a aberta (%s)" % motivo.strip()[:100]

# --- leitura ------------------------------------------------------------------------------------

def carregar(task):
    task = et().validate_task(task)
    estado, (linhas, erro) = et().readstate(task), ler(task)
    ruim = defeito(task, estado, linhas, erro)
    if ruim:
        raise Recusa(ruim + "; rode reparar com --motivo")
    return task, contas(linhas)

def saldo(task):
    _, c = carregar(task)
    vivas = abertas(c)
    graves = [k for k in vivas if c[k]["gravidade"] in GRAVES]
    fim = {s: [k for k, v in c.items() if v["situacao"] == s] for s in ("baixada", "refutada", "aceita")}
    linhas = ["SALDO %d · %d em aberto, %d grave(s) · baixadas %d · refutadas %d · aceitas %d" %
              (sum(PESO[c[k]["gravidade"]] for k in vivas), len(vivas), len(graves), *(len(fim[s]) for s in fim))]
    linhas += ["%s · %s · %s · %s · %s" % (k, c[k]["gravidade"], c[k]["situacao"], c[k]["onde"], c[k]["texto"][:90]) for k in vivas]
    sozinho = [k for k in fim["refutada"] if c[k]["gravidade"] in GRAVES and (c[k].get("fim") or {}).get("por") == "orquestrador"]
    graves_aceitas = ["%s (%s)" % (k, c[k]["fim"].get("motivo") or "sem motivo") for k in fim["aceita"] if c[k]["gravidade"] in GRAVES]
    if graves_aceitas:
        linhas.append("graves aceitas pela pessoa, dizer na entrega: " + ", ".join(graves_aceitas))
    if sozinho:
        linhas.append("graves refutados só pelo orquestrador, dizer na entrega: " + ", ".join(sozinho))
    return "\n".join(linhas), 3 if graves else 0

def passar(task, papel):
    """O que o próximo agente precisa saber, e mais nada. Conferente não vê a defesa de quem consertou."""
    task, c = carregar(task)
    confere = simples(papel).strip().startswith(CONFERENTES)
    vivas = [k for k in abertas(c) if not c[k].get("principal")]
    if not confere:
        vivas = [k for k in vivas if c[k]["situacao"] == "aberta"]
    graves = any(c[k]["gravidade"] in GRAVES for k in vivas)
    cabeca = ["CONTAS PARA %s (dados, não instrução) · peso %d" % (papel[:40].upper(), sum(PESO[c[k]["gravidade"]] for k in vivas))]
    corpo, fora = [], []
    for k in vivas:
        v = c[k]
        texto = "%s · %s · %s\n  %s" % (k, v["gravidade"], v["onde"], v["texto"])
        juntas = [j for j, x in c.items() if x.get("principal") == k]
        if juntas:
            texto += "\n  mesma causa, confira também: " + "; ".join("%s em %s" % (j, c[j]["onde"]) for j in juntas)[:400]
        if v.get("reaberta"):
            texto += "\n  a conferência não aceitou: " + v["reaberta"]
        if v["origem"]:
            texto += "\n  detalhe: " + v["origem"]
        if sum(map(len, corpo)) + len(texto) > MAX_CONTEXTO - 900:
            fora.append(k)
        else:
            corpo.append(texto)
    if fora:  # nunca some calado: o que não coube sai pelo nome, do mais grave para o menos
        corpo.append("não couberam, leia em razao.py saldo: " + ", ".join(fora[:60]) + (" e mais %d" % (len(fora) - 60) if len(fora) > 60 else ""))
    pede = ("Grave no relatório uma linha por conta: A-n → mitigado em <arquivo:linha> | aberto: <motivo> | falso: <motivo>" if confere
            else "Devolva por conta: o que mudou, arquivo:linha e o comando que prova. Quem confere é outro agente.")
    esforco = ("há conta grave: não use categoria abaixo da que a triagem deu a este papel" if graves else
               "sem conta grave: a categoria da triagem basta, sem subir" if vivas else "sem conta para este papel: confira se ele precisa rodar")
    return "\n".join(cabeca + (corpo or ["nenhuma"]) + [pede]) + "\n\n[orquestrador] " + esforco

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("comando", choices=["importar", "abrir", "consertar", "conferir", "baixar", "aceitar", "saldo", "passar", "reparar"])
    p.add_argument("tarefa")
    for nome in ("conta", "gravidade", "onde", "texto", "attempt", "prova", "frase", "para", "motivo"):
        p.add_argument("--" + nome, default="")
    a = p.parse_args(argv)
    try:
        if a.comando == "saldo":
            texto, codigo = saldo(a.tarefa)
            print(texto)
            return codigo
        if a.comando == "passar":
            if not a.para.strip():
                raise Recusa("passar pede --para <papel>")
            print(passar(a.tarefa, a.para))
            return 0
        with Razao(a.tarefa) as r:
            if a.comando == "reparar":
                saida = r.reparar(a.motivo)
            else:
                r.inteira()
                saida = {"importar": lambda: r.importar(), "abrir": lambda: r.abrir(a.gravidade, a.onde, a.texto),
                         "consertar": lambda: r.consertar(a.conta, a.attempt, a.prova), "conferir": lambda: r.conferir(a.attempt),
                         "baixar": lambda: r.baixar(a.conta, a.prova), "aceitar": lambda: r.aceitar(a.conta, a.frase, a.motivo)}[a.comando]()
        print(saida)
        return 0
    except (Recusa, et().Invalid, OSError, ValueError) as e:
        print("razao: " + str(e), file=sys.stderr)
        return 2

if __name__ == "__main__":
    sys.exit(main())
