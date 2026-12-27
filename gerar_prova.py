#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Gera prova.png: desenho do funil a partir dos dados reais do banco.

Este ambiente nao tem navegador para capturar a tela, entao a imagem e
desenhada com os mesmos dados que a tela local mostra (conferidos por HTTP).
"""

from PIL import Image, ImageDraw, ImageFont

import gleads

LARGURA, ALTURA = 1680, 900
FUNDO = (16, 20, 24)
COLUNA = (23, 29, 36)
CARTAO = (13, 17, 22)
TEXTO = (232, 237, 242)
MUTED = (159, 176, 192)
AMARELO = (245, 197, 24)
VERMELHO = (122, 31, 31)


def fonte(tamanho, negrito=False):
    nome = "DejaVuSans-Bold.ttf" if negrito else "DejaVuSans.ttf"
    for caminho in ("/usr/share/fonts/truetype/dejavu/" + nome,
                    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"):
        try:
            return ImageFont.truetype(caminho, tamanho)
        except OSError:
            continue
    return ImageFont.load_default()


def quebrar(desenho, texto, fnt, largura_max):
    palavras, linhas, atual = texto.split(), [], ""
    for palavra in palavras:
        teste = (atual + " " + palavra).strip()
        if desenho.textlength(teste, font=fnt) <= largura_max:
            atual = teste
        else:
            if atual:
                linhas.append(atual)
            atual = palavra
    if atual:
        linhas.append(atual)
    return linhas


def main():
    con = gleads.conectar()
    linhas = gleads.filtrar_funil(con)
    con.close()
    por_etapa = {etapa: [l for l in linhas if l["etapa"] == etapa] for etapa in gleads.ETAPAS}

    img = Image.new("RGB", (LARGURA, ALTURA), FUNDO)
    d = ImageDraw.Draw(img)
    d.text((24, 18), "MAPro", font=fonte(30, True), fill=TEXTO)
    d.text((24, 56), "Garimpo no Google Maps com o CRM dentro da própria ferramenta. "
                     "Dados de prova, marcados como prova.",
           font=fonte(16), fill=MUTED)
    d.text((24, 84), "Entrada obrigatória: 1. Estado   2. Cidade   3. Bairro, o recorte principal (pode enfileirar)   "
                     "Nicho   O que você quer vender",
           font=fonte(16), fill=AMARELO)

    margem, espaco, topo = 16, 10, 130
    largura_coluna = (LARGURA - 2 * margem - espaco * (len(gleads.ETAPAS) - 1)) // len(gleads.ETAPAS)
    for i, etapa in enumerate(gleads.ETAPAS):
        x = margem + i * (largura_coluna + espaco)
        d.rounded_rectangle([x, topo, x + largura_coluna, ALTURA - 16], 12, fill=COLUNA)
        d.text((x + 10, topo + 10), etapa, font=fonte(16, True), fill=TEXTO)
        d.text((x + largura_coluna - 28, topo + 10), str(len(por_etapa[etapa])),
               font=fonte(16, True), fill=MUTED)
        y = topo + 44
        for e in por_etapa[etapa]:
            altura_cartao = 150
            d.rounded_rectangle([x + 8, y, x + largura_coluna - 8, y + altura_cartao], 10,
                                fill=CARTAO, outline=(38, 48, 59))
            cy = y + 8
            for linha in quebrar(d, e["nome"], fonte(14, True), largura_coluna - 70)[:2]:
                d.text((x + 16, cy), linha, font=fonte(14, True), fill=TEXTO)
                cy += 18
            d.ellipse([x + largura_coluna - 52, y + 8, x + largura_coluna - 16, y + 36],
                      fill=AMARELO)
            nota = str(e["nota"])
            d.text((x + largura_coluna - 34 - d.textlength(nota, font=fonte(14, True)) / 2, y + 13),
                   nota, font=fonte(14, True), fill=(17, 17, 17))
            local = ", ".join(p for p in [e["bairro"], e["cidade"], e["estado"]] if p)
            for texto, cor in ((e["telefone"] or "sem telefone", MUTED),
                               (local, MUTED),
                               ("avaliação " + str(e["avaliacao"]).replace(".", ",") +
                                " (" + str(e["qtd_avaliacoes"]) + " avaliações)", MUTED)):
                d.text((x + 16, cy), texto, font=fonte(12), fill=cor)
                cy += 16
            for linha in quebrar(d, e["motivos"] or "", fonte(12), largura_coluna - 32)[:3]:
                d.text((x + 16, cy), linha, font=fonte(12), fill=AMARELO)
                cy += 16
            if e["nao_abordar"]:
                d.rounded_rectangle([x + 16, y + altura_cartao - 26, x + 108, y + altura_cartao - 6],
                                    8, fill=VERMELHO)
                d.text((x + 24, y + altura_cartao - 23), "não abordar", font=fonte(11), fill=TEXTO)
            y += altura_cartao + 10

    destino = gleads.BASE / "prova.png"
    img.save(destino)
    print("Captura salva em", destino, img.size)


if __name__ == "__main__":
    main()
