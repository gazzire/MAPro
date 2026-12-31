"""Limpa uma lista de contatos em CSV: separa os inválidos, com o motivo, e respeita quem pediu para não ser contatado.

    python mapro_limpeza.py lista.csv [--nao-contatar bloqueio.txt]

Grava lista.limpa.csv e lista.recusados.csv ao lado do original, sem mudar o original.
"""
import argparse
import csv
import io
import pathlib
import re

EMAIL = re.compile(r"^[^@\s,;<>()]+@[^@\s,;<>()]+\.[a-z]{2,}$")
# caixas de setor, não de uma pessoa: ficam, mas marcadas
SETOR = {"contato", "comercial", "vendas", "financeiro", "atendimento", "suporte", "sac", "rh", "adm", "admin",
         "info", "faleconosco", "noreply", "no-reply", "nfe", "fiscal"}


def telefone(texto):
    """Telefone brasileiro só com números (DDD + número), ou None."""
    numeros = re.sub(r"\D", "", texto or "")
    if len(numeros) in (12, 13) and numeros.startswith("55"):
        numeros = numeros[2:]
    numeros = numeros.removeprefix("0")
    if len(numeros) not in (10, 11) or numeros[0] == "0" or numeros[1] == "0" or len(set(numeros[2:])) == 1:
        return None
    return numeros if len(numeros) == 10 or numeros[2] == "9" else None


def email(texto):
    valor = (texto or "").strip().lower()
    return valor if EMAIL.match(valor) and ".." not in valor else None


def bloqueios(texto):
    """Telefones, e-mails e domínios (@exemplo.com) que não podem ser contatados."""
    fora = set()
    for linha in (texto or "").splitlines():
        item = linha.strip().lower()
        if not item or item.startswith("#"):
            continue
        fora.add(item if "@" in item else telefone(item) or item)
    return fora


def _coluna(nomes, *palavras):
    return [n for n in nomes if any(p in (n or "").lower() for p in palavras)]


def limpar(linhas, fora=frozenset()):
    """(limpas, recusadas). Cada recusada leva o motivo."""
    boas, ruins, vistos = [], [], set()
    for linha in linhas:
        fones = _coluna(linha, "telefone", "celular", "whats", "fone", "phone")
        mails = _coluna(linha, "email", "e-mail")
        nova = dict(linha)
        numeros, enderecos = [], []
        for coluna in fones:
            nova[coluna] = telefone(linha[coluna]) or ""
            numeros += [nova[coluna]] if nova[coluna] else []
        for coluna in mails:
            nova[coluna] = email(linha[coluna]) or ""
            enderecos += [nova[coluna]] if nova[coluna] else []
        if fora & set(numeros + enderecos + [e[e.index("@"):] for e in enderecos]):
            ruins.append({**linha, "motivo": "pediu para não ser contatado"})
        elif not numeros and not enderecos:
            tinha = any((linha[c] or "").strip() for c in fones + mails)
            ruins.append({**linha, "motivo": "contato inválido" if tinha else "sem contato"})
        elif vistos & set(numeros + enderecos):
            ruins.append({**linha, "motivo": "repetido"})
        else:
            vistos.update(numeros + enderecos)
            setor = any(e.split("@")[0] in SETOR for e in enderecos)
            nova["aviso"] = "e-mail de setor" if setor else ""
            boas.append(nova)
    return boas, ruins


def _protegido(valor):
    """Planilha não pode rodar como fórmula um texto que veio de fora."""
    return "'" + valor if isinstance(valor, str) and valor.startswith(("=", "+", "-", "@", "\t", "\r")) else valor


def _gravar(caminho, linhas, colunas):
    with open(caminho, "x", encoding="utf-8-sig", newline="") as arquivo:  # não passa por cima de arquivo
        escritor = csv.DictWriter(arquivo, colunas, delimiter=";", extrasaction="ignore")
        escritor.writeheader()
        escritor.writerows({k: _protegido(v) for k, v in linha.items()} for linha in linhas)


def arquivo(caminho, bloqueio=None):
    caminho = pathlib.Path(caminho)
    bruto = caminho.read_bytes()
    try:
        texto = bruto.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = bruto.decode("cp1252")  # CSV salvo pelo Excel
    primeira = texto.split("\n", 1)[0]
    separador = max(";,\t", key=primeira.count)
    leitor = csv.DictReader(io.StringIO(texto), delimiter=separador, restkey="sobra", restval="")
    colunas = leitor.fieldnames or []
    if not _coluna(colunas, "telefone", "celular", "whats", "fone", "phone", "email", "e-mail"):
        raise ValueError("a lista precisa de uma coluna de telefone ou de e-mail")
    fora = bloqueios(pathlib.Path(bloqueio).read_text(encoding="utf-8-sig")) if bloqueio else set()
    boas, ruins = limpar(list(leitor), fora)
    saidas = [caminho.with_name(f"{caminho.stem}.{nome}.csv") for nome in ("limpa", "recusados")]
    if any(s.exists() for s in saidas):
        raise ValueError(f"já existe: {', '.join(s.name for s in saidas if s.exists())}")
    _gravar(saidas[0], boas, colunas + ["aviso"])
    _gravar(saidas[1], ruins, colunas + ["motivo"])
    return f"{len(boas)} na lista limpa ({saidas[0].name}), {len(ruins)} recusados com o motivo ({saidas[1].name})."


def main(argv=None):
    parser = argparse.ArgumentParser(description="Limpa uma lista de contatos em CSV.")
    parser.add_argument("lista")
    parser.add_argument("--nao-contatar", help="um telefone, e-mail ou @domínio por linha")
    args = parser.parse_args(argv)
    try:
        print(arquivo(args.lista, args.nao_contatar))
    except (OSError, ValueError, csv.Error) as erro:
        print(f"Não deu para limpar: {erro}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
