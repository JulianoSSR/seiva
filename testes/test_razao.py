#!/usr/bin/env python3
"""Livro-razão: pesos, contrapeso, portão das etapas 8 e 9, contexto limpo e reparo. Sem modelo e sem rede."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import estado_tarefa as et
import razao

ACHADO = "[A-%d] %s · dados · confiança 9\nOnde: src/a.py:%d\nDefeito: %s\nCenário: x\nProva: y\nCorreção sugerida: z\n\n"

class Caso(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        p = mock.patch.dict(os.environ, {"HOME": temp.name, "SEIVA_TRANSCRIPTS": temp.name + "/nada"})
        p.start()
        self.addCleanup(p.stop)
        self.t = Path(temp.name).resolve() / "proj/.seiva/tarefas/2026-01-01-x"
        (self.t / "relatorios").mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(self.t.parents[2])], check=True)
        with mock.patch("builtins.print"):
            et.init(self.t, self.t.parents[2])
            e = json.loads((self.t / "estado.json").read_text())
            e["teto_agentes"] = 0  # aqui se testa o livro; o teto de agentes tem teste em test_estado_tarefa.py
            et.save(self.t, e)
        self.n = 0

    def achados(self, *lista):
        """Passa pelo julgar-pre.sh de verdade, que lança as contas."""
        self.n += 1
        r = self.t / ("relatorios/ataque-%d.md" % self.n)
        r.write_text("".join(ACHADO % (i, g, i * 10, d) for i, (g, d) in enumerate(lista, 1)))
        p = subprocess.run(["bash", str(ROOT / "scripts/julgar-pre.sh"), str(self.t), "codigo", str(r)], capture_output=True, text=True)
        self.assertEqual((0, ""), (p.returncode, p.stderr))

    def veredito(self, linha):
        with (self.t / "achados.md").open("a") as f:
            f.write(linha + "\n")
        return self.faz("importar")

    def agente(self, nome, papel, *linhas, quem=None):
        (self.t / ("relatorios/p-%s.md" % nome)).write_text("pacote " + nome)
        with mock.patch("builtins.print"):
            et.attempt_start(self.t, nome, papel, "relatorios/p-%s.md" % nome, "relatorios/%s.md" % nome, category="padrao")
            ident = json.loads((self.t / "estado.json").read_text())["task_id"]
            (self.t / ("relatorios/%s.md" % nome)).write_text("\n".join(["STATUS: concluído", *linhas, "<!-- seiva:fim %s %s -->" % (ident, nome)]) + "\n")
            et.attempt_complete(self.t, nome, "concluido", ["relatorios/%s.md" % nome], "teste")
        if quem:
            e = json.loads((self.t / "estado.json").read_text())
            e["attempts"][nome]["tokens_measured"] = {"agente": quem}
            (self.t / "estado.json").write_text(json.dumps(e))
        return nome

    def faz(self, ato, *args):
        with razao.Razao(self.t) as r:
            return getattr(r.inteira(), ato)(*args)

    def situacao(self, conta):
        return razao.contas(razao.ler(self.t)[0])[conta]["situacao"]

    def marca(self, n="8", status="feita"):
        (self.t / "prova.md").write_text("ok")
        with mock.patch("builtins.print"):
            et.mark(self.t, n, status, ["prova.md"] if status == "feita" else [], evidence="teste")

    def recusa(self, trecho, f, *args):
        with self.assertRaisesRegex((razao.Recusa, et.Invalid), trecho):
            f(*args)

    def test_cycle_break_fix_check(self):
        self.achados(("CRÍTICO", "vaza"), ("MÉDIO", "lento"))
        texto, codigo = razao.saldo(self.t)
        self.assertIn("SALDO 10 · 2 em aberto, 1 grave", texto)
        self.assertEqual(3, codigo)
        for status in ("feita", "pulada: sem tempo"):
            self.recusa("dívida grave", self.marca, "8", status)
        self.recusa("dívida grave", self.marca, "9")
        self.marca("7")  # só as etapas do fechamento esperam
        self.agente("conserto", "Implementador")
        self.faz("consertar", "A-1", "conserto", "filtro em src/a.py:10")
        self.recusa("dívida grave", self.marca)  # consertado ainda pesa
        self.agente("verif", "Verificador", "A-1 → mitigado em src/a.py:10")
        self.assertIn("A-1 baixada", self.faz("conferir", "verif"))
        self.marca()
        self.assertEqual(0, razao.saldo(self.t)[1])

    def test_who_fixed_cannot_check(self):
        self.achados(("ALTO", "x"))
        linha = "A-1 → mitigado em src/a.py:10"
        self.agente("fez", "Implementador", linha, quem="ag1")
        self.faz("consertar", "A-1", "fez", "mudei o filtro")
        self.recusa("quem confere", self.faz, "conferir", "fez")
        self.agente("mesmo", "Verificador", linha, quem="ag1")  # outro nome, mesma conversa
        self.assertIn("quem consertou não confere", self.faz("conferir", "mesmo"))
        self.agente("outro", "Revisor", "nada sobre a conta", quem="ag2")
        self.assertIn("não cita", self.faz("conferir", "outro"))
        self.assertEqual("a conferir", self.situacao("A-1"))
        self.recusa("conta grave", self.faz, "baixar", "A-1", "eu mesmo olhei")

    def test_check_needs_fix_first_and_single_vote(self):
        self.achados(("ALTO", "x"), ("ALTO", "y"))
        self.agente("cedo", "Revisor", "A-1 → mitigado em src/a.py:10")
        self.assertIn("nenhum conserto", self.faz("conferir", "cedo"))
        e = json.loads((self.t / "estado.json").read_text())
        e["attempts"]["cedo"]["started_at"] = "2020-01-01T00:00:00+00:00"
        (self.t / "estado.json").write_text(json.dumps(e))
        self.faz("consertar", "A-1", "", "mudei depois")
        self.assertIn("começou antes", self.faz("conferir", "cedo"))
        self.agente("dois", "Revisor", "A-1 → mitigado em src/a.py:10", "A-1 → aberto: ainda vaza")
        self.assertIn("mais de uma vez", self.faz("conferir", "dois"))
        self.assertEqual("a conferir", self.situacao("A-1"))

    def test_reopen_and_clean_context(self):
        self.achados(("ALTO", "vaza no export"), ("BAIXO", "nome ruim"))
        self.faz("consertar", "A-1", "", "DEFESA de quem consertou")
        self.assertNotIn("DEFESA", razao.passar(self.t, "Verificador"))
        self.assertIn("A-1", razao.passar(self.t, "Verificador"))
        self.assertNotIn("A-1 ·", razao.passar(self.t, "Implementador"))
        self.agente("v", "Mestre invasor (Resina): quebra", "- A-1 → aberto: o CSV ainda traz")
        self.faz("conferir", "v")
        volta = razao.passar(self.t, "Implementador")
        self.assertIn("a conferência não aceitou: o CSV ainda traz", volta)
        self.assertIn("há conta grave", volta)

    def test_context_never_drops_grave_silently(self):
        self.achados(*[("BAIXO", "b" * 250)] * 20, ("CRÍTICO", "o pior"))
        texto = razao.passar(self.t, "Implementador")
        self.assertLess(texto.index("A-21"), texto.index("A-1 "))
        self.assertLessEqual(len(texto), razao.MAX_CONTEXTO)
        for i in range(1, 22):
            self.assertRegex(texto, r"A-%d\b" % i)

    def test_false_grouped_accepted_and_mechanical(self):
        self.achados(("ALTO", "falso"), ("ALTO", "raiz"), ("MÉDIO", "mesma raiz"), ("MÉDIO", "solto"), ("ALTO", "risco"))
        self.veredito("A-1 → falso: a linha citada é de teste e não roda em produção")
        self.veredito("A-3 → confirmado · ajuste · agrupado com A-2")
        self.assertEqual("refutada", self.situacao("A-1"))
        self.assertIn("refutados só pelo orquestrador, dizer na entrega: A-1", razao.saldo(self.t)[0])
        self.faz("consertar", "A-2", "", "raiz corrigida")
        self.agente("v", "Verificador", "A-2 → mitigado em src/a.py:20")
        self.faz("conferir", "v")
        self.assertEqual("baixada", self.situacao("A-3"))
        self.faz("baixar", "A-4", "grep sem ocorrência")
        self.recusa("--frase", self.faz, "aceitar", "A-5", "")
        self.recusa("--motivo", self.faz, "aceitar", "A-5", "aceito esse risco")
        self.faz("aceitar", "A-5", "aceito esse risco até janeiro", "só no relatório interno, sem dado de cliente")
        self.assertIn("graves aceitas pela pessoa", razao.saldo(self.t)[0])
        self.marca()

    def test_grave_cannot_hide_behind_minor(self):
        self.achados(("CRÍTICO", "x"), ("BAIXO", "y"))
        self.veredito("A-1 → confirmado · agrupado com A-2")
        self.faz("baixar", "A-2", "conferido")
        self.recusa("A-1", self.marca)

    def test_verdict_applied_once(self):
        self.achados(("ALTO", "x"))
        self.assertEqual("0 conta(s) nova(s)", self.faz("importar"))
        antes = len(razao.ler(self.t)[0])
        self.veredito("A-1 → confirmado · plano")
        self.assertEqual(antes, len(razao.ler(self.t)[0]))

    def test_missing_edited_or_cut_ledger_blocks(self):
        self.achados(("ALTO", "x"), ("ALTO", "y"))
        p = self.t / razao.ARQUIVO
        bom = p.read_text()
        for ruim in (bom.replace("ALTO", "BAIXO"), bom.splitlines()[0] + "\n", bom + '{"n": 3', ""):
            p.write_text(ruim)
            self.recusa("razao|razão", self.marca)
        p.unlink()
        self.recusa("razao", self.marca)
        self.recusa("razao", self.faz, "importar")
        with razao.Razao(self.t) as r:
            self.assertIn("REPARADO", r.reparar("arquivo apagado sem querer"))
        self.assertEqual("aberta", self.situacao("A-2"))
        self.recusa("inteiro", lambda: razao.Razao(self.t).__enter__().reparar("de novo sem motivo"))

    def test_repair_reopens_everything(self):
        self.achados(("ALTO", "x"))
        self.faz("aceitar", "A-1", "aceito sim", "risco baixo e escopo interno")
        with (self.t / razao.ARQUIVO).open("a") as f:
            f.write("lixo\n")
        with razao.Razao(self.t) as r:
            r.reparar("linha cortada no meio")
        self.assertEqual("aberta", self.situacao("A-1"))
        self.assertEqual(1, len(list(self.t.glob("razao.quebrado-*"))))

    def baixa(self, nome="v", conta="A-1", **k):
        self.faz("consertar", conta, "", "mudei a linha")
        self.agente(nome, "Verificador", conta + " → mitigado em src/a.py:10", **k)
        return self.faz("conferir", nome)

    def test_reopened_member_leaves_the_group(self):
        self.achados(("CRÍTICO", "raiz"), ("ALTO", "irmã"))
        self.veredito("A-2 → confirmado · ajuste · agrupado com A-1 (mesma causa)")
        self.faz("consertar", "A-1", "", "mudei a raiz")
        self.assertIn("confira também: A-2", razao.passar(self.t, "Revisor"))
        self.agente("v", "Revisor", "A-1 → mitigado em src/a.py:10", "A-2 → aberto: ainda perde dado")
        self.faz("conferir", "v")
        self.assertEqual(("baixada", "aberta"), (self.situacao("A-1"), self.situacao("A-2")))
        self.recusa("A-2", self.marca)

    def test_not_grouped_is_not_grouped(self):
        self.achados(("CRÍTICO", "x"), ("ALTO", "y"))
        self.veredito("A-2 → confirmado · não agrupado com A-1 (causa diferente)")
        self.baixa()
        self.assertEqual("aberta", self.situacao("A-2"))

    def test_quoted_vote_does_not_count(self):
        for i, real in enumerate(("REFERÊNCIAS: A-1 → aberto: vaza", "**A-1** → **aberto:** vaza", "A-1 → Aberto: vaza", "A-1 -> aberto: vaza", "A-1 → continua ruim")):
            with self.subTest(real):
                if not i:
                    self.achados(("CRÍTICO", "x"))
                self.faz("consertar", "A-1", "", "mudei a linha")
                self.agente("v%d" % i, "Revisor", "```", "A-1 → mitigado em src/a.py:1", "```", "> A-1 → mitigado em src/a.py:1", real)
                self.faz("conferir", "v%d" % i)
                self.assertNotEqual("baixada", self.situacao("A-1"))

    def test_defect_that_came_back(self):
        self.achados(("CRÍTICO", "x"))
        self.baixa()
        self.marca()
        self.agente("dois", "Adversário", "A-1 → aberto: voltou com a outra correção")
        self.assertIn("voltou", self.faz("conferir", "dois"))
        self.recusa("A-1", self.marca)
        self.faz("conferir", "v")  # relatório velho não baixa de novo
        self.faz("consertar", "A-1", "", "agora sim")
        self.assertIn("começou antes", self.faz("conferir", "v"))

    def test_fix_author_is_remembered(self):
        self.achados(("ALTO", "x"))
        self.agente("fez", "Implementador", quem="ag1")
        self.faz("consertar", "A-1", "fez", "mudei o filtro")
        self.assertIn("quem consertou não confere", self.baixa(quem="ag1"))

    def test_fix_author_follows_the_group(self):
        self.achados(("CRÍTICO", "raiz"), ("ALTO", "irmã"))
        self.veredito("A-2 → confirmado · agrupado com A-1")
        self.agente("fez", "Implementador", quem="ag1")
        self.faz("consertar", "A-1", "fez", "mudei a raiz")
        self.agente("v", "Revisor", "A-1 → mitigado em src/a.py:10", "A-2 → aberto: falta esta", quem="ag2")
        self.faz("conferir", "v")
        self.assertIn("quem consertou não confere", self.baixa("w", "A-2", quem="ag1"))

    def test_author_measured_later(self):
        self.achados(("ALTO", "x"))
        self.agente("fez", "Implementador")
        self.faz("consertar", "A-1", "fez", "mudei o filtro")
        e = json.loads((self.t / "estado.json").read_text())
        e["attempts"]["fez"]["tokens_measured"] = {"agente": "ag1"}
        (self.t / "estado.json").write_text(json.dumps(e))
        self.assertIn("quem consertou não confere", self.baixa(quem="ag1"))

    def test_half_vote_does_not_close(self):
        self.achados(("CRÍTICO", "x"))
        for i, voto in enumerate(("mitigado em parte: vaza em src/b.py:3", "mitigado em nenhum lugar", "mitigado em src/a.py:3, mas ainda vaza",
                                  "mitigado em src/a.py:10 e segue vazando em src/b.py:3", "mitigado em src/a.py:10, porém não cobre o outro caminho",
                                  "<!-- A-1 → mitigado em src/a.py:3 -->")):
            self.faz("consertar", "A-1", "", "mudei a linha")
            self.agente("m%d" % i, "Revisor", voto if voto.startswith("<") else "A-1 → " + voto)
            self.faz("conferir", "m%d" % i)
            self.assertEqual("a conferir", self.situacao("A-1"), voto)

    def test_quoted_comment_mark_does_not_erase_open_vote(self):
        self.achados(("CRÍTICO", "x"))
        self.assertIn("baixada", self.baixa())
        self.agente("w", "Revisor", "o arquivo tem `<!--` sem fechar", "A-1 → aberto: voltou")
        self.faz("conferir", "w")
        self.assertEqual("aberta", self.situacao("A-1"))

    def test_mitigated_in_more_than_one_place(self):
        self.achados(("CRÍTICO", "x"))
        self.faz("consertar", "A-1", "", "mudei a linha")
        self.agente("w", "Revisor", "- **A-1** → mitigado em `src/a.py:10-12`, src/b.py:3 e :9.")
        self.assertIn("baixada", self.faz("conferir", "w"))

    def test_every_way_of_reopening(self):
        self.achados(("CRÍTICO", "x"))
        for i, voto in enumerate(("`A-1` → aberto: voltou", "A-1 → aberto", "A-1 → reaberto: voltou", "A-1 (CRÍTICO) → aberto: voltou",
                                  "A-1 no export → aberto: voltou", "| A-1 | → **Aberta**: voltou |")):
            self.assertIn("baixada", self.baixa("b%d" % i))
            self.agente("r%d" % i, "Revisor", voto)
            self.faz("conferir", "r%d" % i)
            self.assertEqual("aberta", self.situacao("A-1"), voto)

    def test_legacy_task_with_findings(self):
        (self.t / "estado.json").unlink()
        (self.t / "achados.md").write_text("- A-1 · ALTO · dados · c9 · src/a.py:1 · — · perde dado · origem r.md:1\n")
        with mock.patch("builtins.print"):
            et.init(self.t, self.t.parents[2])
        self.marca()

    def test_time_zones(self):
        self.achados(("ALTO", "x"))
        self.agente("v", "Verificador", "A-1 → mitigado em src/a.py:10")
        self.faz("consertar", "A-1", "", "depois da conferência")
        hora = razao.dt.datetime.now(razao.dt.timezone(razao.dt.timedelta(hours=9))) - razao.dt.timedelta(hours=1)
        e = json.loads((self.t / "estado.json").read_text())
        e["attempts"]["v"]["started_at"] = hora.isoformat()
        (self.t / "estado.json").write_text(json.dumps(e))
        self.assertIn("começou antes", self.faz("conferir", "v"))

    def test_repair_keeps_own_accounts(self):
        self.faz("abrir", "BAIXO", "x", "primeira")
        self.faz("abrir", "ALTO", "y", "decidir o prazo")
        p = self.t / razao.ARQUIVO
        p.write_text(p.read_text().splitlines()[0] + "\n{cortada\n")
        with razao.Razao(self.t) as r:
            r.reparar("linha cortada no meio")
        self.recusa("P-2", self.marca)

    def test_finding_without_account_blocks(self):
        (self.t / "achados.md").write_bytes("- A-1 · ALTO · dados · c9 · src/a.py:1 · — · perde ".encode() + b"\xff" + " dado · origem r.md:1\n".encode())
        self.recusa("sem conta", self.marca)
        self.faz("importar")
        self.recusa("dívida grave", self.marca)

    def test_own_numbers_do_not_collide(self):
        self.assertIn("P-1", self.faz("abrir", "ALTO", "plano", "falta decidir o prazo"))
        self.achados(("ALTO", "x"))
        self.assertEqual({"P-1", "A-1"}, set(razao.contas(razao.ler(self.t)[0])))

    def test_parallel_writers(self):
        erros = []
        def abre(i):
            try:
                self.faz("abrir", "BAIXO", "x", "conta %d" % i)
            except Exception as e:
                erros.append(e)
        fios = [threading.Thread(target=abre, args=(i,)) for i in range(12)]
        [f.start() for f in fios]
        [f.join() for f in fios]
        linhas, erro = razao.ler(self.t)
        self.assertEqual(([], None, 12), (erros, erro, len(razao.contas(linhas))))

    def test_old_task_without_ledger(self):
        self.marca()
        self.marca("9")

if __name__ == "__main__":
    unittest.main()
