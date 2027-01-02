#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MAPro: Web Scraping no Google Maps com CRM dentro da propria ferramenta.

Uma ferramenta so: voce se situa no estado e na cidade, escolhe o bairro (o recorte
principal, obrigatorio, pode enfileirar varios), o nicho e
o que quer vender. Ela coleta as empresas para a área de escolha e só a
selecionada nasce no CRM, com nota de oportunidade e motivo visível.
Sem planilha no meio, sem
exportar para outro CRM. Tudo local, gratuito, sem chave paga.

Uso:
    python3 gleads.py            liga a tela local em http://127.0.0.1:8765
    python3 gleads.py prova      carrega dados de prova marcados como prova
"""

import csv
from concurrent.futures import ThreadPoolExecutor
import inspect
import html as html_lib
import io
import json
import os
import random
import re
import socket
import sqlite3
import sys
import time
import unicodedata
import urllib.error
import urllib.request
import zipfile
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote_plus, unquote, urlparse

from mapro_crm import ETAPAS, etapa_valida, ids_selecionados, pode_abordar, sinais_da_frente
from mapro_fontes import (URL_BAIRROS_OSM, URL_CEP_VIACEP, URL_CIDADES_IBGE,
                          consulta_bairros_osm, normalizar_bairros_osm,
                          normalizar_cep, normalizar_cidades_ibge, url_cep,
                          url_cidades_ibge)
from mapro_regras import (link_site, problemas_do_site, NAO_E_SITE, SITUACOES_CUIDADO, calcular_nota, cnpj_situacao_cuidado, cnpj_valido,
                          classificar_site, extrair_contatos_do_site,
                          extrair_facebook, formatar_telefone_oficial,
                          link_whatsapp, mascara_cep, mascara_cnpj,
                          parece_celular, sem_acento, situacao_site,
                          so_digitos)

BASE = Path(__file__).resolve().parent
BANCO = BASE / "gleads.db"
PORTA = 8765
VERSAO = "1.3.0"
REPOSITORIO = "https://github.com/gazzire/MAPro"


ESTADOS_BRASIL = [('AC', 'Acre'), ('AL', 'Alagoas'), ('AP', 'Amapá'), ('AM', 'Amazonas'), ('BA', 'Bahia'), ('CE', 'Ceará'), ('DF', 'Distrito Federal'), ('ES', 'Espírito Santo'), ('GO', 'Goiás'), ('MA', 'Maranhão'), ('MT', 'Mato Grosso'), ('MS', 'Mato Grosso do Sul'), ('MG', 'Minas Gerais'), ('PA', 'Pará'), ('PB', 'Paraíba'), ('PR', 'Paraná'), ('PE', 'Pernambuco'), ('PI', 'Piauí'), ('RJ', 'Rio de Janeiro'), ('RN', 'Rio Grande do Norte'), ('RS', 'Rio Grande do Sul'), ('RO', 'Rondônia'), ('RR', 'Roraima'), ('SC', 'Santa Catarina'), ('SP', 'São Paulo'), ('SE', 'Sergipe'), ('TO', 'Tocantins')]

# Escolha em cascata: estado, depois as cidades dele, depois os bairros dela.
# Cidades pela API de Localidades do IBGE, gratuita e sem chave. Bairros pelo
# OpenStreetMap, aberto e gratuito. CEP pelo ViaCEP, gratuito e sem chave,
# como chave de conferencia do lugar, porque na Receita existe bairro com
# nome errado: divergiu, mostra os dois e trabalha com o bairro do CEP,
# sem apagar o bairro da Receita.



def agora():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")






# ---------------------------------------------------------------- banco
def conectar(caminho=None):
    con = sqlite3.connect(caminho or BANCO)
    con.row_factory = sqlite3.Row
    con.execute("""
        CREATE TABLE IF NOT EXISTS empresas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            codigo_lugar TEXT,
            nome TEXT NOT NULL,
            telefone TEXT,
            telefone_digitos TEXT,
            site TEXT,
            tem_site INTEGER DEFAULT 0,
            email TEXT,
            instagram TEXT,
            endereco TEXT,
            categoria TEXT,
            avaliacao REAL,
            qtd_avaliacoes INTEGER,
            link_maps TEXT,
            estado TEXT,
            cidade TEXT,
            bairro TEXT,
            nicho TEXT,
            oferta TEXT,
            nota INTEGER DEFAULT 0,
            motivos TEXT,
            etapa TEXT DEFAULT 'Novo',
            origem TEXT DEFAULT 'Google Maps',
            prova INTEGER DEFAULT 0,
            nao_abordar INTEGER DEFAULT 0,
            proxima_acao TEXT,
            mensagem TEXT,
            coletado_em TEXT,
            criado_em TEXT
        )""")
    colunas = [l[1] for l in con.execute("PRAGMA table_info(empresas)")]
    if "facebook" not in colunas:
        con.execute("ALTER TABLE empresas ADD COLUMN facebook TEXT")
    if "site_problemas" not in colunas:
        con.execute("ALTER TABLE empresas ADD COLUMN site_problemas TEXT")
    for coluna, tipo in (("etiquetas", "TEXT"), ("responsavel", "TEXT"),
                         ("proxima_acao_data", "TEXT"), ("horario", "TEXT"),
                         ("anuncia", "INTEGER"), ("anuncio_texto", "TEXT"),
                         ("cnpj", "TEXT"), ("receita_situacao", "TEXT"),
                         ("receita_dados", "TEXT"), ("receita_consultado_em", "TEXT"),
                         ("receita_mei", "INTEGER"), ("casamento_sugerido", "TEXT"),
                         ("casamento_confianca", "INTEGER"), ("cep", "TEXT"),
                         ("lugar_dados", "TEXT"), ("lugar_conferido", "INTEGER"),
                         ("no_crm", "INTEGER DEFAULT 1")):
        if coluna not in colunas:
            con.execute("ALTER TABLE empresas ADD COLUMN " + coluna + " " + tipo)
    con.execute("""
        CREATE TABLE IF NOT EXISTS modelos_mensagem (
            nicho TEXT PRIMARY KEY, texto TEXT NOT NULL, atualizado_em TEXT
        )""")
    con.execute("CREATE TABLE IF NOT EXISTS ajustes (chave TEXT PRIMARY KEY, valor TEXT)")
    con.execute("""
        CREATE TABLE IF NOT EXISTS lotes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            estado TEXT, cidade TEXT, bairro TEXT, nicho TEXT, oferta TEXT,
            modo TEXT, status TEXT, coletadas INTEGER DEFAULT 0,
            novas INTEGER DEFAULT 0, repetidas INTEGER DEFAULT 0,
            puladas INTEGER DEFAULT 0, motivo TEXT,
            criado_em TEXT, atualizado_em TEXT
        )""")
    con.execute("""
        CREATE TABLE IF NOT EXISTS bases_oficiais (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            setor TEXT NOT NULL, codigo_fonte TEXT NOT NULL, nome TEXT NOT NULL,
            cnpj TEXT, telefone TEXT, email TEXT, endereco TEXT, estado TEXT,
            cidade TEXT, bairro TEXT, grupo TEXT, detalhe TEXT, situacao TEXT,
            fonte TEXT, fonte_data TEXT, importado_em TEXT, dados_json TEXT,
            UNIQUE(setor, codigo_fonte)
        )""")
    con.execute("""
        CREATE TABLE IF NOT EXISTS historico (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            empresa_id INTEGER NOT NULL,
            quando TEXT,
            texto TEXT
        )""")
    con.commit()
    return con


def registrar(con, empresa_id, texto):
    con.execute("INSERT INTO historico (empresa_id, quando, texto) VALUES (?, ?, ?)",
                (empresa_id, agora(), texto))


# ---------------------------------------------------------------- conferencia










# ---------------------------------------------------------------- CNPJ Receita








def _baixar_com_tentativa(url, baixar=None, tentativas=2):
    """Fonte fora do ar não trava: tenta de novo uma vez antes de desistir."""
    ultimo = None
    for tentativa in range(max(1, tentativas)):
        try:
            if baixar is not None:
                return baixar(url)
            pedido = urllib.request.Request(url, headers={"User-Agent": "MAPro/" + VERSAO})
            with urllib.request.urlopen(pedido, timeout=20) as resposta:
                return resposta.read().decode("utf-8")
        except Exception as erro:
            ultimo = erro
            if tentativa + 1 < tentativas:
                time.sleep(0.5)
    raise ultimo


def consultar_cnpj(cnpj, baixar=None):
    """
    Consulta gratuita, sem chave, na BrasilAPI, que serve os dados abertos
    de CNPJ da Receita Federal. Devolve so o necessario para o cartao,
    sem dado de socio e sem CPF. Erro vira aviso honesto, sem inventar.
    """
    d = so_digitos(cnpj)
    if not cnpj_valido(d):
        raise ValueError("CNPJ inválido: confira os números e os dígitos verificadores.")
    url = "https://brasilapi.com.br/api/cnpj/v1/" + d
    try:
        bruto = _baixar_com_tentativa(url, baixar=baixar)
    except Exception as erro:
        raise ValueError("Não deu para consultar a Receita agora (rede ou fonte fora do ar). "
                         "Nada foi inventado, tente de novo daqui a pouco.") from erro
    try:
        dados = json.loads(bruto) if isinstance(bruto, (str, bytes)) else bruto
    except (ValueError, TypeError) as erro:
        raise ValueError("A fonte respondeu de um jeito que não deu para ler. "
                         "Nada foi guardado.") from erro
    if not isinstance(dados, dict) or not dados.get("razao_social"):
        raise ValueError("CNPJ não achado na base aberta da Receita. Confira o número.")
    endereco = ", ".join(x for x in [
        (dados.get("logradouro") or "").title(),
        str(dados.get("numero") or ""),
        (dados.get("complemento") or "").title(),
        (dados.get("bairro") or "").title(),
        (dados.get("municipio") or "").title(),
        dados.get("uf") or "",
        ("CEP " + mascara_cep(dados.get("cep"))) if dados.get("cep") else "",
    ] if x)
    return {
        "cnpj": mascara_cnpj(d),
        "razao_social": dados.get("razao_social") or "",
        "nome_fantasia": dados.get("nome_fantasia") or "",
        "situacao": (dados.get("descricao_situacao_cadastral") or "").upper(),
        "atividade": dados.get("cnae_fiscal_descricao") or "",
        "abertura": dados.get("data_inicio_atividade") or "",
        "porte": dados.get("porte") or "",
        "mei": bool(dados.get("opcao_pelo_mei")),
        "endereco_oficial": endereco,
        "bairro_oficial": (dados.get("bairro") or "").title(),
        "cidade_oficial": (dados.get("municipio") or "").title(),
        "estado_oficial": (dados.get("uf") or "").upper(),
        "cep_oficial": mascara_cep(dados.get("cep")),
        "telefone_oficial": formatar_telefone_oficial(dados.get("ddd_telefone_1")),
        "email_oficial": dados.get("email") or "",
        "fonte": "BrasilAPI, dados abertos de CNPJ da Receita Federal",
    }



















def consultar_cep(cep, baixar=None):
    """Consulta gratuita do CEP. Erro ou nao achado vira aviso, sem inventar."""
    d = so_digitos(cep)
    if len(d) != 8:
        raise ValueError("CEP inválido: são 8 números.")
    try:
        bruto = _baixar_com_tentativa(url_cep(d), baixar=baixar)
        dados = json.loads(bruto) if isinstance(bruto, (str, bytes)) else bruto
    except Exception as erro:
        raise ValueError("Não deu para conferir o CEP agora (rede ou fonte fora do ar). "
                         "Lugar não conferido, nada foi inventado.") from erro
    lugar = normalizar_cep(dados)
    if lugar is None:
        raise ValueError("CEP não achado. Lugar não conferido, confira o número.")
    return lugar


def conferir_lugar_por_cep(bairro_receita, lugar_cep):
    """
    Compara o bairro da Receita com o bairro do CEP. Divergiu, os dois
    ficam rotulados e o bairro de trabalho e o do CEP, sem apagar o outro.
    Sem CEP conferido, lugar nao conferido e o bairro de trabalho nao muda.
    """
    bairro_receita = (bairro_receita or "").strip()
    if not lugar_cep:
        return {"conferido": False, "bairro_receita": bairro_receita,
                "bairro_cep": "", "bairro_trabalho": bairro_receita,
                "divergencia": False, "motivo": "lugar não conferido"}
    bairro_cep = (lugar_cep.get("bairro") or "").strip()
    divergencia = bool(bairro_receita and bairro_cep and
                       sem_acento(bairro_receita) != sem_acento(bairro_cep))
    return {"conferido": True, "bairro_receita": bairro_receita,
            "bairro_cep": bairro_cep,
            "bairro_trabalho": bairro_cep or bairro_receita,
            "divergencia": divergencia,
            "rua": lugar_cep.get("rua") or "", "cidade": lugar_cep.get("cidade") or "",
            "estado": lugar_cep.get("estado") or "", "cep": lugar_cep.get("cep") or "",
            "fonte": lugar_cep.get("fonte") or ""}


def guardar_conferencia_cep(con, empresa_id, baixar=None, cep=None):
    """Confere o lugar da empresa pelo CEP da Receita, guardando os dois bairros."""
    linha = con.execute("SELECT * FROM empresas WHERE id = ?", (empresa_id,)).fetchone()
    if linha is None:
        raise ValueError("Empresa não achada no funil.")
    empresa = dict(linha)
    receita = {}
    if empresa.get("receita_dados"):
        try:
            receita = json.loads(empresa["receita_dados"])
        except (ValueError, TypeError):
            receita = {}
    cep = cep or receita.get("cep_oficial") or empresa.get("cep") or ""
    bairro_receita = receita.get("bairro_oficial") or ""
    lugar = None
    motivo = ""
    if so_digitos(cep):
        try:
            lugar = consultar_cep(cep, baixar=baixar)
        except ValueError as erro:
            motivo = str(erro)
    else:
        motivo = "empresa sem CEP na Receita: lugar não conferido"
    conferencia = conferir_lugar_por_cep(bairro_receita, lugar)
    if motivo and not conferencia["conferido"]:
        conferencia["motivo"] = motivo
    con.execute(
        "UPDATE empresas SET cep = ?, lugar_dados = ?, lugar_conferido = ?, "
        "bairro = ? WHERE id = ?",
        (mascara_cep(cep) if so_digitos(cep) else "",
         json.dumps(conferencia, ensure_ascii=False),
         1 if conferencia["conferido"] else 0,
         conferencia["bairro_trabalho"] or empresa.get("bairro") or "",
         empresa_id))
    if conferencia["divergencia"]:
        registrar(con, empresa_id,
                  "Bairro divergente: Receita diz " + conferencia["bairro_receita"] +
                  ", CEP diz " + conferencia["bairro_cep"] +
                  ". Bairro de trabalho: " + conferencia["bairro_trabalho"] +
                  ", sem apagar o da Receita.")
    elif conferencia["conferido"]:
        registrar(con, empresa_id, "Lugar conferido pelo CEP " +
                  conferencia["cep"] + ": bairro " + conferencia["bairro_cep"] + ".")
    else:
        registrar(con, empresa_id, "Lugar não conferido: " +
                  (conferencia.get("motivo") or "sem CEP") + ".")
    con.commit()
    return conferencia


def guardar_cnpj(con, empresa_id, cnpj, baixar=None):
    """Consulta e guarda o resultado da Receita no cartao da empresa."""
    resultado = consultar_cnpj(cnpj, baixar=baixar)
    linha = con.execute("SELECT * FROM empresas WHERE id = ?", (empresa_id,)).fetchone()
    if linha is None:
        raise ValueError("Empresa não achada no funil.")
    empresa = dict(linha)
    empresa["receita_situacao"] = resultado["situacao"]
    nota, motivos = calcular_nota(empresa)
    con.execute(
        "UPDATE empresas SET cnpj = ?, receita_situacao = ?, receita_dados = ?, "
        "receita_consultado_em = ?, receita_mei = ?, nota = ?, motivos = ? WHERE id = ?",
        (resultado["cnpj"], resultado["situacao"],
         json.dumps(resultado, ensure_ascii=False), agora(),
         1 if resultado.get("mei") else 0, nota,
         ", ".join(motivos), empresa_id))
    registrar(con, empresa_id, "CNPJ " + resultado["cnpj"] + " consultado na Receita: " +
              (resultado["situacao"] or "situação não informada") + ".")
    if resultado["situacao"].upper() != "ATIVA":
        registrar(con, empresa_id, "Saiu do funil: só entra empresa ativa. "
                  "Ficou na lista de fora por situação, com o motivo.")
    con.commit()
    resultado["lugar"] = guardar_conferencia_cep(con, empresa_id, baixar=baixar)
    return resultado


def divergencias_fontes(empresa):
    """Compara a vitrine do Google com o oficial da Receita, sem misturar."""
    bruto = empresa.get("receita_dados")
    if not bruto:
        return []
    try:
        r = json.loads(bruto)
    except (ValueError, TypeError):
        return []
    sinais = []
    tel_google = so_digitos(empresa.get("telefone"))
    tel_receita = so_digitos(r.get("telefone_oficial"))
    if tel_google and tel_receita and tel_google[-10:] != tel_receita[-10:]:
        sinais.append("telefone diferente: Google " + (empresa.get("telefone") or "") +
                      ", Receita " + (r.get("telefone_oficial") or ""))
    end_google = sem_acento(empresa.get("endereco"))
    end_receita = sem_acento(r.get("endereco_oficial"))
    if end_google and end_receita:
        rua_google = end_google.split(",")[0].strip()
        if rua_google and rua_google not in end_receita:
            sinais.append("endereço diferente entre Google e Receita")
    if cnpj_situacao_cuidado(r.get("situacao")):
        sinais.append("situação " + r["situacao"].lower() +
                      " na Receita, com ficha ativa no Google")
    lugar = {}
    if empresa.get("lugar_dados"):
        try:
            lugar = json.loads(empresa["lugar_dados"])
        except (ValueError, TypeError):
            lugar = {}
    if lugar.get("divergencia"):
        sinais.append("bairro diferente: Receita " + (lugar.get("bairro_receita") or "") +
                      ", CEP " + (lugar.get("bairro_cep") or "") +
                      " (bairro de trabalho pelo CEP, sem apagar o da Receita)")
    elif empresa.get("receita_dados") and not lugar.get("conferido"):
        sinais.append("lugar não conferido pelo CEP")
    nome_google = sem_acento(empresa.get("nome")).replace(" (prova)", "")
    nomes_receita = [sem_acento(r.get("nome_fantasia")), sem_acento(r.get("razao_social"))]
    if nome_google and not any(nome_google in n or n in nome_google
                               for n in nomes_receita if n):
        sinais.append("nome da ficha diferente da razão social e do nome fantasia")
    return sinais


SQL_ATIVA = ("(receita_situacao IS NULL OR receita_situacao = '' "
             "OR upper(receita_situacao) = 'ATIVA')")


def empresas_fora_situacao(con):
    """Fora do funil por situacao na Receita, para conferir sem poluir."""
    return con.execute(
        "SELECT * FROM empresas WHERE receita_situacao IS NOT NULL "
        "AND receita_situacao != '' AND upper(receita_situacao) != 'ATIVA' "
        "ORDER BY receita_situacao, nome").fetchall()


def aviso_receita(empresa):
    """Aviso claro quando a situacao na Receita pede cuidado."""
    situacao = (empresa.get("receita_situacao") or "").strip().upper()
    if cnpj_situacao_cuidado(situacao):
        return "Cuidado: CNPJ " + situacao.lower() + " na Receita Federal"
    return ""




def url_mapa_embutido(estado, cidade, bairro):
    """
    Mapa do Google embutido sem chave paga, buscando bairro, cidade e estado.
    E essa busca que faz o Google desenhar o contorno do bairro quando ele
    reconhece o bairro como lugar. Sem chave, não há garantia de contorno
    em todo bairro: a tela declara isso em vez de fingir.
    """
    busca = ", ".join(p for p in [bairro, cidade, estado] if p)
    return "https://www.google.com/maps?q=" + quote_plus(busca) + "&output=embed"


def url_mapa_empresa(empresa):
    """Aponta o mapa embutido para a empresa: endereco, senão nome e bairro."""
    alvo = (empresa.get("endereco") or "").strip()
    if not alvo:
        alvo = ", ".join(p for p in [empresa.get("nome"), empresa.get("bairro"),
                                      empresa.get("cidade"), empresa.get("estado")] if p)
    else:
        alvo = ", ".join(p for p in [alvo, empresa.get("cidade"),
                                      empresa.get("estado")] if p)
    return "https://www.google.com/maps?q=" + quote_plus(alvo) + "&output=embed"


def blocos_empresa(empresa):
    """
    A informacao da empresa separada em blocos rotulados, que e o mais
    importante da tela visual: site, telefone, WhatsApp, midia social,
    e-mail, avaliacao, nota com motivos, etapa e nao abordar.
    """
    codigo_site, rotulo_site = situacao_site(empresa)
    whatsapp = link_whatsapp(empresa.get("telefone"))
    redes = []
    if empresa.get("instagram"):
        redes.append("Instagram " + empresa["instagram"])
    if empresa.get("facebook"):
        redes.append("Facebook " + empresa["facebook"])
    if codigo_site == "so_rede_social" and not redes:
        redes.append(empresa.get("site"))
    avaliacao = empresa.get("avaliacao")
    return [
        ("Site", rotulo_site + (": " + empresa["site"] if empresa.get("site") else "")),
        ("Telefone", empresa.get("telefone") or "não achado"),
        ("WhatsApp", "sim, celular " + empresa["telefone"] if whatsapp
         else "não, telefone fixo ou sem telefone"),
        ("Mídia social", ", ".join(r for r in redes if r) or "não achado"),
        ("E-mail", empresa.get("email") or "não achado"),
        ("Avaliação", (str(avaliacao).replace(".", ",") + " com " +
                       str(empresa.get("qtd_avaliacoes") or 0) + " avaliações")
         if avaliacao is not None else "sem avaliação"),
        ("Nota de oportunidade", str(empresa.get("nota") or 0) + ": " +
         (empresa.get("motivos") or "")),
        ("Horário de funcionamento", empresa.get("horario") or "não mostrado na ficha"),
        ("Anuncia no Google", ("sim, sinal na ficha: " + empresa["anuncio_texto"])
         if empresa.get("anuncia") and empresa.get("anuncio_texto")
         else ("sim, sinal na ficha" if empresa.get("anuncia")
               else "sem sinal na ficha, não inventado")),
        ("Etiquetas", empresa.get("etiquetas") or "nenhuma"),
        ("Responsável", empresa.get("responsavel") or "não definido"),
        ("Próxima ação", (empresa.get("proxima_acao") or "Revisar e abordar") +
         (" em " + empresa["proxima_acao_data"] if empresa.get("proxima_acao_data") else "")),
        ("Etapa no funil", empresa.get("etapa") or "Novo"),
        ("CNPJ na Receita", bloco_receita_texto(empresa)),
        ("Não abordar", "sim, marcado, fica fora de qualquer abordagem"
         if empresa.get("nao_abordar") else "não"),
    ]


def bloco_receita_texto(empresa):
    bruto = empresa.get("receita_dados")
    if not bruto:
        return "ainda não consultado"
    try:
        r = json.loads(bruto)
    except (ValueError, TypeError):
        return "consulta guardada ilegível, consulte de novo"
    partes = [r.get("cnpj") or "", r.get("razao_social") or ""]
    if r.get("nome_fantasia"):
        partes.append("fantasia: " + r["nome_fantasia"])
    if r.get("situacao"):
        partes.append("situação: " + r["situacao"])
    if r.get("atividade"):
        partes.append("atividade: " + r["atividade"])
    if r.get("abertura"):
        partes.append("abertura: " + r["abertura"])
    if r.get("porte"):
        partes.append("porte: " + r["porte"])
    if r.get("endereco_oficial"):
        partes.append("endereço oficial: " + r["endereco_oficial"])
    if r.get("bairro_oficial"):
        partes.append("bairro na Receita: " + r["bairro_oficial"])
    lugar = {}
    if empresa.get("lugar_dados"):
        try:
            lugar = json.loads(empresa["lugar_dados"])
        except (ValueError, TypeError):
            lugar = {}
    if lugar.get("conferido"):
        partes.append("bairro pelo CEP: " + (lugar.get("bairro_cep") or "") +
                      " (bairro de trabalho)")
        if lugar.get("divergencia"):
            partes.append("bairro divergente entre Receita e CEP, os dois guardados")
    else:
        partes.append("lugar não conferido pelo CEP")
    if r.get("telefone_oficial"):
        partes.append("telefone oficial: " + r["telefone_oficial"])
    if r.get("email_oficial"):
        partes.append("e-mail oficial: " + r["email_oficial"])
    return " | ".join(x for x in partes if x)




MODELOS_PADRAO = (
    ("posto bandeira branca", "Olá, tudo bem? {apresentacao}Vi o {nome} em {bairro}, {cidade}. Como posto de bandeira branca, vocês decidem sozinhos, sem matriz mandando, e é aí que presença no Google vira cliente na bomba e na loja. Trabalho com {oferta} e posso mostrar uma ideia pronta, sem compromisso. Posso te mandar aqui?"),
    ("posto", "Olá, tudo bem? {apresentacao}Vi o {nome} em {bairro}, {cidade}. Trabalho com {oferta} para postos e posso mostrar uma ideia pronta para o motorista da região encontrar vocês primeiro no Google, sem compromisso. Posso te mandar aqui?"),
    ("escola particular", "Olá, tudo bem? {apresentacao}Vi a {nome} em {bairro}, {cidade}. Época de matrícula se ganha na busca dos pais no Google. Trabalho com {oferta} para escolas particulares e posso mostrar uma ideia pronta, sem compromisso. Posso te mandar aqui?"),
    ("escola", "Olá, tudo bem? {apresentacao}Vi a {nome} em {bairro}, {cidade}. Trabalho com {oferta} para escolas e posso mostrar uma ideia pronta, sem compromisso. Posso te mandar aqui?"),
    ("hospital filantrópico", "Olá, tudo bem? {apresentacao}Vi o {nome} em {bairro}, {cidade}. Hospital filantrópico vive de confiança e de ser encontrado por quem precisa. Trabalho com {oferta} e posso mostrar uma ideia pronta, sem compromisso. Posso te mandar aqui?"),
    ("hospital", "Olá, tudo bem? {apresentacao}Vi o {nome} em {bairro}, {cidade}. Trabalho com {oferta} para hospitais e posso mostrar uma ideia pronta, sem compromisso. Posso te mandar aqui?"),
    ("clínica", "Olá, tudo bem? {apresentacao}Vi a {nome} no Google Maps, em {bairro}, {cidade}. Trabalho com {oferta} para clínicas e posso mostrar uma ideia pronta para vocês captarem mais pacientes pelo Google, sem compromisso. Posso te mandar aqui?"),
    ("barbearia", "Olá, tudo bem? {apresentacao}Vi a {nome} no Google Maps, em {bairro}, {cidade}. Trabalho com {oferta} para barbearias e posso mostrar uma ideia pronta para encher mais a agenda pelo Google, sem compromisso. Posso te mandar aqui?"),
    ("restaurante", "Olá, tudo bem? {apresentacao}Vi o {nome} no Google Maps, em {bairro}, {cidade}. Trabalho com {oferta} para restaurantes e posso mostrar uma ideia pronta para trazer mais clientes pelo Google, sem compromisso. Posso te mandar aqui?"),
    ("loja", "Olá, tudo bem? {apresentacao}Vi a {nome} no Google Maps, em {bairro}, {cidade}. Trabalho com {oferta} para lojas e posso mostrar uma ideia pronta para vender mais para quem busca no bairro, sem compromisso. Posso te mandar aqui?"),
)
MODELO_GERAL = ("Olá, tudo bem? {apresentacao}Vi a {nome} no Google Maps, "
                "em {bairro}, {cidade}. Trabalho com {oferta} e posso te mostrar "
                "uma ideia pronta, sem compromisso. Posso te mandar aqui?")


def modelo_padrao_para_nicho(nicho):
    alvo = sem_acento(nicho)
    for chave, texto in MODELOS_PADRAO:
        if sem_acento(chave) in alvo:
            return texto
    return MODELO_GERAL


def modelo_para_nicho(con, nicho):
    """Modelo editável salvo pela pessoa, senão o modelo padrão do nicho."""
    if con is not None:
        linha = con.execute("SELECT texto FROM modelos_mensagem WHERE lower(nicho) = lower(?)",
                            (nicho or "",)).fetchone()
        if linha:
            return linha["texto"]
    return modelo_padrao_para_nicho(nicho)


def salvar_modelo(con, nicho, texto):
    if not (nicho or "").strip() or not (texto or "").strip():
        raise ValueError("Modelo precisa de nicho e texto preenchidos.")
    con.execute("INSERT INTO modelos_mensagem (nicho, texto, atualizado_em) VALUES (?, ?, ?) "
                "ON CONFLICT(nicho) DO UPDATE SET texto = excluded.texto, "
                "atualizado_em = excluded.atualizado_em",
                (nicho.strip(), texto.strip(), agora()))
    con.commit()
    return texto.strip()


def salvar_apresentacao(con, texto):
    """Como a pessoa se apresenta nas mensagens. Vazio apaga."""
    texto = " ".join((texto or "").split())[:120]
    con.execute("INSERT INTO ajustes (chave, valor) VALUES ('apresentacao', ?) "
                "ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor", (texto,))
    con.commit()
    return texto


def ler_apresentacao(con):
    linha = con.execute("SELECT valor FROM ajustes WHERE chave = 'apresentacao'").fetchone()
    return linha["valor"] if linha else ""


def preparar_mensagem(empresa, oferta, modelo=None, nicho="", bairro="", cidade="",
                      apresentacao=""):
    """Texto de abordagem para revisão manual. Nunca sai sozinho."""
    nome = empresa.get("nome") or "sua empresa"
    texto = modelo or modelo_padrao_para_nicho(nicho or empresa.get("nicho"))
    quem = (apresentacao or "").strip().rstrip(" .!")
    return (texto.replace("{apresentacao}", quem + ". " if quem else "")
            .replace("{nome}", nome)
            .replace("{nicho}", nicho or empresa.get("nicho") or "")
            .replace("{oferta}", oferta or "site e marketing para empresas locais")
            .replace("{bairro}", bairro or empresa.get("bairro") or "")
            .replace("{cidade}", cidade or empresa.get("cidade") or ""))


# ---------------------------------------------------------------- entrada no funil
def ja_existe(con, empresa):
    codigo = (empresa.get("codigo_lugar") or "").strip()
    if codigo:
        linha = con.execute("SELECT id FROM empresas WHERE codigo_lugar = ?", (codigo,)).fetchone()
        if linha:
            return linha["id"]
    digitos = so_digitos(empresa.get("telefone"))
    if digitos:
        linha = con.execute(
            "SELECT id FROM empresas WHERE telefone_digitos = ? AND telefone_digitos != ''",
            (digitos,)).fetchone()
        if linha:
            return linha["id"]
    return None


def entrar_no_funil(con, empresa, estado, cidade, bairro, nicho, oferta, prova=False,
                    direto_crm=False):
    """
    Cria o cartao na area de escolha. So nasce no funil do CRM quem a
    pessoa selecionar e enviar, ou quem entrar direto com direto_crm.
    Devolve (id, criado).
    Repetido pelo código do lugar ou pelo telefone nao duplica:
    so registra no historico que apareceu de novo no garimpo.
    """
    existente = ja_existe(con, empresa)
    if existente:
        registrar(con, existente,
                  "Apareceu de novo na consulta de " + nicho + " em " +
                  ", ".join(p for p in [bairro, cidade, estado] if p) +
                  ". Não duplicou.")
        con.commit()
        return existente, False

    tem_site, instagram_do_link = classificar_site(empresa.get("site"))
    empresa = dict(empresa)
    empresa["tem_site"] = 1 if tem_site else 0
    if not empresa.get("instagram") and instagram_do_link:
        empresa["instagram"] = instagram_do_link
    if not empresa.get("facebook"):
        empresa["facebook"] = extrair_facebook(empresa.get("site"))
    nota, motivos = calcular_nota(empresa)
    empresa["motivos"] = ", ".join(motivos)
    mensagem = preparar_mensagem(empresa, oferta, modelo=modelo_para_nicho(con, nicho), nicho=nicho, bairro=bairro, cidade=cidade,
                                 apresentacao=ler_apresentacao(con))

    cur = con.execute("""
        INSERT INTO empresas (codigo_lugar, nome, telefone, telefone_digitos, site,
            tem_site, email, instagram, facebook, endereco, categoria, avaliacao, qtd_avaliacoes,
            link_maps, estado, cidade, bairro, nicho, oferta, nota, motivos, etapa,
            origem, prova, nao_abordar, proxima_acao, mensagem, coletado_em, criado_em,
            etiquetas, responsavel, proxima_acao_data, horario, anuncia, anuncio_texto, no_crm, site_problemas)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Novo',
            ?, ?, 0, 'Revisar e abordar', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (empresa.get("codigo_lugar"), empresa.get("nome"), empresa.get("telefone"),
         so_digitos(empresa.get("telefone")), empresa.get("site"), empresa["tem_site"],
         empresa.get("email"), empresa.get("instagram"), empresa.get("facebook"),
         empresa.get("endereco"),
         empresa.get("categoria"), empresa.get("avaliacao"), empresa.get("qtd_avaliacoes"),
         empresa.get("link_maps"), estado, cidade, bairro or "", nicho, oferta,
         nota, empresa["motivos"],
         "Prova (dados de exemplo)" if prova else (empresa.get("origem") or "Google Maps"),
         1 if prova else 0, mensagem, agora(), agora(),
         empresa.get("etiquetas"), empresa.get("responsavel"),
         empresa.get("proxima_acao_data"), empresa.get("horario"),
         empresa.get("anuncia"), empresa.get("anuncio_texto"), 1 if direto_crm else 0, empresa.get("site_problemas")))
    empresa_id = cur.lastrowid
    registrar(con, empresa_id,
              "Entrou na área de escolha pela consulta de " + nicho + " em " +
              ", ".join(p for p in [bairro, cidade, estado] if p) +
              ". Nota " + str(nota) + ": " + empresa["motivos"] + ".")
    con.commit()
    return empresa_id, True


