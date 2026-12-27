#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MAPro: garimpo no Google Maps com CRM dentro da propria ferramenta.

Uma ferramenta so: voce se situa no estado e na cidade, escolhe o bairro (o recorte
principal, obrigatorio, pode enfileirar varios), o nicho e
o que quer vender. Ela coleta as empresas e cada uma ja nasce automatica no
funil, com nota de oportunidade e motivo visível. Sem planilha no meio, sem
exportar para outro CRM. Tudo local, gratuito, sem chave paga.

Uso:
    python3 gleads.py            liga a tela local em http://127.0.0.1:8765
    python3 gleads.py prova      carrega dados de prova marcados como prova
"""

import csv
import html as html_lib
import io
import json
import os
import random
import re
import sqlite3
import sys
import time
import unicodedata
import urllib.request
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote_plus, unquote, urlparse

BASE = Path(__file__).resolve().parent
BANCO = BASE / "gleads.db"
PORTA = 8765

ETAPAS = ["Novo", "Qualificado", "Abordado", "Respondeu", "Reunião", "Cliente", "Descartado"]

# Dominios que NAO contam como site de verdade.
NAO_E_SITE = (
    "instagram.com", "facebook.com", "fb.com", "linktr.ee", "linktree",
    "wa.me", "api.whatsapp.com", "whatsapp.com", "tiktok.com",
    "youtube.com", "sites.google.com", "negocio.site", "beacons.ai",
)


def agora():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def sem_acento(texto):
    texto = unicodedata.normalize("NFKD", texto or "")
    return "".join(c for c in texto if not unicodedata.combining(c)).lower().strip()


def so_digitos(texto):
    return re.sub(r"\D", "", texto or "")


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
def classificar_site(site):
    """Devolve (tem_site_de_verdade, instagram_achado_no_link)."""
    if not site:
        return False, None
    baixo = site.lower()
    instagram = None
    m = re.search(r"instagram\.com/([A-Za-z0-9_.]+)", baixo)
    if m and m.group(1) not in ("p", "reel", "explore", "stories"):
        instagram = "@" + m.group(1)
    if any(d in baixo for d in NAO_E_SITE):
        return False, instagram
    return True, instagram


def extrair_contatos_do_site(html):
    """Acha e-mail e Instagram no texto de um site ja baixado."""
    email = None
    m = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", html or "")
    if m and not re.search(r"\.(png|jpg|jpeg|gif|svg|webp)$", m.group(0), re.I):
        email = m.group(0).lower()
    instagram = None
    m = re.search(r"instagram\.com/([A-Za-z0-9_.]+)", html or "", re.I)
    if m and m.group(1).lower() not in ("p", "reel", "explore", "stories"):
        instagram = "@" + m.group(1).lower()
    return email, instagram


def parece_celular(telefone):
    """Celular brasileiro: DDD + 9 digitos comecando com 9."""
    d = so_digitos(telefone)
    if d.startswith("55") and len(d) > 11:
        d = d[2:]
    return len(d) == 11 and d[2] == "9"


def extrair_facebook(texto):
    m = re.search(r"facebook\.com/([A-Za-z0-9_.]+)", texto or "", re.I)
    if m and m.group(1).lower() not in ("p", "reel", "explore", "stories", "sharer"):
        return "facebook.com/" + m.group(1).lower()
    return None


def link_whatsapp(telefone):
    """Link wa.me so para abrir conversa manual. Nunca disparo automatico."""
    if not parece_celular(telefone):
        return None
    d = so_digitos(telefone)
    if not d.startswith("55"):
        d = "55" + d
    return "https://wa.me/" + d


def situacao_site(empresa):
    """
    Separa a situacao do site em tres casos claros:
    tem site de verdade, so rede social (nao conta como site), nao tem.
    Devolve (codigo, rotulo).
    """
    site = (empresa.get("site") or "").strip()
    if empresa.get("tem_site") and site:
        return "tem", "Tem site"
    if site:
        return "so_rede_social", "Só rede social, não conta como site"
    return "nao_tem", "Não tem site"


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
        ("Etapa no funil", empresa.get("etapa") or "Novo"),
        ("Não abordar", "sim, marcado, fica fora de qualquer abordagem"
         if empresa.get("nao_abordar") else "não"),
    ]


def calcular_nota(empresa):
    """Nota de oportunidade de 0 a 100, com motivos visiveis."""
    nota = 0
    motivos = []
    if not empresa.get("tem_site"):
        nota += 35
        motivos.append("sem site de verdade")
    avaliacao = empresa.get("avaliacao")
    if avaliacao is not None and avaliacao < 4.0:
        nota += 20
        motivos.append("avaliação fraca")
    qtd = empresa.get("qtd_avaliacoes")
    if qtd is not None and qtd < 30:
        nota += 15
        motivos.append("poucas avaliações")
    if not empresa.get("instagram"):
        nota += 15
        motivos.append("sem Instagram achado")
    if parece_celular(empresa.get("telefone")):
        nota += 15
        motivos.append("celular para WhatsApp")
    if not motivos:
        motivos.append("presença completa, oportunidade baixa")
    return min(nota, 100), motivos


def preparar_mensagem(empresa, oferta):
    """Texto de abordagem para revisao manual. Nunca sai sozinho."""
    nome = empresa.get("nome") or "sua empresa"
    motivos = empresa.get("motivos") or ""
    gancho = "vi a " + nome + " no Google Maps"
    if "sem site" in motivos:
        gancho += " e notei que vocês ainda não têm um site próprio"
    elif "avaliação fraca" in motivos:
        gancho += " e notei que a avaliação de vocês pode melhorar"
    elif "poucas avaliações" in motivos:
        gancho += " e notei que vocês têm poucas avaliações ainda"
    texto = ("Olá, tudo bem? Sou o André, da GAZIRE. Eu " + gancho + ". "
             "Trabalho com " + (oferta or "site e marketing para empresas locais") +
             " e posso te mostrar uma ideia pronta para a " + nome + ", sem compromisso. "
             "Posso te mandar aqui?")
    return texto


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


def entrar_no_funil(con, empresa, estado, cidade, bairro, nicho, oferta, prova=False):
    """
    Cria o cartao automatico no funil. Devolve (id, criado).
    Repetido pelo código do lugar ou pelo telefone nao duplica:
    so registra no historico que apareceu de novo no garimpo.
    """
    existente = ja_existe(con, empresa)
    if existente:
        registrar(con, existente,
                  "Apareceu de novo no garimpo de " + nicho + " em " +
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
    mensagem = preparar_mensagem(empresa, oferta)

    cur = con.execute("""
        INSERT INTO empresas (codigo_lugar, nome, telefone, telefone_digitos, site,
            tem_site, email, instagram, facebook, endereco, categoria, avaliacao, qtd_avaliacoes,
            link_maps, estado, cidade, bairro, nicho, oferta, nota, motivos, etapa,
            origem, prova, nao_abordar, proxima_acao, mensagem, coletado_em, criado_em)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Novo',
            ?, ?, 0, 'Revisar e abordar', ?, ?, ?)""",
        (empresa.get("codigo_lugar"), empresa.get("nome"), empresa.get("telefone"),
         so_digitos(empresa.get("telefone")), empresa.get("site"), empresa["tem_site"],
         empresa.get("email"), empresa.get("instagram"), empresa.get("facebook"),
         empresa.get("endereco"),
         empresa.get("categoria"), empresa.get("avaliacao"), empresa.get("qtd_avaliacoes"),
         empresa.get("link_maps"), estado, cidade, bairro or "", nicho, oferta,
         nota, empresa["motivos"],
         "Prova (dados de exemplo)" if prova else "Google Maps",
         1 if prova else 0, mensagem, agora(), agora()))
    empresa_id = cur.lastrowid
    registrar(con, empresa_id,
              "Entrou automática no funil pelo garimpo de " + nicho + " em " +
              ", ".join(p for p in [bairro, cidade, estado] if p) +
              ". Nota " + str(nota) + ": " + empresa["motivos"] + ".")
    con.commit()
    return empresa_id, True


def mudar_etapa(con, empresa_id, nova_etapa):
    if nova_etapa not in ETAPAS:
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
        "SELECT * FROM empresas WHERE nao_abordar = 0 AND etapa IN ('Novo', 'Qualificado') "
        "ORDER BY nota DESC").fetchall()


def filtrar_funil(con, estado="", cidade="", bairro="", nicho=""):
    sql = "SELECT * FROM empresas WHERE 1 = 1"
    params = []
    for campo, valor in (("estado", estado), ("cidade", cidade), ("bairro", bairro), ("nicho", nicho)):
        if valor:
            sql += " AND lower(" + campo + ") = lower(?)"
            params.append(valor)
    sql += " ORDER BY nota DESC, nome"
    return con.execute(sql, params).fetchall()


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
                    + sinal + "). O garimpo parou na hora, sem tentar contornar. "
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
    return empresa


def ler_lista_html(html):
    """Modo rápido: empresas da lista de resultados, sem abrir ficha."""
    empresas = []
    vistos = set()
    for m in re.finditer(r'href="(https://www\.google\.com/maps/place/[^"]+)"[^>]*aria-label="([^"]+)"', html or ""):
        link, nome = html_lib.unescape(m.group(1)), _texto_limpo(m.group(2))
        codigo = codigo_do_link(link)
        if codigo in vistos or not nome:
            continue
        vistos.add(codigo)
        empresas.append({"nome": nome, "telefone": None, "site": "", "endereco": None,
                         "categoria": None, "avaliacao": None, "qtd_avaliacoes": None,
                         "codigo_lugar": codigo, "link_maps": link})
    return empresas


def enriquecer_do_site(empresa, baixar=None):
    """
    E-mail e redes sociais a partir do site da propria empresa.
    Leitura leve da página inicial, com limite de tamanho e de tempo.
    """
    site = empresa.get("site") or ""
    tem_site, _ = classificar_site(site)
    if not tem_site:
        return empresa
    try:
        if baixar is not None:
            conteudo = baixar(site)
        else:
            pedido = urllib.request.Request(site, headers={"User-Agent": "MAPro local"})
            with urllib.request.urlopen(pedido, timeout=10) as resposta:
                conteudo = resposta.read(300000).decode("utf-8", "ignore")
    except Exception:
        return empresa
    email, instagram = extrair_contatos_do_site(conteudo)
    empresa = dict(empresa)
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


def abrir_navegador(sync_playwright):
    """
    Navegador real, visível e deslogado por construcao: contexto novo,
    sem sessao salva, sem entrar em conta Google, sem disfarce nenhum.
    """
    playwright = sync_playwright().start()
    navegador = playwright.chromium.launch(headless=not navegador_visivel())
    contexto = navegador.new_context(locale="pt-BR")
    return navegador, contexto.new_page()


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


def coletar_no_maps(nicho, estado, cidade, bairro="", limite=60, con=None,
                    ao_coletar=None, modo="detalhado", progresso=None):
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
    navegador, pagina = abrir_navegador(sync_playwright)
    try:
        pagina.goto(url_da_busca(nicho, estado, cidade, bairro), timeout=60000)
        pagina.wait_for_timeout(3500)
        motivo = detectar_bloqueio(pagina.content(), pagina.url)
        if motivo:
            raise BloqueioDetectado(motivo)
        # Rola a lista de resultados com calma, como uma pessoa faria.
        for _ in range(12):
            pagina.mouse.wheel(0, 2400)
            pagina.wait_for_timeout(1200)
            if pagina.locator("text=Você chegou ao final da lista").count():
                break
        html_lista = pagina.content()
        motivo = detectar_bloqueio(html_lista, pagina.url)
        if motivo:
            raise BloqueioDetectado(motivo)
        da_lista = ler_lista_html(html_lista)[:limite]
        if modo == "rápido":
            empresas = []
            for empresa in da_lista:
                if con is not None and ja_existe(con, empresa):
                    continue
                empresas.append(empresa)
                if ao_coletar is not None:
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
    finally:
        try:
            navegador.close()
        except Exception:
            pass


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
            "Sem " + ", ".join(faltando) + " preenchido o garimpo não começa. "
            "Estado, cidade, bairro e nicho são os quatro obrigatórios juntos: "
            "o bairro fatia o processo e o nicho diz o que procurar ali dentro.")


def validar_localizacao(estado, cidade, bairro):
    validar_garimpo(estado, cidade, bairro, "nicho")


def garimpar(con, estado, cidade, bairro, nicho, oferta, coletor=None, prova=False,
             modo="detalhado"):
    """
    Roda o garimpo de um bairro e joga cada empresa direto no funil,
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
        _, criado = entrar_no_funil(con, empresa, estado, cidade, bairro, nicho,
                                    oferta, prova=prova)
        contagem["coletadas"] += 1
        contagem["novas" if criado else "repetidas"] += 1
        con.execute(
            "UPDATE lotes SET coletadas = ?, novas = ?, repetidas = ?, "
            "atualizado_em = ? WHERE id = ?",
            (contagem["coletadas"], contagem["novas"], contagem["repetidas"],
             agora(), lote_id))
        con.commit()

    try:
        try:
            empresas = coletor(nicho, estado, cidade, bairro, con=con,
                               ao_coletar=ao_coletar, modo=modo)
            ja_entrou = True
        except TypeError:
            empresas = coletor(nicho, estado, cidade, bairro)
            ja_entrou = False
    except (ColetorIndisponivel, BloqueioDetectado) as erro:
        con.execute("UPDATE lotes SET status = 'parado', motivo = ?, atualizado_em = ? "
                    "WHERE id = ?", (str(erro), agora(), lote_id))
        con.commit()
        raise
    if not ja_entrou:
        for empresa in empresas or []:
            ao_coletar(empresa)
    con.execute("UPDATE lotes SET status = 'pronto', atualizado_em = ? WHERE id = ?",
                (agora(), lote_id))
    con.commit()
    return {"bairro": bairro, "coletadas": contagem["coletadas"],
            "novas_no_funil": contagem["novas"], "ja_existiam": contagem["repetidas"],
            "lote": lote_id}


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
def pagina(con, estado="", cidade="", bairro="", aviso="", nicho=""):
    linhas = filtrar_funil(con, estado, cidade, bairro, nicho)
    por_etapa = {etapa: [] for etapa in ETAPAS}
    for linha in linhas:
        por_etapa[linha["etapa"]].append(linha)

    def cartao(e):
        selo = '<span class="selo prova">prova</span>' if e["prova"] else ""
        if e["nao_abordar"]:
            selo += '<span class="selo nao">não abordar</span>'
        local = ", ".join(p for p in [e["bairro"], e["cidade"], e["estado"]] if p)
        botoes = "".join(
            '<button onclick="mover(' + str(e["id"]) + ',\'' + etapa + '\')">' + etapa + "</button>"
            for etapa in ETAPAS if etapa != e["etapa"])
        return (
            '<article class="cartao"><header><strong>' + e["nome"] + "</strong>" + selo +
            '<span class="nota">' + str(e["nota"]) + "</span></header>"
            "<p>" + (e["telefone"] or "sem telefone") + " | " + local + "</p>"
            "<p>" + (e["categoria"] or "") + " | avaliação " +
            (str(e["avaliacao"]).replace(".", ",") if e["avaliacao"] is not None else "sem nota") +
            " (" + str(e["qtd_avaliacoes"] or 0) + " avaliações)</p>"
            '<p class="motivos">' + (e["motivos"] or "") + "</p>"
            "<p>Próxima ação: " + (e["proxima_acao"] or "") + "</p>"
            '<details><summary>Mensagem preparada (revisar antes de enviar)</summary><p>' +
            (e["mensagem"] or "") + "</p></details>"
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
        blocos = []
        for rotulo, valor in blocos_empresa(empresa):
            conteudo = esc(valor)
            if rotulo == "Site" and empresa.get("site"):
                conteudo = esc(rotulo_site) + ': <a href="' + esc(empresa["site"]) + \
                    '" target="_blank" rel="noopener">' + esc(empresa["site"]) + "</a>"
            if rotulo == "WhatsApp" and whatsapp and not e["nao_abordar"]:
                conteudo += ' | <a href="' + whatsapp + '" target="_blank" rel="noopener">' + \
                    "abrir conversa manual</a>"
            classe = "bloco"
            if rotulo == "Site":
                classe += " site-" + codigo_site
            blocos.append('<div class="' + classe + '"><span class="rotulo">' + esc(rotulo) +
                          '</span><span class="valor">' + conteudo + "</span></div>")
        return ('<article class="empresa" tabindex="0" data-mapa="' + esc(url_mapa_empresa(empresa)) +
                '" onclick="apontarMapa(this)"><header><strong>' + esc(e["nome"]) + "</strong>" +
                selos + '<span class="nota">' + str(e["nota"]) + "</span></header>" +
                '<p class="local">' + esc(", ".join(x for x in [e["bairro"], e["cidade"], e["estado"]] if x)) +
                " | " + esc(e["categoria"]) + "</p>" + "".join(blocos) + "</article>")

    # Bairro em foco na tela visual: o do filtro, senão o da primeira empresa.
    bairro_foco = bairro or (linhas[0]["bairro"] if linhas else "")
    cidade_foco = cidade or (linhas[0]["cidade"] if linhas else "")
    estado_foco = estado or (linhas[0]["estado"] if linhas else "")
    do_bairro = [e for e in linhas if not bairro_foco or e["bairro"] == bairro_foco]
    if bairro_foco:
        mapa_html = ('<iframe id="mapa" title="Mapa do bairro" loading="lazy" src="' +
                     esc(url_mapa_embutido(estado_foco, cidade_foco, bairro_foco)) + '"></iframe>'
                     '<p class="limite-mapa">Mapa do Google embutido sem chave paga, buscando ' +
                     esc(bairro_foco) + ", " + esc(cidade_foco) + ", " + esc(estado_foco) +
                     ". É essa busca que faz o Google desenhar o contorno do bairro quando ele "
                     "reconhece o bairro como lugar. Sem chave paga, o contorno não é garantido "
                     "em todo bairro: se não aparecer, o mapa mostra a região do bairro do mesmo jeito.</p>")
    else:
        mapa_html = ('<p class="limite-mapa">Preencha estado, cidade e bairro no filtro para o '
                     "mapa mostrar o bairro aqui do lado esquerdo.</p>")
    lista_html = "".join(cartao_detalhado(e) for e in do_bairro) or \
        '<p class="limite-mapa">Nenhuma empresa neste bairro ainda. Faça o garimpo acima.</p>'
    tela_visual = ('<section class="visual"><div class="lado-mapa"><h2>Mapa: ' +
                   esc(", ".join(x for x in [bairro_foco, cidade_foco, estado_foco] if x) or "bairro") +
                   "</h2>" + mapa_html + '</div><div class="lado-empresas"><h2>Empresas do bairro (' +
                   str(len(do_bairro)) + '), informação separada</h2>' + lista_html + "</div></section>")

    colunas = "".join(
        '<section class="coluna"><h2>' + etapa + " <small>" + str(len(por_etapa[etapa])) +
        "</small></h2>" + "".join(cartao(e) for e in por_etapa[etapa]) + "</section>"
        for etapa in ETAPAS)

    aviso_html = '<p class="aviso">' + aviso + "</p>" if aviso else ""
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
        lotes_html = ('<section class="lotes"><h2>Últimos garimpos (progresso guardado, '
                      'rodar de novo retoma sem rebuscar quem já entrou)</h2><ul>' +
                      itens + "</ul></section>")
    else:
        lotes_html = ''
    return """<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MAPro, garimpo com CRM dentro</title>
<style>
body{font-family:system-ui,sans-serif;margin:0;background:#101418;color:#e8edf2}
header.topo{padding:16px 20px;background:#171d24}
h1{margin:0;font-size:22px} .sub{color:#9fb0c0;margin:4px 0 0}
form.garimpo{display:flex;flex-wrap:wrap;gap:8px;padding:14px 20px;background:#171d24;border-top:1px solid #26303b}
form.garimpo label{font-size:12px;color:#9fb0c0;display:flex;flex-direction:column;gap:4px}
input,select{background:#0d1116;color:#e8edf2;border:1px solid #33404e;border-radius:8px;padding:9px}
button{background:#f5c518;color:#111;border:0;border-radius:8px;padding:10px 14px;font-weight:700;cursor:pointer}
.baixar-planilha{float:right;color:#9fb0c0;font-size:12px;border:1px solid #33404e;border-radius:8px;padding:6px 10px;text-decoration:none}
.lotes{padding:4px 20px;color:#9fb0c0;font-size:13px}.lotes h2{font-size:14px;color:#e8edf2}
.aviso{margin:12px 20px;padding:12px;background:#3a2f10;border:1px solid #f5c518;border-radius:8px}
.visual{display:flex;gap:14px;padding:16px 20px;align-items:flex-start}
.lado-mapa{flex:1.1;position:sticky;top:12px}
.lado-empresas{flex:1;min-width:320px}
.lado-mapa h2,.lado-empresas h2{font-size:16px;margin:0 0 10px}
#mapa{width:100%;height:520px;border:1px solid #26303b;border-radius:12px;background:#0d1116}
.limite-mapa{color:#9fb0c0;font-size:12px;line-height:1.5}
.empresa{background:#171d24;border:1px solid #26303b;border-radius:12px;padding:12px;margin-bottom:12px;cursor:pointer}
.empresa.destacada{border-color:#f5c518;box-shadow:0 0 0 2px #f5c518}
.empresa header{display:flex;gap:6px;align-items:center;justify-content:space-between}
.empresa .local{color:#9fb0c0;font-size:12px;margin:4px 0 8px}
.bloco{display:flex;gap:10px;padding:6px 0;border-top:1px solid #26303b;font-size:13px}
.bloco .rotulo{min-width:150px;color:#9fb0c0;font-weight:700}
.bloco a{color:#f5c518;word-break:break-all}
.bloco.site-tem .valor{color:#7ee2a0}
.bloco.site-nao_tem .valor,.bloco.site-so_rede_social .valor{color:#f5c518;font-weight:700}
@media(max-width:900px){.visual{flex-direction:column}.lado-mapa{position:static;width:100%}}
.funil{display:flex;gap:12px;padding:16px 20px;overflow-x:auto;align-items:flex-start}
.coluna{min-width:270px;flex:1;background:#171d24;border-radius:12px;padding:10px}
.coluna h2{font-size:15px;margin:4px 2px 10px}.coluna small{color:#9fb0c0}
.cartao{background:#0d1116;border:1px solid #26303b;border-radius:10px;padding:10px;margin-bottom:10px}
.cartao p{margin:5px 0;font-size:13px;color:#c4d0dc}
.cartao header{display:flex;gap:6px;align-items:center;justify-content:space-between}
.nota{background:#f5c518;color:#111;font-weight:800;border-radius:999px;padding:2px 9px}
.selo{font-size:10px;border-radius:999px;padding:2px 7px;background:#33404e}
.selo.nao{background:#7a1f1f;color:#fff}
.motivos{color:#f5c518 !important}
.acoes{display:flex;flex-wrap:wrap;gap:4px;margin-top:8px}
.acoes button{background:#26303b;color:#e8edf2;padding:5px 8px;font-size:11px;font-weight:400}
details{font-size:12px;color:#9fb0c0}
</style></head><body>
<header class="topo">""" + botao_planilha + """<h1>MAPro</h1>
<p class="sub">Garimpo no Google Maps com o CRM dentro da própria ferramenta. Cada empresa encontrada já nasce no funil, automática, sem planilha no meio.</p></header>
""" + aviso_html + """
<p class="sub" style="padding:10px 20px 0">Primeiro se situe: estado, depois cidade. O bairro é o recorte principal do garimpo, ele fatia o processo em vez de vir tudo bruto. Estado, cidade, bairro e nicho são os quatro obrigatórios juntos, não pode separar. Para varrer vários bairros da mesma cidade, separe por vírgula: Savassi, Lourdes, Centro. Cada lote entra marcado com seu bairro.</p>
<form class="garimpo" method="post" action="/garimpar">
<label>1. Estado (obrigatório)<input name="estado" placeholder="MG" required></label>
<label>2. Cidade (obrigatória)<input name="cidade" placeholder="Belo Horizonte" required></label>
<label>3. Bairro, o recorte do garimpo (obrigatório, pode enfileirar com vírgula)<input name="bairro" placeholder="Savassi, Lourdes" required></label>
<label>4. Nicho, o que procurar no bairro (obrigatório)<input name="nicho" placeholder="clínica odontológica" required></label>
<label>O que você quer vender<input name="oferta" placeholder="site e marketing para clínicas"></label>
<label>Modo<select name="modo"><option value="detalhado">Detalhado: abre cada ficha, pega telefone e site</option><option value="rapido">Rápido: só a lista, sem abrir ficha</option></select></label>
<button type="submit">Garimpar e jogar no funil</button>
</form>
<form class="garimpo" method="get" action="/">
<label>Filtrar estado<input name="estado" value=\"""" + estado + """\"></label>
<label>Filtrar cidade<input name="cidade" value=\"""" + cidade + """\"></label>
<label>Filtrar bairro<input name="bairro" value=\"""" + bairro + """\"></label>
<label>Filtrar nicho<input name="nicho" value=\"""" + nicho + """\"></label>
<button type="submit">Filtrar funil</button>
</form>
""" + lotes_html + tela_visual + """
<main class="funil">""" + colunas + """</main>
<script>
function apontarMapa(cartao){
  document.querySelectorAll('.empresa.destacada').forEach(function(c){ c.classList.remove('destacada'); });
  cartao.classList.add('destacada');
  var mapa = document.getElementById('mapa');
  if(mapa && cartao.dataset.mapa){ mapa.src = cartao.dataset.mapa; }
}
function mover(id, etapa){
  fetch('/mover', {method:'POST', headers:{'Content-Type':'application/x-www-form-urlencoded'},
    body:'id=' + id + '&etapa=' + encodeURIComponent(etapa)}).then(function(){ location.reload(); });
}
</script>
</body></html>"""


class Manipulador(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def responder(self, corpo, tipo="text/html; charset=utf-8"):
        dados = corpo.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def do_GET(self):
        partes = urlparse(self.path)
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
        q = parse_qs(partes.query)
        con = conectar()
        html = pagina(con, q.get("estado", [""])[0], q.get("cidade", [""])[0],
                      q.get("bairro", [""])[0], nicho=q.get("nicho", [""])[0])
        con.close()
        self.responder(html)

    def do_POST(self):
        tamanho = int(self.headers.get("Content-Length") or 0)
        dados = parse_qs(self.rfile.read(tamanho).decode("utf-8"))
        campo = lambda nome: (dados.get(nome) or [""])[0].strip()
        con = conectar()
        aviso = ""
        if self.path == "/garimpar":
            try:
                resumos = garimpar_bairros(con, campo("estado"), campo("cidade"),
                                           campo("bairro"), campo("nicho"), campo("oferta"),
                                           modo=campo("modo") or "detalhado")
                aviso = "Garimpo pronto, bairro por bairro: " + " | ".join(
                    r["bairro"] + ": " + str(r["coletadas"]) + " coletadas, " +
                    str(r["novas_no_funil"]) + " novas no funil, " +
                    str(r["ja_existiam"]) + " já existiam e não duplicaram"
                    for r in resumos) + "."
            except (ColetorIndisponivel, BloqueioDetectado, ValueError) as erro:
                aviso = str(erro)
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
    servidor = ThreadingHTTPServer(("127.0.0.1", PORTA), Manipulador)
    print("MAPro ligado em http://127.0.0.1:" + str(PORTA) + " (Ctrl+C desliga)")
    servidor.serve_forever()


if __name__ == "__main__":
    main()
