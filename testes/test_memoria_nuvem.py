#!/usr/bin/env python3
"""Memória em arquivos e viagem da tarefa entre máquinas. Repositórios temporários; sem rede e sem modelo."""
import contextlib
import datetime as dt
import io
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import estado_tarefa as e
import memoria as m
import nuvem as n

FALSA = "ghp_" + "a1B2" * 8  # montada aqui para não parecer credencial no repositório

class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name).resolve()
        self.repo = self.novo_repo("um")
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(self.repo)

    def git(self, *args, cwd=None):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd or self.repo,
                              check=True, capture_output=True, text=True).stdout

    def novo_repo(self, nome):
        repo = self.temp / nome
        repo.mkdir()
        self.git("init", "-q", cwd=repo)
        (repo / ".gitignore").write_text(".seiva/\n")
        (repo / "a.txt").write_text("um\n")
        self.git("add", ".", cwd=repo)
        self.git("commit", "-qm", "x", cwd=repo)
        return repo

    def quieto(self, f, *a, **k):
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida), contextlib.redirect_stderr(saida):
            self.valor = f(*a, **k)
        return saida.getvalue()

    def nota(self, tipo="decisao", titulo="título", texto="texto", **k):
        self.quieto(m.salvar, self.repo, tipo, titulo, texto, **k)
        return self.valor