def enviar_selecionadas_crm(con, ids):
    """So o selecionado nasce no funil. Ja no CRM nao duplica."""
    enviadas = ja_estavam = 0
    for empresa_id in ids_selecionados(ids):
        linha = con.execute("SELECT no_crm FROM empresas WHERE id = ?",
                            (empresa_id,)).fetchone()
        if linha is None:
            continue
        if linha["no_crm"]:
            ja_estavam += 1
            continue
        con.execute("UPDATE empresas SET no_crm = 1 WHERE id = ?", (empresa_id,))
        registrar(con, empresa_id, "Selecionada e enviada para o CRM: nasceu no funil.")
        enviadas += 1
    con.commit()
    return {"enviadas": enviadas, "ja_estavam": ja_estavam}


def mudar_etapa(con, empresa_id, nova_etapa):
    if not etapa_valida(nova_etapa):
        raise ValueError("Etapa desconhecida: " + str(nova_etapa))
    linha = con.execute("SELECT etapa, nome FROM empresas WHERE id = ?", (empresa_id,)).fetchone()
    if not linha:
        raise ValueError("Empresa não encontrada")
    con.execute("UPDATE empresas SET etapa = ? WHERE id = ?", (nova_etapa, empresa_id))
    registrar(con, empresa_id, "Mudou de " + linha["etapa"] + " para " + nova_etapa + ".")
    con.commit()
    return linha["etapa"]


def marcar_nao_abordar(con, empresa_id, marcado=True):
    con.execute("UPDATE empresas SET nao_abordar = ? WHERE id = ?",
                (1 if marcado else 0, empresa_id))
    registrar(con, empresa_id,
              "Marcado: não abordar. Fica fora de qualquer abordagem." if marcado
              else "Marca de não abordar retirada.")
    con.commit()


def lista_para_abordar(con):
    """Quem pode receber abordagem revisada: nunca quem esta marcado."""
    return con.execute(
        "SELECT * FROM empresas WHERE nao_abordar = 0 AND no_crm = 1 AND " + SQL_ATIVA +
        " AND etapa IN ('Novo', 'Qualificado') "
        "ORDER BY nota DESC").fetchall()


def filtrar_funil(con, estado="", cidade="", bairro="", nicho="", busca="",
                  etapa="", situacao_site_filtro="", avaliacao_max=None,
                  nota_min=None, etiqueta="", responsavel="", porte_filtro="",
                  instagram_filtro="", whatsapp_filtro=""):
    """Filtros combinados: localização, nicho, busca, etapa, site, avaliação,
    nota, etiqueta e responsável. Tudo junto, do jeito que a pessoa montar."""
    sql = "SELECT * FROM empresas WHERE " + SQL_ATIVA
    params = []
    for campo, valor in (("estado", estado), ("cidade", cidade), ("bairro", bairro),
                         ("nicho", nicho), ("etapa", etapa), ("responsavel", responsavel)):
        if valor:
            sql += " AND lower(" + campo + ") = lower(?)"
            params.append(valor)
    if busca:
        digitos = so_digitos(busca)
        if digitos:
            sql += " AND (lower(nome) LIKE lower(?) OR telefone_digitos LIKE ?)"
            params.extend(["%" + busca + "%", "%" + digitos + "%"])
        else:
            sql += " AND lower(nome) LIKE lower(?)"
            params.append("%" + busca + "%")
    if situacao_site_filtro == "sem_site":
        sql += " AND tem_site = 0 AND (site IS NULL OR site = '')"
    elif situacao_site_filtro == "so_rede_social":
        sql += " AND tem_site = 0 AND site IS NOT NULL AND site != ''"
    elif situacao_site_filtro == "tem_site":
        sql += " AND tem_site = 1"
    if avaliacao_max not in (None, ""):
        sql += " AND avaliacao IS NOT NULL AND avaliacao <= ?"
        params.append(float(str(avaliacao_max).replace(",", ".")))
    if nota_min not in (None, ""):
        sql += " AND nota >= ?"
        params.append(int(nota_min))
    if instagram_filtro == "tem":
        sql += " AND instagram IS NOT NULL AND instagram != ''"
    elif instagram_filtro == "nao":
        sql += " AND (instagram IS NULL OR instagram = '')"
    if whatsapp_filtro in ("tem", "nao"):
        ids = [l["id"] for l in con.execute("SELECT id, telefone FROM empresas")
               if parece_celular(l["telefone"]) == (whatsapp_filtro == "tem")]
        sql += " AND id IN (" + (",".join(str(i) for i in ids) or "0") + ")"
    if porte_filtro == "mei":
        sql += " AND receita_mei = 1"
    elif porte_filtro == "empresa":
        sql += " AND receita_mei = 0"
    elif porte_filtro == "nao_conferido":
        sql += " AND receita_mei IS NULL"
    if etiqueta:
        sql += " AND lower(etiquetas) LIKE lower(?)"
        params.append("%" + etiqueta + "%")
    sql += " ORDER BY nota DESC, nome"
    return con.execute(sql, params).fetchall()


def definir_retorno(con, empresa_id, acao, data_retorno):
    """Agenda de retorno: próxima ação com data, registrada no histórico."""
    try:
        dia = date.fromisoformat((data_retorno or "").strip())
    except ValueError:
        raise ValueError("Data do retorno precisa estar no formato ano-mês-dia, por exemplo 2026-12-30.")
    con.execute("UPDATE empresas SET proxima_acao = ?, proxima_acao_data = ? WHERE id = ?",
                ((acao or "Retornar contato").strip(), dia.isoformat(), empresa_id))
    registrar(con, empresa_id, "Retorno agendado para " + dia.isoformat() +
              ": " + (acao or "Retornar contato").strip() + ".")
    con.commit()
    return dia.isoformat()


def agenda_retornos(con, hoje=None):
    """Lista do dia, atrasadas e próximas. Cliente e descartado ficam fora."""
    hoje = hoje or date.today()
    linhas = con.execute(
        "SELECT * FROM empresas WHERE no_crm = 1 AND " + SQL_ATIVA +
        " AND proxima_acao_data IS NOT NULL "
        "AND proxima_acao_data != '' AND etapa NOT IN ('Cliente', 'Descartado') "
        "ORDER BY proxima_acao_data, nota DESC").fetchall()
    agenda = {"atrasadas": [], "hoje": [], "proximas": []}
    for linha in linhas:
        dia = date.fromisoformat(linha["proxima_acao_data"])
        chave = "atrasadas" if dia < hoje else ("hoje" if dia == hoje else "proximas")
        agenda[chave].append(linha)
    return agenda


def definir_etiquetas_responsavel(con, empresa_id, etiquetas, responsavel):
    con.execute("UPDATE empresas SET etiquetas = ?, responsavel = ? WHERE id = ?",
                ((etiquetas or "").strip() or None,
                 (responsavel or "").strip() or None, empresa_id))
    registrar(con, empresa_id, "Etiquetas: " + ((etiquetas or "").strip() or "nenhuma") +
              ". Responsável: " + ((responsavel or "").strip() or "não definido") + ".")
    con.commit()


def relatorio(con):
    """Relatório simples do funil, contado direto do banco."""
    def conta(sql, params=()):
        return con.execute(sql, params).fetchone()["c"]
    por_bairro = [dict(l) for l in con.execute(
        "SELECT bairro, COUNT(*) total FROM empresas WHERE no_crm = 1 AND " + SQL_ATIVA +
        " GROUP BY bairro ORDER BY total DESC, bairro")]
    por_nicho = [dict(l) for l in con.execute(
        "SELECT nicho, COUNT(*) total FROM empresas WHERE no_crm = 1 AND " + SQL_ATIVA +
        " GROUP BY nicho ORDER BY total DESC, nicho")]
    rende = con.execute(
        "SELECT bairro, COUNT(*) total, "
        "SUM(CASE WHEN etapa = 'Cliente' THEN 1 ELSE 0 END) clientes, "
        "SUM(CASE WHEN etapa IN ('Respondeu', 'Reunião', 'Cliente') THEN 1 ELSE 0 END) responderam "
        "FROM empresas WHERE no_crm = 1 AND " + SQL_ATIVA +
        " GROUP BY bairro ORDER BY clientes DESC, responderam DESC, total DESC LIMIT 1").fetchone()
    return {
        "total": conta("SELECT COUNT(*) c FROM empresas WHERE no_crm = 1 AND " + SQL_ATIVA),
        "fora_situacao": conta(
            "SELECT COUNT(*) c FROM empresas WHERE receita_situacao IS NOT NULL "
            "AND receita_situacao != '' AND upper(receita_situacao) != 'ATIVA'"),
        "mei": conta("SELECT COUNT(*) c FROM empresas WHERE no_crm = 1 AND " + SQL_ATIVA +
                     " AND receita_mei = 1"),
        "empresa": conta("SELECT COUNT(*) c FROM empresas WHERE no_crm = 1 AND " + SQL_ATIVA +
                         " AND receita_mei = 0"),
        "nao_conferidas": conta(
            "SELECT COUNT(*) c FROM empresas WHERE no_crm = 1 AND " + SQL_ATIVA +
            " AND (receita_situacao IS NULL OR receita_situacao = '')"),
        "por_bairro": por_bairro,
        "por_nicho": por_nicho,
        "sem_site": conta("SELECT COUNT(*) c FROM empresas WHERE no_crm = 1 AND " + SQL_ATIVA + " AND tem_site = 0"),
        "abordadas": conta("SELECT COUNT(*) c FROM empresas WHERE no_crm = 1 AND etapa IN "
                           "('Abordado', 'Respondeu', 'Reunião', 'Cliente')"),
        "responderam": conta("SELECT COUNT(*) c FROM empresas WHERE no_crm = 1 AND etapa IN "
                             "('Respondeu', 'Reunião', 'Cliente')"),
        "clientes": conta("SELECT COUNT(*) c FROM empresas WHERE no_crm = 1 AND " + SQL_ATIVA + " AND etapa = 'Cliente'"),
        "bairro_que_mais_rende": dict(rende) if rende else None,
    }


ALIASES_IMPORTACAO = {
    "nome": "nome", "empresa": "nome", "telefone": "telefone", "celular": "telefone",
    "site": "site", "email": "email", "e-mail": "email", "instagram": "instagram",
    "facebook": "facebook", "endereco": "endereco", "endereço": "endereco",
    "categoria": "categoria", "avaliacao": "avaliacao", "avaliação": "avaliacao",
    "qtd_avaliacoes": "qtd_avaliacoes", "quantidade de avaliações": "qtd_avaliacoes",
    "codigo_lugar": "codigo_lugar", "estado": "estado", "cidade": "cidade",
    "bairro": "bairro", "nicho": "nicho", "etapa": "etapa",
    "etapa no funil": "etapa", "etiquetas": "etiquetas", "responsavel": "responsavel",
    "responsável": "responsavel", "proxima_acao_data": "proxima_acao_data",
    "horario": "horario", "horário": "horario",
}


def importar_planilha(con, conteudo, estado="", cidade="", bairro="", nicho="", oferta=""):
    """
    Importa lista existente em arquivo de planilha texto, separado por ponto
    e vírgula ou vírgula. Sem duplicar: vale a trava de código e telefone.
    """
    if isinstance(conteudo, bytes):
        conteudo = conteudo.decode("utf-8-sig", "ignore")
    texto = (conteudo or "").lstrip("\ufeff").strip()
    if not texto:
        raise ValueError("Arquivo de importação vazio.")
    primeira = texto.splitlines()[0]
    delimitador = ";" if primeira.count(";") >= primeira.count(",") else ","
    leitor = csv.DictReader(io.StringIO(texto), delimiter=delimitador)
    novas = repetidas = ignoradas = 0
    for linha in leitor:
        empresa = {}
        for chave, valor in linha.items():
            campo = ALIASES_IMPORTACAO.get(sem_acento(chave).replace("_", " ").strip()) or \
                ALIASES_IMPORTACAO.get((chave or "").strip().lower())
            if campo and valor not in (None, ""):
                empresa[campo] = valor.strip() if isinstance(valor, str) else valor
        if not empresa.get("nome"):
            ignoradas += 1
            continue
        for campo in ("avaliacao",):
            if empresa.get(campo):
                try:
                    empresa[campo] = float(str(empresa[campo]).replace(",", "."))
                except ValueError:
                    empresa[campo] = None
        if empresa.get("qtd_avaliacoes"):
            try:
                empresa["qtd_avaliacoes"] = int(re.sub(r"\D", "", str(empresa["qtd_avaliacoes"])) or 0)
            except ValueError:
                empresa["qtd_avaliacoes"] = None
        etapa = empresa.pop("etapa", None)
        empresa_id, criado = entrar_no_funil(
            con, empresa, empresa.get("estado") or estado,
            empresa.get("cidade") or cidade, empresa.get("bairro") or bairro,
            empresa.get("nicho") or nicho, oferta)
        if criado:
            novas += 1
            if etapa in ETAPAS and etapa != "Novo":
                mudar_etapa(con, empresa_id, etapa)
        else:
            repetidas += 1
    return {"novas": novas, "repetidas": repetidas, "ignoradas": ignoradas}


# ---------------------------------------------------------------- bases oficiais
# Tres listas separadas, nunca misturadas, cada uma com sua fonte oficial:
# postos pela ANP, escolas pelo Inep, hospitais pelo CNES. A base nacional e
# grande demais para a pagina: o aplicativo local baixa, fatia por estado e
# cidade e guarda local. A pagina importa o arquivo fatiado.
SETORES_OFICIAIS = {
    "postos": {
        "rotulo": "Postos de gasolina",
        "fonte": "ANP, dados cadastrais dos revendedores varejistas de combustíveis automotivos",
        "pagina": "https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/dados-cadastrais-dos-revendedores-varejistas-de-combustiveis-automotivos",
        "nicho": "posto de gasolina",
        "grupos": ["Bandeira branca", "Vibra", "Ipiranga", "Raízen", "Outras bandeiras"],
    },
    "escolas": {
        "rotulo": "Escolas",
        "fonte": "Inep, Censo Escolar da Educação Básica e Catálogo de Escolas",
        "pagina": "https://www.gov.br/inep/pt-br/acesso-a-informacao/dados-abertos/inep-data/catalogo-de-escolas",
        "nicho": "escola",
        "grupos": ["Pública municipal", "Pública estadual", "Pública federal", "Particular"],
    },
    "dentistas": {
        "rotulo": "Dentistas e clínicas odontológicas",
        "fonte": "CRO-MG e EPAO, registro de clínicas, mais CNES odontologia, dado de terceiros separado do Google",
        "pagina": "https://cro.mg/consultainscricao",
        "nicho": "dentista",
        "grupos": ["EPAO CRO-MG", "CNES odontologia"],
    },
    "hospitais": {
        "rotulo": "Hospitais",
        "fonte": "CNES, Ministério da Saúde, dados abertos de hospitais e leitos",
        "pagina": "https://dadosabertos.saude.gov.br/dataset?tags=CNES",
        "nicho": "hospital",
        "grupos": ["Público", "Filantrópico", "Particular"],
    },
}

# Conselho por nicho: so entra com fonte oficial gratuita. Dentista ativo
# com CRO-MG, EPAO e CNES. Os demais ficam no desenho ate a fonte abrir.
CONSELHOS_POR_NICHO = {
    "dentista": {"conselho": "CRO", "registro_clinica": "EPAO",
                 "base_saude": "CNES", "ativo": True},
    "clínica odontológica": {"conselho": "CRO", "registro_clinica": "EPAO",
                             "base_saude": "CNES", "ativo": True},
    "médico": {"conselho": "CRM", "base_saude": "CNES", "ativo": False},
    "advocacia": {"conselho": "OAB", "ativo": False},
    "contabilidade": {"conselho": "CRC", "ativo": False},
    "arquitetura": {"conselho": "CAU", "ativo": False},
    "engenharia": {"conselho": "CREA", "ativo": False},
}


def classificar_bandeira(valor):
    """Bandeira branca e categoria propria, nunca misturada com distribuidora."""
    texto = sem_acento(valor)
    if not texto or "branca" in texto or texto in ("sem bandeira", "independente"):
        return "Bandeira branca"
    if "vibra" in texto or "petrobras" in texto:
        return "Vibra"
    if "ipiranga" in texto:
        return "Ipiranga"
    if "raizen" in texto or "shell" in texto:
        return "Raízen"
    return "Outras bandeiras"


def classificar_escola(valor):
    """Dependencia do Inep: 1 federal, 2 estadual, 3 municipal, 4 privada."""
    texto = sem_acento(valor)
    if texto in ("1", "federal") or "federal" in texto:
        return "Pública federal"
    if texto in ("2", "estadual") or "estadual" in texto:
        return "Pública estadual"
    if texto in ("3", "municipal") or "municipal" in texto:
        return "Pública municipal"
    return "Particular"


def classificar_hospital(valor):
    texto = sem_acento(valor)
    if "filantrop" in texto:
        return "Filantrópico"
    if "public" in texto:
        return "Público"
    return "Particular"


def _campo(linha, *nomes):
    for nome in nomes:
        for chave, valor in linha.items():
            if sem_acento(chave).replace(" ", "_") == sem_acento(nome).replace(" ", "_"):
                if valor is not None and str(valor).strip() != "":
                    return str(valor).strip()
    return ""


