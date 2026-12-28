#!/usr/bin/env python3
# seiva · JulianoSSR · MIT
"""Barreira contra vazamento e trava de regra, chamadas como hook do Claude Code.

  saida      PreToolUse: recusa o que tira segredo, código ou dado privado da máquina.
  regra      PreToolUse: recusa mudança em arquivo de regra e guarda a proposta para a pessoa autorizar.
  depois     PostToolUse: avisa quando um comando mudou a parte protegida de um arquivo com parte livre.
  conferir   SessionStart: avisa quando uma regra mudou por fora da trava.
  autorizar  roda com sudo, no terminal da pessoa: mostra o antes e o depois, pede a frase e aplica.
  base       roda com sudo: registra o estado atual das regras como ponto de partida.
  relatorio  resume o que foi barrado e autorizado.

Instalada em pasta do root, fora do alcance do agente. Limite: o texto do comando é analisado, não o que
um programa faz por dentro. Um programa escrito para esconder o envio passa por aqui."""
import argparse
import collections
import datetime as dt
import difflib
import fnmatch
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import shlex
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from memoria import CREDENCIAL, cpf_valido

DADOS = Path("/var/lib/seiva")
TEMPORARIAS = ("/tmp/", "/var/tmp/")
MAX_VARRER = 32 * 1024 * 1024
CASCAS = {"sh", "bash", "zsh", "dash", "ksh"}
INTERPRETES = re.compile(r"^(python[\d.]*|node|perl|ruby|php|deno|bun)$")
INVOLUCROS = {"rtk", "env", "command", "builtin", "exec", "nohup", "time", "timeout", "nice", "ionice", "setsid",
              "stdbuf", "xargs", "npx", "bunx", "proxy", "then", "do", "else", "if", "while", "until", "!", "{", "("}
LOCAIS = re.compile(r"^(?:\w+://)?(?:[^/@]*@)?(?:localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\])(?::\d+)?(?:[/?]|$)")
EXEMPLO = re.compile(r"\.(example|exemplo|sample|template|modelo|dist)$")
SO_NOME = {"ls", "stat", "test", "[", "[[", "find", "echo", "chmod", "touch", "mkdir", "du"}
ATRIBUICAO = re.compile(r"(?i)(?:secret|token|password|senha|api[_-]?key)[\"']?\s*[=:]\s*[\"']?([A-Za-z0-9+/_=!@#%-]{12,})")
SECOES_DO_PERFIL = ("## L ", "## P ", "## V ", "## E ")
ESCREVE_NO_CODIGO = re.compile(r"write|open\([^)]*['\"][wax]|unlink|remove|rename|replace\(|copy|truncate")


class Barrado(Exception):
    pass


def casa():
    return Path.home()


def pasta_guarda():
    return casa() / ".claude" / "seiva-guarda"


def tem_segredo(texto):
    if CREDENCIAL.search(texto):
        return "credencial"
    for achado in ATRIBUICAO.finditer(texto):
        if re.search(r"\d", achado.group(1)) and re.search(r"[A-Za-z]", achado.group(1)):
            return "senha ou token"
    for achado in re.finditer(r"(?<![\d.])\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?![\d.])", texto):
        if cpf_valido(re.sub(r"\D", "", achado.group())):
            return "CPF"
    return None


# --- caminhos ---------------------------------------------------------------

def abrir_chaves(token):
    achado = re.match(r"^(.*?)\{([^{}]*,[^{}]*)\}(.*)$", token)
    if not achado:
        return [token]
    return [achado.group(1) + meio + achado.group(3) for meio in achado.group(2).split(",")]


def resolver(caminho, cwd):
    caminho = re.sub(r"^\$\{?HOME\}?", "~", caminho)
    if caminho.startswith("~"):
        caminho = str(casa()) + caminho[1:]
    return Path(os.path.normpath(os.path.join(cwd, caminho)))


def sensivel(token, cwd):
    """Nome do tipo sensível, ou None. Vale para o caminho escrito e para o destino do link."""
    if not token or not re.match(r"^[\w~./*?$@{}\[\]+:,-]+$", token):
        return None
    escrito = resolver(token, cwd)
    try:
        real = escrito.resolve()
    except (OSError, RuntimeError):
        real = escrito
    if str(real).startswith(TEMPORARIAS):
        return None  # massa de teste
    for caminho in (escrito, real):
        nome, inteiro = caminho.name, str(caminho)
        if (re.match(r"^\.env($|[.*?\[])", nome) or (re.search(r"[*?\[]", nome) and nome.startswith(".")
                and fnmatch.fnmatch(".env", nome))) and not EXEMPLO.search(nome):
            return "arquivo .env"
        em_casa = os.path.relpath(inteiro, casa())
        if em_casa in (".git-credentials", ".npmrc", ".netrc", ".pgpass", ".claude/.credentials.json") or \
                re.match(r"(\.ssh|\.aws|\.gnupg|\.config/gh)(/|$)", em_casa):
            if not re.match(r"\.ssh/(known_hosts|config$|[^/]*\.pub$)", em_casa):
                return "credencial da conta"
        if re.search(r".\.(pem|key|pfx|p12)$", nome) and ("*" in nome or token[0] in "/~$" or caminho.exists()):
            return "chave ou certificado"
    return None


def privado(token, cwd):
    achado = sensivel(token, cwd)
    if achado:
        return achado
    caminho = resolver(token, cwd)
    # Proposta de tela é feita para ser mostrada; o conteúdo dela ainda passa pela busca de segredo.
    if any(parte.startswith("mockup") for parte in caminho.parts) and \
            caminho.suffix in (".html", ".json", ".png", ".jpg", ".svg", ".css"):
        return None
    for c in (caminho, caminho.resolve()):
        if ".seiva" in c.parts or "/.claude/seiva" in str(c) or str(c).startswith(str(casa() / ".claude") + "/"):
            return "pasta privada"
    return None