class Memoria(Base):
    def setUp(self):
        super().setUp()
        self.quieto(m.iniciar, self.repo, "privado")

    def test_exige_inicio_declarado(self):
        outro = self.novo_repo("dois")
        with self.assertRaisesRegex(m.Invalid, "não iniciada"):
            m.salvar(outro, "decisao", "t", "x")

    def test_busca_sem_acento_ordena_pelo_titulo_e_ler_traz_o_texto(self):
        self.nota(titulo="outra", texto="fala de migração")
        alvo = self.nota(titulo="Migração do ponto", texto="roda duas vezes sem mudar nada", arquivos=["backend/x.sql"])
        self.quieto(m.buscar, self.repo, ["MIGRACAO"])
        self.assertEqual((alvo, 2), (self.valor[0], len(self.valor)))
        self.quieto(m.buscar, self.repo, [], None, "x.sql")
        self.assertEqual([alvo], self.valor)
        self.assertIn("roda duas vezes", self.quieto(m.ler, self.repo, [alvo]))
        self.assertIn("> " + alvo, self.quieto(m.linha, self.repo, alvo))

    def test_repetida_nao_duplica_e_substituida_some(self):
        a = self.nota()
        self.assertEqual(a, self.nota())
        b = self.nota(texto="mudou", substitui=a)
        self.assertEqual([b], [x["id"] for x in m.notas(self.repo)])
        with self.assertRaisesRegex(m.Invalid, "já foi substituída"):
            m.salvar(self.repo, "decisao", "t", "z", substitui=a)

    def test_credencial_nunca_entra_e_suspeita_pede_revisao(self):
        with self.assertRaises(m.Invalid) as erro:
            m.salvar(self.repo, "descoberta", "t", "chave " + FALSA, revisado="quero")
        self.assertNotIn(FALSA, str(erro.exception))
        with self.assertRaisesRegex(m.Invalid, "--revisado"):
            m.salvar(self.repo, "descoberta", "t", "senha: abcdefgh123")
        self.nota(texto="password: req.body.password", revisado="é código, não valor")
        with self.assertRaisesRegex(m.Invalid, "dado pessoal"):
            m.salvar(self.repo, "descoberta", "t", "CPF 123.456.789-09")

    def test_exemplo_de_url_local_passa_e_senha_em_url_barra(self):
        url = "postgres:" + "//%s:%s@%s/base"  # partida para não parecer credencial no repositório
        for host in ("127.0.0.1:1", "localhost:5432"):
            self.assertIsNone(m.achar_segredo(url % ("x", "x", host)))
        for caso in (("x", "y", "127.0.0.1:1"), ("app", "app", "127.0.0.1:1"), ("x", "xx", "localhost"),
                     ("x", "x", "db.exemplo.com"), ("x", "x", "127.0.0.1.exemplo.com"), ("x", "x", "localhost.exemplo.com")):
            self.assertEqual("credencial", m.achar_segredo(url % caso)[0], caso)
        junto = url % ("x", "x", "127.0.0.1:1") + " " + url % ("app", "S3nha", "127.0.0.1:1")
        self.assertEqual("credencial", m.achar_segredo(junto)[0])

    def test_projeto_publico_nao_aceita_revisao(self):
        (self.repo / m.PASTA / "config.json").write_text('{"schema": 1, "visibilidade": "publico"}')
        with self.assertRaises(m.Invalid):
            m.salvar(self.repo, "descoberta", "t", "senha: abcdefgh123", revisado="falso alarme")

    def test_inicio_respeita_o_teto_e_nao_esconde_regra(self):
        for i in range(40):
            self.nota(titulo="nota %d" % i, texto="x" * 300)
        self.nota("regra", "commit", "só a pessoa faz commit")
        grande = self.nota("regra", "longa", "y" * 1400)
        saida = self.quieto(m.inicio, self.repo, 300)
        self.assertLess(m.tokens(saida), 400)
        self.assertIn("só a pessoa faz commit", saida)
        self.assertIn("REGRA QUE NÃO COUBE: ler " + grande, saida)
        self.assertIn("fora do teto", saida)

    def test_nota_corrompida_e_ignorada_com_aviso(self):
        self.nota()
        (self.repo / m.PASTA / "notas" / "ruim.md").write_text("sem cabeçalho")
        self.assertIn("nota ignorada: ruim.md", self.quieto(m.notas, self.repo))
        self.assertEqual(1, len(self.valor))

    def test_ordem_vale_entre_fusos(self):
        utc, sp = dt.timezone.utc, dt.timezone(dt.timedelta(hours=-3))
        self.nota("resumo", "a", "primeiro", em=dt.datetime(2026, 12, 28, 13, 0, tzinfo=utc))
        self.nota("resumo", "b", "segundo", em=dt.datetime(2026, 12, 28, 11, 0, tzinfo=sp))
        self.assertEqual(["a", "b"], [x["titulo"] for x in m.notas(self.repo)])

    def test_cpf_sem_pontuacao_e_motivo_de_revisao(self):
        with self.assertRaisesRegex(m.Invalid, "dado pessoal"):
            m.salvar(self.repo, "descoberta", "t", "cpf 12345678909")
        with self.assertRaisesRegex(m.Invalid, "dado pessoal"):
            m.salvar(self.repo, "descoberta", "t", "cpf 123456789-09")
        self.nota(texto="protocolo 12345678901")
        with self.assertRaisesRegex(m.Invalid, "motivo"):
            m.salvar(self.repo, "descoberta", "t", "x", revisado=FALSA)

    def test_importa_titulo_em_bloco(self):
        nativa = self.temp / "n.md"
        nativa.write_text("---\nname: n\ndescription: >-\n  duas\n  linhas\nmetadata: x\n---\ncorpo\n")
        self.quieto(m.importar_md, self.repo, [str(nativa)], "regra")
        self.assertEqual("duas linhas", m.notas(self.repo)[0]["titulo"])

    def test_importa_so_o_escolhido(self):
        nativa = self.temp / "regra.md"
        nativa.write_text("---\nname: regra\ndescription: não commitar\n---\n\nmotivo aqui\n")
        self.quieto(m.importar_md, self.repo, [str(nativa)], "regra")
        banco = self.temp / "mem.db"
        con = sqlite3.connect(banco)
        con.execute("create table observations(id integer, type, title, narrative, facts, text, created_at)")
        con.executemany("insert into observations values(?,?,?,?,?,?,?)", [
            (1, "decision", "usar x", "n" * 3000, "", "", "2026-12-01T10:00:00.000Z"),
            (2, "discovery", "vaza", FALSA, "", "", "2026-12-01T10:00:00.000Z"),
            (3, "discovery", "não pedida", "z", "", "", "2026-12-01T10:00:00.000Z")])
        con.commit(); con.close()
        saida = self.quieto(m.importar_claude_mem, self.repo, banco, [1, 2, 9])
        self.assertIn("fora: 2", saida)
        self.assertIn("fora: 9", saida)
        self.assertEqual({"não commitar", "usar x"}, {x["titulo"] for x in m.notas(self.repo)})

