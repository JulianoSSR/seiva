#!/usr/bin/env python3
"""Busca nas saídas guardadas, retrato de dados sem vazar valor e conta do ganho."""
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import saidas

class Caso(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.t = Path(temp.name)
        (self.t / "saidas").mkdir()

    def arquivo(self, nome, texto):
        p = self.t / nome
        p.write_text(texto)
        return p

    def test_search_ranks_and_caps(self):
        self.arquivo("saidas/20260101-a", "\n".join(["ruído"] * 50 + ["conexão recusada na porta"] + ["ruído"] * 50))
        self.arquivo("saidas/20260102-b", "\n".join("conexao %d %s" % (i, "x" * 300) if i % 10 == 0 else "-" for i in range(500)))
        r = saidas.buscar(self.t, ["CONEXÃO", "porta"])
        self.assertLess(r.index("20260101-a:48-54"), r.index("20260102-b"))
        self.assertLess(len(r), saidas.MAX_BUSCA + 300)
        self.assertIn("nada", saidas.buscar(self.t, ["inexistente"]))

    def test_portrait_never_shows_cell_text(self):
        linhas = ["ana%d;Falsa12345x;1112223334%d;observação da ana;%d,50" % (i, i, i) for i in range(9)]
        p = self.arquivo("c.csv", "usuario;senha;cpf;obs;valor\n" + "\n".join(linhas + ["x;y;1;z;999999,00", "torta;1"]) + "\n")
        r = saidas.dados(p)
        for proibido in ("Falsa", "11122", "ana1", "da ana", "torta"):
            self.assertNotIn(proibido, r)
        self.assertIn("11 registros · 5 colunas", r)
        self.assertIn("número, cerca de 0.5 a 1e+06", r)
        self.assertIn("registros 10", r)
        self.assertIn("diferente: 1 (12)", r)

    def test_file_without_header_does_not_leak_first_row(self):
        r = saidas.dados(self.arquivo("c.csv", "Maria Falsa,11122233344\nJose Falso,55566677788\n"))
        self.assertNotIn("Maria", r)
        self.assertNotIn("111222", r)

    def test_person_as_key_or_header_or_short_number(self):
        for nome, texto in {
            "a.csv": "Maria Souza;Rua das Flores;123.456.789-09\nJoao Lima;Rua B;987.654.321-00\n",
            "b.csv": "joao;Senha@Fraca\nana;Outra!Senha\n",
            "c.csv": "Maria;Cidade Nova\nJoana;Centro\n",
            "d.csv": "matricula;pin\n1;4821\n1;4821\n",
            "e.csv": "12345678909;4821\n12345678909;4821\n",
            "f.json": '{"maria":{"v":1},"123.456.789-09":{"v":2},"(11) 98888-7777":{"v":3}}',
            "g.json": '{"maria":1,"joao":2}',
            "i.json": '[{"maria":1,"joao":3},{"maria":2,"joao":4}]',
            "h.json": '[{"maria":1},{"joao":2}]',
        }.items():
            r = saidas.dados(self.arquivo(nome, texto)).lower()
            for proibido in ("maria", "joao", "123.456", "senha@", "cidade nova", "rua", "4821", "98888", "12345678909"):
                self.assertNotIn(proibido, r, nome)

    def test_header_over_numbers_is_not_a_record(self):
        for texto in ("matricula;turma;nota\n1;a;7\n2;b;8\n", "xis;zeta\n1;a\n2;b\n", "id;Valor (R$);Data\n1;2,50;x\n2;3,50;y\n"):
            r = saidas.dados(self.arquivo("c.csv", texto))
            self.assertIn("2 registros", r)
            self.assertNotIn("misto", r)
            self.assertNotIn("xis", r)

    def test_json_list_and_wrapped(self):
        p = self.arquivo("c.json", '{"ok": true, "itens": [{"status": "erro", "token": "abc123falso", "n": 1}, {"status": "ok", "n": null}]}')
        r = saidas.dados(p)
        self.assertIn("2 registros · 3 colunas", r)
        self.assertNotIn("abc123", r)
        self.assertEqual(2, saidas.main(["dados", str(self.arquivo("r.json", "[1,2]"))]))

    def test_gain(self):
        self.arquivo("saidas/.ganho.tsv", "1000\t100\n3000\t300\n")
        self.assertIn("4000 bytes guardados, 400 devolvidos", saidas.ganho(self.t))
        self.assertIn("90%", saidas.ganho(self.t))

if __name__ == "__main__":
    unittest.main()