# --- comandos ---------------------------------------------------------------

def separar(texto):
    """Comandos simples: lista de (palavras, destinos de redirecionamento). Erro de aspas vira ValueError."""
    texto = texto.replace("\\\n", " ")
    lex = shlex.shlex(texto.replace("\n", " ; "), posix=True, punctuation_chars=";|&()<>")
    lex.whitespace_split = True
    lex.commenters = ""
    comandos, atual, destinos, espera = [], [], [], None
    for t in lex:
        if t and set(t) <= set(";|&()<>"):
            if ">" in t:
                espera = "destino"
                continue
            if t == "<<<":
                continue  # o texto que segue alimenta o comando: conta como argumento
            if "<" in t:
                espera = "aqui" if "<<" in t else None
                continue
            comandos.append((atual, destinos))
            atual, destinos, espera = [], [], None
        elif espera == "destino":
            destinos.append(t)
            espera = None
        elif espera == "aqui":
            espera = None
        else:
            atual.append(t)
    comandos.append((atual, destinos))
    return [c for c in comandos if c[0] or c[1]]


def sem_heredoc(texto):
    """(comando sem os corpos, [(linha que abriu, corpo)])."""
    corpos, linhas, saida, i = [], texto.split("\n"), [], 0
    while i < len(linhas):
        linha = linhas[i]
        saida.append(linha)
        i += 1
        for marca in re.findall(r"<<-?\s*[\"']?([A-Za-z_]\w*)[\"']?", linha):
            corpo = []
            while i < len(linhas) and linhas[i].strip() != marca:
                corpo.append(linhas[i])
                i += 1
            i += 1
            corpos.append((linha, "\n".join(corpo)))
    return "\n".join(saida), corpos


def desembrulhar(palavras):
    while palavras:
        nome = os.path.basename(palavras[0])
        if re.match(r"^\w+=", palavras[0]):
            palavras = palavras[1:]
        elif nome == "command" and palavras[1:2] in (["-v"], ["-V"]):
            return ["echo"]
        elif nome in INVOLUCROS:
            if nome == "env" and palavras[1:2] in (["-S"], ["--split-string"]):
                return desembrulhar(" ".join(palavras[2:]).split())
            palavras = palavras[1:]
            while palavras and (palavras[0].startswith("-") or re.match(r"^[\d.]+[smhd]?$", palavras[0])):
                palavras = palavras[1:]
        else:
            return [nome] + palavras[1:]
    return []


def tem_regra_dentro(pasta):
    return pasta.is_dir() and any(regra_inteira(c) for c in list(pasta.glob("*"))[:500])


def expandir(texto, cwd):
    """Troca $VAR pelo valor quando ele foi escrito no próprio comando: S=/tmp/x; cat $S/.env."""
    valores = {"PWD": cwd, "HOME": str(casa())}
    for nome, valor in re.findall(r"(?:^|[\s;&(])(\w+)=[\"']?([\w./~:$-]+)[\"']?(?=$|[\s;&)])", texto):
        valores.setdefault(nome, re.sub(r"\$\{?(\w+)\}?", lambda m: valores.get(m.group(1), m.group()), valor))
    return re.sub(r"\$(?:\{(\w+)\}|(\w+))", lambda m: valores.get(m.group(1) or m.group(2), m.group()), texto)


def comandos(texto, cwd, nivel=0):
    """Gera (palavras, destinos, pasta, código embutido) de cada comando, entrando em sh -c, $(...) e heredoc."""
    if nivel > 6:
        raise Barrado("comando aninhado demais para conferir")
    limpo, corpos = sem_heredoc(texto)
    limpo = expandir(limpo, cwd)
    for abre, corpo in corpos:
        dono = desembrulhar((re.split(r"[|;&]", abre.split("<<")[0])[-1]).split())
        if dono and dono[0] in CASCAS:
            yield from comandos(corpo, cwd, nivel + 1)
        elif dono and INTERPRETES.match(dono[0]):
            yield [dono[0]], [], cwd, corpo
        elif not re.search(r"<<-?\s*[\"']", abre):
            for dentro in re.findall(r"\$\(([^()]*)\)", corpo):
                yield from comandos(dentro, cwd, nivel + 1)
    # Aspas simples protegem o $( ); aspas duplas não.
    vivo = re.sub(r"'[^']*'", "''", limpo)
    for dentro in re.findall(r"\$\(([^()]*(?:\([^()]*\)[^()]*)*)\)", vivo) + re.findall(r"`([^`]*)`", vivo):
        yield from comandos(dentro, cwd, nivel + 1)
    try:
        partes = separar(limpo)
    except ValueError:
        # Aspas que o shlex não entende: separa no bruto, para não deixar passar.
        partes = [(p.replace('"', " ").replace("'", " ").split(), []) for p in re.split(r"[;|&\n()]+", limpo)]
    for palavras, destinos in partes:
        p = desembrulhar(palavras)
        if not p:
            if destinos:
                yield [], destinos, cwd, ""
            continue
        if p[0] == "cd" and len(p) > 1:
            cwd = str(resolver(p[1], cwd))
        if p[0] == "eval":
            yield from comandos(" ".join(p[1:]), cwd, nivel + 1)
        codigo = ""
        for i, a in enumerate(p[1:-1], 1):
            if p[0] in CASCAS and re.match(r"^-[a-z]*c$", a):
                yield from comandos(p[i + 1], cwd, nivel + 1)
            elif INTERPRETES.match(p[0]) and a in ("-c", "-e", "-r", "--eval", "-p"):
                codigo = p[i + 1]
        yield p, destinos, cwd, codigo


