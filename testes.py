#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Testes automatizados do MAPro. Rodar: python3 testes.py"""

import tempfile
from pathlib import Path

import gleads

passou = 0
falhou = 0


def conferir(nome, condicao, detalhe=""):
    global passou, falhou
    if condicao:
        passou += 1
        print("OK   " + nome)
    else:
        falhou += 1
        print("FALHOU " + nome + (" | " + str(detalhe) if detalhe else ""))


def main():
    banco = Path(tempfile.mkdtemp()) / "teste.db"
    con = gleads.conectar(banco)

    # Hierarquia estado, cidade, bairro na consulta do Maps
    consulta = gleads.montar_consulta("clínica odontológica", "MG", "Belo Horizonte", "Savassi")
    conferir("consulta com bairro: nicho, bairro, cidade, estado",
             consulta == "clínica odontológica Savassi Belo Horizonte MG", consulta)
    # Estado, cidade e bairro sao os tres obrigatorios
    for estado, cidade, bairro, nome in (
            ("", "Belo Horizonte", "Savassi", "sem estado o garimpo nao comeca"),
            ("MG", "", "Savassi", "sem cidade o garimpo nao comeca"),
            ("MG", "Belo Horizonte", "", "sem bairro o garimpo nao comeca"),
            ("MG", "Belo Horizonte", "   ", "bairro so com espaco nao comeca")):
        try:
            gleads.garimpar(con, estado, cidade, bairro, "dentista", "site",
                            coletor=lambda *a: [])
            conferir(nome, False, "nao levantou erro")
        except ValueError:
            conferir(nome, True)

    # Site de verdade ou so rede social
    conferir("Instagram nao conta como site",
             gleads.classificar_site("https://instagram.com/loja")[0] is False)
    conferir("Linktree nao conta como site",
             gleads.classificar_site("https://linktr.ee/loja")[0] is False)
    conferir("site proprio conta como site",
             gleads.classificar_site("https://minhaloja.com.br")[0] is True)
    conferir("Instagram achado no link do site",
             gleads.classificar_site("https://instagram.com/loja")[1] == "@loja")

    # Contatos achados no site da empresa
    email, instagram = gleads.extrair_contatos_do_site(
        "Fale conosco: contato@loja.com.br e instagram.com/lojaoficial")
    conferir("e-mail extraido do site", email == "contato@loja.com.br", email)
    conferir("Instagram extraido do site", instagram == "@lojaoficial", instagram)

    # Celular para WhatsApp
    conferir("celular reconhecido", gleads.parece_celular("(31) 98765-1001") is True)
    conferir("fixo nao e celular", gleads.parece_celular("(31) 3222-2002") is False)

    # Coleta de prova entra automatica no funil, com estado, cidade e bairro
    resumo = gleads.carregar_prova(con)
    total = con.execute("SELECT COUNT(*) c FROM empresas").fetchone()["c"]
    conferir("prova entrou automatica no funil", resumo["novas_no_funil"] == 6 and total == 6,
             (resumo, total))
    conferir("todas nasceram na etapa Novo",
             con.execute("SELECT COUNT(*) c FROM empresas WHERE etapa = 'Novo'").fetchone()["c"] == 6)
    conferir("estado, cidade e bairro registrados em cada empresa",
             con.execute("SELECT COUNT(*) c FROM empresas WHERE estado = 'MG' "
                         "AND cidade = 'Belo Horizonte' AND bairro != ''").fetchone()["c"] == 6)
    conferir("dados de prova marcados como prova",
             con.execute("SELECT COUNT(*) c FROM empresas WHERE prova = 1").fetchone()["c"] == 6)

    # Repetido nao duplica, nem pelo codigo do lugar nem pelo telefone
    resumo2 = gleads.carregar_prova(con)
    total2 = con.execute("SELECT COUNT(*) c FROM empresas").fetchone()["c"]
    conferir("segundo garimpo igual nao duplica",
             resumo2["novas_no_funil"] == 0 and resumo2["ja_existiam"] == 6 and total2 == 6,
             (resumo2, total2))
    mesmo_telefone = dict(gleads.PROVA[0])
    mesmo_telefone["codigo_lugar"] = "outro-codigo"
    _, criado = gleads.entrar_no_funil(con, mesmo_telefone, "MG", "Belo Horizonte",
                                       "Centro", "clínica odontológica", "site", prova=True)
    conferir("mesmo telefone com outro codigo nao duplica", criado is False)

    # Nota e motivo calculados
    pior = con.execute("SELECT * FROM empresas WHERE codigo_lugar = 'prova-003'").fetchone()
    conferir("sem site, avaliacao fraca, poucas avaliacoes, sem Instagram, celular: nota 100",
             pior["nota"] == 100, pior["nota"])
    conferir("motivos visiveis no cartao",
             "sem site" in pior["motivos"] and "avaliação fraca" in pior["motivos"],
             pior["motivos"])
    melhor = con.execute("SELECT * FROM empresas WHERE codigo_lugar = 'prova-002'").fetchone()
    conferir("presenca completa tem nota baixa", melhor["nota"] == 0, melhor["nota"])

    # Filtros por estado, cidade e bairro
    conferir("filtro por bairro Savassi acha 2",
             len(gleads.filtrar_funil(con, "MG", "Belo Horizonte", "Savassi")) == 2)
    conferir("filtro so por estado acha 6", len(gleads.filtrar_funil(con, "MG")) == 6)
    conferir("filtro por bairro inexistente acha 0",
             len(gleads.filtrar_funil(con, "MG", "Belo Horizonte", "Barreiro")) == 0)

    # Cartao muda de etapa e historico registra
    gleads.mudar_etapa(con, pior["id"], "Qualificado")
    gleads.mudar_etapa(con, pior["id"], "Abordado")
    etapa = con.execute("SELECT etapa FROM empresas WHERE id = ?", (pior["id"],)).fetchone()["etapa"]
    conferir("cartao muda de etapa", etapa == "Abordado", etapa)
    historico = [l["texto"] for l in con.execute(
        "SELECT texto FROM historico WHERE empresa_id = ? ORDER BY id", (pior["id"],))]
    conferir("historico registra entrada, repeticao e mudancas",
             any("Entrou automática" in t for t in historico)
             and any("Não duplicou" in t for t in historico)
             and any("para Abordado" in t for t in historico), historico)

    # Marcacao de nao abordar respeitada
    gleads.marcar_nao_abordar(con, melhor["id"], True)
    para_abordar = [l["id"] for l in gleads.lista_para_abordar(con)]
    conferir("quem esta marcado nao entra na lista de abordagem",
             melhor["id"] not in para_abordar, para_abordar)
    conferir("quem ja foi abordado tambem sai da lista",
             pior["id"] not in para_abordar, para_abordar)

    # Mensagem preparada, mas nunca disparada sozinha
    conferir("mensagem de abordagem preparada para revisao",
             bool(pior["mensagem"]) and "André" in pior["mensagem"], pior["mensagem"])

    # Coletor real sem Playwright: limite honesto, sem fingir, com instalacao
    importar_original = gleads.importar_playwright
    def sem_playwright():
        raise ImportError("sem playwright")
    gleads.importar_playwright = sem_playwright
    try:
        gleads.coletar_no_maps("dentista", "MG", "Belo Horizonte", "Savassi")
        conferir("coletor real declara limite sem navegador", False, "nao levantou erro")
    except gleads.ColetorIndisponivel as erro:
        conferir("coletor real declara limite e ensina instalar gratis",
                 "playwright install chromium" in str(erro) and "Savassi" in str(erro),
                 str(erro)[:160])
    finally:
        gleads.importar_playwright = importar_original

    # Garimpo completo com coletor de prova injetado
    def coletor_falso(nicho, estado, cidade, bairro):
        return [{"codigo_lugar": "prova-100", "nome": "Barbearia Teste (prova)",
                 "telefone": "(31) 98888-7777", "site": "", "endereco": "Rua A, 1, Barreiro",
                 "categoria": "Barbearia", "avaliacao": 4.0, "qtd_avaliacoes": 12}]

    resumo3 = gleads.garimpar(con, "MG", "Belo Horizonte", "Barreiro",
                              "barbearia", "site para barbearias", coletor=coletor_falso)
    nova = con.execute("SELECT * FROM empresas WHERE codigo_lugar = 'prova-100'").fetchone()
    conferir("garimpo joga direto no funil com bairro certo",
             resumo3["novas_no_funil"] == 1 and nova["bairro"] == "Barreiro"
             and nova["etapa"] == "Novo", resumo3)

    # Fila de bairros: varre um depois do outro, cada lote com seu bairro
    def coletor_por_bairro(nicho, estado, cidade, bairro):
        return [{"codigo_lugar": "prova-fila-" + bairro,
                 "nome": "Loja " + bairro + " (prova)",
                 "telefone": "(31) 97777-" + ("1111" if bairro == "Funcionários" else "2222"),
                 "site": "", "endereco": "Rua B, 2, " + bairro,
                 "categoria": "Loja", "avaliacao": 4.3, "qtd_avaliacoes": 20}]

    resumos = gleads.garimpar_bairros(con, "MG", "Belo Horizonte",
                                      "Funcionários, Sion", "loja", "site",
                                      coletor=coletor_por_bairro, prova=True)
    conferir("fila varre os dois bairros em ordem",
             [r["bairro"] for r in resumos] == ["Funcionários", "Sion"]
             and all(r["novas_no_funil"] == 1 for r in resumos), resumos)
    conferir("cada lote marcado com seu bairro",
             con.execute("SELECT COUNT(*) c FROM empresas WHERE bairro IN "
                         "('Funcionários', 'Sion')").fetchone()["c"] == 2)
    try:
        gleads.garimpar_bairros(con, "MG", "Belo Horizonte", "", "loja", "site",
                                coletor=coletor_por_bairro)
        conferir("fila vazia nao comeca", False, "nao levantou erro")
    except ValueError:
        conferir("fila vazia nao comeca", True)

    # Tela visual: mapa embutido buscando bairro, cidade e estado
    url_mapa = gleads.url_mapa_embutido("MG", "Belo Horizonte", "Savassi")
    conferir("mapa embutido busca bairro, cidade e estado sem chave",
             url_mapa == "https://www.google.com/maps?q=Savassi%2C+Belo+Horizonte%2C+MG&output=embed"
             and "key=" not in url_mapa, url_mapa)
    conferir("mapa da empresa aponta pelo endereco",
             "Pernambuco" in gleads.url_mapa_empresa(dict(pior)),
             gleads.url_mapa_empresa(dict(pior)))

    # Blocos separados no cartao, informacao rotulada
    blocos = dict(gleads.blocos_empresa(dict(pior)))
    conferir("blocos separados com todos os rotulos",
             list(blocos) == ["Site", "Telefone", "WhatsApp", "Mídia social", "E-mail",
                              "Avaliação", "Nota de oportunidade", "Etapa no funil",
                              "Não abordar"], list(blocos))
    conferir("bloco WhatsApp sim para celular com link manual",
             blocos["WhatsApp"].startswith("sim")
             and gleads.link_whatsapp(pior["telefone"]) == "https://wa.me/5531976543003",
             blocos["WhatsApp"])
    conferir("bloco WhatsApp nao para fixo",
             dict(gleads.blocos_empresa(dict(melhor)))["WhatsApp"].startswith("não")
             and gleads.link_whatsapp(melhor["telefone"]) is None)
    conferir("bloco midia social nao achado quando nao ha",
             blocos["Mídia social"] == "não achado", blocos["Mídia social"])
    conferir("bloco avaliacao com quantidade",
             blocos["Avaliação"] == "3,7 com 18 avaliações", blocos["Avaliação"])
    melhor_marcado = con.execute(
        "SELECT * FROM empresas WHERE codigo_lugar = 'prova-002'").fetchone()
    conferir("bloco nao abordar marcado",
             dict(gleads.blocos_empresa(dict(melhor_marcado)))["Não abordar"].startswith("sim"))

    # Selo de sem site contra so rede social
    so_rede = con.execute("SELECT * FROM empresas WHERE codigo_lugar = 'prova-001'").fetchone()
    conferir("so Instagram: selo so rede social, nao conta como site",
             gleads.situacao_site(dict(so_rede))[0] == "so_rede_social"
             and "não conta como site" in dict(gleads.blocos_empresa(dict(so_rede)))["Site"])
    conferir("sem link nenhum: selo nao tem site",
             gleads.situacao_site(dict(pior)) == ("nao_tem", "Não tem site"))
    conferir("site proprio: selo tem site",
             gleads.situacao_site(dict(melhor))[0] == "tem")
    conferir("midia social mostra Instagram achado",
             "Instagram @clinicasorrisovivo" in
             dict(gleads.blocos_empresa(dict(so_rede)))["Mídia social"])

    # Pagina com mapa a esquerda, empresas a direita e limite declarado
    html = gleads.pagina(con, "MG", "Belo Horizonte", "Savassi")
    conferir("pagina tem mapa embutido do bairro",
             'id="mapa"' in html and "Savassi%2C+Belo+Horizonte%2C+MG" in html)
    conferir("pagina declara limite do contorno sem chave",
             "contorno não é garantido" in html)
    conferir("pagina tem blocos rotulados das empresas do bairro",
             all(r in html for r in ("Site", "Telefone", "WhatsApp", "Mídia social",
                                     "E-mail", "Avaliação", "Nota de oportunidade"))
             and "Dentista Popular Savassi" in html and "OrthoKids" not in html.split("funil")[0])
    conferir("clique na empresa aponta o mapa",
             "apontarMapa" in html and "data-mapa=" in html)

    # ---- coletor real: desenho aprovado pelo Andre
    # Nicho tambem obrigatorio: os quatro juntos, nao pode separar
    try:
        gleads.garimpar(con, "MG", "Belo Horizonte", "Savassi", "", "site",
                        coletor=lambda *a: [])
        conferir("sem nicho o garimpo nao comeca", False, "nao levantou erro")
    except ValueError as erro:
        conferir("sem nicho o garimpo nao comeca, com aviso claro",
                 "nicho" in str(erro) and "quatro obrigatórios" in str(erro), str(erro))
    conferir("funil filtra tambem por nicho",
             len(gleads.filtrar_funil(con, nicho="clínica odontológica")) >= 6
             and len(gleads.filtrar_funil(con, nicho="barbearia")) == 1)
    conferir("nicho registrado em cada empresa",
             con.execute("SELECT COUNT(*) c FROM empresas WHERE nicho = ''").fetchone()["c"] == 0)

    # Limite por hora respeitado
    relogio_falso = [1000000.0]
    limite = gleads.LimiteHora(limite=2, relogio=lambda: relogio_falso[0])
    limite.registrar(); limite.registrar()
    conferir("limite por hora trava na terceira ficha", limite.pode_abrir() is False)
    relogio_falso[0] += 3601
    conferir("depois de uma hora libera de novo", limite.pode_abrir() is True)
    conferir("limite padrao baixo", gleads.LIMITE_POR_HORA_PADRAO <= 60)

    # Deslogado por construcao e navegador visivel por padrao
    import inspect
    fonte_abrir = inspect.getsource(gleads.abrir_navegador)
    conferir("navegador deslogado por construcao, sem sessao salva",
             "new_context" in fonte_abrir and "storage_state" not in fonte_abrir
             and "login" not in fonte_abrir.lower())
    conferir("navegador visivel por padrao", gleads.navegador_visivel() is True)

    # Leitura de ficha a partir de pagina de prova salva localmente
    from pathlib import Path as _P
    html_ficha = (_P(gleads.__file__).parent / "prova_ficha.html").read_text(encoding="utf-8")
    ficha = gleads.ler_ficha_html(html_ficha,
        "https://www.google.com/maps/place/Barbearia+Prova/data=!1s0xabc:0xdef")
    conferir("ficha de prova: nome, telefone, site, endereco, categoria",
             ficha["nome"] == "Barbearia Prova do Bairro"
             and "98888-1234" in ficha["telefone"]
             and ficha["site"] == "https://barbeariaprova.com.br"
             and "Savassi" in ficha["endereco"] and ficha["categoria"] == "Barbearia",
             ficha)
    conferir("ficha de prova: avaliacao, quantidade e codigo do lugar",
             ficha["avaliacao"] == 4.7 and ficha["qtd_avaliacoes"] == 132
             and ficha["codigo_lugar"] == "0xabc:0xdef", ficha)

    # Parada em CAPTCHA simulado, com o ja coletado guardado
    banco2 = Path(tempfile.mkdtemp()) / "captcha.db"
    con2 = gleads.conectar(banco2)
    links = ["https://www.google.com/maps/place/Loja+A/data=!1s0x1:0x1",
             "https://www.google.com/maps/place/Loja+B/data=!1s0x2:0x2",
             "https://www.google.com/maps/place/Loja+C/data=!1s0x3:0x3"]
    paginas = {links[0]: (html_ficha, links[0]),
               links[1]: ("<html>recaptcha nao sou um robo</html>", links[1]),
               links[2]: (html_ficha, links[2])}
    entradas = []
    def ao_coletar_teste(empresa):
        entradas.append(empresa["nome"])
        gleads.entrar_no_funil(con2, empresa, "MG", "Belo Horizonte", "Savassi",
                               "barbearia", "site")
    try:
        gleads.processar_links(links, lambda l: paginas[l], con=con2,
                               limite=gleads.LimiteHora(limite=60),
                               dormir=lambda s: None, pausa=lambda: 0,
                               ao_coletar=ao_coletar_teste)
        conferir("CAPTCHA para o lote na hora", False, "nao levantou erro")
    except gleads.BloqueioDetectado as erro:
        conferir("CAPTCHA para o lote na hora, sem contornar",
                 "parou na hora" in str(erro) and len(entradas) == 1, str(erro)[:120])
    conferir("o que entrou antes do CAPTCHA ficou guardado no funil",
             con2.execute("SELECT COUNT(*) c FROM empresas").fetchone()["c"] == 1)

    # Empresa repetida nao e rebuscada
    abertas = []
    def abrir_contando(link):
        abertas.append(link)
        return html_ficha, link
    empresas_rep, resumo_rep = gleads.processar_links(
        [links[0]], abrir_contando, con=con2, limite=gleads.LimiteHora(limite=60),
        dormir=lambda s: None, pausa=lambda: 0)
    conferir("empresa ja conhecida nao e rebuscada",
             abertas == [] and resumo_rep["puladas_ja_conhecidas"] == 1, resumo_rep)

    # Limite por hora para o lote com progresso guardado
    try:
        gleads.processar_links(links[1:], abrir_contando, con=con2,
                               limite=gleads.LimiteHora(limite=1, relogio=lambda: 2000000.0),
                               dormir=lambda s: None, pausa=lambda: 0)
        conferir("limite por hora para o lote", False, "nao levantou erro")
    except gleads.BloqueioDetectado as erro:
        conferir("limite por hora para o lote e explica retomada",
                 "Limite de 1 fichas por hora" in str(erro), str(erro)[:120])

    # E-mail e redes do site da empresa
    enriquecida = gleads.enriquecer_do_site(
        {"nome": "Loja", "site": "https://loja.com.br"},
        baixar=lambda url: "contato@loja.com.br instagram.com/lojaoficial facebook.com/lojaoficial")
    conferir("e-mail, Instagram e Facebook achados no site",
             enriquecida["email"] == "contato@loja.com.br"
             and enriquecida["instagram"] == "@lojaoficial"
             and enriquecida["facebook"] == "facebook.com/lojaoficial", enriquecida)

    # Progresso guardado e retomada: lote registrado, rodar de novo nao duplica
    lotes = gleads.ultimos_lotes(con)
    conferir("progresso dos lotes guardado",
             len(lotes) >= 1 and all(l["status"] in ("pronto", "parado", "rodando")
                                     for l in lotes),
             [(l["bairro"], l["status"]) for l in lotes])

    # Planilha so como escolha da pessoa: botao discreto e conteudo certo
    html_pagina = gleads.pagina(con, "MG", "Belo Horizonte", "Savassi")
    conferir("botao discreto Baixar planilha no canto, com filtro atual",
             "Baixar planilha" in html_pagina and "/planilha.csv?" in html_pagina
             and "bairro=Savassi" in html_pagina)
    conferir("tela pede os quatro obrigatorios e filtra por nicho",
             "4. Nicho" in html_pagina and "Filtrar nicho" in html_pagina
             and "quatro obrigatórios juntos" in html_pagina)
    planilha = gleads.gerar_planilha_csv(
        gleads.filtrar_funil(con, "MG", "Belo Horizonte", "Savassi"))
    linhas_planilha = planilha.strip().splitlines()
    conferir("planilha abre no Excel: cabecalho separado por ponto e virgula",
             linhas_planilha[0].startswith("\ufeffNome;Telefone;WhatsApp;Site;Tem site")
             and "Etapa no funil" in linhas_planilha[0]
             and "Data da coleta" in linhas_planilha[0], linhas_planilha[0])
    conferir("planilha traz so o filtro atual, com campos separados",
             len(linhas_planilha) == 3
             and "Dentista Popular Savassi" in planilha
             and "OrthoKids" not in planilha
             and "Não tem site" in planilha, planilha[:300])

    con.close()

    print()
    print("Resultado: " + str(passou) + " passaram, " + str(falhou) + " falharam.")
    return 1 if falhou else 0


if __name__ == "__main__":
    raise SystemExit(main())
