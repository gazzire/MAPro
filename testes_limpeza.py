import csv
import pathlib
import tempfile
import unittest

import mapro_limpeza as m


class Limpeza(unittest.TestCase):
    def test_telefone_e_email(self):
        self.assertEqual(m.telefone("+55 (31) 99999-1234"), "31999991234")
        self.assertEqual(m.telefone("031 3333-4444"), "3133334444")
        for ruim in ("123", "(31) 11111-1111", "31 89999-12345", "", None):
            self.assertIsNone(m.telefone(ruim), ruim)
        self.assertEqual(m.email(" Ana@X.com "), "ana@x.com")
        self.assertIsNone(m.email("ana@x"))

    def test_arquivo(self):
        with tempfile.TemporaryDirectory() as pasta:
            lista = pathlib.Path(pasta, "l.csv")
            lista.write_text("nome;telefone;email\n=A;(31) 99999-1234;contato@a.com\nB;31999991234;\nC;123;\n"
                             "D;;d@bloqueado.com\nE;;\n", encoding="cp1252")
            bloqueio = pathlib.Path(pasta, "n.txt")
            bloqueio.write_text("# pediu\n@bloqueado.com\n", encoding="utf-8")
            self.assertIn("1 na lista limpa", m.arquivo(lista, bloqueio))
            boas = list(csv.DictReader(open(pathlib.Path(pasta, "l.limpa.csv"), encoding="utf-8-sig"), delimiter=";"))
            ruins = list(csv.DictReader(open(pathlib.Path(pasta, "l.recusados.csv"), encoding="utf-8-sig"), delimiter=";"))
            self.assertEqual((boas[0]["nome"], boas[0]["aviso"]), ("'=A", "e-mail de setor"))
            self.assertEqual([r["motivo"] for r in ruins],
                             ["repetido", "contato inválido", "pediu para não ser contatado", "sem contato"])
            with self.assertRaises(ValueError):
                m.arquivo(lista)


if __name__ == "__main__":
    unittest.main()