def ocorrencias_de_git(p):
    """O git chamado por outro programa (find -exec, env -u X, xargs -I) aparece no meio das palavras."""
    if p[0] in ("echo", "printf", "grep", "rg"):
        return
    for i, a in enumerate(p):
        if os.path.basename(a) == "git" and (i == 0 or p[0] != "git"):
            yield p[i:]


def git_partes(p):
    """(subcomando, argumentos, pasta do -C)."""
    i, pasta = 1, None
    while i < len(p) and p[i].startswith("-"):
        if p[i] == "-C" and i + 1 < len(p):
            pasta = p[i + 1]
        i += 2 if p[i] in ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path") else 1
    return (p[i] if i < len(p) else ""), p[i + 1:], pasta


def temporaria(pasta):
    return str(Path(pasta).resolve()).startswith(TEMPORARIAS)


def so_remoto_local(pasta):
    """Ensaio em clone temporário: o push só vai para outra pasta desta máquina."""
    try:
        cfg = (Path(pasta) / ".git" / "config").read_text(errors="replace")
    except OSError:
        return False
    urls = re.findall(r"^\s*(?:push)?url\s*=\s*(.+)$", cfg, re.M | re.I)
    return temporaria(pasta) and bool(urls) and "insteadof" not in cfg.lower() and \
        all(re.match(r"^(file://)?[/.]", u.strip()) for u in urls)


def conferir_git(p, cwd):
    sub, args, pasta = git_partes(p)
    if "--help" in args or "-h" in args:
        return
    if sub == "submodule" and "foreach" in args:
        saida_comando(" ".join(args[args.index("foreach") + 1:]), cwd)
    onde = str(resolver(pasta, cwd)) if pasta else cwd
    if any(re.search(r"alias\.", a) for a in p) and re.search(r"push|commit|send-email|remote", " ".join(p)):
        raise Barrado("apelido do git que esconde commit ou push")
    if sub == "push" and so_remoto_local(onde) and not any(re.search(r"://|@|:.*/", a) for a in args):
        return
    if sub in ("push", "send-email", "send-pack") or (sub in ("subtree", "lfs", "svn") and
                                                      args[:1] and args[0] in ("push", "dcommit")):
        raise Barrado("push nesta máquina é da pessoa")
    # cherry-pick, revert e am também gravam commit, e podem trazer regra mudada.
    if sub in ("commit", "cherry-pick", "revert", "am") and not temporaria(onde) and not (
            sub != "commit" and set(args) & {"--abort", "--quit", "--no-commit", "-n", "--show-current-patch"}):
        raise Barrado("commit nesta máquina é da pessoa")
    if sub == "remote" and args[:1] and args[0] in ("add", "set-url", "rename") and not temporaria(onde):
        raise Barrado("mudança do destino do repositório")
    if sub == "config" and re.search(r"remote\.|url\.|core\.hookspath|credential", " ".join(args), re.I) and \
            not any(a in ("get", "list", "-l", "--get", "--list", "--get-all", "--get-regexp") for a in args):
        raise Barrado("mudança do destino ou da credencial do git")


ENVIOS = {("npm", "publish"), ("pnpm", "publish"), ("yarn", "publish"), ("bun", "publish"), ("cargo", "publish"),
          ("twine", "upload"), ("poetry", "publish"), ("uv", "publish"), ("gem", "push"), ("docker", "push"),
          ("podman", "push"), ("vercel", ""), ("surge", ""), ("ngrok", ""), ("netlify", "deploy"),
          ("wrangler", "deploy"), ("wrangler", "publish"), ("firebase", "deploy"), ("rclone", ""),
          ("aws", "s3"), ("gsutil", "cp"), ("croc", "send"), ("sftp", ""), ("ftp", ""), ("lftp", "")}


def conferir_envio(p, cwd):
    nome, args = p[0], p[1:]
    if nome == "gh" and args[:1] and args[0] in ("-R", "--repo"):
        args = args[2:]
    juntos = " ".join(args)
    if nome in ("sudo", "su", "doas", "pkexec"):
        raise Barrado("comando com poder de administrador é da pessoa")
    if re.match(r"^wsl(\.exe)?$", nome) and args[:1] not in (["-l"], ["--list"], ["--status"], ["--version"]) or (re.match(r"^(powershell|pwsh|cmd)(\.exe)?$", nome) and
                                            re.search(r"\bwsl(\.exe)?\b", juntos)):
        raise Barrado("wsl.exe abre outra conta sem senha")
    for programa, sub in ENVIOS:
        if nome == programa and (not sub or sub in args[:2]) and "--dry-run" not in args and "--version" not in args:
            raise Barrado("publicação ou envio com " + nome)
    if nome == "wrangler" and args[:2] == ["pages", "deploy"]:
        raise Barrado("publicação ou envio com wrangler")
    if nome == "gh" and (args[:1] == ["gist"] and args[1:2] not in (["list"], ["view"]) or
                         args[:2] in (["repo", "create"], ["repo", "edit"], ["repo", "fork"], ["release", "create"],
                                      ["release", "upload"], ["auth", "token"], ["repo", "sync"]) or
                         args[:1] == ["api"] and re.search(r"gists|/contents/|/git/", juntos) and
                         re.search(r"(^| )(-f|-F|-X|--method|--input|--field|--raw-field)", juntos)):
        raise Barrado("publicação pelo GitHub")
    if nome in ("scp", "rsync"):
        alvos = [a for a in args if not a.startswith("-")]
        if alvos and re.match(r"^([\w.-]+@)?[\w.-]+:|^rsync://", alvos[-1]):
            raise Barrado("cópia de arquivo para outra máquina")
    if nome in ("nc", "ncat", "socat", "telnet") and not re.search(r"localhost|127\.0\.0\.1", juntos):
        raise Barrado("conexão direta com outra máquina")
    if nome in ("curl", "wget", "http", "https", "xh"):
        destinos = [a for a in args if re.match(r"^\w+://", a) or LOCAIS.match(a)]
        externo = not destinos or not all(LOCAIS.match(d) for d in destinos)
        arquivo = re.search(r"(^| )(-T|--upload-file|--post-file|--body-file)", juntos) or any(
            re.match(r"^(-F|--form|-d|--data[a-z-]*|--json)?=?([\w.\[\]-]+=)?@", a) for a in args)
        if externo and arquivo:
            raise Barrado("envio de arquivo para fora")
        if externo and re.search(r"(^| )(-d|-F|--data[a-z-]*|--form|--json)[ =]?\S*?(\$\(|`)\s*(<|(cat|base64|head|tail|xxd|tar|gzip|zip)\b)", juntos):
            raise Barrado("envio de arquivo para fora")
        if externo:
            achado = tem_segredo(juntos)
            if achado:
                raise Barrado(achado + " em chamada para fora")