def _numero(valor):
    try:
        return int(float(str(valor).replace(",", ".")))
    except (TypeError, ValueError):
        return 0


def normalizar_item_oficial(setor, linha):
    """Uma linha da fonte oficial vira item separado, com fonte rotulada."""
    if setor == "postos":
        bandeira = _campo(linha, "distribuidora", "bandeira", "marca")
        return {
            "codigo_fonte": _campo(linha, "codigoSIMP", "codigo_simp", "cnpj"),
            "nome": _campo(linha, "razaoSocial", "razao_social", "nome", "nome_fantasia"),
            "cnpj": so_digitos(_campo(linha, "cnpj")),
            "telefone": _campo(linha, "telefone"),
            "email": _campo(linha, "email", "e-mail"),
            "endereco": ", ".join(p for p in [_campo(linha, "endereco", "logradouro"),
                                              _campo(linha, "complemento")] if p),
            "estado": _campo(linha, "uf", "estado").upper(),
            "cidade": _campo(linha, "municipio", "cidade").title(),
            "bairro": _campo(linha, "bairro").title(),
            "grupo": classificar_bandeira(bandeira),
            "detalhe": "Bandeira: " + (bandeira.title() if bandeira else "branca") +
                       " | Atividade na Receita: 4731-8/00, comércio varejista de combustíveis",
            "situacao": "ativa",
        }
    if setor == "escolas":
        etapas = []
        for rotulo, campos in (("Educação infantil", ("IN_INF", "educacao_infantil")),
                               ("Ensino fundamental", ("IN_FUND", "ensino_fundamental")),
                               ("Ensino médio", ("IN_MED", "ensino_medio")),
                               ("EJA", ("IN_EJA", "eja"))):
            if any(_campo(linha, c) in ("1", "sim", "Sim") for c in campos):
                etapas.append(rotulo)
        etapa_texto = _campo(linha, "etapa", "etapas", "etapa_ensino")
        if etapa_texto and etapa_texto not in etapas:
            etapas.append(etapa_texto)
        situacao = _campo(linha, "TP_SITUACAO_FUNCIONAMENTO", "situacao", "situacao_funcionamento")
        ativa = situacao in ("", "1") or "ativ" in sem_acento(situacao) or "funcionamento" in sem_acento(situacao)
        endereco = ", ".join(p for p in [_campo(linha, "DS_ENDERECO", "endereco", "logradouro"),
                                         _campo(linha, "NU_ENDERECO", "numero")] if p)
        return {
            "codigo_fonte": _campo(linha, "CO_ENTIDADE", "codigo_inep", "codigo"),
            "nome": _campo(linha, "NO_ENTIDADE", "nome", "nome_escola").title(),
            "cnpj": so_digitos(_campo(linha, "cnpj")),
            "telefone": _campo(linha, "NU_TELEFONE", "telefone"),
            "email": _campo(linha, "email", "e-mail"),
            "endereco": endereco.title(),
            "estado": _campo(linha, "SG_UF", "uf", "estado").upper(),
            "cidade": _campo(linha, "NO_MUNICIPIO", "municipio", "cidade").title(),
            "bairro": _campo(linha, "NO_BAIRRO", "bairro").title(),
            "grupo": classificar_escola(_campo(
                linha, "TP_DEPENDENCIA", "dependencia", "dependencia_administrativa",
                "categoria_administrativa", "rede")),
            "detalhe": "Etapas: " + (", ".join(etapas) if etapas else "não informada na base"),
            "situacao": "ativa" if ativa else "paralisada",
        }
    if setor == "dentistas":
        epao = _campo(linha, "epao", "numero_epao", "registro_epao", "inscricao_epao")
        cro = _campo(linha, "cro", "numero_cro", "inscricao", "registro_cro")
        cnes = _campo(linha, "CNES", "codigo_cnes")
        situacao = _campo(linha, "situacao", "situacao_inscricao", "status")
        motivo = _campo(linha, "MOTIVO_DESABILITACAO", "motivo_desabilitacao")
        sit = sem_acento(situacao)
        ativa = not motivo and (not sit or sit.startswith("ativ")
                                or sit.startswith("regular"))
        endereco = ", ".join(x for x in [_campo(linha, "NO_LOGRADOURO", "endereco", "logradouro"),
                                         _campo(linha, "NU_ENDERECO", "numero")] if x)
        return {
            "codigo_fonte": epao or cnes or cro or _campo(linha, "codigo"),
            "nome": _campo(linha, "NOME_ESTABELECIMENTO", "nome", "nome_fantasia",
                           "razao_social", "profissional").title(),
            "cnpj": so_digitos(_campo(linha, "cnpj", "NU_CNPJ")),
            "telefone": _campo(linha, "NU_TELEFONE", "telefone"),
            "email": _campo(linha, "NO_EMAIL", "email", "e-mail"),
            "endereco": endereco.title(),
            "estado": _campo(linha, "UF", "estado", "SG_UF").upper() or "MG",
            "cidade": _campo(linha, "MUNICIPIO", "cidade", "NO_MUNICIPIO").title(),
            "bairro": _campo(linha, "NO_BAIRRO", "bairro").title(),
            "grupo": "EPAO CRO-MG" if (epao or cro) else "CNES odontologia",
            "detalhe": " | ".join(x for x in [
                ("EPAO: " + epao) if epao else "",
                ("CRO: " + cro) if cro else "",
                ("CNES: " + cnes) if cnes else "",
                ("Responsável técnico: " + _campo(linha, "responsavel_tecnico", "rt").title())
                if _campo(linha, "responsavel_tecnico", "rt") else "",
                "dado de terceiros, separado do Google"] if x),
            "situacao": "ativa" if ativa else "inativa",
        }
    leitos = _numero(_campo(linha, "LEITOS_EXISTENTES", "leitos", "leitos_existentes"))
    uti = _numero(_campo(linha, "UTI_TOTAL_EXIST", "uti", "leitos_uti"))
    motivo = _campo(linha, "MOTIVO_DESABILITACAO", "motivo_desabilitacao")
    endereco = ", ".join(p for p in [_campo(linha, "NO_LOGRADOURO", "endereco", "logradouro"),
                                     _campo(linha, "NU_ENDERECO", "numero")] if p)
    return {
        "codigo_fonte": _campo(linha, "CNES", "codigo_cnes", "codigo"),
        "nome": _campo(linha, "NOME_ESTABELECIMENTO", "nome", "nome_fantasia").title(),
        "cnpj": so_digitos(_campo(linha, "cnpj")),
        "telefone": _campo(linha, "NU_TELEFONE", "telefone"),
        "email": _campo(linha, "NO_EMAIL", "email", "e-mail"),
        "endereco": endereco.title(),
        "estado": _campo(linha, "UF", "estado").upper(),
        "cidade": _campo(linha, "MUNICIPIO", "cidade").title(),
        "bairro": _campo(linha, "NO_BAIRRO", "bairro").title(),
        "grupo": classificar_hospital(_campo(
            linha, "DESC_NATUREZA_JURIDICA", "natureza", "natureza_juridica")),
        "detalhe": "Leitos: " + str(leitos) + " | UTI: " + str(uti) +
                   (" | Tipo: " + _campo(linha, "DS_TIPO_UNIDADE", "tipo").title()
                    if _campo(linha, "DS_TIPO_UNIDADE", "tipo") else ""),
        "situacao": "ativa" if not motivo else "desativada",
        "competencia": _campo(linha, "COMP", "competencia"),
    }


def guardar_item_oficial(con, setor, item, fonte_data=""):
    if setor not in SETORES_OFICIAIS:
        raise ValueError("Setor desconhecido: " + str(setor))
    if not item.get("nome"):
        return None, False
    codigo = item.get("codigo_fonte") or (setor + "-" + sem_acento(item["nome"]) +
                                          "-" + sem_acento(item.get("cidade")))
    existente = con.execute(
        "SELECT id FROM bases_oficiais WHERE setor = ? AND codigo_fonte = ?",
        (setor, codigo)).fetchone()
    valores = (setor, codigo, item["nome"], item.get("cnpj") or "", item.get("telefone") or "",
               item.get("email") or "", item.get("endereco") or "", item.get("estado") or "",
               item.get("cidade") or "", item.get("bairro") or "", item.get("grupo") or "",
               item.get("detalhe") or "", item.get("situacao") or "ativa",
               SETORES_OFICIAIS[setor]["fonte"], fonte_data or agora()[:10], agora(),
               json.dumps(item, ensure_ascii=False))
    if existente:
        con.execute(
            "UPDATE bases_oficiais SET nome=?, cnpj=?, telefone=?, email=?, endereco=?, "
            "estado=?, cidade=?, bairro=?, grupo=?, detalhe=?, situacao=?, fonte=?, "
            "fonte_data=?, importado_em=?, dados_json=? WHERE id=?",
            valores[2:] + (existente["id"],))
        return existente["id"], False
    cur = con.execute(
        "INSERT INTO bases_oficiais (setor, codigo_fonte, nome, cnpj, telefone, email, "
        "endereco, estado, cidade, bairro, grupo, detalhe, situacao, fonte, fonte_data, "
        "importado_em, dados_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        valores)
    return cur.lastrowid, True


def _ler_linhas_csv(conteudo):
    if isinstance(conteudo, bytes):
        for codificacao in ("utf-8-sig", "latin-1"):
            try:
                conteudo = conteudo.decode(codificacao)
                break
            except UnicodeDecodeError:
                continue
    texto = str(conteudo or "").strip()
    if not texto:
        return []
    primeira = texto.splitlines()[0]
    separador = ";" if primeira.count(";") >= primeira.count(",") else ","
    return list(csv.DictReader(io.StringIO(texto), delimiter=separador))


def importar_base_oficial(con, setor, conteudo, estado="", cidade="", fonte_data=""):
    """Importa arquivo fatiado ou base inteira, guardando so o recorte pedido."""
    if setor not in SETORES_OFICIAIS:
        raise ValueError("Setor desconhecido: " + str(setor))
    if isinstance(conteudo, (dict, list)):
        linhas = conteudo.get("data", []) if isinstance(conteudo, dict) else conteudo
    else:
        linhas = _ler_linhas_csv(conteudo)
    # Hospitais: a base traz uma linha por competencia, fica a mais recente.
    if setor == "hospitais":
        recentes = {}
        for linha in linhas:
            codigo = _campo(linha, "CNES", "codigo_cnes", "codigo")
            competencia = _campo(linha, "COMP", "competencia")
            if codigo not in recentes or competencia > recentes[codigo][0]:
                recentes[codigo] = (competencia, linha)
        linhas = [linha for _, linha in recentes.values()]
    resumo = {"lidas": len(linhas), "guardadas": 0, "novas": 0,
              "fora_do_recorte": 0, "fora_por_situacao": 0}
    for linha in linhas:
        item = normalizar_item_oficial(setor, linha)
        if estado and sem_acento(item["estado"]) != sem_acento(estado):
            resumo["fora_do_recorte"] += 1
            continue
        if cidade and sem_acento(item["cidade"]) != sem_acento(cidade):
            resumo["fora_do_recorte"] += 1
            continue
        if item["situacao"] != "ativa":
            resumo["fora_por_situacao"] += 1
            continue
        _, nova = guardar_item_oficial(con, setor, item, fonte_data=fonte_data)
        resumo["guardadas"] += 1
        resumo["novas"] += 1 if nova else 0
    con.commit()
    return resumo


def _baixar_url(url, baixar=None):
    if baixar is not None:
        return baixar(url)
    pedido = urllib.request.Request(url, headers={"User-Agent": "MAPro/" + VERSAO})
    with urllib.request.urlopen(pedido, timeout=180) as resposta:
        return resposta.read()


def urls_microdados_inep(ano):
    """Enderecos oficiais dos microdados do Censo Escolar no portal do Inep.

    Conferido na pagina oficial de microdados em 2026-12-27: a edicao de
    2025 saiu com sublinhado no fim do nome do arquivo, as anteriores sem.
    Tenta os dois nomes, sempre no servidor oficial do Inep.
    """
    base = "https://download.inep.gov.br/dados_abertos/microdados_censo_escolar_"
    return [base + str(ano) + "_.zip", base + str(ano) + ".zip"]


def baixar_base_oficial(con, setor, estado, cidade, baixar=None, ano=None):
    """
    Baixa a base oficial gratuita e fatia por estado e cidade, guardando local.
    Postos: API de revendedores da ANP, ja fatiada por estado e municipio.
    Hospitais: arquivo Hospitais e Leitos do CNES, fatiado aqui.
    Escolas: microdados do Censo Escolar do Inep em arquivo compactado,
    fatiados aqui. Se a fonte nao responder, o erro e declarado.
    """
    estado = (estado or "").strip().upper()
    cidade = (cidade or "").strip()
    if not estado or not cidade:
        raise ValueError("Para baixar a base oficial, informe estado e cidade do recorte.")
    if setor == "postos":
        url = ("https://revendedoresapi.anp.gov.br/v1/combustivel?uf=" + quote_plus(estado) +
               "&municipio=" + quote_plus(cidade.upper()))
        try:
            dados = _baixar_url(url, baixar)
        except Exception as erro:
            raise ValueError("A fonte da ANP não respondeu agora: " + str(erro) +
                             ". Tente de novo ou importe o arquivo baixado do portal.")
        if isinstance(dados, bytes):
            dados = dados.decode("utf-8")
        pacote = json.loads(dados)
        return importar_base_oficial(con, setor, pacote, estado, cidade)
    if setor == "hospitais":
        ano = ano or date.today().year
        ultimo_erro = None
        for tentativa in (ano, ano - 1):
            url = ("https://s3.sa-east-1.amazonaws.com/ckan.saude.gov.br/Leitos_SUS/Leitos_" +
                   str(tentativa) + ".csv")
            try:
                dados = _baixar_url(url, baixar)
                return importar_base_oficial(con, setor, dados, estado, cidade,
                                             fonte_data="arquivo " + str(tentativa))
            except Exception as erro:
                ultimo_erro = erro
        raise ValueError("A fonte do CNES não respondeu agora: " + str(ultimo_erro) +
                         ". Tente de novo ou importe o arquivo baixado do portal.")
    if setor == "dentistas":
        ano = ano or date.today().year
        ultimo_erro = None
        for tentativa in (ano, ano - 1):
            url = ("https://s3.sa-east-1.amazonaws.com/ckan.saude.gov.br/saes/drac/"
                   "CNES_Estabelecimento/json/cnes_estabelecimentos_cadastrados_" +
                   str(tentativa) + "_json.zip")
            try:
                dados = _baixar_url(url, baixar)
                arquivo = zipfile.ZipFile(io.BytesIO(dados))
                nomes = [n for n in arquivo.namelist() if n.lower().endswith(".json")]
                if not nomes:
                    raise ValueError("arquivo do CNES sem dados dentro")
                linhas = json.loads(arquivo.read(nomes[0]).decode("utf-8"))
                if isinstance(linhas, dict):
                    linhas = linhas.get("data") or list(linhas.values())
                odonto = [l for l in linhas if any(
                    t in sem_acento(str(l)) for t in ("odonto", "dentist"))]
                return importar_base_oficial(con, setor, odonto, estado, cidade,
                                             fonte_data="CNES " + str(tentativa))
            except Exception as erro:
                ultimo_erro = erro
        raise ValueError("A fonte do CNES não respondeu agora: " + str(ultimo_erro) +
                         ". Importe o arquivo do CRO-MG, EPAO ou CNES aqui.")
    if setor == "escolas":
        ano = ano or (date.today().year - 1)
        ultimo_erro = None
        for tentativa in (ano, ano - 1):
          for url in urls_microdados_inep(tentativa):
            try:
                dados = _baixar_url(url, baixar)
                arquivo = zipfile.ZipFile(io.BytesIO(dados))
                nomes = [n for n in arquivo.namelist()
                         if n.lower().endswith(".csv") and "ed_basica" in n.lower()]
                if not nomes:
                    nomes = [n for n in arquivo.namelist() if n.lower().endswith(".csv")]
                if not nomes:
                    raise ValueError("arquivo do Inep sem planilha dentro")
                conteudo = arquivo.read(nomes[0])
                return importar_base_oficial(con, setor, conteudo, estado, cidade,
                                             fonte_data="Censo Escolar " + str(tentativa))
            except Exception as erro:
                ultimo_erro = erro
        raise ValueError("A fonte do Inep não respondeu agora: " + str(ultimo_erro) +
                         ". Baixe o arquivo no Catálogo de Escolas ou nos microdados "
                         "e importe aqui, o caminho de importação funciona igual.")
    raise ValueError("Setor desconhecido: " + str(setor))


def listar_base_oficial(con, setor, estado="", cidade="", bairro="", grupo="", busca=""):
    consulta = "SELECT * FROM bases_oficiais WHERE setor = ? AND situacao = 'ativa'"
    valores = [setor]
    for coluna, filtro in (("estado", estado), ("cidade", cidade),
                           ("bairro", bairro), ("grupo", grupo)):
        if filtro:
            consulta += " AND lower(" + coluna + ") = lower(?)"
            valores.append(filtro)
    if busca:
        consulta += " AND lower(nome) LIKE lower(?)"
        valores.append("%" + busca + "%")
    consulta += " ORDER BY grupo, bairro, nome"
    return con.execute(consulta, valores).fetchall()


def resumo_bases_oficiais(con):
    resumo = {}
    for setor in SETORES_OFICIAIS:
        linhas = con.execute(
            "SELECT grupo, COUNT(*) c FROM bases_oficiais WHERE setor = ? "
            "AND situacao = 'ativa' GROUP BY grupo", (setor,)).fetchall()
        resumo[setor] = {l["grupo"]: l["c"] for l in linhas}
        resumo[setor]["total"] = sum(l["c"] for l in linhas)
    return resumo


def exportar_base_fatiada(con, setor, estado="", cidade=""):
    """Arquivo fatiado para a pessoa levar para a pagina do GitHub."""
    linhas = listar_base_oficial(con, setor, estado, cidade)
    saida = io.StringIO()
    escritor = csv.writer(saida, delimiter=";")
    escritor.writerow(["setor", "codigo_fonte", "nome", "cnpj", "telefone", "email",
                       "endereco", "estado", "cidade", "bairro", "grupo", "detalhe",
                       "situacao", "fonte", "fonte_data"])
    for l in linhas:
        escritor.writerow([l["setor"], l["codigo_fonte"], l["nome"], l["cnpj"],
                           l["telefone"], l["email"], l["endereco"], l["estado"],
                           l["cidade"], l["bairro"], l["grupo"], l["detalhe"],
                           l["situacao"], l["fonte"], l["fonte_data"]])
    return saida.getvalue()


def entrar_base_no_crm(con, item_id, oferta=""):
    """
    Um toque: item da base oficial nasce no funil do CRM proprio, com fonte
    rotulada e marca de esta na base oficial e nao esta no Google, porque
    nao ha ficha do Google ligada a ele. So entra ativa.
    """
    item = con.execute("SELECT * FROM bases_oficiais WHERE id = ?", (item_id,)).fetchone()
    if not item:
        raise ValueError("Item da base oficial não encontrado.")
    if item["situacao"] != "ativa":
        raise ValueError("Só entra empresa ativa. Este item está " + item["situacao"] + ".")
    setor = SETORES_OFICIAIS[item["setor"]]
    empresa = {
        "codigo_lugar": "base-" + item["setor"] + "-" + str(item["codigo_fonte"]),
        "nome": item["nome"], "telefone": item["telefone"], "site": "",
        "email": item["email"], "instagram": "", "facebook": "",
        "endereco": item["endereco"],
        "categoria": setor["rotulo"] + " | " + item["grupo"] + " | " + item["detalhe"],
        "avaliacao": None, "qtd_avaliacoes": None, "link_maps": "",
        "etiquetas": "base oficial, " + item["setor"] + ", " + item["grupo"].lower() +
                     ", sem ficha no Google",
    }
    nicho_especifico = {"postos": "posto bandeira branca" if item["grupo"] == "Bandeira branca" else "posto de gasolina",
                        "escolas": "escola particular" if item["grupo"] == "Particular" else "escola",
                        "hospitais": "hospital filantrópico" if item["grupo"] == "Filantrópico" else "hospital",
                        "dentistas": "dentista"}[item["setor"]]
    empresa_id, criado = entrar_no_funil(
        con, empresa, item["estado"], item["cidade"], item["bairro"] or "sem bairro na base",
        nicho_especifico, oferta or "presença no Google, site e marketing")
    con.execute("UPDATE empresas SET origem = ?, cnpj = COALESCE(NULLIF(cnpj, ''), ?) "
                "WHERE id = ?",
                ("Base oficial: " + item["fonte"] + " (" + (item["fonte_data"] or "") + ")",
                 item["cnpj"] or None, empresa_id))
    registrar(con, empresa_id,
              "Entrou da base oficial separada de " + setor["rotulo"].lower() +
              " (" + item["grupo"] + "), fonte: " + item["fonte"] +
              ". Está na base oficial e não está no Google: nenhuma ficha ligada ainda.")
    con.commit()
    return empresa_id, criado


# ---------------------------------------------------------------- casamento Google x Receita
def _tokens(texto):
    parar = {"de", "da", "do", "das", "dos", "e", "ltda", "me", "eireli", "sa", "s", "a"}
    return {t for t in re.split(r"[^a-z0-9]+", sem_acento(texto)) if t and t not in parar}


def pontuar_casamento(empresa, candidato):
    """
    Grau de confianca do casamento entre a ficha do Google e o registro
    oficial, por nome, endereco, telefone, bairro e cidade. Sem inventar:
    sinal que nao existe nao pontua.
    """
    pontos = 0
    motivos = []
    nome_a, nome_b = _tokens(empresa.get("nome")), _tokens(candidato.get("nome"))
    if nome_a and nome_b:
        comum = nome_a & nome_b
        proporcao = len(comum) / max(len(nome_a), len(nome_b))
        if proporcao >= 0.8:
            pontos += 40
            motivos.append("nome quase igual")
        elif proporcao >= 0.5:
            pontos += 25
            motivos.append("nome parecido")
        elif comum:
            pontos += 10
            motivos.append("parte do nome igual")
    tel_a = so_digitos(empresa.get("telefone"))
    tel_b = so_digitos(candidato.get("telefone"))
    if tel_a and tel_b and tel_a[-10:] == tel_b[-10:]:
        pontos += 30
        motivos.append("telefone igual")
    end_a, end_b = _tokens(empresa.get("endereco")), _tokens(candidato.get("endereco"))
    if end_a and end_b:
        comum = end_a & end_b
        if len(comum) >= 3:
            pontos += 20
            motivos.append("endereço igual")
        elif len(comum) >= 2:
            pontos += 10
            motivos.append("endereço parecido")
    if empresa.get("bairro") and candidato.get("bairro") and \
            sem_acento(empresa["bairro"]) == sem_acento(candidato["bairro"]):
        pontos += 5
        motivos.append("mesmo bairro")
    if empresa.get("cidade") and candidato.get("cidade") and \
            sem_acento(empresa["cidade"]) == sem_acento(candidato["cidade"]):
        pontos += 5
        motivos.append("mesma cidade")
    pontos = min(pontos, 100)
    rotulo = "alta" if pontos >= 80 else ("média" if pontos >= 50 else "baixa")
    return pontos, rotulo, motivos


def casar_com_base_oficial(con, empresa_id, baixar=None):
    """
    Casa sozinho a empresa do Google com a base oficial quando ha CNPJ.
    Confianca alta: liga o CNPJ e consulta a Receita. Media ou baixa:
    guarda a sugestao com o grau visivel e espera a confirmacao da pessoa.
    Sem candidato com sinal suficiente, nao inventa casamento.
    """
    linha = con.execute("SELECT * FROM empresas WHERE id = ?", (empresa_id,)).fetchone()
    if linha is None:
        raise ValueError("Empresa não achada no funil.")
    empresa = dict(linha)
    candidatos = con.execute(
        "SELECT * FROM bases_oficiais WHERE situacao = 'ativa' AND cnpj != ''").fetchall()
    melhor = None
    for candidato in candidatos:
        pontos, rotulo, motivos = pontuar_casamento(empresa, dict(candidato))
        if melhor is None or pontos > melhor[0]:
            melhor = (pontos, rotulo, motivos, dict(candidato))
    if melhor is None or melhor[0] < 50:
        return {"casou": False, "confianca": melhor[0] if melhor else 0,
                "rotulo": "baixa", "motivo": "nenhum registro oficial com sinal "
                "suficiente, casamento não inventado"}
    pontos, rotulo, motivos, candidato = melhor
    sugestao = {"base_id": candidato["id"], "setor": candidato["setor"],
                "nome": candidato["nome"], "cnpj": candidato["cnpj"],
                "confianca": pontos, "rotulo": rotulo, "motivos": motivos}
    con.execute("UPDATE empresas SET casamento_sugerido = ?, casamento_confianca = ? "
                "WHERE id = ?", (json.dumps(sugestao, ensure_ascii=False), pontos, empresa_id))
    registrar(con, empresa_id,
              "Casamento com a base oficial: " + candidato["nome"] + ", confiança " +
              rotulo + " (" + str(pontos) + "): " + ", ".join(motivos) + ".")
    con.commit()
    if rotulo == "alta":
        guardar_cnpj(con, empresa_id, candidato["cnpj"], baixar=baixar)
        return {"casou": True, "confianca": pontos, "rotulo": rotulo,
                "cnpj": candidato["cnpj"], "nome": candidato["nome"], "motivos": motivos}
    return {"casou": False, "aguardando_confirmacao": True, "confianca": pontos,
            "rotulo": rotulo, "cnpj": candidato["cnpj"], "nome": candidato["nome"],
            "motivos": motivos}


def confirmar_casamento(con, empresa_id, baixar=None):
    """A pessoa confirma a sugestao de confianca media ou baixa."""
    linha = con.execute("SELECT casamento_sugerido FROM empresas WHERE id = ?",
                        (empresa_id,)).fetchone()
    if not linha or not linha["casamento_sugerido"]:
        raise ValueError("Não há casamento sugerido para confirmar.")
    sugestao = json.loads(linha["casamento_sugerido"])
    resultado = guardar_cnpj(con, empresa_id, sugestao["cnpj"], baixar=baixar)
    registrar(con, empresa_id, "Casamento confirmado pela pessoa, confiança " +
              sugestao["rotulo"] + " (" + str(sugestao["confianca"]) + ").")
    con.commit()
    return resultado


def idade_da_base(con, setor):
    """Data mais recente da base guardada e se ela ja esta velha."""
    linha = con.execute(
        "SELECT MAX(importado_em) recente, MAX(fonte_data) fonte_data, COUNT(*) c "
        "FROM bases_oficiais WHERE setor = ?", (setor,)).fetchone()
    if not linha or not linha["c"]:
        return {"total": 0, "data": "", "velha": False, "dias": None}
    data_texto = (linha["recente"] or "")[:10]
    dias = None
    try:
        dias = (date.today() - date.fromisoformat(data_texto)).days
    except ValueError:
        pass
    return {"total": linha["c"], "data": linha["fonte_data"] or data_texto,
            "importado_em": data_texto, "dias": dias,
            "velha": dias is not None and dias > 45}


def atualizar_bases_oficiais(con, baixar=None):
    """Um toque: baixa de novo cada recorte guardado, nas tres listas separadas."""
    recortes = con.execute(
        "SELECT DISTINCT setor, estado, cidade FROM bases_oficiais "
        "WHERE estado != '' AND cidade != ''").fetchall()
    if not recortes:
        return {"recortes": 0, "avisos": ["Nenhuma base guardada ainda para atualizar. "
                                          "Baixe o primeiro recorte da sua cidade."]}
    resumo = {"recortes": len(recortes), "guardadas": 0, "avisos": []}
    for recorte in recortes:
        try:
            resultado = baixar_base_oficial(con, recorte["setor"], recorte["estado"],
                                            recorte["cidade"], baixar=baixar)
            resumo["guardadas"] += resultado["guardadas"]
        except ValueError as erro:
            resumo["avisos"].append(SETORES_OFICIAIS[recorte["setor"]]["rotulo"] +
                                    ": " + str(erro))
    return resumo


def copia_seguranca(con):
    """Cópia de segurança dos dados com um toque, em texto guardável."""
    return {
        "ferramenta": "MAPro", "versao": VERSAO, "gerado_em": agora(),
        "empresas": [dict(l) for l in con.execute("SELECT * FROM empresas ORDER BY id")],
        "historico": [dict(l) for l in con.execute("SELECT * FROM historico ORDER BY id")],
        "lotes": [dict(l) for l in con.execute("SELECT * FROM lotes ORDER BY id")],
        "modelos_mensagem": [dict(l) for l in con.execute("SELECT * FROM modelos_mensagem")],
        "bases_oficiais": [dict(l) for l in con.execute("SELECT * FROM bases_oficiais ORDER BY id")],
    }


def restaurar_copia(con, dados):
    """Restaura a cópia de segurança, trocando os dados atuais pelos da cópia."""
    if isinstance(dados, (str, bytes)):
        dados = json.loads(dados)
    if not isinstance(dados, dict) or dados.get("ferramenta") != "MAPro":
        raise ValueError("Este arquivo não é uma cópia de segurança do MAPro.")
    with con:
        for tabela in ("historico", "lotes", "modelos_mensagem", "empresas", "bases_oficiais"):
            con.execute("DELETE FROM " + tabela)
        for tabela in ("empresas", "historico", "lotes", "modelos_mensagem", "bases_oficiais"):
            colunas = [l[1] for l in con.execute("PRAGMA table_info(" + tabela + ")")]
            for linha in dados.get(tabela, []):
                campos = [c for c in colunas if c in linha]
                con.execute("INSERT INTO " + tabela + " (" + ", ".join(campos) +
                            ") VALUES (" + ", ".join("?" for _ in campos) + ")",
                            [linha[c] for c in campos])
    return {"empresas": len(dados.get("empresas", [])),
            "historico": len(dados.get("historico", []))}


def verificar_atualizacao(buscar=None):
    """
    Confere se há versão nova no repositório, quando houver rede.
    Só avisa: nunca baixa nem instala nada sozinho.
    """
    url = "https://raw.githubusercontent.com/gazzire/MAPro/main/gleads.py"
    try:
        if buscar is not None:
            texto = buscar(url)
        else:
            pedido = urllib.request.Request(url, headers={"User-Agent": "MAPro local"})
            with urllib.request.urlopen(pedido, timeout=8) as resposta:
                texto = resposta.read(200000).decode("utf-8", "ignore")
    except Exception as erro:
        return {"versao_atual": VERSAO, "versao_nova": None, "tem_atualizacao": False,
                "aviso": "Não deu para conferir atualização agora, sem rede ou sem resposta. "
                         "Nada foi baixado. (" + type(erro).__name__ + ")"}
    m = re.search(r'VERSAO\s*=\s*"([0-9.]+)"', texto or "")
    nova = m.group(1) if m else None
    def partes(v):
        return tuple(int(x) for x in (v or "0").split(".") if x.isdigit())
    tem = bool(nova) and partes(nova) > partes(VERSAO)
    return {"versao_atual": VERSAO, "versao_nova": nova, "tem_atualizacao": tem,
            "aviso": ("Tem versão nova do MAPro: " + nova + ". Você está na " + VERSAO +
                      ". Para atualizar, baixe do repositório " + REPOSITORIO +
                      ". Nada foi baixado sozinho.") if tem else
                     "Você já está na versão mais nova conferida: " + VERSAO + "."}


# ---------------------------------------------------------------- coletor do Maps
# Desenho aprovado pelo Andre: robo local em Python, navegador de verdade e
# visível, deslogado, um bairro por vez, limite por hora baixo, pausa de
# ritmo humano e parada imediata no CAPTCHA. Sem disfarce anti-robo, sem
# endereço rotativo, sem conta falsa, sem contornar bloqueio nenhum.

LIMITE_POR_HORA_PADRAO = 60          # fichas abertas por hora, baixo de propósito
PAUSA_MINIMA_SEGUNDOS = 4.0          # pausa entre uma ficha e outra
PAUSA_MAXIMA_SEGUNDOS = 9.0


class ColetorIndisponivel(Exception):
    pass


class BloqueioDetectado(Exception):
    """CAPTCHA ou tela de bloqueio: para na hora e espera a pessoa."""
    pass


def montar_consulta(nicho, estado, cidade, bairro=""):
    """Consulta do Maps na hierarquia certa: nicho, bairro, cidade, estado."""
    partes = [nicho] + [p for p in [bairro, cidade, estado] if p]
    return " ".join(partes)


def url_da_busca(nicho, estado, cidade, bairro=""):
    return "https://www.google.com/maps/search/" + quote_plus(
        montar_consulta(nicho, estado, cidade, bairro))


def limite_por_hora():
    try:
        valor = int(os.environ.get("MAPRO_LIMITE_HORA") or os.environ.get("GLEADS_LIMITE_HORA", LIMITE_POR_HORA_PADRAO))
    except ValueError:
        valor = LIMITE_POR_HORA_PADRAO
    return max(1, valor)


class LimiteHora:
    """Janela deslizante de uma hora: nunca abre ficha acima do limite."""

    def __init__(self, limite=None, relogio=time.time):
        self.limite = limite or limite_por_hora()
        self.relogio = relogio
        self.aberturas = []

    def _limpar(self):
        corte = self.relogio() - 3600
        self.aberturas = [t for t in self.aberturas if t > corte]

    def pode_abrir(self):
        self._limpar()
        return len(self.aberturas) < self.limite

    def registrar(self):
        self._limpar()
        self.aberturas.append(self.relogio())
        return len(self.aberturas)

    def usadas(self):
        self._limpar()
        return len(self.aberturas)


SINAIS_DE_BLOQUEIO = (
    "recaptcha", "captcha", "não sou um robô", "nao sou um robo",
    "unusual traffic", "tráfego incomum", "tráfego incomum",
    "sorry/index", "detectamos tráfego", "verify you are human",
    "confirme que você não é um robô",
)


def detectar_bloqueio(texto="", url=""):
    """Devolve o motivo se a tela for CAPTCHA ou bloqueio, senão None."""
    alvo = ((texto or "") + " " + (url or "")).lower()
    for sinal in SINAIS_DE_BLOQUEIO:
        if sinal in alvo:
            return ("O Google mostrou uma tela de verificação ou bloqueio ("
                    + sinal + "). A consulta parou na hora, sem tentar contornar. "
                    "Resolva na janela do navegador ou espere e tente mais tarde "
                    "com um lote menor.")
    return None


def codigo_do_link(link):
    """Codigo do lugar a partir do link da ficha, para nao rebuscar conhecido."""
    if not link:
        return None
    m = re.search(r"!1s(0x[0-9a-f]+:0x[0-9a-f]+)", link)
    if m:
        return m.group(1)
    m = re.search(r"[?&]cid=(\d+)", link)
    if m:
        return "cid:" + m.group(1)
    m = re.search(r"/maps/place/([^/@]+)", link)
    if m:
        return "lugar:" + sem_acento(unquote(m.group(1)).replace("+", " "))
    return None


def _texto_limpo(fragmento):
    texto = re.sub(r"<[^>]+>", " ", fragmento or "")
    return re.sub(r"\s+", " ", html_lib.unescape(texto)).strip()


def ler_ficha_html(html, url=""):
    """
    Le uma ficha do Maps ja aberta (ou salva localmente, na prova) e devolve
    só os campos necessarios: nome, telefone, site, endereco, categoria,
    avaliacao, quantidade de avaliações, código e link do lugar.
    Nada de avaliação escrita nem foto.
    """
    html = html or ""
    empresa = {"link_maps": url, "codigo_lugar": codigo_do_link(url)}

    m = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S | re.I)
    empresa["nome"] = _texto_limpo(m.group(1)) if m else None

    m = re.search(r'data-item-id="phone:tel:([^"]+)"', html)
    if not m:
        m = re.search(r'aria-label="Telefone:\s*([^"]+)"', html)
    empresa["telefone"] = _texto_limpo(m.group(1)) if m else None

    m = re.search(r'data-item-id="authority"[^>]*href="([^"]+)"', html)
    if not m:
        m = re.search(r'href="([^"]+)"[^>]*data-item-id="authority"', html)
    if not m:
        m = re.search(r'aria-label="Site:\s*([^"]+)"', html)
    site = html_lib.unescape(m.group(1)).strip() if m else None
    if site and not site.startswith("http"):
        site = "https://" + site
    empresa["site"] = site or ""

    m = re.search(r'data-item-id="address"[^>]*aria-label="Endereço:\s*([^"]+)"', html)
    if not m:
        m = re.search(r'aria-label="Endereço:\s*([^"]+)"', html)
    empresa["endereco"] = _texto_limpo(m.group(1)) if m else None

    m = re.search(r'jsaction="[^"]*category[^"]*"[^>]*>(.*?)</button>', html, re.S | re.I)
    empresa["categoria"] = _texto_limpo(m.group(1)) if m else None

    m = re.search(r'aria-label="([0-9]+[.,][0-9]+)\s+estrelas?"', html)
    empresa["avaliacao"] = float(m.group(1).replace(",", ".")) if m else None

    m = re.search(r'aria-label="([0-9.]+)\s+avaliações"', html)
    if not m:
        m = re.search(r"\(([0-9.]+)\)\s*</span>", html)
    empresa["qtd_avaliacoes"] = int(m.group(1).replace(".", "")) if m else None

    # Horário e anúncio só quando a ficha mostra. Sem sinal, não inventa.
    m = re.search(r'aria-label="Horário de funcionamento:\s*([^"]+)"', html)
    if not m:
        m = re.search(r"Horário de funcionamento[^<]*<[^>]*>([^<]+)<", html)
    empresa["horario"] = _texto_limpo(m.group(1)) if m else None
    m = re.search(r"\b(Patrocinado|Anúncio|Sponsored|Ad)\b", _texto_limpo(html))
    empresa["anuncia"] = 1 if m else None
    empresa["anuncio_texto"] = m.group(1) if m else None
    return empresa


