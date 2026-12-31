# -*- coding: utf-8 -*-
"""Regras puras do MAPro, sem banco e sem rede.

Site de verdade, celular e WhatsApp, CNPJ, CEP, situacao do site e nota de
oportunidade. A pagina e o aplicativo local seguem as mesmas regras, e o
teste de fonte unica confere que os dois lados nao divergem.
"""

import re
import unicodedata

SITUACOES_CUIDADO = ("BAIXADA", "INAPTA", "SUSPENSA", "NULA")

NAO_E_SITE = (
    "instagram.com", "facebook.com", "fb.com", "linktr.ee", "linktree",
    "wa.me", "api.whatsapp.com", "whatsapp.com", "tiktok.com",
    "youtube.com", "sites.google.com", "negocio.site", "beacons.ai",
)


def sem_acento(texto):
    texto = unicodedata.normalize("NFKD", texto or "")
    return "".join(c for c in texto if not unicodedata.combining(c)).lower().strip()

def so_digitos(texto):
    return re.sub(r"\D", "", texto or "")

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

def problemas_do_site(url_final, html):
    """
    O que da para afirmar abrindo a pagina inicial. Devolve "ok" ou a lista
    dos problemas. So entra o que se ve sem rodar a pagina.
    """
    problemas = []
    if (url_final or "").lower().startswith("http://"):
        problemas.append("abre sem cadeado de segurança")
    if "<html" in (html or "").lower() and not re.search(r"name\s*=\s*[\"']?viewport", html, re.I):
        problemas.append("não se ajusta ao celular")
    return ", ".join(problemas) or "ok"

def site_com_problema(empresa):
    achado = empresa.get("site_problemas")
    return achado if achado and achado != "ok" else ""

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

def mascara_cnpj(texto):
    """Formata 14 digitos como 00.000.000/0000-00, parcial enquanto digita."""
    d = so_digitos(texto)[:14]
    partes = [d[0:2], d[2:5], d[5:8], d[8:12], d[12:14]]
    saida = partes[0]
    if len(d) > 2:
        saida += "." + partes[1]
    if len(d) > 5:
        saida += "." + partes[2]
    if len(d) > 8:
        saida += "/" + partes[3]
    if len(d) > 12:
        saida += "-" + partes[4]
    return saida

def cnpj_valido(texto):
    """Confere os dois digitos verificadores do CNPJ."""
    d = so_digitos(texto)
    if len(d) != 14 or len(set(d)) == 1:
        return False
    for tamanho in (12, 13):
        pesos = list(range(tamanho - 7, 1, -1)) + list(range(9, 1, -1))
        soma = sum(int(d[i]) * pesos[i] for i in range(tamanho))
        resto = soma % 11
        esperado = 0 if resto < 2 else 11 - resto
        if int(d[tamanho]) != esperado:
            return False
    return True

def mascara_cep(cep):
    d = so_digitos(cep)
    return d[:5] + "-" + d[5:] if len(d) == 8 else d

def formatar_telefone_oficial(telefone):
    d = so_digitos(telefone)
    if len(d) == 11:
        return "(" + d[:2] + ") " + d[2:7] + "-" + d[7:]
    if len(d) == 10:
        return "(" + d[:2] + ") " + d[2:6] + "-" + d[6:]
    return d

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

def calcular_nota(empresa):
    """Nota de oportunidade de 0 a 100, com motivos visiveis."""
    nota = 0
    motivos = []
    if not empresa.get("tem_site"):
        nota += 35
        motivos.append("sem site de verdade")
    elif site_com_problema(empresa):
        nota += 20
        motivos.append("site com problema: " + site_com_problema(empresa))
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
    if cnpj_situacao_cuidado(empresa.get("receita_situacao")):
        nota = max(0, nota - 30)
        motivos.append("cuidado: CNPJ " +
                       empresa["receita_situacao"].strip().lower() + " na Receita")
    if not motivos:
        motivos.append("presença completa, oportunidade baixa")
    return min(nota, 100), motivos

def cnpj_situacao_cuidado(situacao):
    return (situacao or "").strip().upper() in SITUACOES_CUIDADO


def link_site(site):
    """So http e https viram link: um site importado com javascript: nao executa nada."""
    s = str(site or "").strip()
    return s if s.lower().startswith(("http://", "https://")) else "https://" + s.lstrip("/")