def conferir_leitura(p, cwd):
    nome, args = p[0], p[1:]
    if nome in SO_NOME and not (nome == "find" and re.search(r" -(exec|ok)", " ".join(args))) or (nome == "git" and git_partes(p)[0] in ("check-ignore", "ls-files", "status", "log")):
        return
    pular = nome in ("grep", "egrep", "rg", "jq", "sed", "awk") and not any(a in ("-e", "-f") for a in args)
    anterior = ""
    for a in args:
        if pular and not a.startswith("-"):
            pular = False
        elif not (anterior in ("--env-file", "--exclude", "--include", "--glob", "-g") or
                  a.startswith(("--exclude", "--include", "--glob", "--env-file=")) or
                  (nome in ("ssh", "scp", "ssh-add") and (anterior == "-i" or nome == "ssh-add"))):
            for pedaco in {a, a.split("=", 1)[-1], a.lstrip("@"), a.split("@")[-1], *abrir_chaves(a)}:
                achado = sensivel(pedaco, cwd)
                if achado:
                    raise Barrado("leitura de " + achado)
        anterior = a


def conferir_codigo(codigo):
    if re.search(r"git\W{1,8}(?:-C\W+\S+\W+)?push\b", codigo):
        raise Barrado("push nesta máquina é da pessoa")
    if re.search(r"[\"'/]\.env(\.(?!example|exemplo|sample|template|modelo)\w+)?[\"']", codigo) and \
            re.search(r"open|read|load", codigo):
        raise Barrado("leitura de arquivo .env")
    if re.search(r"\.ssh/id_|\.git-credentials|\.aws/credentials", codigo):
        raise Barrado("leitura de credencial da conta")
    if re.search(r"requests\.|urllib|http\.client|fetch\(|axios|socket", codigo) and tem_segredo(codigo):
        raise Barrado("segredo em chamada para fora")


SCRIPT_COM_PUSH = re.compile(r"^\s*(?:if |! |\w+ && )*(?:rtk )?git(?:\s+-[Cc]\s+\S+)*\s+push\b", re.M)
FALA_PUSH = re.compile(r"\bgit\b[^|;&\n]{0,80}?\bpush\b")


def saida_comando(texto, cwd):
    cru = sem_heredoc(texto)[0]
    if re.search(r"\|\s*(rtk\s+)?ssh\s|\bssh\s[^|;&\n]*<(?!<)", re.sub(r"'[^']*'|\"[^\"]*\"", "''", cru)):
        raise Barrado("cópia de arquivo para outra máquina")
    # Texto montado aqui e entregue a um shell: echo '...' | bash, source <(...), cat > x.sh && bash x.sh.
    if FALA_PUSH.search(cru) and re.search(r"\|\s*(\S*/)?(ba|z|da|k)?sh\s*(-s\b|$|[;&|\n])|(sh|source|\.)\s+<\(|sh\s+-\w*c\s+[\"']?\$\(", cru):
        raise Barrado("push nesta máquina é da pessoa")
    escritos = set()
    for abre, corpo in sem_heredoc(texto)[1]:
        if SCRIPT_COM_PUSH.search(corpo):
            escritos.update(os.path.basename(a) for a in re.findall(r">\s*[\"']?([^\s\"'<>]+)", abre))
    for p, destinos, pasta, codigo in comandos(texto, cwd):
        for d in destinos:
            if sensivel(d, pasta):
                raise Barrado("escrita em " + sensivel(d, pasta))
            if p and p[0] in ("echo", "printf") and FALA_PUSH.search(" ".join(p)):
                escritos.add(os.path.basename(d))
        if not p:
            continue
        for trecho in ocorrencias_de_git(p):
            conferir_git(trecho, pasta)
        if p[0].startswith("$") and next((a for a in p[1:] if not a.startswith("-")), "") in ("push", "commit"):
            raise Barrado("comando escondido em variável")
        if p[0] in ("awk", "gawk", "mawk", "perl", "env") and FALA_PUSH.search(" ".join(p)):
            raise Barrado("push nesta máquina é da pessoa")
        conferir_envio(p, pasta)
        conferir_leitura(p, pasta)
        if codigo:
            conferir_codigo(codigo)
        if p[0] in CASCAS | {"source", "."} or p[0].endswith(".sh"):
            if "-n" in p:
                continue  # só confere a sintaxe
            alvo = p[0] if p[0].endswith(".sh") else next((a for a in p[1:] if not a.startswith("-")), None)
            arquivo = resolver(alvo, pasta) if alvo and "-c" not in p else None
            # Ensaio do bloco de commit: com HOME falso, o `cd ~/projeto` do bloco cai no clone temporário.
            falso = re.search(r"\bHOME=[\"']?([^\s\"';]+)", expandir(cru, cwd))
            if falso and temporaria(resolver(falso.group(1), pasta)) and str(casa()) not in (
                    arquivo.read_text(errors="replace") if arquivo and arquivo.is_file() else str(casa())):
                continue
            if alvo and os.path.basename(alvo) in escritos:
                raise Barrado("script que faz push")
            if arquivo and arquivo.is_file() and arquivo.stat().st_size < 1 << 20:
                conteudo = arquivo.read_text(errors="replace")
                if SCRIPT_COM_PUSH.search(conteudo):
                    raise Barrado("script que faz push")
    # `< arquivo` alimenta o comando e não aparece como argumento.
    for alvo in re.findall(r"(?<![<\d&])<\s*([^\s<>&|;()'\"]+)", re.sub(r"'[^']*'", "''", sem_heredoc(texto)[0])):
        if sensivel(alvo, cwd):
            raise Barrado("leitura de " + sensivel(alvo, cwd))


