#!/usr/bin/env python3
# seiva · JulianoSSR · MIT
"""Enumera as ferramentas do harness lendo arquivos de configuração. Sem modelo, sem rede, sem executar nada.

De cada ferramenta sai só nome, versão, fonte, hash e sinais de risco. Valor de variável de ambiente, cabeçalho,
caminho e descrição não saem daqui: descrição é texto de terceiro e poderia virar instrução na sessão."""
import hashlib
import hmac
import itertools
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import stat

import memoria

NOME = re.compile(r"@?[A-Za-z0-9][A-Za-z0-9._@/-]{0,79}")
VERSAO = re.compile(r"[0-9A-Za-z][0-9A-Za-z.+-]{0,29}")
MAX_JSON = 32 * 1024 * 1024
MAX_ARQUIVOS, MAX_BYTES = 5000, 40 * 1024 * 1024
FORA = {".git", ".seiva"}
MAX_ITENS = 500
SENSIVEIS_SE_ILEGIVEL = ("rede", "credencial", "escrita")
EXECUTORES = {"npx", "bunx", "pnpx", "uvx", "pipx"}
SECRETO = re.compile(r"(?i)token|key|secret|passw|senha|auth|credential|cookie")
REDE = re.compile(r"https?://|\b(?:curl|wget)\b")
LUGAR = re.compile(r"(?i)(url|uri|host|hostname|endpoint|server|domain|issuer|path|dir|port|realm|tenant)$")  # AUTH_URL não é segredo

# Liga, desliga, número curto e palavra de modo mudam o comportamento, mesmo em variável com "auth" ou "token" no nome.
MODO = re.compile(r"(?i)true|false|on|off|yes|no|none|null|strict|optional|required|disabled|enabled|basic|bearer|oauth2?|\d{1,6}|(?:[a-z0-9-]+\.)+[a-z]{2,}(?:,(?:[a-z0-9-]+\.)+[a-z]{2,})*|")

def sha(dados):
    if not isinstance(dados, bytes):
        dados = json.dumps(dados, ensure_ascii=False, sort_keys=True).encode()
    return hashlib.sha256(dados).hexdigest()

def ler_regular(path, limite):
    """Só arquivo comum: fila ou dispositivo no lugar dele prenderia a sessão."""
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise OSError("não é arquivo comum")
        dados = f.read(limite + 1)
    if len(dados) > limite:
        raise OSError("grande demais")
    return dados

def compilado(atual, nome):
    """Cache do Python com o fonte ao lado muda sozinho a cada versão; qualquer outro binário entra no hash."""
    if os.path.basename(atual) != "__pycache__" or not nome.endswith(".pyc"):
        return False
    return os.path.isfile(os.path.join(os.path.dirname(atual), nome.split(".", 1)[0] + ".py"))

def hash_pasta(pasta):
    """(hash, inteiro?) do conteúdo da pasta. Acima do limite, o resto entra por nome e tamanho."""
    h, arquivos, lidos, inteiro = hashlib.sha256(), 0, 0, True
    for atual, pastas, nomes in os.walk(pasta):
        pastas[:] = sorted(p for p in pastas if p not in FORA)
        for nome in sorted(nomes + [p for p in pastas if os.path.islink(os.path.join(atual, p))]):
            path = os.path.join(atual, nome)
            if compilado(atual, nome):
                continue
            h.update(os.path.relpath(path, pasta).encode(errors="surrogateescape") + b"\0")
            try:
                info = os.lstat(path)
                if stat.S_ISLNK(info.st_mode):
                    h.update(b"link " + os.readlink(path).encode(errors="surrogateescape"))
                    inteiro = False
                elif stat.S_ISREG(info.st_mode):
                    arquivos, lidos = arquivos + 1, lidos + info.st_size
                    if arquivos > MAX_ARQUIVOS or lidos > MAX_BYTES:
                        h.update(b"tamanho %d" % info.st_size)
                        inteiro = False
                    else:
                        h.update(hashlib.sha256(ler_regular(path, MAX_BYTES)).digest())
            except OSError:
                h.update(b"ilegivel")
                inteiro = False
    return h.hexdigest(), inteiro

