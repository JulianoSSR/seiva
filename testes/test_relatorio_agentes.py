#!/usr/bin/env python3
"""Relatório dos agentes com registros montados aqui; sem rede e sem modelo."""
import contextlib
import datetime as dt
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import relatorio_agentes as r

AGORA = dt.datetime(2026, 12, 28, 12, tzinfo=dt.timezone.utc)
SEMANA = AGORA - dt.timedelta(days=7)


def tentativa(nome, agente="construtor", tokens=100000, dias=1, minutos=10, modelo="sonnet", **extra):
    ini = AGORA - dt.timedelta(days=dias)
    a = {"attempt_id": nome, "agent": agente, "status": "concluido", "started_at": ini.isoformat(), "model": modelo,
         "terminal": {"completed_at": (ini + dt.timedelta(minutes=minutos)).isoformat()}, "tarefa": "t"}
    if tokens:
        a["tokens_spent"] = tokens
    a.update(extra)
    return a


class Relatorio(unittest.TestCase):
    def test_conta_por_papel_e_periodo(self):
        texto = r.montar([tentativa("a-r1", tokens=100000), tentativa("b-r1", tokens=300000),
                          tentativa("c-r1", tokens=500000, dias=10), tentativa("d-r1", dias=40)], [], SEMANA, AGORA)
        self.assertIn("2 tentativas em 1 tarefas (período anterior: 1)", texto)
        self.assertIn("| construtor | 2 | 2 | 10,0 min | 200 mil | 2 | 500 mil |", texto)

    def test_ausente_nao_vira_zero(self):
        texto = r.montar([tentativa("a-r1", tokens=None)], [], SEMANA, AGORA)
        self.assertIn("| sem dado | 0 | sem dado |", texto)
        self.assertIn("faltam em 1 de 1", texto)

    def test_compara_modelo_so_com_amostra(self):
        def grupo(n):
            return [tentativa("o%d" % i, "verificador", 200000, modelo="opus") for i in range(n)] + \
                   [tentativa("s%d" % i, "verificador", 100000) for i in range(n)]
        self.assertFalse(any("Testar" in d for d in r.recomendar(grupo(4))))
        dica = next(d for d in r.recomendar(grupo(5)) if "Testar" in d)
        self.assertIn("sonnet no lugar de opus", dica)
        self.assertIn("hipótese", dica)

    def test_so_nuvem_e_periodo_fechado(self):
        texto = r.montar([tentativa("a-r1", ambiente="nuvem", tokens_measured={"novos": 90000, "relidos": 2000000}),
                          tentativa("b-r1", ambiente="local"), tentativa("c-r1"),
                          tentativa("d-r1", ambiente="nuvem", dias=-2)], [], SEMANA, AGORA, nuvem=True)
        self.assertIn("1 tentativas em 1 tarefas", texto)
        self.assertIn("1 tentativas do período não dizem", texto)
        self.assertIn("90 mil tokens novos e 2,0 milhões relidos", texto)

    def test_mesma_tentativa_em_dois_lugares_conta_uma_vez(self):
        with tempfile.TemporaryDirectory() as temp:
            tarefas, medicoes = Path(temp) / "tarefas", Path(temp) / "medicoes"
            (tarefas / "t1").mkdir(parents=True)
            medicoes.mkdir()
            (tarefas / "t1/estado.json").write_text(json.dumps({"attempts": {"a": tentativa("a", tokens=None)}}))
            (medicoes / "t1.json").write_text(json.dumps({"attempts": {"a": tentativa("a", tokens=5000)}}))
            todas, ruins = r.carregar(tarefas, medicoes)
        self.assertEqual(([r.gasto(a) for a in todas], ruins), ([5000], []))

    def test_familia_do_modelo(self):
        self.assertEqual(r.modelo({"model": "opus", "model_real": "claude-opus-5-6"}), "opus")
        self.assertEqual(r.modelo({}), "modelo não registrado")
        self.assertEqual(r.mil(10487000), "10,5 milhões")

    def test_interrupcao_e_rodadas(self):
        parada = tentativa("x-r4", status="interrompida", terminal=None, interruption={"reason": "Sem sinal há 1h"})
        dicas = " ".join(r.recomendar([parada, tentativa("y-r1")]))
        self.assertIn("1 de 2 tentativas pararam", dicas)
        self.assertIn("1 delas sem sinal", dicas)
        self.assertIn("4 rodadas", dicas)

    def test_periodo_vazio(self):
        self.assertIn("Nenhuma tentativa", r.montar([], [], SEMANA, AGORA))

    def test_registro_ilegivel_aparece_e_saida_e_privada(self):
        with tempfile.TemporaryDirectory() as temp:
            for nome, corpo in (("boa", json.dumps({"attempts": {"a": tentativa(
                    "a-r1", started_at=dt.datetime.now().astimezone().isoformat())}})), ("ruim", "{")):
                (Path(temp) / "t" / nome).mkdir(parents=True)
                (Path(temp) / "t" / nome / "estado.json").write_text(corpo)
            saida = Path(temp) / "r/rel.md"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(r.main([temp + "/t", "--saida", str(saida)]), 0)
            self.assertIn("fora da conta: ruim", saida.read_text())
            self.assertEqual(saida.stat().st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()
