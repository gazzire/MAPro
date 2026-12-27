#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Gera prova-mapa.png: desenho da tela visual a partir dos dados reais do banco.

Este ambiente nao tem navegador para capturar a tela nem o mapa do Google,
entao a imagem e desenhada com os mesmos dados que a tela local mostra
(conferidos por HTTP). O lado esquerdo e um desenho esquematico do mapa com
o contorno do bairro, nao e foto do Google Maps.
"""

from PIL import Image, ImageDraw, ImageFont

import gleads

LARGURA, ALTURA = 1680, 980
FUNDO = (16, 20, 24)
PAINEL = (23, 29, 36)
CARTAO = (13, 17, 22)
TEXTO = (232, 237, 242)
MUTED = (159, 176, 192)
AMARELO = (245, 197, 24)
VERDE = (126, 226, 160)
MAPA_FUNDO = (28, 38, 32)
MAPA_RUA = (70, 90, 78)


def fonte(tamanho, negrito=False):
    nome = "DejaVuSans-Bold.ttf" if negrito else "DejaVuSans.ttf"
    try:
        return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/" + nome, tamanho)
    except OSError:
        return ImageFont.load_default()


def quebrar(desenho, texto, fnt, largura_max):
    linhas, atual = [], ""
    for palavra in str(texto).split():
        teste = (atual + " " + palavra).strip()
        if desenho.textlength(teste, font=fnt) <= largura_max:
            atual = teste
        else:
            linhas.append(atual)
            atual = palavra
    if atual:
        linhas.append(atual)
    return linhas or [""]


def main():
    con = gleads.conectar()
    empresas = gleads.filtrar_funil(con, "MG", "Belo Horizonte", "Savassi")
    con.close()

    img = Image.new("RGB", (LARGURA, ALTURA), FUNDO)
    d = ImageDraw.Draw(img)
    d.text((30, 22), "MAPro, tela visual do garimpo", font=fonte(30, True), fill=TEXTO)
    d.text((30, 62), "Esquerda: mapa do bairro. Direita: empresas com a informação separada.",
           font=fonte(18), fill=MUTED)

    # Lado esquerdo: desenho esquematico do mapa com contorno do bairro
    mx0, my0, mx1, my1 = 30, 110, 820, 900
    d.rounded_rectangle([mx0, my0, mx1, my1], 14, fill=MAPA_FUNDO, outline=(38, 48, 59), width=2)
    for i in range(7):
        y = my0 + 90 + i * 105
        d.line([mx0 + 20, y, mx1 - 20, y - 40], fill=MAPA_RUA, width=10)
    for i in range(6):
        x = mx0 + 90 + i * 125
        d.line([x, my0 + 20, x - 50, my1 - 20], fill=MAPA_RUA, width=10)
    contorno = [(210, 250), (430, 190), (640, 260), (700, 470), (560, 690),
                (330, 730), (180, 540)]
    for a, b in zip(contorno, contorno[1:] + contorno[:1]):
        d.line([a, b], fill=AMARELO, width=6)
    d.text((360, 430), "Savassi", font=fonte(40, True), fill=TEXTO)
    d.text((300, 480), "Belo Horizonte, MG", font=fonte(22), fill=TEXTO)
    for x, y in ((300, 340), (560, 560)):
        d.ellipse([x - 13, y - 13, x + 13, y + 13], fill=(220, 60, 60), outline=TEXTO, width=3)
    d.text((mx0 + 18, my1 - 58),
           "Desenho esquemático a partir dos dados do banco.",
           font=fonte(16), fill=MUTED)
    d.text((mx0 + 18, my1 - 34),
           "Na tela real, o mapa do Google embutido busca o bairro e desenha o contorno.",
           font=fonte(16), fill=MUTED)

    # Lado direito: empresas do bairro, blocos separados
    x0 = 850
    d.text((x0, 110), "Empresas do bairro (Savassi): " + str(len(empresas)),
           font=fonte(22, True), fill=TEXTO)
    y = 150
    for e in empresas:
        empresa = dict(e)
        blocos = gleads.blocos_empresa(empresa)
        altura_cartao = 64 + len(blocos) * 30
        d.rounded_rectangle([x0, y, LARGURA - 30, y + altura_cartao], 12,
                            fill=PAINEL, outline=(38, 48, 59), width=2)
        d.text((x0 + 16, y + 12), e["nome"], font=fonte(20, True), fill=TEXTO)
        d.rounded_rectangle([LARGURA - 110, y + 10, LARGURA - 46, y + 42], 14, fill=AMARELO)
        d.text((LARGURA - 92, y + 15), str(e["nota"]), font=fonte(18, True), fill=(17, 17, 17))
        by = y + 52
        for rotulo, valor in blocos:
            d.text((x0 + 16, by), rotulo, font=fonte(15, True), fill=MUTED)
            cor = TEXTO
            if rotulo == "Site":
                cor = VERDE if gleads.situacao_site(empresa)[0] == "tem" else AMARELO
            linhas = quebrar(d, valor, fonte(15), 470)
            d.text((x0 + 240, by), linhas[0], font=fonte(15), fill=cor)
            by += 30
        y += altura_cartao + 18

    img.save(gleads.BASE / "prova-mapa.png")
    print("prova-mapa.png gerada com", len(empresas), "empresas da Savassi")


if __name__ == "__main__":
    main()