def ler_cartao_da_lista(cartao):
    """O que o proprio cartao da lista mostra: nota, ramo, endereco, telefone, site."""
    dados = {}
    nota = re.search(r'aria-label="(\d(?:[.,]\d)?) estrelas?', cartao)
    if nota:
        dados["avaliacao"] = float(nota.group(1).replace(",", "."))
    # De fora do Brasil o Google escreve +55 31 em vez de (31).
    telefone = re.search(r">\s*(?:\((\d{2})\)|\+55\s(\d{2}))\s?(9?\d{4}-\d{4})\s*<", cartao)
    if telefone:
        dados["telefone"] = "(" + (telefone.group(1) or telefone.group(2)) + ") " + telefone.group(3)
    else:
        # Outro jeito de escrever: ler o campo do telefone e ficar so com os numeros.
        campo = re.search(r'class="UsdlK"[^>]*>([^<]+)<', cartao)
        numeros = re.sub(r"\D", "", html_lib.unescape(campo.group(1))) if campo else ""
        if len(numeros) in (12, 13) and numeros.startswith("55"):
            numeros = numeros[2:]
        elif len(numeros) in (11, 12) and numeros.startswith("0"):
            numeros = numeros[1:]
        if len(numeros) in (10, 11):
            dados["telefone"] = f"({numeros[:2]}) {numeros[2:-4]}-{numeros[-4:]}"
    for marca in re.findall(r"<a\b[^>]*>", cartao):
        destino = re.search(r'\shref="(http[^"]+)"', marca)
        if destino and 'data-value="Website"' in marca:
            dados["site"] = html_lib.unescape(destino.group(1))
    linha = re.search(r'<div class="W4Efsd"><div class="W4Efsd">(.*?)</div>', cartao, re.S)
    if linha:
        partes = [re.sub(r"[\ue000-\uf8ff]", "", p).strip()
                  for p in _texto_limpo(linha.group(1)).split("·")]
        partes = [p for p in partes if p]
        if partes:
            dados["categoria"] = partes[0]
        if len(partes) > 1:
            dados["endereco"] = partes[-1]
    return dados


def ler_lista_html(html):
    """Modo rápido: empresas da lista de resultados, sem abrir ficha."""
    empresas = []
    vistos = set()
    html = html or ""
    marcas = [m for m in re.finditer(r"<a\b[^>]*>", html)
              if "https://www.google.com/maps/place/" in m.group(0)]
    for posicao, m in enumerate(marcas):
        fim = marcas[posicao + 1].start() if posicao + 1 < len(marcas) else len(html)
        cartao = html[m.end():fim]
        # O Google muda a ordem dos atributos: ler cada um separado.
        marca = m.group(0)
        achado_link = re.search(r'\shref="(https://www\.google\.com/maps/place/[^"]+)"', marca)
        achado_nome = re.search(r'\saria-label="([^"]+)"', marca)
        if not achado_link or not achado_nome:
            continue
        link, nome = html_lib.unescape(achado_link.group(1)), _texto_limpo(achado_nome.group(1))
        codigo = codigo_do_link(link)
        if codigo in vistos or not nome:
            continue
        vistos.add(codigo)
        empresa = {"nome": nome, "telefone": None, "site": "", "endereco": None,
                   "categoria": None, "avaliacao": None, "qtd_avaliacoes": None,
                   "horario": None, "anuncia": None, "anuncio_texto": None,
                   "codigo_lugar": codigo, "link_maps": link}
        empresa.update(ler_cartao_da_lista(cartao))
        empresas.append(empresa)
    if empresas:
        # Vai para o registro do servidor: mostra se o Google mandou o telefone na lista.
        print(f"lista: {len(empresas)} empresas, "
              f"{sum(1 for e in empresas if e['telefone'])} com telefone, "
              f"{html.count('UsdlK')} campos de telefone na pagina", flush=True)
    return empresas


def site_fora_do_ar(erro):
    """
    So quando da para afirmar: pagina que nao existe, erro do servidor ou
    endereco que nao responde. Bloqueio a robo, demora e certificado ficam
    como "nao conferido", para nunca acusar um site que abre no navegador.
    """
    if isinstance(erro, urllib.error.HTTPError):
        return erro.code in (404, 410) or erro.code >= 500
    motivo = getattr(erro, "reason", None)
    return isinstance(motivo, (socket.gaierror, ConnectionRefusedError))


def enriquecer_do_site(empresa, baixar=None):
    """
    E-mail e redes sociais a partir do site da propria empresa.
    Leitura leve da página inicial, com limite de tamanho e de tempo.
    """
    site = empresa.get("site") or ""
    tem_site, _ = classificar_site(site)
    if not tem_site:
        return empresa
    final = site if "://" in site else "http://" + site
    try:
        if baixar is not None:
            conteudo = baixar(site)
        else:
            pedido = urllib.request.Request(final, headers={"User-Agent": "MAPro local"})
            with urllib.request.urlopen(pedido, timeout=10) as resposta:
                final = resposta.geturl()
                conteudo = resposta.read(300000).decode("utf-8", "ignore")
    except Exception as erro:
        return dict(empresa, site_problemas="não abre") if site_fora_do_ar(erro) else empresa
    email, instagram = extrair_contatos_do_site(conteudo)
    empresa = dict(empresa, site_problemas=problemas_do_site(final, conteudo))
    if email and not empresa.get("email"):
        empresa["email"] = email
    if instagram and not empresa.get("instagram"):
        empresa["instagram"] = instagram
    if not empresa.get("facebook"):
        empresa["facebook"] = extrair_facebook(conteudo)
    return empresa


def importar_playwright():
    from playwright.sync_api import sync_playwright
    return sync_playwright


def navegador_visivel():
    """Visivel por padrão. Oculto so se a pessoa pedir no ambiente."""
    return (os.environ.get("MAPRO_NAVEGADOR_OCULTO") or os.environ.get("GLEADS_NAVEGADOR_OCULTO", "")) != "1"


# Servidor de 512 MB: um processo de pagina so e sem desenhar o mapa.
MODO_ECONOMICO = ["--disable-gpu", "--disable-webgl", "--disable-3d-apis",
                  "--disable-dev-shm-usage", "--no-zygote", "--renderer-process-limit=1",
                  "--disable-features=site-per-process", "--disable-extensions",
                  "--js-flags=--max-old-space-size=256"]


def abrir_navegador(sync_playwright):
    """
    Navegador real, visível e deslogado por construcao: contexto novo,
    sem sessao salva, sem entrar em conta Google, sem disfarce nenhum.
    """
    playwright = sync_playwright().start()
    try:
        navegador = playwright.chromium.launch(
            headless=not navegador_visivel(),
            args=[] if navegador_visivel() else MODO_ECONOMICO)
    except Exception:
        playwright.stop()
        raise
    navegador._mapro_playwright = playwright
    contexto = navegador.new_context(
        locale="pt-BR", viewport=None if navegador_visivel() else {"width": 800, "height": 600})
    pagina = contexto.new_page()
    if not navegador_visivel():
        # No servidor de 512 MB: sem imagem, fonte e video, a lista vem igual.
        pagina.route("**/*", lambda rota: rota.abort()
                     if rota.request.resource_type in ("image", "font", "media")
                     or "/maps/vt" in rota.request.url
                     else rota.continue_())
    return navegador, pagina


def relato_da_coleta(empresas, parou):
    """O que veio, o que faltou e por que a lista parou de carregar."""
    return {"na_lista": len(empresas),
            "sem_telefone": sum(1 for e in empresas if not e.get("telefone")),
            "sem_endereco": sum(1 for e in empresas if not e.get("endereco")),
            "parou": parou}


def processar_links(links, abrir_ficha, con=None, limite=None, dormir=time.sleep,
                    pausa=lambda: random.uniform(PAUSA_MINIMA_SEGUNDOS, PAUSA_MAXIMA_SEGUNDOS),
                    ao_coletar=None, progresso=None):
    """
    Abre ficha por ficha respeitando limite por hora e pausa de ritmo humano.
    Empresa ja conhecida pelo código do lugar não é rebuscada.
    CAPTCHA para na hora, com o que já entrou guardado no funil.
    Devolve (empresas, resumo).
    """
    limite = limite or LimiteHora()
    empresas, puladas, abertas = [], 0, 0
    for link in links:
        codigo = codigo_do_link(link)
        if con is not None and codigo and ja_existe(con, {"codigo_lugar": codigo}):
            puladas += 1
            continue
        if not limite.pode_abrir():
            raise BloqueioDetectado(
                "Limite de " + str(limite.limite) + " fichas por hora atingido. "
                "O lote parou aqui para não forçar o Google. O que já entrou esta "
                "guardado no funil e rodar de novo depois continua de onde parou, "
                "sem rebuscar quem já está dentro.")
        if abertas:
            dormir(pausa())
        html, url_final = abrir_ficha(link)
        limite.registrar()
        abertas += 1
        motivo = detectar_bloqueio(html, url_final)
        if motivo:
            raise BloqueioDetectado(motivo)
        empresa = ler_ficha_html(html, url_final or link)
        if not empresa.get("nome"):
            continue
        empresa = enriquecer_do_site(empresa)
        empresas.append(empresa)
        if ao_coletar is not None:
            ao_coletar(empresa)
        if progresso is not None:
            progresso(abertas, len(links), limite.usadas(), limite.limite)
    return empresas, {"abertas": abertas, "puladas_ja_conhecidas": puladas,
                      "usadas_na_hora": limite.usadas(), "limite_hora": limite.limite}


def _erro_google(nicho, estado, cidade, bairro, erro):
    """Erro de rede ou do navegador vira recado curto, com a evidência."""
    texto = str(erro)
    m = re.search(r"net::[A-Z_]+", texto)
    evidencia = m.group(0) if m else type(erro).__name__
    return ColetorIndisponivel(
        "Não deu para abrir o Google Maps neste computador agora (" + evidencia +
        "). A consulta parou aqui e o que já entrou está guardado. "
        "Confira a internet e tente de novo. Consulta preparada: " +
        montar_consulta(nicho, estado, cidade, bairro) + ".")


def coletar_no_maps(nicho, estado, cidade, bairro="", limite=60, con=None,
                    ao_coletar=None, modo="detalhado", progresso=None, relato=None):
    """
    Coletor real do Google Maps, no desenho aprovado: navegador de verdade
    e visível, deslogado, um bairro por vez, limite por hora, pausa de
    ritmo humano e parada imediata no CAPTCHA.
    Modo rápido le só a lista de resultados. Modo detalhado abre cada ficha.
    """
    try:
        sync_playwright = importar_playwright()
    except ImportError:
        raise ColetorIndisponivel(
            "O coletor real precisa do Playwright com Chromium, que não está "
            "instalado neste ambiente. Instale uma vez, gratis, na pasta do "
            "projeto: python3 -m venv .venv, depois .venv/bin/pip install "
            "playwright, depois .venv/bin/playwright install chromium, e ligue "
            "com .venv/bin/python gleads.py. Nada foi coletado de verdade. "
            "A consulta preparada seria: " +
            montar_consulta(nicho, estado, cidade, bairro) +
            " (" + url_da_busca(nicho, estado, cidade, bairro) + ").")
    try:
        navegador, pagina = abrir_navegador(sync_playwright)
    except Exception as erro:
        raise _erro_google(nicho, estado, cidade, bairro, erro) from erro
    try:
        # Pede a versao brasileira mesmo com o servidor em outro pais.
        pagina.goto(url_da_busca(nicho, estado, cidade, bairro) + "?hl=pt-BR&gl=br",
                    timeout=60000)
        pagina.wait_for_timeout(3500)
        motivo = detectar_bloqueio(pagina.content(), pagina.url)
        if motivo:
            raise BloqueioDetectado(motivo)
        # Rola a lista de resultados com calma, como uma pessoa faria.
        lista = pagina.locator("div[role=feed]")
        # Servidor lento demora a receber mais empresas: rolar ate a lista parar
        # de crescer, em vez de um numero fixo de vezes.
        fim_do_prazo = time.monotonic() + 75
        antes, parada = 0, 0
        parou = "prazo"
        while time.monotonic() < fim_do_prazo:
            if lista.count():
                lista.first.hover()  # a roda so anda a lista com o mouse sobre ela
            pagina.mouse.wheel(0, 2400)
            pagina.wait_for_timeout(1200)
            agora = pagina.locator('a[href*="/maps/place/"]').count()
            parada = 0 if agora > antes else parada + 1
            antes = agora
            if pagina.locator("text=Você chegou ao final da lista").count():
                parou = "fim"
                break
            if agora >= limite:
                parou = "limite"
                break
            if parada >= 8:
                parou = "sem_crescer"
                break
        html_lista = pagina.content()
        motivo = detectar_bloqueio(html_lista, pagina.url)
        if motivo:
            raise BloqueioDetectado(motivo)
        da_lista = ler_lista_html(html_lista)[:limite]
        if not da_lista and "/maps/place/" in html_lista:
            # Tem empresa na pagina e o leitor nao entendeu: e falha, nao vazio.
            raise ColetorIndisponivel(
                "O Google mostrou empresas, mas o coletor não conseguiu ler. "
                "Isso é falha do coletor, não falta de empresa.")
        if relato is not None:
            relato.update(relato_da_coleta(da_lista, parou))
        if modo == "rápido":
            empresas = []
            for empresa in da_lista:
                if con is not None and ja_existe(con, empresa):
                    continue
                empresas.append(empresa)
            # Instagram e e-mail vem do site da empresa, varios ao mesmo tempo.
            with ThreadPoolExecutor(max_workers=10) as fila:
                empresas = list(fila.map(enriquecer_do_site, empresas))
            if ao_coletar is not None:
                for empresa in empresas:
                    ao_coletar(empresa)
            return empresas

        def abrir_ficha(link):
            pagina.goto(link, timeout=60000)
            pagina.wait_for_timeout(2500)
            return pagina.content(), pagina.url

        empresas, _resumo = processar_links(
            [e["link_maps"] for e in da_lista], abrir_ficha, con=con,
            ao_coletar=ao_coletar, progresso=progresso)
        return empresas
    except (BloqueioDetectado, ColetorIndisponivel):
        raise
    except Exception as erro:
        raise _erro_google(nicho, estado, cidade, bairro, erro) from erro
    finally:
        try:
            navegador.close()
        except Exception:
            pass
        try:
            navegador._mapro_playwright.stop()
        except Exception:
            pass