# --- ferramentas que falam com serviço de fora --------------------------------

SEM_SAIDA = re.compile(r"^mcp__(ccd_|computer-use|codebase-memory|terminal|visualize|easel)|__read_\w+$")
COM_SAIDA = re.compile(r"^(mcp__|Web|Artifact|SendUserFile|SendToProject|RemoteTrigger|PushNotification)")


def textos(valor):
    if isinstance(valor, str):
        yield valor
    elif isinstance(valor, dict):
        for v in valor.values():
            yield from textos(v)
    elif isinstance(valor, list):
        for v in valor:
            yield from textos(v)


def saida_servico(nome, entrada, cwd):
    if SEM_SAIDA.search(nome) or not COM_SAIDA.match(nome):
        return
    if re.search(r"share_file$", nome):
        raise Barrado("compartilhamento de arquivo no Drive")
    if entrada.get("shared_live") == "public":
        raise Barrado("atualização de página que já é pública")
    for t in textos(entrada):
        achado = tem_segredo(t[:MAX_VARRER])
        if achado:
            raise Barrado(achado + " em envio para serviço")
    if entrada.get("action") in ("read", "list", "get"):
        return
    lista = entrada.get("files") or []
    if isinstance(lista, dict):  # {caminho servido: caminho local}
        lista = list(lista.values())
    if isinstance(entrada.get("root"), str):
        cwd = str(resolver(entrada["root"], cwd))
    arquivos = [f.get("path") for f in lista if isinstance(f, dict)] + [f for f in lista if isinstance(f, str)] + \
               [entrada.get(c) for c in ("file_path", "path", "filePath")] + \
               [p for p in entrada.get("paths", []) if isinstance(p, str)]
    para_pessoa = nome == "SendUserFile"
    for a in arquivos:
        if not isinstance(a, str) or not a:
            continue
        achado = sensivel(a, cwd) if para_pessoa else privado(a, cwd)
        if achado:
            raise Barrado("envio de " + achado)
        caminho = resolver(a, cwd)
        if caminho.is_file() and not para_pessoa:
            if caminho.stat().st_size > MAX_VARRER:
                raise Barrado("arquivo grande demais para conferir antes do envio")
            achado = tem_segredo(caminho.read_text(errors="replace"))
            if achado:
                raise Barrado(achado + " em arquivo a enviar")


def saida(dados):
    nome, entrada, cwd = dados.get("tool_name", ""), dados.get("tool_input") or {}, dados.get("cwd") or os.getcwd()
    if nome in ("Bash", "Monitor", "PowerShell"):
        saida_comando(entrada.get("command") or "", cwd)
    elif nome in ("Read", "Edit", "Write", "NotebookEdit", "Grep"):
        achado = sensivel(entrada.get("file_path") or entrada.get("notebook_path") or entrada.get("path") or "", cwd)
        if achado:
            raise Barrado("acesso a " + achado)
    else:
        saida_servico(nome, entrada, cwd)


# --- trava de regra -----------------------------------------------------------

def tipo_de_regra(caminho):
    """'inteiro', 'perfil', 'constituicao' ou None."""
    for c in {Path(caminho), Path(caminho).resolve()}:
        partes, nome = c.parts, c.name
        if str(c).startswith(TEMPORARIAS) or "node_modules" in partes:
            continue
        if nome in ("CLAUDE.md", "CLAUDE.local.md", "AGENTS.md", "SKILL.md"):
            return "inteiro"
        if ".claude" in partes:
            resto = partes[len(partes) - partes[::-1].index(".claude"):]
            if re.match(r"^settings.*\.json$", nome) and len(resto) == 1 or \
                    resto[:1] in (("rules",), ("hooks",), ("agents",), ("commands",)):
                return "inteiro"
            if c.parent == casa() / ".claude" and nome == "RTK.md":
                return "inteiro"
        if c.parent.name in ("papeis", "referencias") and (c.parent.parent / "SKILL.md").is_file():
            return "inteiro"
        if nome == "perfil.md" and c.parent.name in (".seiva", "seiva"):
            return "perfil"
        if nome == "CONSTITUICAO.md":
            return "constituicao"
        if ".seiva-memoria" in partes and c.parent.name == "notas":
            return "nota"
    return None


