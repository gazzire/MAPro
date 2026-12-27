# -*- coding: utf-8 -*-
"""CRM do MAPro como peça isolada, pronta para virar repositório próprio.

Entrada clara: empresa em dicionário, vinda do Google, da Receita, de base
oficial rotulada ou de importação. Saída clara: etapa do funil, sinais da
frente, seleção manual e próxima ação. Os dados cruzam com o resto pelo
mesmo cadastro da empresa, nada de ilha: quem grava é o aplicativo, esta
peça só decide as regras do CRM, sem banco e sem tela.
"""

ETAPAS = ["Novo", "Qualificado", "Abordado", "Respondeu", "Reunião",
          "Cliente", "Descartado"]

ETAPAS_FECHADAS = ("Cliente", "Descartado")


def etapa_valida(etapa):
    return etapa in ETAPAS


def ids_selecionados(ids):
    """Seleção manual limpa: só número inteiro, sem repetir, ordem mantida."""
    limpos = []
    for valor in ids or []:
        try:
            numero = int(valor)
        except (TypeError, ValueError):
            continue
        if numero not in limpos:
            limpos.append(numero)
    return limpos


def sinais_da_frente(empresa, tem_whatsapp=False):
    """Os quatro sinais da frente do cartão: Instagram, WhatsApp, site, nota."""
    return {
        "instagram": bool((empresa.get("instagram") or "").strip()),
        "whatsapp": bool(tem_whatsapp),
        "site": bool(empresa.get("tem_site")),
        "nota": int(empresa.get("nota") or 0),
    }


def pode_abordar(empresa):
    """Nunca abordar quem está marcado, descartado ou com situação baixada."""
    if empresa.get("nao_abordar"):
        return False
    if empresa.get("etapa") == "Descartado":
        return False
    situacao = (empresa.get("receita_situacao") or "").strip().upper()
    return situacao in ("", "ATIVA")