def cruzar_com_oficial(con, empresa_id, baixar=None):
    """Google alimenta tudo cruzado, sem misturar as fontes.

    A ficha do Google entra na área de escolha e, havendo base oficial
    guardada, o casamento com Receita e bases roda no mesmo cadastro:
    confiança alta liga o CNPJ e consulta a Receita, média ou baixa guarda
    a sugestão para a pessoa confirmar. Dado de terceiros continua
    separado e rotulado, nunca vira Google. Falha de fonte não derruba
    a consulta: fica registrada no histórico.
    """
    try:
        return casar_com_base_oficial(con, empresa_id, baixar=baixar)
    except Exception as erro:
        registrar(con, empresa_id,
                  "Cruzamento com base oficial não completou agora: " + str(erro) +
                  ". A ficha do Google ficou guardada na área de escolha.")
        con.commit()
        return {"casou": False, "erro": str(erro)}


def validar_garimpo(estado, cidade, bairro, nicho):
    """
    Estado, cidade, bairro e nicho sao os quatro obrigatorios juntos,
    nao pode separar. Bairro sozinho nao situa ninguem: primeiro a pessoa
    se situa no estado e na cidade, o bairro e o recorte do garimpo e o
    nicho diz o que procurar ali dentro.
    """
    faltando = [nome for nome, valor in
                (("estado", estado), ("cidade", cidade), ("bairro", bairro),
                 ("nicho", nicho))
                if not (valor or "").strip()]
    if faltando:
        raise ValueError(
            "Sem " + ", ".join(faltando) + " preenchido a consulta não começa. "
            "Estado, cidade, bairro e nicho são os quatro obrigatórios juntos: "
            "o bairro fatia o processo e o nicho diz o que procurar ali dentro.")


def validar_localizacao(estado, cidade, bairro):
    validar_garimpo(estado, cidade, bairro, "nicho")


def garimpar(con, estado, cidade, bairro, nicho, oferta, coletor=None, prova=False,
             modo="detalhado", baixar_cruzamento=None):
    """
    Roda o garimpo de um bairro e deixa cada empresa na área de escolha,
    assim que ela e coletada. Progresso guardado na tabela de lotes:
    se parar no meio, rodar de novo continua sem rebuscar quem já entrou.
    Devolve resumo com quantas entraram e quantas já existiam.
    """
    validar_garimpo(estado, cidade, bairro, nicho)
    coletor = coletor or coletar_no_maps
    cur = con.execute(
        "INSERT INTO lotes (estado, cidade, bairro, nicho, oferta, modo, status, "
        "criado_em, atualizado_em) VALUES (?, ?, ?, ?, ?, ?, 'rodando', ?, ?)",
        (estado, cidade, bairro, nicho, oferta, modo, agora(), agora()))
    lote_id = cur.lastrowid
    con.commit()
    contagem = {"coletadas": 0, "novas": 0, "repetidas": 0}

    def ao_coletar(empresa):
        empresa_id, criado = entrar_no_funil(con, empresa, estado, cidade, bairro, nicho,
                                    oferta, prova=prova)
        if criado and not prova:
            cruzar_com_oficial(con, empresa_id, baixar=baixar_cruzamento)
        contagem["coletadas"] += 1
        contagem["novas" if criado else "repetidas"] += 1
        con.execute(
            "UPDATE lotes SET coletadas = ?, novas = ?, repetidas = ?, "
            "atualizado_em = ? WHERE id = ?",
            (contagem["coletadas"], contagem["novas"], contagem["repetidas"],
             agora(), lote_id))
        con.commit()

    relato = {}
    try:
        parametros = inspect.signature(coletor).parameters
        aceita = ("ao_coletar" in parametros or
                  any(p.kind == inspect.Parameter.VAR_KEYWORD
                      for p in parametros.values()))
        if aceita:
            extra = {"relato": relato} if "relato" in parametros else {}
            empresas = coletor(nicho, estado, cidade, bairro, con=con,
                               ao_coletar=ao_coletar, modo=modo, **extra)
            ja_entrou = True
        else:
            empresas = coletor(nicho, estado, cidade, bairro)
            ja_entrou = False
    except (ColetorIndisponivel, BloqueioDetectado) as erro:
        con.execute("UPDATE lotes SET status = 'parado', motivo = ?, atualizado_em = ? "
                    "WHERE id = ?", (str(erro), agora(), lote_id))
        con.commit()
        raise
    except Exception as erro:
        motivo = ("A consulta parou por um erro inesperado (" +
                  type(erro).__name__ + "). O que já entrou está guardado "
                  "na área de escolha. Tente de novo.")
        con.execute("UPDATE lotes SET status = 'parado', motivo = ?, atualizado_em = ? "
                    "WHERE id = ?", (motivo, agora(), lote_id))
        con.commit()
        raise ColetorIndisponivel(motivo) from erro
    if not ja_entrou:
        for empresa in empresas or []:
            ao_coletar(empresa)
    con.execute("UPDATE lotes SET status = 'pronto', atualizado_em = ? WHERE id = ?",
                (agora(), lote_id))
    con.commit()
    return {"bairro": bairro, "coletadas": contagem["coletadas"],
            "novas_no_funil": contagem["novas"], "ja_existiam": contagem["repetidas"],
            "lote": lote_id, "relato": relato}


def garimpar_bairros(con, estado, cidade, bairros, nicho, oferta, coletor=None,
                     prova=False, modo="detalhado"):
    """
    Fila de bairros da mesma cidade: varre um depois do outro,
    cada lote marcado com seu bairro. Devolve a lista de resumos.
    """
    if isinstance(bairros, str):
        bairros = [b.strip() for b in bairros.split(",") if b.strip()]
    if not bairros:
        validar_garimpo(estado, cidade, "", nicho)
    resumos = []
    for bairro in bairros:
        resumos.append(garimpar(con, estado, cidade, bairro, nicho, oferta,
                                coletor=coletor, prova=prova, modo=modo))
    return resumos


def ultimos_lotes(con, quantos=5):
    return con.execute("SELECT * FROM lotes ORDER BY id DESC LIMIT ?",
                       (quantos,)).fetchall()


# ---------------------------------------------------------------- planilha opcional
# Planilha so como escolha da pessoa: o fluxo continua direto para o CRM
# proprio, sem planilha no meio. Nada e gerado no caminho do garimpo.
CAMPOS_PLANILHA = [
    ("nome", "Nome"), ("telefone", "Telefone"), ("whatsapp", "WhatsApp"),
    ("site", "Site"), ("tem_site_rotulo", "Tem site"), ("instagram", "Instagram"),
    ("facebook", "Facebook"), ("email", "E-mail"), ("avaliacao", "Avaliação"),
    ("qtd_avaliacoes", "Quantidade de avaliações"),
    ("nota", "Nota de oportunidade"), ("motivos", "Motivos"),
    ("estado", "Estado"), ("cidade", "Cidade"), ("bairro", "Bairro"),
    ("etapa", "Etapa no funil"), ("coletado_em", "Data da coleta"),
    ("nicho", "Nicho"), ("etiquetas", "Etiquetas"), ("responsavel", "Responsável"),
    ("proxima_acao", "Próxima ação"), ("proxima_acao_data", "Data do retorno"),
    ("horario", "Horário de funcionamento"), ("anuncia_rotulo", "Anuncia no Google"),
    ("cnpj", "CNPJ"), ("receita_situacao", "Situação na Receita"),
    ("mei_rotulo", "MEI ou empresa"),
]


def gerar_planilha_csv(linhas):
    """Arquivo de planilha que abre no Excel, campos separados, ponto e virgula."""
    saida = io.StringIO()
    escritor = csv.writer(saida, delimiter=";")
    escritor.writerow([rotulo for _campo, rotulo in CAMPOS_PLANILHA])
    for linha in linhas:
        empresa = dict(linha)
        empresa["whatsapp"] = "sim" if parece_celular(empresa.get("telefone")) else "não"
        empresa["tem_site_rotulo"] = situacao_site(empresa)[1]
        empresa["anuncia_rotulo"] = "sim" if empresa.get("anuncia") else "sem sinal na ficha"
        empresa["mei_rotulo"] = ("MEI" if empresa.get("receita_mei") == 1 else
                                 "Empresa" if empresa.get("receita_mei") == 0
                                 else "ainda não conferido")
        empresa["receita_situacao"] = empresa.get("receita_situacao") or "não conferida"
        escritor.writerow([
            str(empresa.get(campo)).replace(".", ",")
            if campo == "avaliacao" and empresa.get(campo) is not None
            else (empresa.get(campo) if empresa.get(campo) is not None else "")
            for campo, _rotulo in CAMPOS_PLANILHA])
    return "\ufeff" + saida.getvalue()


# ---------------------------------------------------------------- dados de prova
PROVA = [
    {"codigo_lugar": "prova-001", "nome": "Clínica Sorriso Vivo (prova)",
     "telefone": "(31) 98765-1001", "site": "https://instagram.com/clinicasorrisovivo",
     "endereco": "Rua das Flores, 120, Centro", "categoria": "Clínica odontológica",
     "avaliacao": 4.8, "qtd_avaliacoes": 210, "link_maps": ""},
    {"codigo_lugar": "prova-002", "nome": "Odonto Center BH (prova)",
     "telefone": "(31) 3222-2002", "site": "https://odontocenterbh.com.br",
     "email": "contato@odontocenterbh.com.br", "instagram": "@odontocenterbh",
     "endereco": "Av. Afonso Pena, 900, Centro", "categoria": "Clínica odontológica",
     "avaliacao": 4.6, "qtd_avaliacoes": 540, "link_maps": ""},
    {"codigo_lugar": "prova-003", "nome": "Dentista Popular Savassi (prova)",
     "telefone": "(31) 97654-3003", "site": "",
     "endereco": "Rua Pernambuco, 45, Savassi", "categoria": "Dentista",
     "avaliacao": 3.7, "qtd_avaliacoes": 18, "link_maps": ""},
    {"codigo_lugar": "prova-004", "nome": "Implantes Prime (prova)",
     "telefone": "(31) 96543-4004", "site": "https://linktr.ee/implantesprime",
     "endereco": "Rua Sergipe, 300, Savassi", "categoria": "Clínica odontológica",
     "avaliacao": 4.2, "qtd_avaliacoes": 64, "link_maps": ""},
    {"codigo_lugar": "prova-005", "nome": "OrthoKids BH (prova)",
     "telefone": "(31) 3333-5005", "site": "https://orthokidsbh.com.br",
     "instagram": "@orthokidsbh",
     "endereco": "Av. do Contorno, 1500, Lourdes", "categoria": "Ortodontia",
     "avaliacao": 4.9, "qtd_avaliacoes": 320, "link_maps": ""},
    {"codigo_lugar": "prova-006", "nome": "Sorriso Fácil Lourdes (prova)",
     "telefone": "(31) 95432-6006", "site": "",
     "endereco": "Rua Marília de Dirceu, 80, Lourdes", "categoria": "Dentista",
     "avaliacao": 4.1, "qtd_avaliacoes": 9, "link_maps": ""},
]


def limpar_tudo(con):
    """Volta ao zerado: apaga empresas, historico e lotes guardados."""
    for tabela in ("historico", "empresas", "lotes", "bases_oficiais"):
        con.execute("DELETE FROM " + tabela)
    con.commit()
    return {"limpo": True}


def carregar_prova(con):
    """Carrega os dados de prova, marcados como prova, pelo mesmo caminho real."""
    novas = repetidas = 0
    for empresa in PROVA:
        bairro = "Savassi" if "Savassi" in empresa["endereco"] else (
            "Lourdes" if "Lourdes" in empresa["endereco"] else "Centro")
        _, criado = entrar_no_funil(
            con, empresa, "MG", "Belo Horizonte", bairro,
            "clínica odontológica", "site e marketing para clínicas", prova=True)
        if criado:
            novas += 1
        else:
            repetidas += 1
    return {"coletadas": len(PROVA), "novas_no_funil": novas, "ja_existiam": repetidas}