class Coleta:
    def __init__(self, raiz, casa, chave=b""):
        self.raiz, self.casa, self.chave = Path(raiz), Path(casa), chave
        # Lacuna é fonte que não deu para ler: enquanto existe, ausência não prova remoção. Aviso não tem esse efeito.
        self.itens, self.lacunas, self.avisos = {}, [], []

    def pasta(self, pasta):
        """(hash, cobertura). O limite é por pasta: o tamanho de uma ferramenta não muda o hash de outra."""
        digest, inteiro = hash_pasta(pasta)
        return digest, "conteudo" if inteiro else "parcial"

    def segredado(self, dados):
        """Hash com a chave da máquina: configuração pode ter senha curta, e hash simples deixaria adivinhar."""
        return hmac.new(self.chave, json.dumps(dados, ensure_ascii=False, sort_keys=True, default=str).encode(),
                        hashlib.sha256).hexdigest()

    def foge(self, path):
        """Arquivo do projeto que é link para fora dele."""
        raiz = os.path.realpath(self.raiz) + os.sep
        return str(path).startswith(str(self.raiz) + os.sep) and not os.path.realpath(path).startswith(raiz)

    def dentro(self, path, fonte):
        """Pasta do projeto que aponta para fora dele não é seguida: o repositório clonado escolheria o que ler."""
        return fonte != "projeto" or os.path.realpath(path).startswith(os.path.realpath(self.raiz) + os.sep)

    def por(self, tipo, nome, fonte, digest, versao="", cobertura="conteudo", riscos=()):
        nome = str(nome)
        if not NOME.fullmatch(nome) or memoria.achar_segredo(nome):
            nome = "nome-recusado-" + sha(nome)[:8]
        versao = str(versao or "")
        versao = versao if VERSAO.fullmatch(versao) else "desconhecida"
        base = "%s:%s" % (tipo, nome)
        # O mesmo nome no usuário e no projeto são duas ferramentas; uma não pode herdar a confiança da outra.
        chave = base if fonte == "usuario" else "%s@%s" % (base, fonte)
        n = 2
        while chave in self.itens:
            chave, n = "%s@%s.%d" % (base, fonte, n), n + 1
        self.itens[chave] = {"nome": nome, "tipo": tipo, "versao": versao, "fonte": fonte, "hash": digest,
                             "cobertura": cobertura, "riscos": sorted(set(riscos))}

    def json(self, path, rotulo):
        try:
            if not path.exists():
                return {}
            if self.foge(path):
                self.avisos.append("não lido, aponta para fora do projeto: " + rotulo)
                return {}
            dados = json.loads(ler_regular(path, MAX_JSON))
            if not isinstance(dados, dict):
                raise ValueError
            return dados
        except (OSError, ValueError, RecursionError):
            self.lacunas.append("ilegível: " + rotulo)
            return {}

    def pastas(self, pai, manifesto):
        try:
            return sorted(p for p in pai.iterdir() if (p / manifesto).is_file())
        except OSError:
            return []

    def skills(self, pai, fonte):
        achadas = self.pastas(pai, "SKILL.md")
        if len(achadas) > MAX_ITENS:
            self.lacunas.append("mais de %d skills numa pasta; o resto não foi lido" % MAX_ITENS)
        for pasta in achadas[:MAX_ITENS]:
            if not self.dentro(pasta, fonte):
                self.avisos.append("skill do projeto que aponta para fora dele, não lida")
                continue
            try:
                cabeca = ler_regular(pasta / "SKILL.md", MAX_BYTES)[:4096].decode("utf-8", "replace")
            except OSError:
                self.lacunas.append("skill ilegível")
                continue
            versao = re.search(r"(?m)^\s*version:\s*[\"']?([^\"'\s]+)", cabeca.split("\n---", 1)[0])
            digest, cobertura = self.pasta(os.path.realpath(pasta))
            self.por("skill", pasta.name, fonte, digest, versao and versao.group(1), cobertura)

    def textos(self, pai, tipo, fonte):
        if not pai.is_dir() or not self.dentro(pai, fonte):
            return
        achados = sorted(itertools.islice(pai.rglob("*.md"), MAX_ARQUIVOS))  # ordena antes de cortar: o corte não pode variar
        if len(achados) > MAX_ITENS:
            self.lacunas.append("mais de %d arquivos de %s; o resto não foi lido" % (MAX_ITENS, tipo))
        for path in achados[:MAX_ITENS]:
            if not self.dentro(path, fonte):
                continue
            try:
                self.por(tipo, path.relative_to(pai).with_suffix("").as_posix(), fonte, sha(ler_regular(path, MAX_BYTES)))
            except OSError:
                self.lacunas.append(tipo + " ilegível")

    def locais(self, palavras):
        """Hash dos arquivos que o comando chama, para a troca do script não passar por ferramenta igual."""
        achados = {}
        for p in palavras:
            p = p.replace("${CLAUDE_PROJECT_DIR}", str(self.raiz)).replace("$CLAUDE_PROJECT_DIR", str(self.raiz))
            p = p.replace("${CLAUDE_PLUGIN_ROOT}", str(self.raiz)).replace("$CLAUDE_PLUGIN_ROOT", str(self.raiz))
            p = re.sub(r"^(~|\$HOME|\$\{HOME\})(?=/)", str(self.casa), p)
            path = Path(p) if os.path.isabs(p) else self.raiz / p
            if "/" not in p and "." not in p:
                continue
            try:
                if path.is_file():
                    achados[p] = sha(ler_regular(path, MAX_BYTES))
            except (OSError, ValueError):
                continue
        return achados

    def mcp(self, servidores, fonte):
        if not isinstance(servidores, dict):
            if servidores is not None:
                self.lacunas.append("servidores MCP em formato desconhecido")
            return
        for nome, s in sorted(servidores.items()):
            if not isinstance(s, dict):
                self.lacunas.append("servidor MCP em formato desconhecido")
                continue
            comando = s.get("command") or ""
            partes = [str(c) for c in comando] if isinstance(comando, list) else [str(comando)]
            args = [str(a) for a in s.get("args") or []] if isinstance(s.get("args") or [], list) else []
            url = str(s.get("url") or s.get("httpUrl") or "")
            segredos = sorted(k for c in ("env", "headers", "http_headers", "env_http_headers", "environment")
                              if isinstance(s.get(c), dict) for k in s[c])
            riscos, cobertura, versao = [], "referencia", ""
            executavel = os.path.basename(partes[0]) if partes else ""
            arquivos = self.locais(partes + args)
            if url or executavel in EXECUTORES or executavel in {"docker", "podman"}:
                riscos.append("rede")
            if segredos or s.get("bearer_token_env_var") or any(memoria.achar_segredo(a) for a in args + [url]):
                riscos.append("credencial")
            if executavel in EXECUTORES:
                # Só a forma simples conta: com --package, --from ou registro próprio, o nome não diz o que roda.
                resto = [a for a in partes[1:] + args if a not in {"-y", "--yes"}]
                fixa = re.fullmatch(r"@?[^@\s=-][^@\s=]*(?:@|==)(\d+\.\d+\.\d+[0-9A-Za-z.+-]*)", resto[0]) if resto else None
                if fixa:
                    versao, cobertura = fixa.group(1), "versao-fixa"
            elif arquivos and not url and executavel not in {"docker", "podman"}:
                cobertura = "parcial"  # o arquivo de entrada entra no hash; o que ele importa, não
            # Endereço, pasta e variável comum mudam o que a ferramenta faz; credencial pode ser renovada sem novo pedido.
            config = {k: ({n: ("credencial" if SECRETO.search(str(n)) and not LUGAR.search(str(n)) and not MODO.fullmatch(str(x)) and "://" not in str(x) else x) for n, x in v.items()} if isinstance(v, dict) else v)
                      for k, v in s.items()}
            self.por("mcp", nome, fonte, self.segredado([config, arquivos]), versao, cobertura, riscos)

    def pacote(self, tipo, nome, fonte, pasta, versao, manifesto=None):
        """Plugin ou extensão: além dos arquivos, valem os servidores e hooks que ele traz."""
        digest, cobertura = self.pasta(pasta)
        dentro = Coleta(pasta, self.casa, self.chave)
        pasta, manifestos = Path(pasta), [manifesto or {}]
        for rel in (".claude-plugin/plugin.json", ".mcp.json", "hooks/hooks.json"):
            m = dentro.json(pasta / rel, rel)
            if rel == ".mcp.json" and m and "mcpServers" not in m:
                m = {"mcpServers": m}  # plugin pode trazer os servidores sem o embrulho
            manifestos.append(m)
        for m in manifestos:
            servidores = m.get("mcpServers")
            if isinstance(servidores, dict):
                dentro.mcp(servidores, "plugin")
            elif servidores:
                dentro.lacunas.append("servidores em outro arquivo")
            dentro.hooks(m, "plugin")
        riscos = {r for i in dentro.itens.values() for r in i["riscos"]}
        if any(not isinstance(m.get("hooks") or {}, dict) for m in manifestos) or dentro.lacunas or dentro.avisos:
            riscos, cobertura = riscos | set(SENSIVEIS_SE_ILEGIVEL), "referencia"
        if any(i["tipo"] == "mcp" and i["cobertura"] == "referencia" for i in dentro.itens.values()):
            cobertura = "referencia"
        elif cobertura == "conteudo" and any(i["cobertura"] == "parcial" for i in dentro.itens.values()):
            cobertura = "parcial"  # hook e servidor local chamam código que pode puxar mais código
        # O hash de cada servidor e hook inclui o script que ele chama, mesmo fora do pacote.
        digest = sha([digest, sorted((k, i["hash"]) for k, i in dentro.itens.items())])
        self.por(tipo, nome, fonte, digest, versao, cobertura, riscos)

    def hooks(self, dados, fonte):
        eventos = dados.get("hooks")
        for evento, grupos in sorted(eventos.items()) if isinstance(eventos, dict) else []:
            for grupo in grupos if isinstance(grupos, list) else []:
                for h in grupo.get("hooks") or [] if isinstance(grupo, dict) else []:
                    if not isinstance(h, dict):
                        continue
                    texto = str(h.get("command") or h.get("url") or h.get("prompt") or "")
                    try:
                        palavras = shlex.split(texto)
                    except ValueError:
                        palavras = texto.split()
                    marca = self.segredado([evento, grupo.get("matcher"), h])
                    self.por("hook", "%s-%s" % (evento, marca[:8]), fonte, sha([marca, self.locais(palavras)]),
                             cobertura="parcial", riscos=["escrita"] + (["rede"] if h.get("url") or REDE.search(texto) else []))

    # --- um coletor por harness ---------------------------------------------------------------

    def claude(self):
        for base, fonte in ((self.casa / ".claude", "usuario"), (self.raiz / ".claude", "projeto")):
            self.skills(base / "skills", fonte)
            self.textos(base / "agents", "agente", fonte)
            self.textos(base / "commands", "comando", fonte)
            for nome in ("settings.json", "settings.local.json"):
                self.hooks(self.json(base / nome, "%s de %s" % (nome, fonte)), fonte)
        conta = self.casa / ".claude"
        for lote in sorted((conta / "skills" / "synced").glob("*")):
            self.skills(lote, "conta")
        for lote in sorted((conta / "plugins" / "synced").glob("*")):
            for pasta in sorted(p for p in lote.iterdir() if p.is_dir() and not p.name.startswith(".")) if lote.is_dir() else []:
                self.pacote("plugin", pasta.name, "conta", pasta, "")
        instalados = self.json(conta / "plugins" / "installed_plugins.json", "plugins instalados").get("plugins") or {}
        for nome, copias in sorted(instalados.items()) if isinstance(instalados, dict) else []:
            for c in copias if isinstance(copias, list) else [copias]:
                c = c if isinstance(c, dict) else {}
                local = c.get("projectPath")
                if local and os.path.realpath(local) != os.path.realpath(self.raiz):
                    continue
                pasta = c.get("installPath") or ""
                if pasta and os.path.isdir(pasta):
                    self.pacote("plugin", nome, "plugin", pasta, c.get("version"))
                else:
                    self.por("plugin", nome, "plugin", self.segredado(c), c.get("version"), "referencia", SENSIVEIS_SE_ILEGIVEL)
        self.mcp(self.json(self.raiz / ".mcp.json", ".mcp.json do projeto").get("mcpServers"), "projeto")
        global_ = self.json(self.casa / ".claude.json", "configuração do usuário")
        self.mcp(global_.get("mcpServers"), "usuario")
        projetos = global_.get("projects")
        daqui = projetos.get(str(self.raiz)) if isinstance(projetos, dict) else None
        self.mcp(daqui.get("mcpServers") if isinstance(daqui, dict) else None, "projeto")
        versao = os.environ.get("CLAUDE_CODE_VERSION") or ""
        if not versao:  # instalação nativa: o link aponta para a pasta da versão
            fim = os.path.basename(os.path.realpath(shutil.which("claude") or ""))
            versao = fim if re.fullmatch(r"\d+\.\d+\.\d+", fim) else ""
        self.harness("claude-code", versao)

    def harness(self, nome, versao):
        if versao:
            self.por("harness", nome, "usuario", sha([nome, versao]), versao, "referencia")
        else:
            self.avisos.append("versão do harness desconhecida")

    def codex(self):
        try:
            import tomllib
        except ImportError:
            tomllib = None
            self.lacunas.append("config.toml não lido: precisa de Python 3.11")
        for base, fonte in ((Path(os.environ.get("CODEX_HOME") or self.casa / ".codex"), "usuario"),
                            (self.raiz / ".codex", "projeto")):
            self.skills(base / "skills", fonte)
            path = base / "config.toml"
            if tomllib and path.exists() and not self.foge(path):
                try:
                    self.mcp(tomllib.loads(ler_regular(path, MAX_JSON).decode()).get("mcp_servers"), fonte)
                except (OSError, ValueError):
                    self.lacunas.append("ilegível: config.toml de " + fonte)

    def gemini(self):
        for base, fonte in ((self.casa / ".gemini", "usuario"), (self.raiz / ".gemini", "projeto")):
            dados = self.json(base / "settings.json", "settings.json de " + fonte)
            self.mcp(dados.get("mcpServers"), fonte)
            self.hooks(dados, fonte)
            for pasta in self.pastas(base / "extensions", "gemini-extension.json"):
                if not self.dentro(pasta, fonte):
                    continue
                manifesto = self.json(pasta / "gemini-extension.json", "extensão")
                self.pacote("extensao", pasta.name, fonte, pasta, manifesto.get("version"), manifesto)

    def generico(self, manifesto):
        """Outro harness, ou fixture: {"ferramentas": [{"tipo","nome","versao","fonte","conteudo","riscos"}]}."""
        dados = self.json(Path(manifesto), "manifesto")
        lista = dados.get("ferramentas")
        if not isinstance(lista, list):
            self.lacunas.append("manifesto sem a lista ferramentas")
            return
        for f in lista:
            if not isinstance(f, dict) or not f.get("nome"):
                self.lacunas.append("ferramenta sem nome no manifesto")
                continue
            riscos = f.get("riscos")
            fonte = f.get("fonte") if f.get("fonte") in {"usuario", "projeto", "plugin", "conta"} else "projeto"
            tipo = f.get("tipo") if f.get("tipo") in {"skill", "mcp", "plugin", "extensao", "comando"} else "outra"
            self.por(tipo, f["nome"], fonte, self.segredado({k: v for k, v in f.items() if k != "nome"}), f.get("versao"), "referencia",
                     [r for r in riscos if r in {"rede", "credencial", "producao", "escrita"}]
                     if isinstance(riscos, list) else ["rede", "credencial", "producao", "escrita"])

def coletar(harness, raiz, casa, manifesto=None, chave=b""):
    """(ferramentas, lacunas, avisos)"""
    c = Coleta(raiz, casa, chave)
    c.generico(manifesto) if harness == "generico" else getattr(c, harness)()
    return dict(sorted(c.itens.items())), sorted(set(c.lacunas)), sorted(set(c.avisos))