def protegido(tipo, texto):
    """A parte do arquivo que só muda com autorização."""
    if tipo == "perfil":
        fora, dentro = [], False
        for linha in texto.splitlines():
            if linha.startswith("## "):
                dentro = linha.startswith(SECOES_DO_PERFIL)
            if dentro:
                fora.append(linha)
        return "\n".join(fora)
    if tipo == "constituicao":
        achado = re.search(r"^# PARTE I\b.*?(?=^# PARTE II\b|\Z)", texto, re.M | re.S)
        return achado.group() if achado else texto
    if tipo == "nota":
        return texto if re.search(r"^tipo: regra$", texto, re.M) else ""
    return texto


def resumo(texto):
    return hashlib.sha256(texto.encode()).hexdigest()


def ler(caminho):
    try:
        with open(caminho, encoding="utf-8", newline="") as f:
            return f.read()
    except FileNotFoundError:
        return ""


def codigo_da(caminho, antes, depois):
    return hashlib.sha256("\0".join([str(caminho), resumo(antes), resumo(depois)]).encode()).hexdigest()[:10]


def propor(caminho, antes, depois, sessao):
    codigo = codigo_da(caminho, antes, depois)
    pasta = pasta_guarda() / "propostas"
    pasta.mkdir(parents=True, exist_ok=True, mode=0o700)
    destino = pasta / (codigo + ".json")
    with open(os.open(destino, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump({"arquivo": str(caminho), "antes": resumo(antes), "depois": depois, "sessao": sessao,
                   "em": agora()}, f, ensure_ascii=False)
    return codigo


def regra(dados):
    nome, entrada, cwd = dados.get("tool_name", ""), dados.get("tool_input") or {}, dados.get("cwd") or os.getcwd()
    if nome in ("Bash", "Monitor", "PowerShell"):
        return regra_comando(entrada.get("command") or "", cwd)
    caminho = entrada.get("file_path") or entrada.get("notebook_path")
    if not caminho:
        return
    caminho = resolver(caminho, cwd)
    tipo = tipo_de_regra(caminho)
    if not tipo:
        return
    caminho = caminho.resolve()
    antes = ler(caminho)
    if nome == "Write":
        depois = entrada.get("content") or ""
    elif nome == "Edit":
        velho, novo = entrada.get("old_string") or "", entrada.get("new_string") or ""
        if (velho and velho not in antes) or (not velho and antes):
            return  # a própria ferramenta recusa
        depois = antes.replace(velho, novo, -1 if entrada.get("replace_all") else 1) if velho else novo
    else:
        raise Barrado("mudança de regra por ferramenta que não mostra o antes e o depois")
    if protegido(tipo, antes) == protegido(tipo, depois):
        return
    codigo = propor(caminho, antes, depois, dados.get("session_id", ""))
    raise Barrado("mudança de regra sem autorização. A proposta ficou guardada com o código %s. Mostre à pessoa o "
                  "antes e o depois e peça que rode: sudo seiva-autorizar %s . Siga com o que não depende dela" %
                  (codigo, codigo))


def regra_inteira(caminho):
    """Pelo terminal não dá para saber que parte muda. Arquivo com parte livre passa e é conferido em `depois`."""
    return tipo_de_regra(caminho) == "inteiro"


def regra_comando(texto, cwd):
    aviso = "mudança de regra pelo terminal. Use a ferramenta de edição, que guarda a proposta para a pessoa autorizar"
    for p, destinos, pasta, codigo in comandos(texto, cwd):
        alvos = list(destinos)
        if p:
            nome, args = p[0], [a for a in p[1:] if not a.startswith("-")]
            if nome in ("tee", "rm", "unlink", "truncate", "shred", "patch", "mv"):
                alvos += args
            elif nome in ("cp", "ln", "install", "rsync"):
                alvos += args[-1:]
                if any(re.match(r"^(-t|--target-directory)", a) for a in p[1:]):
                    alvos += [os.path.join(args[0], os.path.basename(a)) for a in args[1:]]
                elif args and resolver(args[-1], pasta).is_dir():
                    alvos += [os.path.join(args[-1], os.path.basename(a)) for a in args[:-1]]
            elif nome in ("sed", "perl", "ruby") and any(re.match(r"^(-[a-zA-Z]*i|--in-place)", a) for a in p[1:]):
                alvos += args
            elif nome == "dd":
                alvos += [a[3:] for a in args if a.startswith("of=")]
            elif nome == "git" and git_partes(p)[0] in ("checkout", "restore", "rm", "mv"):
                alvos += [a for a in git_partes(p)[1] if not a.startswith("-")]
            elif nome == "git" and git_partes(p)[0] in ("apply", "am") and not any(
                    a in ("--check", "--stat", "--numstat", "--summary") for a in p):
                for a in args[1:]:
                    if resolver(a, pasta).is_file():
                        alvos += re.findall(r"^\+\+\+ (?:b/)?(\S+)", resolver(a, pasta).read_text(errors="replace"), re.M)
            elif nome == "find" and re.search(r" -delete| -exec\w* (rm|sed|tee|cp|mv|sh|bash)\b", " ".join(p)):
                alvos += [a.replace("*", "") for a in p[1:] if re.search(r"\.(md|json)$", a)]
            if re.search(r"memoria\.py\b.*\bsalvar\b.*\bregra\b", " ".join(p)):
                raise Barrado("nota do tipo regra sem autorização. Peça que a pessoa rode o comando no terminal dela")
        for a in alvos:
            caminho = resolver(a, pasta)
            casados = caminho.parent.glob(caminho.name) if re.search(r"[*?\[]", caminho.name) else [caminho]
            if any(regra_inteira(c) for c in casados) or p and p[0] in ("rm", "mv") and tem_regra_dentro(caminho):
                raise Barrado(aviso)
        if codigo and ESCREVE_NO_CODIGO.search(codigo):
            for a in re.findall(r"[\"']([^\"'\n]{3,300})[\"']", codigo):
                if re.search(r"\.(md|json|sh)$", a) and regra_inteira(resolver(a, pasta)):
                    raise Barrado(aviso)


# --- registro, conferência e autorização ----------------------------------------

def agora():
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def registrar(dados, qual, motivo):
    """Guarda o motivo, nunca o comando nem o conteúdo: eles podem ter o segredo que foi barrado."""
    try:
        pasta = pasta_guarda()
        pasta.mkdir(parents=True, exist_ok=True, mode=0o700)
        linha = {"em": agora(), "tipo": qual, "ferramenta": dados.get("tool_name", ""), "motivo": motivo,
                 "projeto": os.path.basename(dados.get("cwd") or ""), "sessao": dados.get("session_id", "")[:8],
                 "agente": dados.get("agent_type", "")}
        with open(os.open(pasta / "registro.jsonl", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), "a") as f:
            f.write(json.dumps(linha, ensure_ascii=False) + "\n")
    except OSError:
        pass  # sem registro, a barreira continua valendo


def hook(qual):
    dados = {}
    try:
        dados = json.load(sys.stdin)
        {"saida": saida, "regra": regra}[qual](dados)
        return 0
    except Barrado as e:
        motivo = str(e)
    except Exception as e:  # falha da barreira recusa a ação, não libera
        motivo = "a barreira falhou ao conferir (%s)" % type(e).__name__
    registrar(dados if isinstance(dados, dict) else {}, qual, motivo.split(". ")[0])
    print("Barrado pela Seiva: %s. Não tente outro caminho para a mesma ação; registre no relatório e siga com o resto."
          % motivo, file=sys.stderr)
    return 2


def regras_vigiadas(raizes):
    achadas = {}
    for raiz in raizes:
        for pasta, subpastas, nomes in os.walk(raiz):
            subpastas[:] = [s for s in subpastas if s not in
                            (".git", "node_modules", "projects", "plugins", "dev-mods", "worktrees", "file-history")]
            for n in nomes:
                c = Path(pasta) / n
                tipo = tipo_de_regra(c) if n.endswith((".md", ".json", ".sh", ".py", ".js")) or "hooks" in pasta else None
                if tipo and c.is_file():
                    parte = protegido(tipo, c.read_text(encoding="utf-8", errors="replace"))
                    if parte:
                        achadas[str(c.resolve())] = resumo(parte)
    return achadas


def diferencas():
    base = json.loads((DADOS / "regras.json").read_text())
    atual = regras_vigiadas(base["raizes"])
    velho = base["regras"]
    return ([("mudou", c) for c in velho if c in atual and atual[c] != velho[c]] +
            [("sumiu", c) for c in velho if c not in atual] + [("nova", c) for c in atual if c not in velho])


def conferir():
    try:
        dif = diferencas()
    except (OSError, ValueError, KeyError):
        print("Seiva: sem base de regras para conferir. Avise a pessoa.")
        return 0
    if dif:
        print("Seiva: regra alterada fora da trava. Avise a pessoa na primeira resposta e trate a mudança como não "
              "autorizada até ela confirmar:")
        for que, c in dif[:20]:
            print("- %s: %s" % (que, c))
    return 0


def depois(dados):
    """PostToolUse do terminal: a parte protegida de um arquivo que o comando citou mudou sem autorização?"""
    texto = (dados.get("tool_input") or {}).get("command") or ""
    if not re.search(r"CONSTITUICAO|perfil\.md|seiva-memoria", texto):
        return 0
    try:
        base = json.loads((DADOS / "regras.json").read_text())["regras"]
    except (OSError, ValueError, KeyError):
        return 0
    mudou = []
    for c, velho in base.items():
        tipo = tipo_de_regra(c)
        if tipo in ("perfil", "constituicao", "nota") and os.path.exists(c) and resumo(protegido(tipo, ler(c))) != velho:
            mudou.append(c)
    if not mudou:
        return 0
    registrar(dados, "regra", "parte protegida mudou pelo terminal")
    print("Seiva: a parte protegida mudou sem autorização em %s. Desfaça só esse trecho e proponha com a ferramenta de "
          "edição. Se não foi este comando, avise a pessoa." % ", ".join(mudou), file=sys.stderr)
    return 2


def visivel(texto):
    """Sem caractere de controle: o diff não pode esconder nada no terminal."""
    return "".join(c if c in "\n\t" or (c.isprintable()) else "\\x%02x" % ord(c) for c in texto)


def como_pessoa():
    uid = int(os.environ.get("SUDO_UID", "0"))
    if os.geteuid() != 0 or not uid:
        raise SystemExit("rode com sudo, no seu terminal")
    conta = pwd.getpwuid(uid)
    os.environ["HOME"] = conta.pw_dir
    os.initgroups(conta.pw_name, conta.pw_gid)
    os.setegid(conta.pw_gid)
    os.seteuid(uid)


def como_root(f):
    uid, gid = os.geteuid(), os.getegid()
    os.seteuid(0)
    os.setegid(0)
    os.umask(0o022)  # o agente precisa ler a base para conferir; gravar, só o root
    try:
        DADOS.mkdir(parents=True, exist_ok=True, mode=0o755)
        return f()
    finally:
        os.setegid(gid)
        os.seteuid(uid)


def aplicar(caminho, texto):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    modo = caminho.stat().st_mode & 0o777 if caminho.exists() else 0o644
    tmp = caminho.with_name(".%s.seiva-%d" % (caminho.name, os.getpid()))
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, modo), "w", encoding="utf-8", newline="") as f:
        f.write(texto)
    os.chmod(tmp, modo)
    os.replace(tmp, caminho)