# ---------------------------------------------------------------- tela local
def pagina(con, estado="", cidade="", bairro="", aviso="", nicho="", filtros=None):
    filtros = filtros or {}
    linhas = filtrar_funil(con, estado, cidade, bairro, nicho, **filtros)
    por_etapa = {etapa: [] for etapa in ETAPAS}
    for linha in linhas:
        if linha["no_crm"]:
            por_etapa[linha["etapa"]].append(linha)

    def cartao(e):
        selo = '<span class="selo prova">prova</span>' if e["prova"] else ""
        if e["nao_abordar"]:
            selo += '<span class="selo nao">não abordar</span>'
        if aviso_receita(dict(e)):
            selo += '<span class="selo nao">⚠ ' + aviso_receita(dict(e)) + "</span>"
        local = ", ".join(p for p in [e["bairro"], e["cidade"], e["estado"]] if p)
        botoes = "".join(
            '<button onclick="mover(' + str(e["id"]) + ',\'' + etapa + '\')">' + etapa + "</button>"
            for etapa in ETAPAS if etapa != e["etapa"])
        return (
            '<article class="cartao" data-cartao="' + str(e["id"]) + '">'
            '<div class="alca" data-alca="' + str(e["id"]) + '" '
            'title="Segure e arraste para outra etapa">⠿ ARRASTAR</div>'
            '<header><strong>' + e["nome"] + "</strong>" + selo +
            '<span class="nota">' + str(e["nota"]) + "</span></header>"
            "<p>" + (e["telefone"] or "sem telefone") + " | " + local + "</p>"
            "<p>" + (e["categoria"] or "") + " | avaliação " +
            (str(e["avaliacao"]).replace(".", ",") if e["avaliacao"] is not None else "sem nota") +
            "</p>"
            '<p class="motivos">' + (e["motivos"] or "") + "</p>"
            "<p>Próxima ação: " + (e["proxima_acao"] or "") + "</p>"
            '<details><summary>Mensagem preparada (revisar antes de enviar)</summary><p>' +
            (e["mensagem"] or "") + "</p></details>"
            '<form method="post" action="/retorno" class="mini-form">'
            '<input type="hidden" name="id" value="' + str(e["id"]) + '">'
            '<label>Retorno <input type="date" name="data" value="' + (e["proxima_acao_data"] or "") + '"></label>'
            '<input name="acao" placeholder="Próxima ação" value="' + html_lib.escape(e["proxima_acao"] or "", quote=True) + '">'
            '<button type="submit">Agendar</button></form>'
            '<form method="post" action="/etiquetas" class="mini-form">'
            '<input type="hidden" name="id" value="' + str(e["id"]) + '">'
            '<input name="etiquetas" placeholder="Etiquetas, separadas por vírgula" value="' + html_lib.escape(e["etiquetas"] or "", quote=True) + '">'
            '<input name="responsavel" placeholder="Responsável" value="' + html_lib.escape(e["responsavel"] or "", quote=True) + '">'
            '<button type="submit">Guardar</button></form>'
            '<div class="acoes">' + botoes + "</div></article>")

    def esc(v):
        return html_lib.escape(str(v or ""), quote=True)

    def cartao_detalhado(e):
        empresa = dict(e)
        codigo_site, rotulo_site = situacao_site(empresa)
        whatsapp = link_whatsapp(empresa.get("telefone"))
        selos = '<span class="selo prova">prova</span>' if e["prova"] else ""
        if e["nao_abordar"]:
            selos += '<span class="selo nao">não abordar</span>'
        if aviso_receita(empresa):
            selos += '<span class="selo nao">⚠ ' + esc(aviso_receita(empresa)) + "</span>"
        elif not (empresa.get("receita_situacao") or ""):
            selos += '<span class="selo prova">situação não conferida</span>'
        if empresa.get("receita_mei") == 1:
            selos += '<span class="selo prova">MEI</span>'
        elif empresa.get("receita_mei") == 0:
            selos += '<span class="selo prova">Empresa</span>'
        # Cartao simples igual a lista do Google: nome, avaliacao, endereco
        # e botoes em pilula. O resto fica atras do toque Ver tudo.
        if e["avaliacao"] is not None:
            linha_meta = (str(e["avaliacao"]).replace(".", ",") +
                          ' <span class="estrela">★</span>')
        else:
            linha_meta = "Sem avaliação"
        if e["categoria"]:
            linha_meta += " · " + esc(e["categoria"])
        partes_local = []
        if e["horario"]:
            classe_h = "fechado" if e["horario"].strip().lower().startswith("fechado") else "aberto"
            partes_local.append('<span class="' + classe_h + '">' + esc(e["horario"]) + "</span>")
        endereco = ", ".join(x for x in [e["endereco"], e["cidade"], e["estado"]] if x)
        if endereco:
            partes_local.append(esc(endereco))
        destino = quote_plus(", ".join(x for x in
                             [e["endereco"] or e["nome"], e["cidade"], e["estado"]] if x))
        pilulas = []
        if e["telefone"]:
            pilulas.append('<a class="pilula" href="tel:+55' + so_digitos(e["telefone"]) +
                           '">☎ Ligar</a>')
        pilulas.append('<a class="pilula" href="https://www.google.com/maps/dir/?api=1'
                       '&destination=' + destino + '" target="_blank" rel="noopener">➤ Rotas</a>')
        if codigo_site == "tem":
            pilulas.append('<a class="pilula" href="' + esc(link_site(e["site"])) +
                           '" target="_blank" rel="noopener">◎ Site</a>')
        elif codigo_site == "so_rede_social":
            pilulas.append('<span class="pilula semsite">Sem site, só rede social</span>')
        else:
            pilulas.append('<span class="pilula semsite">Sem site</span>')
        if whatsapp and not e["nao_abordar"]:
            pilulas.append('<a class="pilula" href="' + whatsapp +
                           '" target="_blank" rel="noopener">WhatsApp</a>')
        motivo_curto = (e["motivos"] or "").split(", ")[0]
        def sinal(tem, rotulo_tem, rotulo_nao):
            return ('<span class="sinal tem">✓ ' + rotulo_tem + "</span>" if tem
                    else '<span class="sinal nao">✕ ' + rotulo_nao + "</span>")
        sinais_html = ('<div class="sinais">'
                       + sinal(bool(e["instagram"]), "Instagram", "Sem Instagram")
                       + sinal(bool(whatsapp), "WhatsApp", "Sem WhatsApp")
                       + sinal(codigo_site == "tem", "Site", "Sem site")
                       + '<span class="sinal pontos">Pontuação ' + str(e["nota"]) +
                       (" <small>" + esc(motivo_curto) + "</small>" if motivo_curto else "") +
                       "</span></div>")
        nota_discreta = sinais_html
        receita = {}
        if empresa.get("receita_dados"):
            try:
                receita = json.loads(empresa["receita_dados"])
            except (ValueError, TypeError):
                receita = {}
        def linha_fonte(rotulo, valor):
            return ('<div class="linha-fonte"><span class="rotulo">' + esc(rotulo) +
                    '</span><span>' + esc(valor or "não achado") + "</span></div>")
        google_html = "".join([
            linha_fonte("Nome que o cliente vê", e["nome"]),
            linha_fonte("Avaliação", (str(e["avaliacao"]).replace(".", ",") + " com " +
                        str(e["qtd_avaliacoes"] or 0) + " avaliações")
                        if e["avaliacao"] is not None else "sem avaliação"),
            linha_fonte("Horário", e["horario"] or "não mostrado na ficha"),
            linha_fonte("Site", e["site"] or "não tem site"),
            linha_fonte("Telefone", e["telefone"]),
            linha_fonte("Endereço da ficha", endereco),
        ])
        if receita:
            receita_html = "".join([
                linha_fonte("CNPJ", receita.get("cnpj")),
                linha_fonte("Razão social", receita.get("razao_social")),
                linha_fonte("Nome fantasia", receita.get("nome_fantasia")),
                linha_fonte("Situação", receita.get("situacao")),
                linha_fonte("Atividade principal", receita.get("atividade")),
                linha_fonte("Data de abertura", receita.get("abertura")),
                linha_fonte("Porte", receita.get("porte")),
                linha_fonte("MEI ou empresa", "MEI" if receita.get("mei")
                            else "Empresa de outro porte"),
                linha_fonte("Endereço oficial", receita.get("endereco_oficial")),
                linha_fonte("Telefone oficial", receita.get("telefone_oficial")),
                linha_fonte("E-mail oficial", receita.get("email_oficial")),
            ])
        else:
            receita_html = ('<p class="limite-mapa">Situação não conferida. '
                            'Informe o CNPJ abaixo e aperte Consultar na Receita.</p>')
        sinais = divergencias_fontes(empresa)
        sinais_html = ""
        if sinais:
            sinais_html = ('<div class="divergencias"><strong>Divergência entre as fontes:</strong><ul>' +
                           "".join("<li>" + esc(x) + "</li>" for x in sinais) + "</ul></div>")
        fontes_html = ('<div class="fontes">'
                       '<div class="fonte"><h4>Google, a vitrine do cliente</h4>' + google_html + "</div>"
                       '<div class="fonte"><h4>Receita Federal, o oficial</h4>' + receita_html + "</div>"
                       "</div>" + sinais_html)
        blocos = []
        for rotulo, valor in blocos_empresa(empresa):
            if rotulo == "CNPJ na Receita":
                continue
            conteudo = esc(valor)
            if rotulo == "Site" and empresa.get("site"):
                conteudo = esc(rotulo_site) + ': <a href="' + esc(link_site(empresa["site"])) + \
                    '" target="_blank" rel="noopener">' + esc(empresa["site"]) + "</a>"
            if rotulo == "WhatsApp" and whatsapp and not e["nao_abordar"]:
                conteudo += ' | <a href="' + whatsapp + '" target="_blank" rel="noopener">' + \
                    "abrir conversa manual</a>"
            classe = "bloco"
            if rotulo == "Site":
                classe += " site-" + codigo_site
            blocos.append('<div class="' + classe + '"><span class="rotulo">' + esc(rotulo) +
                          '</span><span class="valor">' + conteudo + "</span></div>")
        historico = con.execute(
            "SELECT quando, texto FROM historico WHERE empresa_id = ? ORDER BY id",
            (e["id"],)).fetchall()
        hist_html = "<br>".join(esc(h["quando"]) + ": " + esc(h["texto"]) for h in historico) \
            or "Sem registro ainda."
        blocos.append('<div class="bloco"><span class="rotulo">Mensagem preparada, '
                      'revisar antes de enviar</span><span class="valor">' +
                      esc(e["mensagem"] or "") + "</span></div>")
        blocos.append('<div class="bloco"><span class="rotulo">Histórico</span>'
                      '<span class="valor">' + hist_html + "</span></div>")
        casamento_html = ""
        if empresa.get("casamento_sugerido"):
            try:
                sug = json.loads(empresa["casamento_sugerido"])
                casamento_html = ('<div class="divergencias"><strong>Casamento sugerido com a '
                    'base oficial:</strong> ' + esc(sug["nome"]) + ", confiança " +
                    esc(sug["rotulo"]) + " (" + str(sug["confianca"]) + "): " +
                    esc(", ".join(sug["motivos"])) +
                    '. Confiança baixa ou média só casa com a sua confirmação.'
                    '<form method="post" action="/casamento-confirmar">'
                    '<input type="hidden" name="id" value="' + str(e["id"]) + '">'
                    '<button type="submit">Confirmar casamento e consultar a Receita</button>'
                    "</form></div>")
            except (ValueError, TypeError, KeyError):
                casamento_html = ""
        formularios = (
            '<form method="post" action="/casar" class="mini-form">'
            '<input type="hidden" name="id" value="' + str(e["id"]) + '">'
            '<button type="submit">Casar com a base oficial e a Receita</button></form>'
            '<form method="post" action="/cnpj" class="mini-form">'
            '<input type="hidden" name="id" value="' + str(e["id"]) + '">'
            '<input name="cnpj" inputmode="numeric" placeholder="CNPJ 00.000.000/0000-00" '
            'value="' + esc(e["cnpj"] or "") + '" aria-label="CNPJ da empresa" '
            'oninput="this.value=mascararCnpj(this.value)">'
            '<button type="submit">Consultar na Receita</button></form>'
            '<form method="post" action="/retorno" class="mini-form">'
            '<input type="hidden" name="id" value="' + str(e["id"]) + '">'
            '<label>Retorno <input type="date" name="data" value="' +
            esc(e["proxima_acao_data"] or "") + '"></label>'
            '<input name="acao" placeholder="Próxima ação" value="' +
            esc(e["proxima_acao"] or "") + '"><button type="submit">Agendar</button></form>'
            '<form method="post" action="/etiquetas" class="mini-form">'
            '<input type="hidden" name="id" value="' + str(e["id"]) + '">'
            '<input name="etiquetas" placeholder="Etiquetas, separadas por vírgula" value="' +
            esc(e["etiquetas"] or "") + '">'
            '<input name="responsavel" placeholder="Responsável" value="' +
            esc(e["responsavel"] or "") + '"><button type="submit">Guardar</button></form>')
        escolha = ('<label class="escolha"><input type="checkbox" checked disabled> '
                   'Já está no CRM</label>' if e["no_crm"] else
                   '<label class="escolha"><input type="checkbox" class="caixa-escolha" '
                   'name="selecionada" value="' + str(e["id"]) + '"> '
                   'Selecionar para o CRM</label>')
        return ('<article class="empresa" tabindex="0" data-mapa="' + esc(url_mapa_empresa(empresa)) +
                '" onclick="apontarMapa(this, event)">' + escolha +
                "<h3>" + esc(e["nome"]) + selos + "</h3>" +
                '<div class="linha-meta">' + linha_meta + "</div>" +
                '<div class="linha-local">' + " · ".join(partes_local) + "</div>" +
                '<div class="pilulas">' + "".join(pilulas) + "</div>" +
                nota_discreta +
                '<details class="vertudo"><summary>Ver tudo</summary>' + fontes_html + casamento_html +
                "".join(blocos) + formularios + "</details></article>")

    # Bairro em foco na tela visual: o do filtro, senão o da primeira empresa.
    bairro_foco = bairro or (linhas[0]["bairro"] if linhas else "")
    cidade_foco = cidade or (linhas[0]["cidade"] if linhas else "")
    estado_foco = estado or (linhas[0]["estado"] if linhas else "")
    do_bairro = [e for e in linhas if not bairro_foco or e["bairro"] == bairro_foco]
    if bairro_foco:
        mapa_html = ('<iframe id="mapa" title="Mapa do bairro" loading="lazy" data-src="' +
                     esc(url_mapa_embutido(estado_foco, cidade_foco, bairro_foco)) + '"></iframe>'
                     '<p class="limite-mapa">Mapa do Google embutido sem chave paga, buscando ' +
                     esc(bairro_foco) + ", " + esc(cidade_foco) + ", " + esc(estado_foco) +
                     ". É essa busca que faz o Google desenhar o contorno do bairro quando ele "
                     "reconhece o bairro como lugar. Sem chave paga, o contorno não é garantido "
                     "em todo bairro: se não aparecer, o mapa mostra a região do bairro do mesmo jeito. "
                     "O mapa só carrega quando você abre este apoio, para não atrasar a tela.</p>")
    else:
        mapa_html = ('<p class="limite-mapa"></p>')
    empresas_no_foco = filtrar_funil(con, estado, cidade, bairro, nicho)
    if do_bairro:
        lista_html = "".join(cartao_detalhado(e) for e in do_bairro)
    elif nicho and bairro_foco and not empresas_no_foco:
        coleta_pronta = con.execute(
            "SELECT 1 FROM lotes WHERE lower(estado)=lower(?) AND "
            "lower(cidade)=lower(?) AND lower(bairro)=lower(?) AND "
            "lower(nicho)=lower(?) AND status='pronto' LIMIT 1",
            (estado_foco, cidade_foco, bairro_foco, nicho)).fetchone()
        if coleta_pronta:
            lista_html = ('<div class="vazio"><strong>Não tem empresa neste nicho '
                          'neste bairro.</strong><br>' + esc(nicho) + ' | ' +
                          esc(bairro_foco) + '<br><a class="botao-nova-consulta" '
                          'href="#formulario">Nova consulta</a></div>')
        else:
            lista_html = ('<div class="vazio"><strong>Consulta ainda não '
                          'rodou.</strong><br>' + esc(nicho) + ' | ' +
                          esc(bairro_foco) + '<br><a class="botao-nova-consulta" '
                          'href="#formulario">Fazer a consulta</a></div>')
    elif empresas_no_foco:
        lista_html = ('<div class="vazio"><strong>Nenhuma empresa com esses '
                      'filtros.</strong><br><a class="botao-nova-consulta" '
                      'href="#formulario">Nova consulta</a></div>')
    else:
        lista_html = ('<div class="vazio"><strong>Nada aqui ainda.</strong><br>'
                      '<a class="botao-nova-consulta" href="#formulario">'
                      'Nova consulta</a></div>')
    filtros_oculto = ' hidden' if not empresas_no_foco else '' 
    if do_bairro:
        barra_escolha = ('<form method="post" action="/enviar-crm" id="formEscolha">'
                         '<p class="sub">'
                         '<strong id="contadorEscolha">0 selecionados</strong></p>'
                         '<button class="secundario" type="button" id="selecionarFiltrados">'
                         'Selecionar todos os filtrados</button> '
                         '<button type="submit">Enviar selecionados para o CRM</button>'
                         + lista_html + "</form>")
    else:
        barra_escolha = lista_html
    tela_visual = ('<section class="visual"><div class="lado-empresas"><h2>Empresas (' +
                   str(len(do_bairro)) + ')</h2>'
                   '<p class="caminho"><a href="#formulario" '
                   'aria-label="Voltar para a consulta">← Voltar</a>'
                   '<span>MAPro / Empresas</span>'
                   '<a class="botao-nova-consulta" href="#formulario">'
                   'Nova consulta</a></p>' + barra_escolha +
                   '</div><details class="lado-mapa" id="mapaApoio"><summary><strong>Mapa</strong>: ' +
                   esc(", ".join(x for x in [bairro_foco, cidade_foco, estado_foco] if x) or "bairro") +
                   "</summary>" + mapa_html + "</details></section>")

    colunas = "".join(
        '<section class="coluna" data-etapa="' + etapa + '"><h2>' + etapa +
        ' <small class="contador">' + str(len(por_etapa[etapa])) + "</small></h2>" +
        ("".join(cartao(e) for e in por_etapa[etapa]) or
         '<div class="soltar">Solte um cartão aqui</div>') + "</section>"
        for etapa in ETAPAS)

    aviso_html = '<p class="aviso">' + aviso + "</p>" if aviso else ""
    total_empresas = con.execute("SELECT COUNT(*) c FROM empresas").fetchone()["c"]
    if total_empresas == 0:
        aviso_html += '<section class="painel"><h2>Web Scraping</h2></section>'
    from urllib.parse import urlencode
    filtro_qs = urlencode({k: v for k, v in
                           (("estado", estado), ("cidade", cidade), ("bairro", bairro), ("nicho", nicho)) if v})
    botao_planilha = ('<a class="baixar-planilha" href="/planilha.csv' +
                      ("?" + filtro_qs if filtro_qs else "") +
                      '">Baixar planilha</a>')
    lotes = ultimos_lotes(con)
    if lotes:
        itens = "".join(
            "<li>" + esc(l["bairro"]) + ", " + esc(l["cidade"]) + ", " + esc(l["estado"]) +
            " | " + esc(l["nicho"]) + " | " + esc(l["status"]) + " | " +
            str(l["coletadas"]) + " coletadas, " + str(l["novas"]) + " novas, " +
            str(l["repetidas"]) + " já existiam" +
            (" | " + esc(l["motivo"]) if l["motivo"] else "") + "</li>"
            for l in lotes)
        lotes_html = ('<section class="lotes"><h2>Últimas consultas</h2><ul>' +
                      itens + "</ul></section>")
    else:
        lotes_html = ''
    fora = empresas_fora_situacao(con)
    if fora:
        itens_fora = "".join(
            "<li><strong>" + esc(e["nome"]) + "</strong> | CNPJ " + esc(e["cnpj"] or "") +
            " | situação " + esc(e["receita_situacao"]) + " na Receita | " +
            esc(e["bairro"]) + ", " + esc(e["cidade"]) + ", " + esc(e["estado"]) +
            " | fora do funil</li>" for e in fora)
        fora_html = ('<section class="painel"><h2>Fora por situação na Receita (' +
                     str(len(fora)) + ')</h2><ul>' + itens_fora + "</ul></section>")
    else:
        fora_html = ""
    agenda = agenda_retornos(con)
    def itens_agenda(lista):
        return "".join("<li><strong>" + esc(e["nome"]) + "</strong> | " +
                       esc(e["proxima_acao_data"]) + " | " + esc(e["proxima_acao"]) +
                       " | " + esc(e["bairro"]) + ", " + esc(e["cidade"]) + "</li>"
                       for e in lista) or "<li>Nenhum.</li>"
    aviso_agenda = ""
    if agenda["atrasadas"] or agenda["hoje"]:
        aviso_agenda = ('<p class="aviso">Agenda: ' +
                        str(len(agenda["atrasadas"])) + " atrasadas, " +
                        str(len(agenda["hoje"])) + " para hoje.</p>")
    agenda_html = ('<section class="painel"><p class="caminho"><a href="#formulario" aria-label="Voltar para a consulta">← Voltar</a><span>MAPro / Agenda</span></p><h2>Agenda</h2>'
                   "<h3>Atrasadas</h3><ul>" + itens_agenda(agenda["atrasadas"]) + "</ul>"
                   "<h3>Hoje</h3><ul>" + itens_agenda(agenda["hoje"]) + "</ul>"
                   "<h3>Próximas</h3><ul>" + itens_agenda(agenda["proximas"]) + "</ul></section>")
    rel = relatorio(con)
    rende = rel["bairro_que_mais_rende"] or {}
    relatorio_html = ('<section class="painel"><p class="caminho"><a href="#formulario" aria-label="Voltar para a consulta">← Voltar</a><span>MAPro / Relatório</span></p><h2>Relatório</h2><ul>'
        "<li>No funil: " + str(rel["total"]) + "</li>"
        "<li>Fora por situação na Receita: " + str(rel["fora_situacao"]) +
        " | Situação não conferida: " + str(rel["nao_conferidas"]) + "</li>"
        "<li>MEI: " + str(rel["mei"]) + " | Empresa: " +
        str(rel["empresa"]) + " | Ainda não conferido: " +
        str(rel["nao_conferidas"]) + "</li>"
        "<li>Sem site: " + str(rel["sem_site"]) + "</li>"
        "<li>Abordadas: " + str(rel["abordadas"]) + " | Responderam: " +
        str(rel["responderam"]) + " | Viraram cliente: " + str(rel["clientes"]) + "</li>"
        "<li>Por bairro: " + esc(", ".join(str(x["bairro"]) + " (" + str(x["total"]) + ")"
                                           for x in rel["por_bairro"])) + "</li>"
        "<li>Por nicho: " + esc(", ".join(str(x["nicho"]) + " (" + str(x["total"]) + ")"
                                          for x in rel["por_nicho"])) + "</li>"
        "<li>Bairro que mais rende: " + esc(rende.get("bairro") or "ainda nenhum") +
        " (" + str(rende.get("clientes") or 0) + " clientes, " +
        str(rende.get("responderam") or 0) + " respostas)</li></ul></section>")
    resumo_bases = resumo_bases_oficiais(con)
    blocos_bases = []
    cnpjs_no_crm = {so_digitos(l["cnpj"]) for l in con.execute(
        "SELECT cnpj FROM empresas WHERE no_crm = 1 AND cnpj IS NOT NULL")}
    for chave_setor, setor in SETORES_OFICIAIS.items():
        contagens = ", ".join(g + ": " + str(resumo_bases[chave_setor].get(g, 0))
                              for g in setor["grupos"])
        itens_base = listar_base_oficial(con, chave_setor)[:60]
        def caixa_base(i):
            if so_digitos(i["cnpj"]) and so_digitos(i["cnpj"]) in cnpjs_no_crm:
                return ('<label class="escolha"><input type="checkbox" checked disabled> '
                        'Já está no CRM</label>')
            return ('<label class="escolha"><input type="checkbox" class="caixa-base" '
                    'name="base_selecionada" value="' + str(i["id"]) + '"> '
                    'Selecionar para o CRM</label>')
        cartoes_base = "".join(
            '<article class="empresa">' + caixa_base(i) + '<h3>' + esc(i["nome"]) +
            '<span class="selo prova">' + esc(i["grupo"]) + "</span></h3>"
            '<div class="linha-local">' + esc(", ".join(x for x in
                [i["endereco"], i["bairro"], i["cidade"], i["estado"]] if x)) + "</div>"
            '<div class="sinais"><span class="sinal nao">✕ Sem Instagram</span>'
            '<span class="sinal ' + ("tem\">✓ WhatsApp" if parece_celular(i["telefone"])
                                    else "nao\">✕ Sem WhatsApp") + "</span>"
            '<span class="sinal nao">✕ Sem site</span>'
            '<span class="sinal pontos">Está na base oficial e não está no Google</span></div>'
            "<p>" + esc(i["detalhe"]) + " | Fonte: " + esc(i["fonte"]) +
            " (" + esc(i["fonte_data"]) + ")</p>"
            '</article>'
            for i in itens_base) or ('<p class="limite-mapa">Nada guardado. Cole o recorte abaixo.</p>')
        idade = idade_da_base(con, chave_setor)
        aviso_idade = ""
        if idade["total"]:
            aviso_idade = (" Data da base: " + esc(idade["data"]) + ", baixada em " +
                           esc(idade["importado_em"]) + "." +
                           (" <strong>Aviso: base velha, mais de 45 dias. "
                            "Atualize com um toque.</strong>" if idade["velha"] else ""))
        blocos_bases.append(
            '<section class="painel"><h3>' + setor["rotulo"] + " (" +
            str(resumo_bases[chave_setor]["total"]) + " guardados)</h3>"
            "<p>Separados: " + esc(contagens) + "." + aviso_idade +
            " Fonte oficial: " + esc(setor["fonte"]) +
            '. <a href="' + setor["pagina"] + '" target="_blank" rel="noopener">Abrir a fonte</a> | '
            '<a href="/base.csv?setor=' + chave_setor + '">Baixar arquivo fatiado para a página do GitHub</a></p>'
            '<form class="garimpo" method="post" action="/base-baixar">'
            '<input type="hidden" name="setor" value="' + chave_setor + '">'
            '<label>Estado<input name="estado" placeholder="MG" required></label>'
            '<label>Cidade<input name="cidade" placeholder="Belo Horizonte" required></label>'
            '<button type="submit">Baixar da fonte oficial e fatiar</button></form>'
            '<details><summary>Importar arquivo fatiado desta lista</summary>'
            '<form method="post" action="/base-importar">'
            '<input type="hidden" name="setor" value="' + chave_setor + '">'
            '<label>Estado do recorte <input name="estado"></label> '
            '<label>Cidade do recorte <input name="cidade"></label><br>'
            '<textarea name="conteudo" rows="5" style="width:100%" '
            'placeholder="Cole aqui o conteúdo do arquivo da fonte oficial"></textarea><br>'
            '<button type="submit">Importar sem misturar</button></form></details>'
            '<form method="post" action="/base-enviar" class="form-base-escolha">'
            '<p class="sub">'
            '<strong class="contador-base">0 selecionados</strong></p>'
            '<button class="secundario" type="button" class="selecionar-base">'
            'Selecionar todos os filtrados</button> '
            '<button type="submit">Enviar selecionados para o CRM</button>'
            + cartoes_base + "</form></section>")
    bases_html = ('<section class="painel"><p class="caminho"><a href="#formulario" aria-label="Voltar para a consulta">← Voltar</a><span>MAPro / Bases oficiais</span></p><h2>Bases oficiais</h2>'
                  ""
                  '<form method="post" action="/base-atualizar">'
                  '<button type="submit">Atualizar bases</button></form>'
                  "</section>" + "".join(blocos_bases))
    ferramentas_html = """<section class="painel"><p class="caminho"><a href="#formulario" aria-label="Voltar para a consulta">← Voltar</a><span>MAPro / Ferramentas</span></p><h2>Ferramentas</h2>
<p><a class="botao-link" href="/copia.json">Baixar cópia de segurança</a>
<a class="botao-link" href="/atualizacao">Conferir atualização</a>
<a class="botao-link" href="https://github.com/gazzire/MAPro" target="_blank" rel="noopener">Abrir o MAPro no GitHub</a></p>
<details><summary>Importar lista</summary>
<p>Cole a planilha texto. Repetido não duplica.</p>
<form method="post" action="/importar">
<label>Estado <input name="estado"></label> <label>Cidade <input name="cidade"></label>
<label>Bairro <input name="bairro"></label> <label>Nicho <input name="nicho"></label>
<label>Oferta <input name="oferta"></label><br>
<textarea name="conteudo" rows="6" style="width:100%" placeholder="nome;telefone;site;estado;cidade;bairro;nicho"></textarea><br>
<button type="submit">Importar sem duplicar</button></form></details>
<details><summary>Restaurar cópia de segurança</summary>
<p>Cole a cópia. Ela troca os dados atuais.</p>
<form method="post" action="/restaurar">
<textarea name="conteudo" rows="6" style="width:100%"></textarea><br>
<button type="submit">Restaurar cópia</button></form></details>
<details><summary>Mensagem por nicho</summary>
<form method="post" action="/apresentacao">
<label>Como você se apresenta <input name="texto" maxlength="120" placeholder="Aqui é Maria, da Studio Z"></label>
<button type="submit">Guardar apresentação</button></form>
<p>{apresentacao} {nome} {nicho} {oferta} {bairro} {cidade}</p>
<form method="post" action="/modelo">
<label>Nicho <input name="nicho" required></label><br>
<textarea name="texto" rows="4" style="width:100%" required></textarea><br>
<button type="submit">Guardar modelo</button></form></details>
</section>
<section class="painel"><h2>Tenha o seu MAPro</h2>
<ol>
<li>Abra <a href="https://github.com/gazzire/MAPro" target="_blank" rel="noopener">github.com/gazzire/MAPro</a>.</li>
<li>Aperte <strong>Fork</strong>.</li>
<li>Ligue o <strong>Pages</strong>: <strong>main</strong>, pasta <strong>docs</strong>.</li>
<li>Seu endereço: <strong>usuario.github.io/MAPro</strong>.</li>
</ol>
<p>Cada um com a sua cópia e os seus dados.</p>
</section>
<section class="painel"><h2>Ajuda</h2>
<ul>
<li>Os quatro campos, juntos. Bairros por vírgula.</li>
<li>Robô deslogado. Para no CAPTCHA.</li>
<li>Só o selecionado vai para o CRM.</li>
<li>Mensagem é rascunho. Revise antes.</li>
<li>Não abordar fica fora.</li>
<li>Fontes: IBGE, OpenStreetMap, ViaCEP, ANP, Inep, CNES e Receita.</li>
</ul></section>"""
    return """<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark light">
<meta name="description" content="MAPro: Web Scraping no Google Maps por estado, cidade, bairro e nicho, com CRM próprio. O resultado fica na área de escolha e só o selecionado nasce no funil, sem planilha no meio.">
<meta name="theme-color" content="#0c0f14">
<script>
(function(){
  var tema = null;
  try{ tema = localStorage.getItem("mapro-tema"); }catch(e){}
  if(tema !== "claro" && tema !== "escuro"){
    tema = (window.matchMedia && window.matchMedia("(prefers-color-scheme: light)").matches)
      ? "claro" : "escuro";
  }
  document.documentElement.setAttribute("data-tema", tema);
  var metaTema = document.querySelector('meta[name="theme-color"]');
  if(metaTema) metaTema.setAttribute("content", tema==="claro" ? "#f7f4ec" : "#0c0f14");
})();
</script>
<title>MAPro - Web Scraping</title>
<style>
:root{--raio:16px;--espaco-1:8px;--espaco-2:16px;--espaco-3:24px;--espaco-4:36px;--fonte-titulo:Georgia,'Times New Roman',serif;--fonte-texto:system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;--fundo:#0c0f14;--painel:#151a22;--painel2:#1d242f;--campo:#0f141c;--texto:#f5f2ea;--suave:#c2cad6;--linha:#39434f;--linha-forte:#55626f;--destaque:#ffc42e;--destaque-fundo:#f5b921;--destaque-texto:#1a1202;--verde:#5ee08d;--vermelho:var(--vermelho);--azul:#8fc2ff;--placeholder:#93a1b1;--selo-prova-fundo:#453610;--selo-prova-texto:#ffd45e;--selo-nao-fundo:#4a1712;--selo-nao-texto:#ffb0a3;--aviso-fundo:#2b2110;--sombra:0 14px 34px rgba(0,0,0,.55);color-scheme:dark}
html[data-tema="claro"]{--fundo:#f7f4ec;--painel:#ffffff;--painel2:#f1ebdd;--campo:#ffffff;--texto:#171c24;--suave:#3f4a59;--linha:#c9bfa8;--linha-forte:#8d8271;--destaque:#7c5600;--destaque-fundo:#f5b921;--destaque-texto:#1a1202;--verde:#0d6b34;--vermelho:#b42318;--azul:#0b4f9e;--placeholder:#5d6875;--selo-prova-fundo:#fbe9b7;--selo-prova-texto:#6b4a00;--selo-nao-fundo:#fbd9d3;--selo-nao-texto:#8f1d12;--aviso-fundo:#fdf3d8;--sombra:0 14px 34px rgba(60,45,10,.28);color-scheme:light}
@media (prefers-color-scheme: light){ html:not([data-tema]){--fundo:#f7f4ec;--painel:#ffffff;--painel2:#f1ebdd;--campo:#ffffff;--texto:#171c24;--suave:#3f4a59;--linha:#c9bfa8;--linha-forte:#8d8271;--destaque:#7c5600;--destaque-fundo:#f5b921;--destaque-texto:#1a1202;--verde:#0d6b34;--vermelho:#b42318;--azul:#0b4f9e;--placeholder:#5d6875;--selo-prova-fundo:#fbe9b7;--selo-prova-texto:#6b4a00;--selo-nao-fundo:#fbd9d3;--selo-nao-texto:#8f1d12;--aviso-fundo:#fdf3d8;--sombra:0 14px 34px rgba(60,45,10,.28);color-scheme:light} }
*{box-sizing:border-box}
body{font-family:system-ui,sans-serif;margin:0;background:var(--fundo);color:var(--texto)}
header.topo{padding:16px 20px;background:var(--painel)}
h1{margin:0;font-size:22px} .sub{color:var(--suave);margin:4px 0 0}
form.garimpo{display:flex;flex-wrap:wrap;gap:8px;padding:14px 20px;background:var(--painel);border-top:1px solid var(--linha)}
form.garimpo label{font-size:12px;color:var(--suave);display:flex;flex-direction:column;gap:4px}
input,select{background:var(--campo);color:var(--texto);border:1.5px solid var(--linha-forte);border-radius:8px;padding:9px}
button{background:var(--destaque-fundo);color:var(--destaque-texto);}
button.secundario{background:var(--painel);color:var(--texto);border:1.5px solid var(--linha-forte);font-weight:600}
button#tema{border-color:var(--destaque);color:var(--destaque);font-weight:800}
button{border:0;border-radius:8px;padding:10px 14px;font-weight:700;cursor:pointer}
.baixar-planilha{float:right;color:var(--suave);font-size:12px;border:1px solid var(--linha-forte);border-radius:8px;padding:6px 10px;text-decoration:none}
.lotes{padding:4px 20px;color:var(--suave);font-size:13px}.lotes h2{font-size:14px;color:var(--texto)}
.aviso{margin:12px 20px;padding:12px;background:var(--aviso-fundo);color:var(--texto);border:1px solid var(--linha);border-left:4px solid var(--destaque);border-radius:10px}
.visual{display:block;padding:16px 20px}
.lado-mapa{margin-top:18px}
.lado-empresas{flex:1;min-width:320px}
.lado-mapa h2,.lado-empresas h2{font-size:16px;margin:0 0 10px}
#mapa{width:100%;height:300px;border:2px solid var(--linha-forte);box-shadow:var(--sombra);border-radius:12px;background:var(--campo)}
.caminho{display:flex;align-items:center;gap:14px;margin:0 0 14px;color:var(--suave);font-size:15px}.caminho a{background:var(--painel2);color:var(--texto);border:1.5px solid var(--linha-forte);border-radius:999px;padding:10px 18px;font-size:16px;font-weight:800;text-decoration:none}.marca{color:inherit;text-decoration:none}.botao-nova-consulta{display:inline-block;margin:10px 0;padding:12px 20px;border-radius:999px;background:var(--destaque);color:var(--sobre-destaque,#111);font-weight:800;text-decoration:none}.vazio{border:1.5px dashed var(--linha-forte);background:var(--painel);border-radius:12px;padding:36px 24px;text-align:center;color:var(--suave);line-height:1.7;font-size:16px}.vazio strong{color:var(--texto);font-size:19px}.limite-mapa{color:var(--suave);font-size:12px;line-height:1.5}
.empresa{background:var(--painel);border:1px solid var(--linha);border-radius:12px;padding:12px;margin-bottom:12px;cursor:pointer}
.empresa.destacada{border-color:var(--destaque);box-shadow:0 0 0 2px var(--destaque)}
.empresa header{display:flex;gap:6px;align-items:center;justify-content:space-between}
.empresa h3{margin:0 0 2px;font-size:20px;font-weight:400}
.linha-meta{color:var(--suave);font-size:14px;margin:2px 0}
.linha-meta .estrela{color:var(--destaque)}
.linha-local{color:var(--suave);font-size:14px;margin:2px 0 12px}
.aberto{color:var(--verde);font-weight:700}.fechado{color:var(--vermelho);font-weight:700}
.sinais{display:flex;flex-wrap:wrap;gap:6px 14px;margin:0 0 10px;font-size:14px;font-weight:600}.sinal.tem{color:var(--verde)}.sinal.nao{color:var(--vermelho);text-decoration:line-through;text-decoration-thickness:1px}.sinal.pontos{color:var(--destaque);text-decoration:none}.sinal.pontos small{color:var(--suave);font-weight:400;font-style:italic}.pilulas{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 10px}
.pilula{display:inline-flex;align-items:center;gap:6px;border:1.5px solid var(--linha-forte);background:var(--painel);font-weight:600;border-radius:999px;padding:7px 15px;font-size:14px;color:var(--azul);text-decoration:none;font-family:system-ui,sans-serif}
.pilula:hover{border-color:var(--azul)}
.pilula.semsite{color:var(--vermelho);font-weight:700}
.nota-discreta{color:var(--suave);font-size:13.5px;font-style:italic;margin:0}
.nota-discreta b{color:var(--destaque);font-style:normal}
details.vertudo{margin-top:8px}details.vertudo>summary{font-size:14px;font-family:system-ui,sans-serif;cursor:pointer;color:var(--azul)}
.empresa .local{color:var(--suave);font-size:12px;margin:4px 0 8px}
.bloco{display:flex;gap:10px;padding:6px 0;border-top:1px solid var(--linha);font-size:13px}
.bloco .rotulo{min-width:150px;color:var(--suave);font-weight:700}
.bloco a{color:var(--destaque);word-break:break-all}
.bloco.site-tem .valor{color:var(--verde)}
.bloco.site-nao_tem .valor,.bloco.site-so_rede_social .valor{color:var(--destaque);font-weight:700}
@media(max-width:900px){.visual{flex-direction:column}.lado-mapa{position:static;width:100%}.lado-empresas{min-width:0;width:100%}form.garimpo label{flex:1 1 140px;min-width:0}form.garimpo input,form.garimpo select{width:100%;box-sizing:border-box}}
.fontes{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin:10px 0}.fonte h4{margin:0 0 8px}.linha-fonte{display:flex;flex-direction:column;margin:0 0 8px}.divergencias{border-left:3px solid var(--destaque,#c90);padding:4px 10px;margin:8px 0}@media(max-width:700px){.fontes{grid-template-columns:1fr}}.funil{display:flex;flex-wrap:nowrap;gap:12px;padding:16px 20px;overflow-x:auto;overflow-y:hidden;align-items:flex-start;scroll-behavior:smooth;scroll-snap-type:x proximity;-webkit-overflow-scrolling:touch;cursor:grab}
.coluna{flex:0 0 290px;scroll-snap-align:start;background:var(--painel);border:1.5px solid var(--linha);box-shadow:var(--sombra);border-radius:12px;padding:10px;min-height:180px;transition:border-color .15s,box-shadow .15s}
.coluna.destino{border-color:var(--destaque);box-shadow:0 0 0 2px var(--destaque)}
.contador{background:var(--painel2);border:1px solid var(--linha);font-weight:700;color:var(--texto);border-radius:999px;padding:1px 9px}
.soltar{border:1.5px dashed var(--linha-forte);border-radius:10px;padding:18px 8px;text-align:center;color:var(--suave);font-size:13px}
.coluna.destino .soltar{border-color:var(--destaque);color:var(--destaque)}
.alca{cursor:grab;touch-action:none;user-select:none;-webkit-user-select:none;color:var(--suave);font-size:12px;font-weight:700;letter-spacing:.5px;padding:2px 0 8px}
.cartao.arrastando{opacity:.45}
.fantasma{position:fixed;z-index:99;pointer-events:none;opacity:.96;box-shadow:var(--sombra);background:var(--painel2);color:var(--texto);transform:rotate(2deg)}
.coluna h2{font-size:15px;margin:4px 2px 10px}.coluna small{color:var(--suave)}
.cartao{background:var(--painel2);border:1.5px solid var(--linha);border-radius:10px;padding:10px;margin-bottom:10px}
.cartao p{margin:5px 0;font-size:13px;color:var(--suave)}
.cartao header{display:flex;gap:6px;align-items:center;justify-content:space-between}
.nota{background:var(--destaque-fundo);color:var(--destaque-texto);font-weight:800;border-radius:999px;padding:2px 9px}
.selo{font-size:10px;font-weight:700;border-radius:999px;padding:2px 7px;background:var(--selo-prova-fundo);color:var(--selo-prova-texto);border:1px solid var(--destaque)}
.selo.nao{background:var(--selo-nao-fundo);color:var(--selo-nao-texto);border-color:var(--vermelho)}
.motivos{color:var(--destaque) !important}
.acoes{display:flex;flex-wrap:wrap;gap:4px;margin-top:8px}
.acoes button{background:var(--painel2);color:var(--texto);border:1px solid var(--linha-forte);padding:5px 8px;font-size:11px;font-weight:400}
details{font-size:12px;color:var(--suave)}
.painel{margin:14px 20px;padding:14px 16px;background:var(--painel);border:1px solid var(--linha);border-radius:12px}
.painel h2{font-size:16px;margin:0 0 8px}.painel li,.painel p{font-size:13px;color:var(--suave);line-height:1.55}
.botao-link{display:inline-block;margin:0 8px 8px 0;color:var(--destaque);border:1px solid var(--linha-forte);border-radius:8px;padding:7px 11px;text-decoration:none;font-size:13px}
.mini-form{display:flex;flex-wrap:wrap;gap:4px;margin-top:8px}
.mini-form input{padding:6px;font-size:12px;max-width:160px}
.mini-form button{padding:6px 9px;font-size:11px}
textarea{background:var(--campo);color:var(--texto);border:1.5px solid var(--linha-forte);border-radius:8px;padding:9px}
body.grande{font-size:19px} body.grande .cartao p,body.grande .bloco,body.grande .painel li{font-size:16px}

/* desenho editorial limpo */
body{font-family:Georgia,"Times New Roman",serif;line-height:1.55}
button,input,select,textarea{font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
:focus-visible{outline:3px solid var(--destaque);outline-offset:2px}
header.topo{padding:30px 32px 18px}
header.topo h1{font-size:46px;font-weight:400;letter-spacing:-1px}
.painel{margin:22px 32px;padding:6px 0 10px;background:none;border:none;border-top:1.5px solid var(--linha);border-radius:0}
.painel h2{font-size:26px;font-weight:400}
form.garimpo{padding:18px 32px;gap:16px}
form.garimpo input,form.garimpo select{padding:13px 15px;font-size:16px;border-radius:12px}
.visual{padding:10px 32px;gap:36px}
.empresa{border:none;border-top:1px solid var(--linha);border-radius:0;padding:20px 2px;background:none}
.empresa.destacada{box-shadow:none;border-top-color:var(--destaque)}
.bloco{border-top:none;padding:8px 0}
.funil{padding:16px 32px 26px}
.coluna{border-radius:16px;padding:16px}
.cartao{border-radius:12px;padding:14px}
form.garimpo label.nicho-destaque{flex:2 1 280px;color:var(--destaque);font-weight:800;font-size:14px}
form.garimpo label.nicho-destaque input{border:2.5px solid var(--destaque);padding:13px 15px;font-size:16px;font-weight:700;background:var(--painel2)}
.sugestoes-nicho{display:flex;flex-wrap:wrap;gap:8px;align-content:center;flex:2 1 280px}
.sugestoes-nicho button{background:var(--painel);color:var(--texto);border:1.5px solid var(--linha-forte);border-radius:999px;padding:9px 15px;font-size:14.5px}
.sugestoes-nicho button.ativo{border-color:var(--destaque);color:var(--destaque)}
button.apagado{background:var(--painel2);color:var(--suave);border:1.5px solid var(--linha-forte)}
@media(max-width:900px){header.topo,form.garimpo,.visual,.funil{padding-left:18px;padding-right:18px}.painel{margin-left:18px;margin-right:18px}form.garimpo label.nicho-destaque,.sugestoes-nicho{flex-basis:100%}}
button,input,select,textarea{transition:border-color .18s ease,background .18s ease,color .18s ease,transform .18s ease}
button:active{transform:translateY(1px)}
form.garimpo input:focus,form.garimpo select:focus{border-color:var(--destaque);box-shadow:0 0 0 3px var(--aviso-fundo);outline:none}
html{scroll-behavior:smooth}
.barra-consulta{display:flex;gap:10px;align-items:center;flex-wrap:wrap;flex:1 1 260px;align-self:flex-end}.barra-consulta #montarGarimpo{flex:1;padding:15px 22px;font-size:18px;font-weight:800;border-radius:12px;white-space:nowrap}@media(max-width:900px){.barra-consulta{flex-basis:100%}.barra-consulta #montarGarimpo{width:100%}}
@media (prefers-reduced-motion: reduce){*{scroll-behavior:auto !important;transition:none !important;animation:none !important}}
</style></head><body>
<header class="topo">""" + botao_planilha + """<a class="marca" href="#formulario" aria-label="MAPro, voltar para a consulta"><h1>MAPro</h1><p class="sub">Web Scraping</p></a>
<p><button class="secundario" type="button" id="tema" aria-pressed="false" onclick="alternarTema()">☀ Modo claro</button>
<button class="secundario" type="button" onclick="alternarLetras()">Letras grandes</button></p>
</header>
""" + aviso_html + """

<form class="garimpo" id="formulario" method="post" action="/garimpar" novalidate>
<label>1 Estado<select id="estado" name="estado"><option value="">Escolha</option><option value="AC">AC | Acre</option><option value="AL">AL | Alagoas</option><option value="AP">AP | Amapá</option><option value="AM">AM | Amazonas</option><option value="BA">BA | Bahia</option><option value="CE">CE | Ceará</option><option value="DF">DF | Distrito Federal</option><option value="ES">ES | Espírito Santo</option><option value="GO">GO | Goiás</option><option value="MA">MA | Maranhão</option><option value="MT">MT | Mato Grosso</option><option value="MS">MS | Mato Grosso do Sul</option><option value="MG">MG | Minas Gerais</option><option value="PA">PA | Pará</option><option value="PB">PB | Paraíba</option><option value="PR">PR | Paraná</option><option value="PE">PE | Pernambuco</option><option value="PI">PI | Piauí</option><option value="RJ">RJ | Rio de Janeiro</option><option value="RN">RN | Rio Grande do Norte</option><option value="RS">RS | Rio Grande do Sul</option><option value="RO">RO | Rondônia</option><option value="RR">RR | Roraima</option><option value="SC">SC | Santa Catarina</option><option value="SP">SP | São Paulo</option><option value="SE">SE | Sergipe</option><option value="TO">TO | Tocantins</option></select></label>
<label>2 Cidade<input id="cidade" name="cidade" list="listaCidades" placeholder="Cidade" autocomplete="off" value=\"""" + esc(cidade) + """\"></label>
<label>3 Bairro<input id="bairro" name="bairro" list="listaBairros" placeholder="Bairro" autocomplete="off" value=\"""" + esc(bairro) + """\"></label>
<datalist id="listaCidades"></datalist>
<datalist id="listaBairros"></datalist>
<p class="sub" id="lugarRecado" aria-live="polite"></p>
<label class="nicho-destaque">4 Nicho<input id="nicho" name="nicho" list="listaNichos" placeholder="O que procurar? gráfica" autocomplete="off" value=\"""" + esc(nicho) + """\"></label>
<div class="barra-consulta"><button class="apagado" id="montarGarimpo" type="submit" aria-disabled="true">Falta estado</button><span id="recado" aria-live="polite"></span>
<button class="secundario" type="submit" formaction="/limpar" formnovalidate>Limpar</button></div>
<datalist id="listaNichos"><option value="gráfica"></option><option value="dentista"></option><option value="posto de gasolina"></option><option value="escola"></option><option value="hospital"></option><option value="restaurante"></option><option value="oficina"></option><option value="salão"></option><option value="padaria"></option><option value="farmácia"></option><option value="academia"></option><option value="pet shop"></option><option value="imobiliária"></option><option value="advocacia"></option><option value="contabilidade"></option><option value="clínica odontológica"></option><option value="clínica médica"></option><option value="loja de roupas"></option><option value="mercado"></option><option value="pizzaria"></option><option value="barbearia"></option><option value="auto elétrica"></option><option value="borracharia"></option><option value="vidraçaria"></option><option value="marcenaria"></option><option value="serralheria"></option><option value="escola particular"></option><option value="hospital filantrópico"></option><option value="posto bandeira branca"></option><option value="hotel"></option><option value="pousada"></option><option value="creche"></option><option value="veterinária"></option><option value="ótica"></option><option value="papelaria"></option></datalist>
<div class="sugestoes-nicho" aria-label="Sugestões de nicho"><button type="button" data-nicho-sugestao="gráfica">gráfica</button><button type="button" data-nicho-sugestao="dentista">dentista</button><button type="button" data-nicho-sugestao="posto de gasolina">posto de gasolina</button><button type="button" data-nicho-sugestao="escola">escola</button><button type="button" data-nicho-sugestao="hospital">hospital</button><button type="button" data-nicho-sugestao="restaurante">restaurante</button><button type="button" data-nicho-sugestao="oficina">oficina</button><button type="button" data-nicho-sugestao="salão">salão</button></div>
<label>Oferta<input name="oferta" placeholder="site e marketing"></label>
<label>Modo<select name="modo"><option value="detalhado">Detalhado</option><option value="rapido">Rápido</option></select></label>
</form>
<script>document.getElementById("estado").value=\"""" + esc(estado) + """\";document.getElementById("cidade").disabled=!document.getElementById("estado").value;document.getElementById("bairro").disabled=!document.getElementById("cidade").value;</script><form class="garimpo" method="get" action="/" id="filtrosEmpresas\"""" + filtros_oculto + """>
<label>Estado<input name="estado" value=\"""" + estado + """\"></label>
<label>Cidade<input name="cidade" value=\"""" + cidade + """\"></label>
<label>Bairro<input name="bairro" value=\"""" + bairro + """\"></label>
<label>Nicho<input name="nicho" value=\"""" + nicho + """\"></label>
<label>Buscar nome ou telefone<input name="busca"></label>
<label>Etapa<select name="etapa"><option value="">Todas</option><option>Novo</option><option>Qualificado</option><option>Abordado</option><option>Respondeu</option><option>Reunião</option><option>Cliente</option><option>Descartado</option></select></label>
<label>Instagram<select name="instagram"><option value="">Todos</option><option value="tem">Tem</option><option value="nao">Não tem</option></select></label>
<label>WhatsApp<select name="whatsapp"><option value="">Todos</option><option value="tem">Tem</option><option value="nao">Não tem</option></select></label>
<label>Porte<select name="porte"><option value="">Todos</option><option value="mei">MEI</option><option value="empresa">Empresa</option><option value="nao_conferido">Ainda não conferido</option></select></label>
<label>Site<select name="situacao"><option value="">Todos</option><option value="sem_site">Sem site</option><option value="so_rede_social">Só rede social</option><option value="tem_site">Tem site</option></select></label>
<label>Avaliação até<input name="avaliacao_max" placeholder="4,0"></label>
<label>Nota mínima<input name="nota_min" placeholder="50"></label>
<label>Etiqueta<input name="etiqueta"></label>
<label>Responsável<input name="responsavel"></label>
<button type="submit">Filtrar</button>
</form>
""" + aviso_agenda + tela_visual + """
<section class="painel"><p class="caminho"><a href="#formulario" aria-label="Voltar para a consulta">← Voltar</a><span>MAPro / CRM</span></p><h2>CRM</h2>
</section>
<main class="funil" id="funil">""" + colunas + """</main>
""" + fora_html + agenda_html + relatorio_html + bases_html + ferramentas_html + lotes_html + """
<script>


function buscarComTentativa(url, opcoes, tentativas){
  opcoes=opcoes||{}; tentativas=tentativas||3;
  function tentar(restam){
    var controle=("AbortController" in window)?new AbortController():null;
    var copia={}; for(var k in opcoes) copia[k]=opcoes[k];
    if(controle) copia.signal=controle.signal;
    var relogio=controle?setTimeout(function(){controle.abort();},12000):null;
    return fetch(url,copia).then(function(resp){
      if(relogio)clearTimeout(relogio);
      if(resp.status>=500&&restam>1)throw new Error("fonte");
      return resp;
    }).catch(function(erro){
      if(relogio)clearTimeout(relogio);
      if(restam<=1)throw erro;
      return new Promise(function(r){setTimeout(r,500*(tentativas-restam+1));}).then(function(){return tentar(restam-1);});
    });
  }
  return tentar(tentativas);
}
function camposGarimpo(){return{cep:document.getElementById("nicho"),estado:document.getElementById("estado"),cidade:document.getElementById("cidade"),bairro:document.getElementById("bairro"),nicho:document.getElementById("nicho")};}
function salvarRascunho(){var c=camposGarimpo();if(!c.estado)return;
  try{localStorage.setItem("mapro-rascunho",JSON.stringify({cep:c.cep?c.cep.value:"",estado:c.estado.value,cidade:c.cidade.value,bairro:c.bairro.value,nicho:c.nicho.value}));}catch(err){}}
function atualizarBotaoGarimpo(){var c=camposGarimpo(),botao=document.getElementById("montarGarimpo");
  if(!botao||!c.estado)return;
  var ordem=[["estado",c.estado.value],["cidade",c.cidade.value],["bairro",c.bairro.value],["nicho",c.nicho.value]],falta=null;
  ordem.forEach(function(par){if(!falta&&!String(par[1]||"").trim())falta=par[0];});
  botao.textContent=falta?"Falta "+falta:"Fazer a consulta";
  botao.classList.toggle("apagado",!!falta);
  botao.setAttribute("aria-disabled",falta?"true":"false");
  document.querySelectorAll("[data-nicho-sugestao]").forEach(function(chip){
    chip.classList.toggle("ativo",normalizarLugar(chip.getAttribute("data-nicho-sugestao"))===normalizarLugar(c.nicho.value));});}
function aoMudarGarimpo(){salvarRascunho();atualizarBotaoGarimpo();}
function restaurarRascunho(){var r=null;
  try{r=JSON.parse(localStorage.getItem("mapro-rascunho")||"null");}catch(err){}
  if(!r){atualizarBotaoGarimpo();return;}
  var c=camposGarimpo();
  if(c.cep)c.cep.value=r.cep||""; if(c.nicho)c.nicho.value=r.nicho||"";
  if(r.estado&&typeof sincronizarCascata==="function")sincronizarCascata(r.estado,r.cidade||"",r.bairro||"");
  atualizarBotaoGarimpo();}
/* Escolha em cascata: estado, cidades dele pelo IBGE, bairros dela pelo
   OpenStreetMap, campo livre de bairro sempre. CEP pelo ViaCEP preenche
   estado, cidade e bairro sozinho e confere o lugar. */
var cidadesDoEstado = [], cidadeEscolhida = "", bairrosDaCidade = [];
function normalizarLugar(t){ return String(t||"").normalize("NFD").replace(/[\\u0300-\\u036f]/g,"").toLowerCase().trim(); }
function lugarRecado(texto){ var r=document.getElementById("lugarRecado"); if(r) r.textContent=texto; }
function encherLista(id, valores){
  var lista=document.getElementById(id); if(!lista) return;
  lista.innerHTML=valores.map(function(v){
    return '<option value="'+String(v).replace(/"/g,"&quot;")+'"></option>'; }).join("");
}
function guardaLocal(chave, valor){
  try{ if(valor===undefined) return JSON.parse(localStorage.getItem(chave)||"null");
       localStorage.setItem(chave, JSON.stringify(valor)); }catch(err){ return null; }
}
function carregarCidades(uf, manterCidade, depois){
  var campoCidade=document.getElementById("cidade");
  var campoBairro=document.getElementById("bairro");
  if(!uf){ cidadesDoEstado=[]; encherLista("listaCidades",[]); return; }
  var guardadas=guardaLocal("mapro-cidades-"+uf);
  function aplicar(cidades, daGuarda){
    cidadesDoEstado=cidades;
    encherLista("listaCidades", cidades.map(function(c){ return c.nome; }));
    campoCidade.disabled=false;
    campoCidade.placeholder="digite e escolha a cidade de "+uf;
    lugarRecado("");
    if(manterCidade){ campoCidade.value=manterCidade; cidadeEscolhida=manterCidade; }
    aoMudarGarimpo();
    if(depois) depois();
  }
  if(guardadas && guardadas.length){ aplicar(guardadas, true); return; }
  campoCidade.disabled=false; campoCidade.placeholder="buscando cidades de "+uf+", ou digite";
  lugarRecado("Buscando as cidades de "+uf+" no IBGE...");
  buscarComTentativa("https://servicodados.ibge.gov.br/api/v1/localidades/estados/"+uf+"/municipios?orderBy=nome")
    .then(function(r){ if(!r.ok) throw new Error("fonte"); return r.json(); })
    .then(function(dados){
      var cidades=(dados||[]).filter(function(x){ return x && x.nome; })
        .map(function(x){ return {id:x.id, nome:x.nome}; });
      guardaLocal("mapro-cidades-"+uf, cidades);
      aplicar(cidades, false);
    })
    .catch(function(){
      cidadesDoEstado=[]; encherLista("listaCidades",[]);
      campoCidade.disabled=false; campoCidade.placeholder="digite a cidade";
      lugarRecado("Fonte fora do ar, tentei de novo. Digite a cidade.");
      if(depois) depois();
    });
}
function carregarBairros(manterBairro){
  var uf=document.getElementById("estado").value;
  var cidade=document.getElementById("cidade").value.trim();
  var campoBairro=document.getElementById("bairro");
  if(!cidade){ bairrosDaCidade=[]; encherLista("listaBairros",[]); return; }
  var chave="mapro-bairros-"+uf+"-"+normalizarLugar(cidade);
  var guardados=guardaLocal(chave);
  function aplicar(bairros, daGuarda){
    bairrosDaCidade=bairros; encherLista("listaBairros", bairros);
    campoBairro.disabled=false;
    campoBairro.placeholder=bairros.length ? "digite e escolha o bairro, ou escreva o seu" : "escreva o bairro";
    lugarRecado("");
    if(manterBairro) campoBairro.value=manterBairro;
    aoMudarGarimpo();
  }
  if(guardados && guardados.length){ aplicar(guardados, true); return; }
  campoBairro.disabled=false; campoBairro.placeholder="buscando bairros, ou digite";
  lugarRecado("Buscando os bairros de "+cidade+"...");
  var consulta='[out:json][timeout:25];area["name"="'+cidade.replace(/"/g,"")+'"]["admin_level"="8"]->.a;'
    +'(node["place"~"suburb|neighbourhood"](area.a);way["place"~"suburb|neighbourhood"](area.a);'
    +'relation["place"~"suburb|neighbourhood"](area.a););out tags;';
  buscarComTentativa("https://overpass-api.de/api/interpreter", {method:"POST",
      headers:{"Content-Type":"application/x-www-form-urlencoded"},
      body:"data="+encodeURIComponent(consulta)})
    .then(function(r){ if(!r.ok) throw new Error("fonte"); return r.json(); })
    .then(function(dados){
      var vistos={}, bairros=[];
      (dados.elements||[]).forEach(function(item){
        var nome=item.tags && item.tags.name;
        if(nome && !vistos[nome]){ vistos[nome]=true; bairros.push(nome); }
      });
      bairros.sort(function(a,b){ return a.localeCompare(b,"pt-BR"); });
      guardaLocal(chave, bairros);
      aplicar(bairros, false);
    })
    .catch(function(){
      bairrosDaCidade=[]; encherLista("listaBairros",[]);
      campoBairro.disabled=false; campoBairro.placeholder="escreva o bairro";
      lugarRecado("Fonte fora do ar, tentei de novo. Digite o bairro.");
      if(manterBairro) campoBairro.value=manterBairro;
    });
}
function cidadeDaLista(valor){
  var achada=null;
  cidadesDoEstado.forEach(function(c){
    if(normalizarLugar(c.nome)===normalizarLugar(valor)) achada=c.nome; });
  return achada;
}
function sincronizarCascata(estado, cidade, bairro){
  var campoEstado=document.getElementById("estado");
  var campoCidade=document.getElementById("cidade");
  var campoBairro=document.getElementById("bairro");
  if(!campoEstado) return;
  campoEstado.value=estado||""; campoCidade.value=cidade||""; campoBairro.value=bairro||"";
  cidadeEscolhida=cidade||"";
  campoCidade.disabled=!estado; campoBairro.disabled=!cidade;
  if(estado) carregarCidades(estado, cidade, function(){ if(cidade) carregarBairros(bairro); });
}
function zerarCascata(){
  cidadeEscolhida=""; cidadesDoEstado=[]; bairrosDaCidade=[];
  encherLista("listaCidades",[]); encherLista("listaBairros",[]);
  var campoCidade=document.getElementById("cidade");
  var campoBairro=document.getElementById("bairro");
  if(campoCidade){ campoCidade.disabled=true; campoCidade.placeholder="escolha o estado primeiro"; }
  if(campoBairro){ campoBairro.disabled=true; campoBairro.placeholder="escolha a cidade primeiro"; }
  lugarRecado("");
}
function iniciarCascataLugares(){
  var campoEstado=document.getElementById("estado");
  var campoCidade=document.getElementById("cidade");
  var campoBairro=document.getElementById("bairro");
    if(!campoEstado || !campoCidade || !campoBairro) return;
  campoEstado.addEventListener("change", function(){ aoMudarGarimpo();
    campoCidade.value=""; campoBairro.value=""; cidadeEscolhida="";
    encherLista("listaBairros",[]); bairrosDaCidade=[];
    campoBairro.disabled=true; campoBairro.placeholder="escolha a cidade primeiro";
    if(campoEstado.value) carregarCidades(campoEstado.value, "", null);
    else zerarCascata();
  });
  function aoEscolherCidade(){
    var valor=campoCidade.value.trim();
    if(normalizarLugar(valor)!==normalizarLugar(cidadeEscolhida)){
      campoBairro.value=""; encherLista("listaBairros",[]); bairrosDaCidade=[];
    }
    var daLista=cidadeDaLista(valor);
    if(daLista){
      campoCidade.value=daLista; cidadeEscolhida=daLista;
      carregarBairros("");
    } else if(valor && !cidadesDoEstado.length){
      cidadeEscolhida=valor;
      document.getElementById("bairro").disabled=false;
      carregarBairros("");
    }
  }
  campoCidade.addEventListener("change", aoEscolherCidade);
  campoCidade.addEventListener("input", function(){ aoMudarGarimpo();
    if(cidadeDaLista(campoCidade.value.trim())) aoEscolherCidade();
    else if(normalizarLugar(campoCidade.value)!==normalizarLugar(cidadeEscolhida)){
      campoBairro.value=""; cidadeEscolhida="";
      if(campoCidade.value.trim() && !cidadesDoEstado.length){
        cidadeEscolhida=campoCidade.value.trim(); campoBairro.disabled=false;
      }
    }
  });
  campoBairro.addEventListener("input", aoMudarGarimpo);
  campoBairro.addEventListener("change", aoMudarGarimpo);
  var campoNicho=document.getElementById("nicho");
  if(campoNicho){campoNicho.addEventListener("input",aoMudarGarimpo);campoNicho.addEventListener("change",aoMudarGarimpo);}
  document.querySelectorAll("[data-nicho-sugestao]").forEach(function(chip){
    chip.addEventListener("click",function(){if(campoNicho){campoNicho.value=chip.getAttribute("data-nicho-sugestao");campoNicho.focus();}aoMudarGarimpo();});});
}
try{iniciarCascataLugares();}catch(err){}
try{restaurarRascunho();}catch(err){}
(function(){var form=document.getElementById("formulario");if(!form)return;
  form.addEventListener("submit",function(ev){
    var c=camposGarimpo(),ordem=[["estado",c.estado],["cidade",c.cidade],["bairro",c.bairro],["nicho",c.nicho]],falta=null;
    ordem.forEach(function(par){if(!falta&&!par[1].value.trim())falta=par;});
    if(falta&&document.activeElement&&document.activeElement.id==="montarGarimpo"){
      ev.preventDefault();atualizarBotaoGarimpo();
      var r=document.getElementById("recado");if(r)r.textContent="Falta "+falta[0]+".";
      falta[1].focus();return;}
    salvarRascunho();
  });})();

(function(){
  var apoio = document.getElementById('mapaApoio');
  if(apoio) apoio.addEventListener('toggle', function(){
    var mapa = document.getElementById('mapa');
    if(apoio.open && mapa && mapa.dataset.src) mapa.src = mapa.dataset.src;
  });
})();

(function(){
  function ligar(formId, classe, contadorId){
    var form=document.getElementById(formId); if(!form) return;
    var contador=document.getElementById(contadorId);
    function atualizar(){
      var n=form.querySelectorAll('.'+classe+':checked').length;
      if(contador) contador.textContent=n+(n===1?' selecionado':' selecionados');
      try{var vals=[];form.querySelectorAll('.'+classe+':checked').forEach(function(c){vals.push(c.value);});
        localStorage.setItem('mapro-selecionadas',JSON.stringify(vals));}catch(err){}
    }
    try{var guardadas=JSON.parse(localStorage.getItem('mapro-selecionadas')||'[]');
      form.querySelectorAll('.'+classe).forEach(function(c){if(guardadas.indexOf(c.value)>-1)c.checked=true;});}catch(err){}
    form.addEventListener('change', atualizar);
    var botao=document.getElementById('selecionarFiltrados');
    if(botao) botao.addEventListener('click', function(){
      form.querySelectorAll('.'+classe).forEach(function(c){ c.checked=true; });
      atualizar();
    });
    atualizar();
  }
  ligar('formEscolha','caixa-escolha','contadorEscolha');
  document.querySelectorAll('.form-base-escolha').forEach(function(form){
    var contador=form.querySelector('.contador-base');
    function atualizar(){
      var n=form.querySelectorAll('.caixa-base:checked').length;
      if(contador) contador.textContent=n+(n===1?' selecionado':' selecionados');
      try{var todas=JSON.parse(localStorage.getItem('mapro-selecionadas-bases')||'[]');
        form.querySelectorAll('.caixa-base').forEach(function(c){
          var i=todas.indexOf(c.value);
          if(c.checked&&i<0)todas.push(c.value);
          if(!c.checked&&i>-1)todas.splice(i,1);});
        localStorage.setItem('mapro-selecionadas-bases',JSON.stringify(todas));}catch(err){}
    }
    try{var guardadasBase=JSON.parse(localStorage.getItem('mapro-selecionadas-bases')||'[]');
      form.querySelectorAll('.caixa-base').forEach(function(c){if(guardadasBase.indexOf(c.value)>-1)c.checked=true;});}catch(err){}
    form.addEventListener('change', atualizar);
    var botao=form.querySelector('.selecionar-base');
    if(botao) botao.addEventListener('click', function(){
      form.querySelectorAll('.caixa-base').forEach(function(c){ c.checked=true; });
      atualizar();
    });
    atualizar();
  });
})();

function mascararCnpj(v){var d=v.replace(/\\D/g,"").slice(0,14);var s=d.slice(0,2);if(d.length>2)s+="."+d.slice(2,5);if(d.length>5)s+="."+d.slice(5,8);if(d.length>8)s+="/"+d.slice(8,12);if(d.length>12)s+="-"+d.slice(12,14);return s;}
function apontarMapa(cartao, ev){
  if(ev && ev.target.closest('a,summary,input,button,select,textarea,label,details')) return;
  document.querySelectorAll('.empresa.destacada').forEach(function(c){ c.classList.remove('destacada'); });
  cartao.classList.add('destacada');
  var mapa = document.getElementById('mapa');
  var apoio = document.getElementById('mapaApoio');
  if(mapa && cartao.dataset.mapa){ mapa.dataset.src = cartao.dataset.mapa;
    if(apoio && apoio.open) mapa.src = cartao.dataset.mapa; }
}
function aplicarTema(tema, guardar){
  document.documentElement.setAttribute('data-tema', tema);
  var metaTema = document.querySelector('meta[name="theme-color"]');
  if(metaTema) metaTema.setAttribute('content', tema === 'claro' ? '#f7f4ec' : '#0c0f14');
  var botao = document.getElementById('tema');
  if(botao){ botao.textContent = tema === 'claro' ? '☾ Modo escuro' : '☀ Modo claro';
             botao.setAttribute('aria-pressed', tema === 'claro' ? 'true' : 'false'); }
  if(guardar){ try{ localStorage.setItem('mapro-tema', tema); }catch(e){} }
}
function alternarTema(){
  var atual = document.documentElement.getAttribute('data-tema');
  aplicarTema(atual === 'claro' ? 'escuro' : 'claro', true);
}
aplicarTema(document.documentElement.getAttribute('data-tema') || 'escuro', false);
function alternarLetras(){ document.body.classList.toggle('grande');
  try{ localStorage.setItem('mapro-letras', document.body.classList.contains('grande') ? 'grande' : 'normal'); }catch(e){} }
try{ if(localStorage.getItem('mapro-letras') === 'grande') document.body.classList.add('grande'); }catch(e){}
function mover(id, etapa){
  buscarComTentativa('/mover', {method:'POST', headers:{'Content-Type':'application/x-www-form-urlencoded'},
    body:'id=' + id + '&etapa=' + encodeURIComponent(etapa)}).then(function(){ location.reload(); })
    .catch(function(){ alert('Não deu para mover agora. Tentei de novo, a etapa continua como estava.'); });
}
(function(){
  var funil = document.getElementById('funil');
  if(!funil) return;
  funil.addEventListener('wheel', function(ev){
    if(ev.shiftKey && Math.abs(ev.deltaY) > Math.abs(ev.deltaX)){
      funil.scrollLeft += ev.deltaY; ev.preventDefault();
    }
  }, {passive:false});
  funil.querySelectorAll('[data-alca]').forEach(function(alca){
    alca.addEventListener('pointerdown', function(ev){
      ev.preventDefault();
      var id = alca.getAttribute('data-alca');
      var cartao = funil.querySelector('[data-cartao="' + id + '"]');
      if(!cartao) return;
      var r = cartao.getBoundingClientRect();
      var fantasma = cartao.cloneNode(true);
      fantasma.className = 'cartao fantasma';
      fantasma.style.width = r.width + 'px';
      fantasma.style.left = r.left + 'px';
      fantasma.style.top = r.top + 'px';
      document.body.appendChild(fantasma);
      cartao.classList.add('arrastando');
      var dx = ev.clientX - r.left, dy = ev.clientY - r.top, destino = null;
      function colunaEm(x, y){
        var achada = null;
        funil.querySelectorAll('.coluna').forEach(function(c){
          var b = c.getBoundingClientRect();
          if(x >= b.left && x <= b.right && y >= b.top - 40 && y <= b.bottom + 40) achada = c;
        });
        return achada;
      }
      function aoMover(ev2){
        fantasma.style.left = (ev2.clientX - dx) + 'px';
        fantasma.style.top = (ev2.clientY - dy) + 'px';
        var nova = colunaEm(ev2.clientX, ev2.clientY);
        if(nova !== destino){
          if(destino) destino.classList.remove('destino');
          destino = nova;
          if(destino) destino.classList.add('destino');
        }
        var fr = funil.getBoundingClientRect();
        if(ev2.clientX > fr.right - 50) funil.scrollLeft += 14;
        if(ev2.clientX < fr.left + 50) funil.scrollLeft -= 14;
      }
      function aoSoltar(ev2){
        document.removeEventListener('pointermove', aoMover);
        document.removeEventListener('pointerup', aoSoltar);
        document.removeEventListener('pointercancel', aoSoltar);
        fantasma.remove();
        cartao.classList.remove('arrastando');
        var alvo = destino || colunaEm(ev2.clientX, ev2.clientY);
        if(destino) destino.classList.remove('destino');
        if(alvo) mover(id, alvo.getAttribute('data-etapa'));
      }
      document.addEventListener('pointermove', aoMover);
      document.addEventListener('pointerup', aoSoltar);
      document.addEventListener('pointercancel', aoSoltar);
    });
  });
})();

</script>
</body></html>"""



