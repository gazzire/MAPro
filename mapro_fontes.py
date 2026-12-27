# -*- coding: utf-8 -*-
"""Fontes oficiais e abertas do MAPro: IBGE, OpenStreetMap e ViaCEP.

So monta o endereco da consulta e normaliza a resposta. Quem baixa e quem
guarda no cadastro da empresa continua no aplicativo, para Google, Receita,
bases oficiais, CRM, agenda e relatorio lerem o mesmo cadastro.
"""

from mapro_regras import mascara_cep, sem_acento, so_digitos

URL_CIDADES_IBGE = "https://servicodados.ibge.gov.br/api/v1/localidades/estados/{uf}/municipios?orderBy=nome"

URL_CEP_VIACEP = "https://viacep.com.br/ws/{cep}/json/"

URL_BAIRROS_OSM = "https://overpass-api.de/api/interpreter"


def url_cidades_ibge(uf):
    return URL_CIDADES_IBGE.format(uf=(uf or "").strip().upper())

def normalizar_cidades_ibge(dados):
    """Lista de cidades de um estado, so id e nome, em ordem alfabetica."""
    cidades = [{"id": item.get("id"), "nome": item.get("nome") or ""}
               for item in (dados or []) if isinstance(item, dict) and item.get("nome")]
    return sorted(cidades, key=lambda c: sem_acento(c["nome"]))

def consulta_bairros_osm(cidade, estado=""):
    """Consulta aberta de bairros conhecidos da cidade no OpenStreetMap."""
    cidade = (cidade or "").replace('"', "").strip()
    return ('[out:json][timeout:25];'
            'area["name"="' + cidade + '"]["admin_level"="8"]->.a;'
            '(node["place"~"suburb|neighbourhood"](area.a);'
            'way["place"~"suburb|neighbourhood"](area.a);'
            'relation["place"~"suburb|neighbourhood"](area.a););out tags;')

def normalizar_bairros_osm(dados):
    """Nomes de bairro conhecidos, sem repetir, em ordem alfabetica."""
    nomes = set()
    for item in (dados or {}).get("elements", []):
        nome = ((item.get("tags") or {}).get("name") or "").strip()
        if nome:
            nomes.add(nome)
    return sorted(nomes, key=sem_acento)

def url_cep(cep):
    return URL_CEP_VIACEP.format(cep=so_digitos(cep))

def normalizar_cep(dados):
    """Rua, bairro, cidade e estado oficiais do CEP, ou None se nao achado."""
    if not isinstance(dados, dict) or dados.get("erro"):
        return None
    if not (dados.get("localidade") and dados.get("uf")):
        return None
    return {
        "cep": mascara_cep(dados.get("cep")),
        "rua": dados.get("logradouro") or "",
        "bairro": dados.get("bairro") or "",
        "cidade": dados.get("localidade") or "",
        "estado": (dados.get("uf") or "").upper(),
        "ibge": str(dados.get("ibge") or ""),
        "fonte": "ViaCEP, endereco oficial do CEP",
    }
