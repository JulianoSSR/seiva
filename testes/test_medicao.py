#!/usr/bin/env python3
"""Medição do gasto pela conversa do agente. Casa e repositório falsos; sem rede e sem modelo."""
import contextlib
import datetime as dt
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import medicao as m


class Medicao(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.casa, self.repo = Path(temp.name) / "casa", Path(temp.name) / "repo"
        self.repo.mkdir()
        self.inicio = dt.datetime.now().astimezone() - dt.timedelta(minutes=5)
        self.a = {"attempt_id": "impl-r1", "agent": "construtor", "status": "concluido", "package": "pacote-x.md",
                  "report": "relatorios/impl-r1.md", "started_at": self.inicio.isoformat(timespec="seconds")}
        self.estado = {"repository": str(self.repo), "attempts": {"impl-r1": self.a}}
        p = mock.patch.object(m.Path, "home", lambda: self.casa)
        p.start()
        self.addCleanup(p.stop)

    def conversa(self, nome="agent-1", pedido="Leia pacote-x.md", pasta=None, minutos=1):
        path = self.casa / ".claude/projects/p/s/subagents" / (nome + ".jsonl")
        path.parent.mkdir(parents=True, exist_ok=True)
        quando = (self.inicio + dt.timedelta(minutes=minutos)).astimezone(dt.timezone.utc).isoformat().replace("+00:00", "Z")
        def resposta(i, novo, lido, saida):
            return {"type": "assistant", "message": {"id": i, "model": "claude-sonnet-5-6", "usage": {
                "input_tokens": 0, "cache_creation_input_tokens": novo, "cache_read_input_tokens": lido, "output_tokens": saida}}}
        linhas = [{"type": "user", "timestamp": quando, "cwd": str(pasta or self.repo), "message": {"content": pedido}},
                  resposta("1", 1000, 0, 10), resposta("1", 1000, 0, 10), resposta("2", 500, 1000, 20)]
        path.write_text("\n".join(map(json.dumps, linhas)) + "\nlixo\n")

    def test_mede_e_nao_conta_resposta_repetida(self):
        self.conversa()
        n = m.medir(self.estado, self.a)
        self.assertEqual((n["final"], n["novos"], n["relidos"]), (1520, 1530, 1000))

    def test_na_duvida_fica_sem_dado(self):
        self.assertIsNone(m.medir(self.estado, self.a))
        self.conversa("agent-1", pasta="/outro/projeto")
        self.conversa("agent-2", pedido="outro pacote")
        self.conversa("agent-3", minutos=-60)
        self.assertIsNone(m.medir(self.estado, self.a))
        self.conversa("agent-4")
        self.conversa("agent-5")
        self.assertIsNone(m.medir(self.estado, self.a))
        self.estado["attempts"]["outra"] = {"attempt_id": "outra", "tokens_measured": {"agente": "agent-4"}}
        self.assertIsNotNone(m.medir(self.estado, self.a))

    def test_interrompida_e_depois_concluida_mede_de_novo(self):
        self.conversa()
        self.a["tokens_measured"] = {"agente": "agent-1"}
        self.assertIsNotNone(m.medir(self.estado, self.a))

    def test_registro_feito_depois_do_disparo(self):
        self.conversa("agent-1", minutos=-60)
        self.assertIsNone(m.medir(self.estado, self.a, "/x/tarefas/2026-t"))
        self.conversa("agent-2", pedido="2026-t: leia pacote-x.md", minutos=-60)
        self.assertEqual(m.medir(self.estado, self.a, "/x/tarefas/2026-t")["agente"], "agent-2")
        self.conversa("agent-3", pedido="2026-t: leia pacote-x.md e grave impl-r1.md", minutos=-50)
        self.assertEqual(m.medir(self.estado, self.a, "/x/tarefas/2026-t")["agente"], "agent-3")

    def test_numero_informado_vence(self):
        self.conversa()
        self.assertEqual(m.ao_encerrar("t", self.estado, self.a, 77), 77)
        self.assertEqual(m.ao_encerrar("t", self.estado, dict(self.a), None), 1520)

    def test_na_nuvem_guarda_so_numeros(self):
        memoria = self.repo / ".seiva-memoria"
        memoria.mkdir()
        self.a.update(tokens_spent=9, terminal={"completed_at": "2026-12-28T10:00:00-03:00", "evidence": "SEGREDO"})
        def exporta(remoto, visibilidade):
            (memoria / "config.json").write_text(json.dumps({"visibilidade": visibilidade}))
            with mock.patch.dict(os.environ, {"CLAUDE_CODE_REMOTE": remoto}):
                return m.exportar("/x/tarefas/t1", self.estado)
        self.assertIsNone(exporta("", "privado"))
        self.assertIsNone(exporta("true", "publico"))
        destino = exporta("true", "privado")
        self.assertEqual(destino, memoria / "medicoes/t1.json")
        texto = destino.read_text()
        self.assertNotIn("SEGREDO", texto)
        self.assertNotIn("pacote-x", texto)
        self.assertEqual(json.loads(texto)["attempts"]["impl-r1"]["tokens_spent"], 9)

    def test_falha_nao_impede_encerrar(self):
        with mock.patch.object(m, "medir", side_effect=RuntimeError), contextlib.redirect_stdout(io.StringIO()):
            self.assertIsNone(m.ao_encerrar("t", self.estado, self.a, None))


if __name__ == "__main__":
    unittest.main()