def empresa_para_pagina(e):
    """Empresa do banco local no formato que a pagina usa na area de escolha."""
    e = dict(e)
    receita = None
    if e.get("receita_dados"):
        try:
            receita = json.loads(e["receita_dados"])
        except (ValueError, TypeError):
            receita = None
    if receita is None and e.get("receita_situacao"):
        receita = {"cnpj": e.get("cnpj") or "", "situacao": e["receita_situacao"],
                   "mei": bool(e.get("receita_mei"))}
    return {
        "id": "local-" + str(e["id"]), "codigoLugar": e.get("codigo_lugar") or "",
        "nome": e.get("nome") or "", "telefone": e.get("telefone") or "",
        "site": e.get("site") or "", "email": e.get("email") or "",
        "siteProblemas": e.get("site_problemas") or "",
        "instagram": e.get("instagram") or "", "facebook": e.get("facebook") or "",
        "endereco": e.get("endereco") or "", "categoria": e.get("categoria") or "",
        "avaliacao": e.get("avaliacao"), "qtd": e.get("qtd_avaliacoes") or 0,
        "estado": e.get("estado") or "", "cidade": e.get("cidade") or "",
        "bairro": e.get("bairro") or "", "nicho": e.get("nicho") or "",
        "naoAbordar": bool(e.get("nao_abordar")), "horario": e.get("horario") or "",
        "anuncia": bool(e.get("anuncia")), "etiquetas": e.get("etiquetas") or "",
        "responsavel": e.get("responsavel") or "",
        "retorno": e.get("proxima_acao_data") or "",
        "acao": e.get("proxima_acao") or "Revisar e abordar",
        "etapa": e.get("etapa") or "Novo", "noCrm": bool(e.get("no_crm")),
        "prova": bool(e.get("prova")), "cnpj": e.get("cnpj") or "",
        "cep": e.get("cep") or "", "receita": receita, "historico": [],
    }