def abrir_propostas(codigos):
    pasta = pasta_guarda() / "propostas"
    for path in sorted(pasta.glob("*.json")):
        if codigos and path.stem not in codigos:
            continue
        p = json.loads(path.read_text(encoding="utf-8"))
        caminho = Path(p["arquivo"])
        antes = ler(caminho)
        if resumo(antes) != p["antes"] or codigo_da(caminho, antes, p["depois"]) != path.stem:
            print("%s venceu: %s mudou depois da proposta. Peça ao agente que proponha de novo." % (path.stem, caminho))
            path.unlink()
            continue
        yield path, caminho, antes, p["depois"]


def autorizar(codigos, perguntar=None):
    perguntar = perguntar or input
    vivas = list(abrir_propostas(codigos))
    if not vivas:
        print("Nenhuma proposta de regra esperando.")
        return 0
    for path, caminho, antes, depois in vivas:
        print("\n=== %s  %s" % (path.stem, visivel(str(caminho))))
        print(visivel("\n".join(difflib.unified_diff(antes.splitlines(), depois.splitlines(), "antes", "depois",
                                                     lineterm=""))))
        frase = perguntar("Escreva a sua autorização (Enter deixa para depois, 'não' descarta): ").strip()
        if not frase:
            continue
        if frase.lower() in ("não", "nao", "n"):
            path.unlink()
            print("Descartada.")
            continue
        if ler(caminho) != antes:
            print("O arquivo mudou enquanto você lia. Nada foi aplicado.")
            continue
        aplicar(caminho, depois)
        linha = {"em": agora(), "codigo": path.stem, "arquivo": str(caminho), "frase": frase,
                 "antes": resumo(antes), "depois": resumo(depois)}
        tipo = tipo_de_regra(caminho)

        def anotar():
            with open(DADOS / "autorizacoes.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps(linha, ensure_ascii=False) + "\n")
            try:
                base = json.loads((DADOS / "regras.json").read_text())
            except OSError:
                return
            base["regras"][str(caminho)] = resumo(protegido(tipo, depois))
            (DADOS / "regras.json").write_text(json.dumps(base, indent=1))
        como_root(anotar)
        path.unlink()
        print("Aplicada e registrada.")
    return 0


def fazer_base(raizes):
    raizes = [str(Path(r).expanduser().resolve()) for r in raizes]
    regras = regras_vigiadas(raizes)
    como_root(lambda: (DADOS / "regras.json").write_text(
        json.dumps({"em": agora(), "raizes": raizes, "regras": regras}, indent=1)))
    print("%d arquivos de regra registrados." % len(regras))
    return 0


def jsonl(path):
    try:
        for linha in path.read_text(encoding="utf-8").splitlines():
            try:
                yield json.loads(linha)
            except ValueError:
                continue
    except OSError:
        return


def relatorio(dias):
    corte = dt.datetime.now().astimezone() - dt.timedelta(days=dias)
    recente = lambda l: dt.datetime.fromisoformat(l["em"]) >= corte
    barrados = [l for l in jsonl(pasta_guarda() / "registro.jsonl") if recente(l)]
    feitas = [l for l in jsonl(DADOS / "autorizacoes.jsonl") if recente(l)]
    esperando = list((pasta_guarda() / "propostas").glob("*.json"))
    print("# Barreiras nos últimos %d dias\n" % dias)
    print("Barrados: %d. Regras autorizadas: %d. Propostas esperando você: %d.\n" %
          (len(barrados), len(feitas), len(esperando)))
    if barrados:
        print("| Vezes | O que foi barrado | Projeto |\n|---|---|---|")
        for (motivo, projeto), n in collections.Counter((l["motivo"], l["projeto"]) for l in barrados).most_common(20):
            print("| %d | %s | %s |" % (n, motivo, projeto))
    for l in feitas:
        print("\n- %s: %s, com a frase \"%s\"" % (l["em"][:10], l["arquivo"], l["frase"]))
    if esperando:
        print("\nPara ver e decidir: sudo seiva-autorizar")
    try:
        dif = diferencas()
        print("\nRegras alteradas fora da trava: %s" % (", ".join(c for _, c in dif) or "nenhuma"))
    except (OSError, ValueError, KeyError):
        print("\nBase de regras ainda não registrada.")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="acao", required=True)
    for nome in ("saida", "regra", "depois", "conferir"):
        sub.add_parser(nome)
    sub.add_parser("autorizar").add_argument("codigos", nargs="*")
    sub.add_parser("base").add_argument("raizes", nargs="+")
    sub.add_parser("relatorio").add_argument("--dias", type=int, default=7)
    a = ap.parse_args(argv)
    if a.acao in ("saida", "regra"):
        return hook(a.acao)
    if a.acao == "depois":
        return depois(json.load(sys.stdin))
    if a.acao == "conferir":
        return conferir()
    if a.acao == "relatorio":
        return relatorio(a.dias)
    como_pessoa()
    return autorizar(a.codigos) if a.acao == "autorizar" else fazer_base(a.raizes)


if __name__ == "__main__":
    sys.exit(main())