class Nuvem(Base):
    def setUp(self):
        super().setUp()
        self.preparar()

    def preparar(self):
        self.quieto(m.iniciar, self.repo, "privado")
        self.tarefa = self.repo / ".seiva/tarefas/2026-12-28-t"
        self.tarefa.mkdir(parents=True)
        (self.repo / ".seiva/perfil.md").write_text("perfil\n")
        self.quieto(e.init, self.tarefa, self.repo)
        (self.tarefa / "plano.md").write_text("plano\n")
        self.quieto(e.mark, self.tarefa, "3", "feita", ["plano.md"], evidence="teste")

    def viajar(self):
        self.git("add", "-A"); self.git("commit", "-qm", "memoria")
        outro = self.temp / "maquina2"
        self.git("clone", "-q", str(self.repo), str(outro))
        return outro

    def test_ida_e_volta_mantem_a_prova_e_solta_o_que_era_da_maquina(self):
        self.quieto(e.base, self.tarefa, ["a.txt"], True)
        (self.tarefa / "p.md").write_text("pacote")
        self.quieto(e.attempt_start, self.tarefa, "r1", "ag", "p.md", "r.md", category="padrao")
        self.quieto(n.guardar, self.repo, self.tarefa)
        outro = self.viajar()
        os.chdir(outro)
        saida = self.quieto(n.restaurar, outro, self.tarefa.name, outro / ".seiva")
        nova = outro / ".seiva/tarefas" / self.tarefa.name
        estado = e.readstate(nova)
        self.assertEqual((str(outro), {}, "interrompida"),
                         (estado["repository"], estado["claims"], estado["attempts"]["r1"]["status"]))
        self.assertTrue(e.stage_valid(nova, estado, estado["stages"]["3"]))
        self.assertIn("a.txt", saida)
        self.assertEqual("perfil\n", (outro / ".seiva/perfil.md").read_text())
        (outro / "a.txt").write_text("dois\n")
        with self.assertRaises(e.Invalid):  # editar antes de pedir o escopo continua recusado
            e.base(nova, ["a.txt"], True)
        (outro / "a.txt").write_text("um\n")
        self.quieto(e.base, nova, ["a.txt"], True)
        (outro / "a.txt").write_text("dois\n")
        self.quieto(e.diff, nova, ["a.txt"])
        self.assertIn("+dois", (nova / "diff.patch").read_text())

    def test_tarefa_recem_criada_viaja_e_recem_restaurada_nao_conta_como_mudada(self):
        raiz_da_skill = Path(n.__file__).resolve().parent.parent
        (self.tarefa / "registro.md").write_text((raiz_da_skill / "moldes/registro.md").read_text())
        self.quieto(n.guardar, self.repo, self.tarefa)  # sem --revisado: "tokens: indisponível" não é segredo
        outro = self.viajar()
        os.chdir(outro)
        self.quieto(n.restaurar, outro, self.tarefa.name, outro / ".seiva")
        nova = outro / ".seiva/tarefas" / self.tarefa.name
        self.assertTrue((nova / "relatorios").is_dir())
        self.assertNotIn("mudou depois", self.quieto(n.conferir, outro, outro / ".seiva"))
        (nova / "plano.md").write_text("plano novo\n")
        self.assertIn("mudou depois", self.quieto(n.conferir, outro, outro / ".seiva"))
        self.quieto(n.guardar, outro, nova)
        self.assertNotIn("mudou depois", self.quieto(n.conferir, outro, outro / ".seiva"))

    def test_contagem_de_tokens_nao_e_segredo_mas_token_com_valor_e(self):
        self.assertIsNone(m.achar_segredo("tokens: 1.234.567 na tarefa"))
        for nome in ("token", "access_tokens", "API_TOKEN"):
            self.assertEqual("suspeita", m.achar_segredo(nome + ": " + "ab12" * 3)[0])

    def test_segredo_no_conteudo_da_base_tambem_barra(self):
        (self.repo / "novo.txt").write_text(FALSA)
        t2 = self.repo / ".seiva/tarefas/t2"
        t2.mkdir()
        self.quieto(e.init, t2, self.repo)
        with self.assertRaisesRegex(m.Invalid, "estado.json"):
            n.guardar(self.repo, t2, revisado="tanto faz")
        self.assertFalse((self.repo / m.PASTA / "tarefas/t2").exists())

    def test_publico_recusa_e_copia_mais_nova_nao_e_sobrescrita(self):
        self.quieto(n.guardar, self.repo, self.tarefa)
        copia = self.repo / m.PASTA / "tarefas" / self.tarefa.name / "plano.md"
        copia.write_text("feito em outra máquina\n")
        (self.tarefa / "plano.md").write_text("feito aqui\n")
        with self.assertRaisesRegex(m.Invalid, "outra máquina"):
            n.guardar(self.repo, self.tarefa)
        self.quieto(n.guardar, self.repo, self.tarefa, "", True)
        (self.repo / m.PASTA / "config.json").write_text('{"schema": 1, "visibilidade": "publico"}')
        with self.assertRaisesRegex(m.Invalid, "público"):
            n.guardar(self.repo, self.tarefa)

    def test_restaurar_nao_toca_tarefa_local_nem_pasta_versionada(self):
        self.quieto(n.guardar, self.repo, self.tarefa)
        with self.assertRaisesRegex(m.Invalid, "já existe"):
            n.restaurar(self.repo, self.tarefa.name, self.repo / ".seiva")
        with self.assertRaisesRegex(m.Invalid, "ignorada"):
            n.restaurar(self.repo, self.tarefa.name, self.repo / "aberta")
        with self.assertRaisesRegex(m.Invalid, "não encontrada"):
            n.restaurar(self.repo, "../notas", self.repo / ".seiva")

    def test_conferir_acusa_o_que_se_perde_so_na_nuvem(self):
        trabalho = self.repo / ".seiva"
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_REMOTE": "true"}):
            self.assertIn("aberta sem cópia", self.quieto(n.conferir, self.repo, trabalho))
            self.assertEqual(1, self.valor)
            self.quieto(n.guardar, self.repo, self.tarefa)
            (self.tarefa / "plano.md").write_text("outro\n")
            self.assertIn("mudou depois da cópia", self.quieto(n.conferir, self.repo, trabalho))
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_REMOTE": ""}):
            self.quieto(n.conferir, self.repo, trabalho)
            self.assertEqual(0, self.valor)

    def test_nuvem_e_local_alternam_sem_depender_do_relogio(self):
        self.quieto(n.guardar, self.repo, self.tarefa)
        self.quieto(n.guardar, self.repo, self.tarefa)
        outro = self.viajar()
        os.chdir(outro)
        self.quieto(n.restaurar, outro, self.tarefa.name, outro / ".seiva")
        nova = outro / ".seiva/tarefas" / self.tarefa.name
        (nova / "plano.md").write_text("nuvem\n")
        self.quieto(n.guardar, outro, nova)
        self.assertEqual("nuvem\n", (outro / m.PASTA / "tarefas" / nova.name / "plano.md").read_text())

    def test_nome_estado_e_binario_tambem_sao_conferidos(self):
        (self.tarefa / "cpf-123.456.789-09.md").write_text("x")
        with self.assertRaisesRegex(m.Invalid, "suspeita"):
            n.guardar(self.repo, self.tarefa)
        (self.tarefa / "cpf-123.456.789-09.md").unlink()
        self.quieto(e.mark, self.tarefa, "3", "feita", ["plano.md"], evidence='rodei com senha="hunter2hunter2"')
        with self.assertRaisesRegex(m.Invalid, "estado.json"):
            n.guardar(self.repo, self.tarefa)
        self.quieto(e.mark, self.tarefa, "3", "feita", ["plano.md"], evidence="ok")
        (self.tarefa / "log.txt").write_bytes(FALSA.encode("utf-16"))
        self.assertIn("log.txt (binário)", self.quieto(n.guardar, self.repo, self.tarefa))
        self.assertIn("não viaja", self.quieto(n.conferir, self.repo, self.repo / ".seiva"))

    def test_conferir_acusa_memoria_ignorada_e_perfil_mudado(self):
        self.quieto(n.guardar, self.repo, self.tarefa)
        (self.repo / ".git/info/exclude").write_text(m.PASTA + "/\n")
        (self.repo / ".seiva/perfil.md").write_text("outro\n")
        saida = self.quieto(n.conferir, self.repo, self.repo / ".seiva")
        self.assertIn("que o git ignora", saida)
        self.assertIn("perfil.md difere", saida)

    def test_arquivo_da_copia_ignorado_por_padrao_comum_e_perda(self):
        (self.repo / ".gitignore").write_text(".seiva/\n*.log\n")
        (self.tarefa / "saida.log").write_text("ok\n")
        self.quieto(n.guardar, self.repo, self.tarefa)
        self.git("add", "-A"); self.git("commit", "-qm", "x")
        self.assertIn("saida.log", self.quieto(n.conferir, self.repo, self.repo / ".seiva"))
        self.git("add", "-f", m.PASTA)
        self.assertNotIn("saida.log", self.quieto(n.conferir, self.repo, self.repo / ".seiva"))

    def test_perfil_mudado_em_outra_maquina_nao_e_sobrescrito(self):
        self.quieto(n.guardar, self.repo, self.tarefa)
        (self.repo / ".seiva/perfil.md").write_text("editado aqui\n")
        self.quieto(n.guardar, self.repo, self.tarefa)  # só a local mudou: segue
        copia = self.repo / m.PASTA / "trabalho/perfil.md"
        copia.write_text("novo da outra máquina\n")
        with self.assertRaisesRegex(m.Invalid, "perfil.md guardado mudou"):
            n.guardar(self.repo, self.tarefa)
        self.assertEqual("novo da outra máquina\n", copia.read_text())

    def test_estado_grande_viaja_e_o_que_nao_cabe_preserva_a_copia(self):
        self.quieto(n.guardar, self.repo, self.tarefa)
        self.quieto(e.mark, self.tarefa, "3", "feita", ["plano.md"], evidence="linha ok " * 150000)
        self.assertGreater((self.tarefa / "estado.json").stat().st_size, n.MAX_ARQUIVO)
        self.quieto(n.guardar, self.repo, self.tarefa)
        outro = self.viajar()
        self.quieto(n.restaurar, outro, self.tarefa.name, outro / ".seiva")
        self.assertEqual("feita", e.readstate(outro / ".seiva/tarefas" / self.tarefa.name)["stages"]["3"]["status"])
        copia = self.repo / m.PASTA / "tarefas" / self.tarefa.name
        antes = n.impressao({p.name: p.read_bytes() for p in copia.iterdir()})
        (self.tarefa / "plano.md").write_text("mudou\n")
        with mock.patch.object(n, "MAX_ESTADO", 1_000_000):
            with self.assertRaisesRegex(m.Invalid, "nada foi copiado.*estado.json"):
                n.guardar(self.repo, self.tarefa, "", True)
        self.assertEqual(antes, n.impressao({p.name: p.read_bytes() for p in copia.iterdir()}))

    def test_perfil_igual_ao_restaurar_conta_como_visto(self):
        self.quieto(n.guardar, self.repo, self.tarefa)
        outro = self.viajar()
        (outro / ".seiva").mkdir()
        perfil = outro / ".seiva/perfil.md"
        perfil.write_text("perfil\n")
        self.quieto(n.restaurar, outro, self.tarefa.name, outro / ".seiva")
        perfil.write_text("editado aqui\n")
        self.quieto(n.guardar, outro, outro / ".seiva/tarefas" / self.tarefa.name)
        self.assertEqual("editado aqui\n", (outro / m.PASTA / "trabalho/perfil.md").read_text())

    def test_perfil_diferente_ao_restaurar_nao_conta_como_visto(self):
        self.quieto(n.guardar, self.repo, self.tarefa)
        outro = self.viajar()
        (outro / ".seiva").mkdir()
        (outro / ".seiva/perfil.md").write_text("outro\n")
        self.quieto(n.restaurar, outro, self.tarefa.name, outro / ".seiva")
        with self.assertRaisesRegex(m.Invalid, "perfil.md guardado mudou"):
            n.guardar(outro, outro / ".seiva/tarefas" / self.tarefa.name)

    def test_conferir_mostra_acento_e_acusa_git_que_falha(self):
        (self.repo / ".gitignore").write_text(".seiva/\n*.log\n")
        (self.tarefa / "saída.log").write_text("ok\n")
        self.quieto(n.guardar, self.repo, self.tarefa)
        self.assertIn("saída.log", self.quieto(n.conferir, self.repo, self.repo / ".seiva"))
        (self.repo / ".git").rename(self.temp / "git-fora")
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_REMOTE": "true"}):
            self.assertIn("git não respondeu", self.quieto(n.conferir, self.repo, self.repo / ".seiva"))
        self.assertEqual(1, self.valor)

    def test_caminho_absoluto_continua_provado_na_outra_maquina(self):
        self.quieto(e.mark, self.tarefa, "3", "feita", [str(self.tarefa / "plano.md")], evidence="teste")
        self.quieto(n.guardar, self.repo, self.tarefa)
        outro = self.viajar()
        self.quieto(n.restaurar, outro, self.tarefa.name, outro / ".seiva")
        nova = outro / ".seiva/tarefas" / self.tarefa.name
        estado = e.readstate(nova)
        self.assertTrue(e.stage_valid(nova, estado, estado["stages"]["3"]))