def consultar_local(con, dados, coletor=None):
    """Consulta pedida pela pagina: coleta no Google e devolve a area de escolha."""
    estado = str(dados.get("estado") or "").strip()
    cidade = str(dados.get("cidade") or "").strip()
    bairro = str(dados.get("bairro") or "").strip()
    nicho = str(dados.get("nicho") or "").strip()
    validar_garimpo(estado, cidade, bairro, nicho)
    resumos = garimpar_bairros(con, estado, cidade, bairro, nicho,
                               str(dados.get("oferta") or ""), coletor=coletor,
                               modo=str(dados.get("modo") or "rápido"))
    empresas = []
    for resumo in resumos:
        empresas.extend(empresa_para_pagina(e) for e in filtrar_funil(
            con, estado, cidade, resumo["bairro"], nicho))
    return {"ok": True, "coletou": True, "resumos": resumos, "empresas": empresas}


def origens_do_github():
    """A pagina do autor e, numa copia, a pagina de quem copiou."""
    origens = {"https://gazzire.github.io", "https://mapro.gazire.com.br"}
    for arquivo, padrao in ((BASE / ".git" / "config", r"github\.com[:/]([\w-]+)/"),
                            (BASE / "minha-pagina.txt", r"(?:https://)?([\w-]+)\.github\.io")):
        try:
            for dono in re.findall(padrao, arquivo.read_text(encoding="utf-8")):
                origens.add("https://" + dono.lower() + ".github.io")
        except OSError:
            pass
    return origens


class Manipulador(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def origem_permitida(self):
        origem = self.headers.get("Origin") or ""
        if origem in origens_do_github() or re.fullmatch(
                r"http://(127\.0\.0\.1|localhost)(:\d+)?", origem):
            return origem
        return ""

    def cabecalhos_locais(self):
        origem = self.origem_permitida()
        if origem:
            self.send_header("Access-Control-Allow-Origin", origem)
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Private-Network", "true")
            self.send_header("Vary", "Origin")

    def responder(self, corpo, tipo="text/html; charset=utf-8", status=200):
        dados = corpo.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(dados)))
        self.cabecalhos_locais()
        self.end_headers()
        self.wfile.write(dados)

    def responder_json(self, dados, status=200):
        self.responder(json.dumps(dados, ensure_ascii=False),
                       "application/json; charset=utf-8", status=status)

    def do_OPTIONS(self):
        self.send_response(204)
        self.cabecalhos_locais()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        partes = urlparse(self.path)
        if partes.path == "/api/saude":
            self.responder_json({"ok": True, "maproLocal": True})
            return
        if partes.path == "/planilha.csv":
            q = parse_qs(partes.query)
            con = conectar()
            linhas = filtrar_funil(con, q.get("estado", [""])[0],
                                   q.get("cidade", [""])[0], q.get("bairro", [""])[0],
                                   q.get("nicho", [""])[0])
            conteudo = gerar_planilha_csv(linhas)
            con.close()
            dados = conteudo.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition",
                             'attachment; filename="g-leads-planilha.csv"')
            self.send_header("Content-Length", str(len(dados)))
            self.end_headers()
            self.wfile.write(dados)
            return
        if partes.path == "/api/empresas":
            q = parse_qs(partes.query)
            con = conectar()
            linhas = filtrar_funil(con, q.get("estado", [""])[0],
                                   q.get("cidade", [""])[0], q.get("bairro", [""])[0],
                                   q.get("nicho", [""])[0])
            con.close()
            self.responder(json.dumps([dict(l) for l in linhas], ensure_ascii=False),
                           "application/json; charset=utf-8")
            return
        if partes.path == "/base.csv":
            q = parse_qs(partes.query)
            con = conectar()
            conteudo = exportar_base_fatiada(con, q.get("setor", ["postos"])[0],
                                             q.get("estado", [""])[0], q.get("cidade", [""])[0])
            con.close()
            dados = conteudo.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition",
                             'attachment; filename="mapro-base-fatiada.csv"')
            self.send_header("Content-Length", str(len(dados)))
            self.end_headers()
            self.wfile.write(dados)
            return
        if partes.path == "/copia.json":
            con = conectar()
            conteudo = json.dumps(copia_seguranca(con), ensure_ascii=False, indent=2)
            con.close()
            dados = conteudo.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Disposition",
                             'attachment; filename="mapro-copia-seguranca.json"')
            self.send_header("Content-Length", str(len(dados)))
            self.end_headers()
            self.wfile.write(dados)
            return
        if partes.path == "/atualizacao":
            resultado = verificar_atualizacao()
            con = conectar()
            html = pagina(con, aviso=resultado["aviso"])
            con.close()
            self.responder(html)
            return
        q = parse_qs(partes.query)
        con = conectar()
        filtros = {"busca": q.get("busca", [""])[0], "etapa": q.get("etapa", [""])[0],
                   "situacao_site_filtro": q.get("situacao", [""])[0],
                   "avaliacao_max": q.get("avaliacao_max", [""])[0],
                   "nota_min": q.get("nota_min", [""])[0],
                   "etiqueta": q.get("etiqueta", [""])[0],
                   "responsavel": q.get("responsavel", [""])[0],
                   "porte_filtro": q.get("porte", [""])[0],
                   "instagram_filtro": q.get("instagram", [""])[0],
                   "whatsapp_filtro": q.get("whatsapp", [""])[0]}
        html = pagina(con, q.get("estado", [""])[0], q.get("cidade", [""])[0],
                      q.get("bairro", [""])[0], nicho=q.get("nicho", [""])[0],
                      filtros=filtros)
        con.close()
        self.responder(html)

    def do_POST(self):
        tamanho = int(self.headers.get("Content-Length") or 0)
        bruto = self.rfile.read(tamanho)
        # Ligado o tempo todo: pagina de fora nao pode mandar gravar nada aqui.
        if self.headers.get("Origin") and not self.origem_permitida():
            self.responder_json({"ok": False, "erro": "Página não autorizada."}, status=403)
            return
        if urlparse(self.path).path == "/api/consultar":
            con = conectar()
            try:
                pedido = json.loads(bruto.decode("utf-8") or "{}")
                self.responder_json(consultar_local(con, pedido))
            except (ColetorIndisponivel, BloqueioDetectado, ValueError) as erro:
                self.responder_json({"ok": False, "coletou": False,
                                     "erro": str(erro)}, status=502)
            except (json.JSONDecodeError, UnicodeDecodeError):
                self.responder_json({"ok": False, "coletou": False,
                                     "erro": "Pedido incompleto."}, status=400)
            finally:
                con.close()
            return
        dados = parse_qs(bruto.decode("utf-8"))
        campo = lambda nome: (dados.get(nome) or [""])[0].strip()
        con = conectar()
        aviso = ""
        if self.path == "/garimpar":
            try:
                resumos = garimpar_bairros(con, campo("estado"), campo("cidade"),
                                           campo("bairro"), campo("nicho"), campo("oferta"),
                                           modo=campo("modo") or "detalhado")
                aviso = "Consulta pronta, bairro por bairro: " + " | ".join(
                    r["bairro"] + ": " + str(r["coletadas"]) + " coletadas, " +
                    str(r["novas_no_funil"]) + " novas na área de escolha, " +
                    str(r["ja_existiam"]) + " já existiam e não duplicaram"
                    for r in resumos) + "."
            except (ColetorIndisponivel, BloqueioDetectado, ValueError) as erro:
                aviso = str(erro)
        elif self.path == "/retorno":
            try:
                definir_retorno(con, int(campo("id")), campo("acao"), campo("data"))
                aviso = "Retorno agendado. Ele aparece na agenda de retorno."
            except ValueError as erro:
                aviso = str(erro)
        elif self.path == "/cnpj":
            try:
                resultado = guardar_cnpj(con, int(campo("id")), campo("cnpj"))
                aviso = ("CNPJ consultado na Receita e guardado no cartão: " +
                         resultado["razao_social"] + ", situação " +
                         (resultado["situacao"] or "não informada") + ".")
                if cnpj_situacao_cuidado(resultado["situacao"]):
                    aviso += " Cuidado: situação " + resultado["situacao"].lower() +                              ", confira antes de abordar."
            except ValueError as erro:
                aviso = str(erro)
        elif self.path == "/etiquetas":
            definir_etiquetas_responsavel(con, int(campo("id")), campo("etiquetas"),
                                          campo("responsavel"))
            aviso = "Etiquetas e responsável guardados."
        elif self.path == "/importar":
            try:
                resumo = importar_planilha(con, campo("conteudo"), campo("estado"),
                                           campo("cidade"), campo("bairro"),
                                           campo("nicho"), campo("oferta"))
                aviso = ("Importação pronta: " + str(resumo["novas"]) + " novas na área de escolha, " +
                         str(resumo["repetidas"]) + " repetidas sem duplicar, " +
                         str(resumo["ignoradas"]) + " ignoradas sem nome.")
            except ValueError as erro:
                aviso = str(erro)
        elif self.path == "/restaurar":
            try:
                resumo = restaurar_copia(con, campo("conteudo"))
                aviso = ("Cópia restaurada: " + str(resumo["empresas"]) +
                         " empresas de volta ao funil.")
            except (ValueError, json.JSONDecodeError) as erro:
                aviso = "Não deu para restaurar: " + str(erro)
        elif self.path == "/apresentacao":
            guardada = salvar_apresentacao(con, campo("texto"))
            aviso = ("Apresentação guardada. Vale para as próximas empresas."
                     if guardada else "Apresentação apagada.")
        elif self.path == "/modelo":
            try:
                salvar_modelo(con, campo("nicho"), campo("texto"))
                aviso = "Modelo de mensagem guardado para o nicho " + campo("nicho") + "."
            except ValueError as erro:
                aviso = str(erro)
        elif self.path == "/base-baixar":
            try:
                resumo = baixar_base_oficial(con, campo("setor"), campo("estado"), campo("cidade"))
                aviso = ("Base oficial baixada e fatiada: " + str(resumo["guardadas"]) +
                         " guardadas no recorte, " + str(resumo["novas"]) + " novas, " +
                         str(resumo["fora_por_situacao"]) + " fora por situação.")
            except ValueError as erro:
                aviso = str(erro)
        elif self.path == "/base-importar":
            try:
                resumo = importar_base_oficial(con, campo("setor"), campo("conteudo"),
                                               campo("estado"), campo("cidade"))
                aviso = ("Arquivo importado sem misturar: " + str(resumo["guardadas"]) +
                         " guardadas, " + str(resumo["novas"]) + " novas.")
            except ValueError as erro:
                aviso = str(erro)
        elif self.path == "/enviar-crm":
            resumo = enviar_selecionadas_crm(con, dados.get("selecionada") or [])
            aviso = (str(resumo["enviadas"]) + " selecionados entraram no CRM. " +
                     str(resumo["ja_estavam"]) + " já estavam e não duplicaram.")
        elif self.path == "/base-enviar":
            enviadas = ja_estavam = 0
            for item_id in dados.get("base_selecionada") or []:
                try:
                    _, criado = entrar_base_no_crm(con, int(item_id))
                    if criado: enviadas += 1
                    else: ja_estavam += 1
                except ValueError:
                    pass
            aviso = (str(enviadas) + " selecionados da base oficial entraram no CRM. " +
                     str(ja_estavam) + " já estavam e não duplicaram.")
        elif self.path == "/base-entrar":
            try:
                _, criado = entrar_base_no_crm(con, int(campo("id")))
                aviso = ("Item da base oficial entrou no CRM." if criado else
                         "Já estava no CRM, não duplicou.")
            except ValueError as erro:
                aviso = str(erro)
        elif self.path == "/base-atualizar":
            resumo = atualizar_bases_oficiais(con)
            aviso = ("Bases oficiais atualizadas: " + str(resumo["recortes"]) +
                     " recorte(s), " + str(resumo["guardadas"]) + " itens guardados. " +
                     " ".join(resumo["avisos"]))
        elif self.path == "/casar":
            try:
                resultado = casar_com_base_oficial(con, int(campo("id")))
                if resultado["casou"]:
                    aviso = ("Casou sozinho com confiança " + resultado["rotulo"] +
                             " (" + str(resultado["confianca"]) + "): " + resultado["nome"] +
                             ", CNPJ consultado na Receita.")
                elif resultado.get("aguardando_confirmacao"):
                    aviso = ("Casamento sugerido com confiança " + resultado["rotulo"] +
                             " (" + str(resultado["confianca"]) + "): " + resultado["nome"] +
                             ". Confirme no cartão, no Ver tudo.")
                else:
                    aviso = "Sem casamento com sinal suficiente. Nada foi inventado."
            except ValueError as erro:
                aviso = str(erro)
        elif self.path == "/casamento-confirmar":
            try:
                resultado = confirmar_casamento(con, int(campo("id")))
                aviso = ("Casamento confirmado: " + resultado["razao_social"] +
                         ", situação " + (resultado["situacao"] or "") + " na Receita.")
            except ValueError as erro:
                aviso = str(erro)
        elif self.path == "/prova":
            resumo = carregar_prova(con)
            aviso = ("Empresas de prova carregadas, marcadas como prova: " +
                     str(resumo["novas_no_funil"]) + " novas na área de escolha. Selecione quem vai para o CRM.")
        elif self.path == "/limpar":
            limpar_tudo(con)
            aviso = "Tudo limpo. O MAPro voltou ao zerado."
        elif self.path == "/mover":
            mudar_etapa(con, int(campo("id")), campo("etapa"))
            aviso = "Cartão movido."
        html = pagina(con, aviso=aviso)
        con.close()
        self.responder(html)


def main():
    con = conectar()
    if len(sys.argv) > 1 and sys.argv[1] == "prova":
        resumo = carregar_prova(con)
        print("Prova carregada:", resumo)
        con.close()
        return
    con.close()
    if "segundo-plano" in sys.argv:
        os.environ["MAPRO_NAVEGADOR_OCULTO"] = "1"  # sem janela na frente
    servidor = ThreadingHTTPServer(("127.0.0.1", PORTA), Manipulador)
    print("MAPro ligado em http://127.0.0.1:" + str(PORTA) + " (Ctrl+C desliga)")
    servidor.serve_forever()


if __name__ == "__main__":
    main()