class Tentativas(Base):
    def setUp(self):
        super().setUp()
        Nuvem.preparar(self)

    def tentativa(self, aid, tokens=None, **k):
        (self.tarefa / ("p-%s.md" % aid)).write_text("pacote " + aid)
        self.quieto(e.attempt_start, self.tarefa, aid, "ag-" + aid, "p-%s.md" % aid, aid + ".md", category="padrao", **k)
        tid = e.readstate(self.tarefa)["task_id"]
        (self.tarefa / (aid + ".md")).write_text("ok\n<!-- seiva:fim %s %s -->\n" % (tid, aid))
        return self.quieto(e.attempt_complete, self.tarefa, aid, "concluido", [aid + ".md"], "ok", None, tokens)

    def test_etapa_aceita_duas_tentativas_paralelas(self):
        self.tentativa("adv"); self.tentativa("lente")
        with self.assertRaisesRegex(e.Invalid, "falta o de lente"):
            e.mark(self.tarefa, "4", "feita", ["adv.md"], attempt=["adv", "lente"])
        self.quieto(e.mark, self.tarefa, "4", "feita", ["adv.md", "lente.md"], attempt=["adv", "lente"])
        estado = e.readstate(self.tarefa)
        self.assertTrue(e.stage_valid(self.tarefa, estado, estado["stages"]["4"]))
        (self.tarefa / "lente.md").write_text("mudou")
        self.assertFalse(e.stage_valid(self.tarefa, estado, estado["stages"]["4"]))

    def test_gasto_acima_do_teto_trava_o_proximo_ate_corrigir(self):
        self.assertIn("ACIMA DO TETO em 1000", self.tentativa("a", 161000))
        with self.assertRaisesRegex(e.Invalid, "correcao-gasto"):
            self.tentativa("b")
        self.tentativa("b", 1000, correction="pacote só com o diff")
        self.tentativa("c")
        self.assertIn("GASTO DOS AGENTES sonnet 162000 · 1 sem medida · 1 acima do teto", self.quieto(e.check, self.tarefa))

    def test_interrompida_acima_do_teto_tambem_trava(self):
        (self.tarefa / "p.md").write_text("pacote")
        self.quieto(e.attempt_start, self.tarefa, "x", "ag", "p.md", "x.md", category="padrao")
        self.quieto(e.attempt_interrupt, self.tarefa, "x", "limite", 900000)
        with self.assertRaisesRegex(e.Invalid, "correcao-gasto"):
            e.attempt_start(self.tarefa, "y", "ag", "p.md", "y.md", category="padrao", resume="x")

class Troca(Base):
    tentativa = Tentativas.tentativa

    def setUp(self):
        super().setUp()
        Nuvem.preparar(self)
        self.casa = self.temp / "casa"
        self.casa.mkdir()
        ambiente = mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "s1", "HOME": str(self.casa)})
        ambiente.start()
        self.addCleanup(ambiente.stop)

    def contexto(self, acao):
        (self.tarefa / "contexto-tarefa.md").write_text("# C\n\n## Próxima ação\n%s\n\n## Outra\nx\n" % acao)

    def test_troca_so_a_partir_de_50_e_trava_a_sessao_antiga(self):
        self.contexto("construir T2")
        self.quieto(e.handoff, self.tarefa, 49.9)
        self.assertEqual(0, self.valor)
        for _ in range(2):  # repetir não duplica o registro
            self.assertIn("/seiva retomar " + str(self.tarefa), self.quieto(e.handoff, self.tarefa, 50))
            self.assertEqual(3, self.valor)
        self.assertEqual(1, len(e.readstate(self.tarefa)["handoffs"]))
        with self.assertRaisesRegex(e.Invalid, "já passou a tarefa"):
            self.tentativa("a")
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "s2"}):
            self.tentativa("a")

    def test_sessao_que_ja_passou_nao_volta_a_seguir(self):
        self.contexto("construir T2")
        self.quieto(e.handoff, self.tarefa, 60)
        saida = self.quieto(e.handoff, self.tarefa, 20)  # compactou: continua fora da tarefa
        self.assertEqual(3, self.valor)
        self.assertNotIn("SEGUE", saida)
        self.assertNotIn("AVISO", saida)
        estado = e.readstate(self.tarefa)
        estado["handoffs"][0]["at"] = "2026-01-01T00:00:00+00:00"
        e.jsonwrite(self.tarefa / "estado.json", estado)
        self.assertIn("AVISO: o estado mudou", self.quieto(e.handoff, self.tarefa, 60))

    def test_sem_identificador_confere_o_contexto_toda_vez(self):
        self.contexto("construir T2")
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": ""}):
            for _ in range(2):
                self.quieto(e.handoff, self.tarefa, 60)
                self.assertEqual(3, self.valor)
            os.utime(self.tarefa / "contexto-tarefa.md", (1, 1))
            with self.assertRaisesRegex(e.Invalid, "mais velho"):
                e.handoff(self.tarefa, 60)

    def test_acao_que_comeca_com_nenhuma_nao_fecha(self):
        self.contexto("Nenhuma decisão falta: construir T2")
        self.assertIn("TROCAR", self.quieto(e.handoff, self.tarefa, 60))

    def test_registro_em_duas_pastas_vale_o_mais_novo(self):
        for pasta, tokens, quando in (("a", 10, 1), ("b", 150000, 900), ("c", 20, 2)):
            arquivo = self.casa / ".claude/projects" / pasta / "s1.jsonl"
            arquivo.parent.mkdir(parents=True)
            arquivo.write_text(json.dumps({"type": "assistant", "message": {"model": "x", "usage": {"input_tokens": tokens}}}))
            os.utime(arquivo, (quando, quando))
        self.assertEqual(150000, e.session_tokens("s1"))

    def test_nao_troca_sem_proxima_acao_com_agente_rodando_ou_contexto_velho(self):
        for acao in ("", "<Até 3 linhas>"):
            self.contexto(acao)
            with self.assertRaisesRegex(e.Invalid, "Próxima ação"):
                e.handoff(self.tarefa, 60)
        self.contexto("Nenhuma.")
        self.assertIn("FECHA AQUI", self.quieto(e.handoff, self.tarefa, 60))
        self.contexto("seguir")
        os.utime(self.tarefa / "contexto-tarefa.md", (1, 1))
        with self.assertRaisesRegex(e.Invalid, "mais velho"):
            e.handoff(self.tarefa, 60)
        (self.tarefa / "p.md").write_text("pacote")
        self.quieto(e.attempt_start, self.tarefa, "x", "ag", "p.md", "x.md", category="padrao")
        with self.assertRaisesRegex(e.Invalid, "espere x"):
            e.handoff(self.tarefa, 60)

    def test_mede_pelo_registro_da_sessao_sem_contar_subagente(self):
        self.contexto("seguir")
        with self.assertRaisesRegex(e.Invalid, "sem fonte"):
            e.handoff(self.tarefa)
        pasta = self.casa / ".claude/projects/p"
        pasta.mkdir(parents=True)
        def linha(n, lado=False):
            return json.dumps({"type": "assistant", "isSidechain": lado, "message": {"model": "claude-x",
                               "usage": {"input_tokens": 1000, "cache_read_input_tokens": n}}}) + "\n"
        (pasta / "s1.jsonl").write_text(linha(9000) + linha(119000) + linha(1, True) + "quebrada \"usage\"\n")
        with self.assertRaisesRegex(e.Invalid, "120000 tokens"):
            e.handoff(self.tarefa)
        self.assertIn("SEGUE · contexto em 30%", self.quieto(e.handoff, self.tarefa, None, 400000))
        self.quieto(e.handoff, self.tarefa, None, 200000)
        self.assertEqual(3, self.valor)

if __name__ == "__main__":
    unittest.main()
