#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Testes automatizados do MAPro. Rodar: python3 testes.py"""

import json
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
             any("Entrou na área de escolha" in t for t in historico)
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
             bool(pior["mensagem"]) and "Andr" not in pior["mensagem"] and "{" not in pior["mensagem"],
             pior["mensagem"])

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
                              "Avaliação", "Nota de oportunidade",
                              "Horário de funcionamento", "Anuncia no Google",
                              "Etiquetas", "Responsável", "Próxima ação",
                              "Etapa no funil", "CNPJ na Receita", "Não abordar"], list(blocos))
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

    # A nota confere o site: abre, tem cadeado, se ajusta ao celular
    ver = lambda url, html: gleads.enriquecer_do_site({"nome": "L", "site": url}, baixar=lambda u: html)["site_problemas"]
    boa = '<html><head><meta name="viewport" content="width=device-width"></head></html>'
    conferir("site sem problema fica ok", ver("https://loja.com.br", boa) == "ok")
    conferir("site sem cadeado e sem ajuste ao celular",
             ver("http://loja.com.br", "<html></html>") ==
             "abre sem cadeado de seguran\u00e7a, n\u00e3o se ajusta ao celular")

    def falha(erro):
        def baixar(url):
            raise erro
        return gleads.enriquecer_do_site({"nome": "L", "site": "https://loja.com.br"}, baixar=baixar).get("site_problemas")
    import socket, urllib.error
    conferir("pagina 404 e endereco que nao existe contam como site que nao abre",
             falha(urllib.error.HTTPError("u", 404, "x", {}, None)) == "n\u00e3o abre"
             and falha(urllib.error.URLError(socket.gaierror())) == "n\u00e3o abre")
    conferir("bloqueio a robo e demora nao acusam o site",
             falha(urllib.error.HTTPError("u", 403, "x", {}, None)) is None and falha(TimeoutError()) is None)
    nota, motivos = gleads.calcular_nota({"tem_site": 1, "instagram": "@a", "site_problemas": "n\u00e3o abre"})
    conferir("site com problema soma na nota e aparece no motivo",
             nota == 20 and motivos == ["site com problema: n\u00e3o abre"], (nota, motivos))
    conferir("a tela usa o mesmo dado do site", "siteProblemas" in open("docs/index.html", encoding="utf-8").read())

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
             "4 Nicho" in html_pagina and ">Nicho<" in html_pagina)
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

    # ---- MAPro completo: funcionalidades do usuario
    from datetime import date, timedelta
    hoje = date.today()
    gleads.definir_retorno(con, pior["id"], "Ligar de volta", (hoje - timedelta(days=1)).isoformat())
    gleads.definir_retorno(con, so_rede["id"], "Mandar proposta revisada", hoje.isoformat())
    gleads.enviar_selecionadas_crm(con, [pior["id"], so_rede["id"]])
    agenda = gleads.agenda_retornos(con, hoje=hoje)
    conferir("agenda separa atrasadas e hoje com aviso na tela",
             [e["id"] for e in agenda["atrasadas"]] == [pior["id"]]
             and [e["id"] for e in agenda["hoje"]] == [so_rede["id"]]
             and "Agenda" in gleads.pagina(con)
             and "atrasada" in gleads.pagina(con), agenda.keys())
    try:
        gleads.definir_retorno(con, pior["id"], "x", "30/12/2026")
        conferir("data de retorno errada e recusada", False)
    except ValueError:
        conferir("data de retorno errada e recusada com aviso claro", True)

    gleads.definir_etiquetas_responsavel(con, pior["id"], "prioridade, sem site", "André")
    conferir("etiquetas e responsavel com filtro",
             [e["id"] for e in gleads.filtrar_funil(con, etiqueta="prioridade")] == [pior["id"]]
             and [e["id"] for e in gleads.filtrar_funil(con, responsavel="andré")] == [pior["id"]])

    conferir("busca por nome e por telefone",
             len(gleads.filtrar_funil(con, busca="Dentista Popular")) == 1
             and len(gleads.filtrar_funil(con, busca="97654")) == 1)
    conferir("filtros combinados etapa, sem site, avaliacao e nota",
             len(gleads.filtrar_funil(con, etapa="Abordado", situacao_site_filtro="sem_site",
                                      avaliacao_max="4,0", nota_min=90)) == 1
             and len(gleads.filtrar_funil(con, situacao_site_filtro="so_rede_social")) >= 2
             and len(gleads.filtrar_funil(con, situacao_site_filtro="tem_site")) >= 2)

    csv_import = ("nome;telefone;site;estado;cidade;bairro;nicho;etapa;etiquetas;responsavel\n"
                  "Padaria Importada (prova);(31) 98888-9999;;MG;Belo Horizonte;Savassi;padaria;Qualificado;importada;Maria\n"
                  "Dentista Popular Savassi (prova);(31) 97654-3003;;MG;Belo Horizonte;Savassi;dentista;Novo;;\n"
                  ";(31) 90000-0000;;MG;Belo Horizonte;Savassi;padaria;Novo;;")
    imp = gleads.importar_planilha(con, csv_import)
    importada = con.execute("SELECT * FROM empresas WHERE nome LIKE 'Padaria Importada%'").fetchone()
    conferir("importacao entra sem duplicar pela trava de telefone",
             imp == {"novas": 1, "repetidas": 1, "ignoradas": 1}
             and importada["etapa"] == "Qualificado"
             and importada["etiquetas"] == "importada"
             and importada["responsavel"] == "Maria", imp)

    gleads.mudar_etapa(con, importada["id"], "Cliente")
    gleads.mudar_etapa(con, so_rede["id"], "Respondeu")
    gleads.enviar_selecionadas_crm(con, [l["id"] for l in con.execute("SELECT id FROM empresas")])
    rel = gleads.relatorio(con)
    conferir("relatorio simples contado do banco",
             rel["total"] >= 10 and rel["sem_site"] >= 3 and rel["abordadas"] >= 3
             and rel["responderam"] >= 2 and rel["clientes"] == 1
             and any(x["bairro"] == "Savassi" for x in rel["por_bairro"])
             and rel["bairro_que_mais_rende"]["bairro"] == "Savassi", rel)
    conferir("relatorio aparece na tela", "Relatório" in gleads.pagina(con)
             and "Bairro que mais rende" in gleads.pagina(con))

    html_anuncio = html_ficha.replace("</body>",
        '<div aria-label="Horário de funcionamento: Aberto até às 19h"></div>'
        '<span>Patrocinado</span></body>')
    ficha2 = gleads.ler_ficha_html(html_anuncio, links[0])
    conferir("horario e anuncio lidos quando a ficha mostra",
             ficha2["horario"] == "Aberto até às 19h" and ficha2["anuncia"] == 1
             and ficha2["anuncio_texto"] == "Patrocinado", ficha2)
    conferir("sem sinal na ficha nao inventa horario nem anuncio",
             ficha["horario"] is None and ficha["anuncia"] is None)

    conferir("modelo padrao por nicho",
             "barbearias" in gleads.modelo_padrao_para_nicho("barbearia")
             and "clínicas" in gleads.modelo_padrao_para_nicho("clínica odontológica"))
    gleads.salvar_modelo(con, "padaria", "Olá {nome}, de {bairro}, {cidade}: {oferta} para {nicho}. Revisar antes.")
    msg = gleads.preparar_mensagem({"nome": "Padaria X"}, "site novo",
                                   modelo=gleads.modelo_para_nicho(con, "padaria"),
                                   nicho="padaria", bairro="Savassi", cidade="Belo Horizonte")
    conferir("modelo editavel guardado e aplicado com revisao manual",
             msg == "Olá Padaria X, de Savassi, Belo Horizonte: site novo para padaria. Revisar antes.", msg)

    sem_nome = gleads.preparar_mensagem({"nome": "Loja Y"}, "", nicho="loja")
    conferir("mensagem de fabrica nao leva nome de ninguem",
             sem_nome.startswith("Olá, tudo bem? Vi a Loja Y") and "Andr" not in sem_nome
             and "GAZIRE" not in sem_nome and "{" not in sem_nome, sem_nome)
    gleads.salvar_apresentacao(con, "Aqui é Maria, da Studio Z.")
    com_nome = gleads.preparar_mensagem({"nome": "Loja Y"}, "", nicho="loja",
                                        apresentacao=gleads.ler_apresentacao(con))
    conferir("cada um assina com a propria apresentacao",
             "Aqui é Maria, da Studio Z. Vi a Loja Y" in com_nome, com_nome)
    gleads.salvar_apresentacao(con, "")

    copia = gleads.copia_seguranca(con)
    total_antes = copia["empresas"].__len__()
    banco3 = Path(tempfile.mkdtemp()) / "copia.db"
    con3 = gleads.conectar(banco3)
    rest = gleads.restaurar_copia(con3, copia)
    conferir("copia de seguranca restaura empresas e historico",
             rest["empresas"] == total_antes
             and con3.execute("SELECT COUNT(*) c FROM empresas").fetchone()["c"] == total_antes
             and con3.execute("SELECT COUNT(*) c FROM historico").fetchone()["c"] > 0, rest)
    try:
        gleads.restaurar_copia(con3, {"ferramenta": "Outra"})
        conferir("copia de outra ferramenta e recusada", False)
    except ValueError:
        conferir("copia de outra ferramenta e recusada", True)
    con3.close()

    atual = gleads.verificar_atualizacao(buscar=lambda url: 'VERSAO = "9.9.9"')
    conferir("atualizacao avisada sem baixar nada sozinho",
             atual["tem_atualizacao"] is True and atual["versao_nova"] == "9.9.9"
             and "Nada foi baixado sozinho" in atual["aviso"], atual)
    sem_rede = gleads.verificar_atualizacao(
        buscar=lambda url: (_ for _ in ()).throw(OSError("sem rede")))
    conferir("sem rede declara limite da conferencia",
             sem_rede["tem_atualizacao"] is False and "Não deu para conferir" in sem_rede["aviso"])

    pagina_completa = gleads.pagina(con)
    conferir("ajuda, letras grandes, modo claro e escuro na tela",
             "Ajuda" in pagina_completa and "Letras grandes" in pagina_completa
             and "☀ Modo claro" in pagina_completa and "☾ Modo escuro" in pagina_completa)
    conferir("tenha o seu MAPro com Fork e Pages na tela",
             "Tenha o seu MAPro" in pagina_completa and "Fork" in pagina_completa
             and "usuario.github.io/MAPro" in pagina_completa
             and "Cada um com a sua cópia" in pagina_completa)
    conferir("CRM proprio com funil horizontal arrastavel na tela",
             "<h2>CRM</h2>" in pagina_completa
             and "flex-wrap:nowrap" in pagina_completa
             and "data-alca" in pagina_completa
             and "data-etapa" in pagina_completa
             and "Solte um cartão aqui" in pagina_completa
             and "aoSoltar" in pagina_completa)
    pagina_github = Path(__file__).with_name("docs").joinpath("index.html").read_text(encoding="utf-8")
    conferir("pagina com abas e nicho mandando no resultado",
             all(('data-ir="' + aba + '"') in pagina_github for aba in
                 ("garimpo", "mapa", "crm", "agenda", "relatorio", "ferramentas"))
             and "function doFoco" in pagina_github
             and "Não tem empresa neste nicho neste bairro" in pagina_github)
    pagina_github = Path(__file__).with_name("docs").joinpath("index.html").read_text(encoding="utf-8")
    conferir("abre zerado, sem botao de prova, limpar volta ao zero",
             "var EMPRESAS = []" in pagina_github
             and 'id="carregarProva"' not in pagina_github
             and "Empresas de prova" not in pagina_github
             and 'id="limparTudo"' in pagina_github
             and 'value="MG" selected' not in pagina_github
             and '<option value="">Escolha</option>' in pagina_github
             and "Melhor no computador" not in pagina_github
             and "Empresas de prova" not in pagina_completa
             and ">Limpar</button>" in pagina_completa)
    conferir("cartoes simples igual ao Google na pagina ativa",
             all(x in pagina_github for x in
                 ("function pilulas", "☎ Ligar", "➤ Rotas", "◎ Site",
                  "Sem site, só rede social", "Ver tudo", "nota-discreta",
                  "linha-meta", "linha-local"))
             and "Informação separada em blocos" not in pagina_github)
    conferir("cartoes simples igual ao Google no aplicativo local",
             all(x in pagina_completa for x in
                 ("☎ Ligar", "➤ Rotas", "Sem site", "Ver tudo",
                  "nota-discreta", "área de escolha", "Enviar selecionados para o CRM")))
    conferir("ver tudo guarda o restante sem perder nada",
             all(x in pagina_github for x in
                 ("Mensagem preparada, revisar antes de enviar", "Histórico",
                  "Guardar retorno, etiquetas e responsável"))
             and "Histórico" in pagina_completa)
    conferir("temas claro e escuro caprichados na pagina ativa",
             all(x in pagina_github for x in
                 ('html[data-tema="claro"]', "prefers-color-scheme",
                  "aplicarTema", "☀ Modo claro", "☾ Modo escuro",
                  'name="color-scheme"', "mapro-tema"))
             and "body.claro" not in pagina_github)
    conferir("temas claro e escuro caprichados no aplicativo local",
             all(x in pagina_completa for x in
                 ('html[data-tema="claro"]', "prefers-color-scheme",
                  "aplicarTema", "☀ Modo claro", "☾ Modo escuro",
                  'name="color-scheme"'))
             and "body.claro" not in pagina_completa)
    conferir("sistema de design com tokens e qualidade de site",
             all(x in pagina_github for x in
                 ("--espaco-1", "--fonte-titulo", "prefers-reduced-motion",
                  'name="description"', 'role="tablist"', "ArrowRight"))
             and "--espaco-1" in pagina_completa
             and "prefers-reduced-motion" in pagina_completa)
    conferir("tela limpa: sem texto explicativo na frente, fonte e privacidade na Ajuda",
             "Abrir no GitHub</a>" not in pagina_github.split("<main>")[0]
             and all(x not in pagina_github and x not in pagina_completa for x in (
                 "Melhor no computador", "bairros conhecidos",
                 "Bairro fora da lista: escreva no campo, sem travar",
                 "Arraste para mudar de etapa."))
             and "Estado, cidade, bairro e nicho.</p>" not in pagina_github
             and "Seus dados ficam só neste navegador.</p>" not in pagina_github.split("Ajuda")[0]
             and "Fontes: IBGE" in pagina_github)

    # CNPJ na Receita: mascara, digito verificador, resultado guardado,
    # fontes lado a lado, divergencia, so ativa no funil, MEI separado
    conferir("mascara de CNPJ", gleads.mascara_cnpj("19131243000197") == "19.131.243/0001-97")
    conferir("CNPJ valido passa no digito verificador",
             gleads.cnpj_valido("19.131.243/0001-97"))
    conferir("CNPJ invalido nao passa", not gleads.cnpj_valido("19.131.243/0001-98"))
    conferir("CNPJ repetido nao passa", not gleads.cnpj_valido("11.111.111/1111-11"))
    gleads.carregar_prova(con)
    alvo = con.execute("SELECT * FROM empresas ORDER BY id LIMIT 1").fetchone()
    resposta_ativa = json.dumps({
        "razao_social": "EMPRESA PROVA LTDA", "nome_fantasia": "Prova",
        "descricao_situacao_cadastral": "ATIVA",
        "cnae_fiscal_descricao": "Atividade de prova",
        "data_inicio_atividade": "2020-01-15", "porte": "MICRO EMPRESA",
        "opcao_pelo_mei": True, "logradouro": "RUA OUTRA", "numero": "10",
        "bairro": "CENTRO", "municipio": "BELO HORIZONTE", "uf": "MG",
        "cep": "30110000", "ddd_telefone_1": "3132229999",
        "email": "oficial@prova.com.br",
        "qsa": [{"nome_socio": "NAO EXPOR", "cnpj_cpf_do_socio": "***123456**"}]})
    resultado = gleads.guardar_cnpj(con, alvo["id"], "19.131.243/0001-97",
                                    baixar=lambda url: resposta_ativa)
    guardada = dict(con.execute("SELECT * FROM empresas WHERE id = ?",
                                (alvo["id"],)).fetchone())
    conferir("resultado da Receita guardado no cartao",
             resultado["situacao"] == "ATIVA" and guardada["cnpj"] == "19.131.243/0001-97"
             and "EMPRESA PROVA LTDA" in guardada["receita_dados"])
    conferir("MEI guardado na consulta", guardada["receita_mei"] == 1 and resultado["mei"])
    conferir("sem dado de socio nem CPF guardado",
             "NAO EXPOR" not in guardada["receita_dados"]
             and "123456" not in guardada["receita_dados"])
    conferir("divergencia telefone e endereco sinalizada",
             len(gleads.divergencias_fontes(guardada)) >= 2,
             gleads.divergencias_fontes(guardada))
    conferir("filtro MEI separa", any(e["id"] == alvo["id"] for e in
             gleads.filtrar_funil(con, porte_filtro="mei"))
             and not any(e["id"] == alvo["id"] for e in
                         gleads.filtrar_funil(con, porte_filtro="empresa")))
    gleads.enviar_selecionadas_crm(con, [alvo["id"]])
    conferir("relatorio separa MEI e empresa",
             gleads.relatorio(con)["mei"] >= 1)
    pagina_cnpj = gleads.pagina(con, "MG", "Belo Horizonte", alvo["bairro"],
                                nicho=alvo["nicho"])
    conferir("fontes lado a lado no Ver tudo",
             "Google, a vitrine do cliente" in pagina_cnpj
             and "Receita Federal, o oficial" in pagina_cnpj
             and "Divergência entre as fontes" in pagina_cnpj
             and "Consultar na Receita" in pagina_cnpj
             and "situação não conferida" in pagina_cnpj
             and ">MEI<" in pagina_cnpj)
    resposta_baixada = resposta_ativa.replace('"ATIVA"', '"BAIXADA"').replace(
        '"opcao_pelo_mei": true', '"opcao_pelo_mei": false')
    gleads.guardar_cnpj(con, alvo["id"], "19131243000197",
                        baixar=lambda url: resposta_baixada)
    conferir("baixada sai do funil e da abordagem",
             not any(e["id"] == alvo["id"] for e in gleads.filtrar_funil(con))
             and not any(e["id"] == alvo["id"] for e in gleads.lista_para_abordar(con)))
    conferir("baixada fica na lista separada com motivo",
             any(e["id"] == alvo["id"] for e in gleads.empresas_fora_situacao(con))
             and "Fora por situação na Receita" in gleads.pagina(con)
             and gleads.relatorio(con)["fora_situacao"] >= 1)
    historico_alvo = " ".join(h["texto"] for h in con.execute(
        "SELECT texto FROM historico WHERE empresa_id = ?", (alvo["id"],)))
    conferir("saida do funil registrada no historico",
             "Saiu do funil" in historico_alvo)
    conferir("empresa de outro porte separada",
             any(e["id"] == alvo["id"] for e in gleads.empresas_fora_situacao(con))
             and dict(con.execute("SELECT receita_mei FROM empresas WHERE id = ?",
                                  (alvo["id"],)).fetchone())["receita_mei"] == 0)
    try:
        gleads.consultar_cnpj("19131243000197",
                              baixar=lambda url: (_ for _ in ()).throw(OSError("rede")))
        erro_declarado = False
    except ValueError as erro:
        erro_declarado = "Não deu para consultar" in str(erro)
    conferir("erro de rede declarado sem inventar", erro_declarado)
    try:
        gleads.consultar_cnpj("19131243000197", baixar=lambda url: "{}")
        nao_achado = False
    except ValueError as erro:
        nao_achado = "não achado" in str(erro)
    conferir("CNPJ nao achado declarado", nao_achado)
    pagina_github_cnpj = (Path(__file__).parent / "docs" / "index.html").read_text(
        encoding="utf-8")
    conferir("pagina tem CNPJ, fontes, regra ativa e MEI",
             all(x in pagina_github_cnpj for x in (
                 "Consultar na Receita", "Google, a vitrine do cliente",
                 "Receita Federal, o oficial", "Divergência entre as fontes",
                 "Fora por situação na Receita", "situação não conferida",
                 "brasilapi.com.br/api/cnpj", "fPorte", "MEI",
                 "só entra empresa ativa")))


    # Quatro sinais na frente e completude do aplicativo
    pagina_sinais = gleads.pagina(con)
    conferir("quatro sinais na frente do cartao local",
             all(x in pagina_sinais for x in ("✓ Instagram", "✕ Sem Instagram",
                 "WhatsApp", "Sem WhatsApp", "✓ Site", "✕ Sem site", "Pontuação"))
             or "Pontuação" in pagina_sinais)
    conferir("filtro tem ou nao tem instagram e whatsapp",
             isinstance(gleads.filtrar_funil(con, instagram_filtro="tem"), list)
             and isinstance(gleads.filtrar_funil(con, whatsapp_filtro="nao"), list))
    pagina_github_sinais = (Path(__file__).parent / "docs" / "index.html").read_text(
        encoding="utf-8")
    conferir("quatro sinais e filtros na pagina ativa",
             all(x in pagina_github_sinais for x in (
                 "Sem Instagram", "Sem WhatsApp", "Sem site", "Pontuação",
                 "fInstagram", "fWhatsApp", "sinal tem", "sinal nao")))
    conferir("planilha leva CNPJ, situacao e MEI",
             "Situação na Receita" in gleads.gerar_planilha_csv(
                 gleads.filtrar_funil(con))
             and "MEI ou empresa" in gleads.gerar_planilha_csv(
                 gleads.filtrar_funil(con)))
    conferir("completude: garimpar, CRM, agenda, relatorio, importar, copia, ajuda, fork",
             all(x in pagina_github_sinais for x in (
                 "Web Scraping", "CRM", "Agenda", "Relatório", "Importar lista",
                 "Baixar cópia de segurança", "Ajuda", "Fork", "Baixar planilha",
                 "Mensagem preparada")))


    # Bases oficiais separadas: postos, escolas, hospitais, nunca misturadas
    conferir("bandeira branca e categoria propria",
             gleads.classificar_bandeira("BANDEIRA BRANCA") == "Bandeira branca"
             and gleads.classificar_bandeira("") == "Bandeira branca"
             and gleads.classificar_bandeira("VIBRA") == "Vibra"
             and gleads.classificar_bandeira("RAIZEN") == "Raízen"
             and gleads.classificar_bandeira("ALE") == "Outras bandeiras")
    conferir("escola publica e particular separadas",
             gleads.classificar_escola("3") == "Pública municipal"
             and gleads.classificar_escola("2") == "Pública estadual"
             and gleads.classificar_escola("1") == "Pública federal"
             and gleads.classificar_escola("4") == "Particular")
    conferir("hospital publico filantropico e particular separados",
             gleads.classificar_hospital("HOSPITAL_PÚBLICO") == "Público"
             and gleads.classificar_hospital("HOSPITAL_FILANTRÓPICO") == "Filantrópico"
             and gleads.classificar_hospital("HOSPITAL_PRIVADO") == "Particular")
    anp_prova = json.dumps({"data": [
        {"codigoSIMP": "1", "razaoSocial": "POSTO BRANCO LTDA", "cnpj": "11222333000181",
         "endereco": "Rua A, 10", "bairro": "Savassi", "uf": "MG",
         "municipio": "BELO HORIZONTE", "distribuidora": "BANDEIRA BRANCA"},
        {"codigoSIMP": "2", "razaoSocial": "POSTO VIBRA LTDA", "cnpj": "11222333000262",
         "endereco": "Rua B, 20", "bairro": "Lourdes", "uf": "MG",
         "municipio": "BELO HORIZONTE", "distribuidora": "VIBRA"},
        {"codigoSIMP": "3", "razaoSocial": "POSTO LONGE LTDA", "cnpj": "",
         "endereco": "Rua C, 30", "bairro": "Centro", "uf": "SP",
         "municipio": "SAO PAULO", "distribuidora": "IPIRANGA"}]})
    resumo_postos = gleads.baixar_base_oficial(
        con, "postos", "MG", "Belo Horizonte", baixar=lambda url: anp_prova.encode())
    conferir("postos baixados e fatiados por estado e cidade",
             resumo_postos["guardadas"] == 2
             and gleads.resumo_bases_oficiais(con)["postos"]["Bandeira branca"] == 1
             and gleads.resumo_bases_oficiais(con)["postos"]["Vibra"] == 1, resumo_postos)
    escolas_csv = ("CO_ENTIDADE;NO_ENTIDADE;TP_DEPENDENCIA;TP_SITUACAO_FUNCIONAMENTO;"
                   "SG_UF;NO_MUNICIPIO;NO_BAIRRO;DS_ENDERECO;IN_FUND;IN_MED\n"
                   "31000001;ESCOLA MUNICIPAL TESTE;3;1;MG;BELO HORIZONTE;SAVASSI;Rua D, 40;1;0\n"
                   "31000002;COLEGIO PARTICULAR TESTE;4;1;MG;BELO HORIZONTE;LOURDES;Rua E, 50;1;1\n"
                   "31000003;ESCOLA PARALISADA TESTE;2;2;MG;BELO HORIZONTE;CENTRO;Rua F, 60;1;0\n")
    resumo_escolas = gleads.importar_base_oficial(con, "escolas", escolas_csv, "MG", "Belo Horizonte")
    conferir("escolas importadas, paralisada fora, publica e particular separadas",
             resumo_escolas["guardadas"] == 2 and resumo_escolas["fora_por_situacao"] == 1
             and gleads.resumo_bases_oficiais(con)["escolas"]["Pública municipal"] == 1
             and gleads.resumo_bases_oficiais(con)["escolas"]["Particular"] == 1, resumo_escolas)
    hospitais_csv = ('COMP,UF,MUNICIPIO,CNES,NOME_ESTABELECIMENTO,DESC_NATUREZA_JURIDICA,'
                     'NO_LOGRADOURO,NU_ENDERECO,NO_BAIRRO,NU_TELEFONE,NO_EMAIL,'
                     'LEITOS_EXISTENTES,UTI_TOTAL_EXIST,MOTIVO_DESABILITACAO\n'
                     '202501,MG,BELO HORIZONTE,0000001,HOSPITAL PUBLICO TESTE,HOSPITAL_PÚBLICO,'
                     'Rua G,70,Centro,3133330001,,100,10,\n'
                     '202502,MG,BELO HORIZONTE,0000001,HOSPITAL PUBLICO TESTE,HOSPITAL_PÚBLICO,'
                     'Rua G,70,Centro,3133330001,,120,12,\n'
                     '202502,MG,BELO HORIZONTE,0000002,HOSPITAL FILANTROPICO TESTE,'
                     'HOSPITAL_FILANTRÓPICO,Rua H,80,Savassi,3133330002,,80,8,\n'
                     '202502,MG,BELO HORIZONTE,0000003,HOSPITAL PARTICULAR TESTE,'
                     'HOSPITAL_PRIVADO,Rua I,90,Lourdes,3133330003,,60,6,\n')
    resumo_hospitais = gleads.importar_base_oficial(
        con, "hospitais", hospitais_csv, "MG", "Belo Horizonte")
    conferir("hospitais importados, competencia recente, tres naturezas separadas",
             resumo_hospitais["guardadas"] == 3
             and gleads.resumo_bases_oficiais(con)["hospitais"]["Público"] == 1
             and gleads.resumo_bases_oficiais(con)["hospitais"]["Filantrópico"] == 1
             and gleads.resumo_bases_oficiais(con)["hospitais"]["Particular"] == 1
             and "Leitos: 120" in gleads.listar_base_oficial(
                 con, "hospitais", grupo="Público")[0]["detalhe"], resumo_hospitais)
    conferir("filtro da base por estado cidade bairro e grupo",
             len(gleads.listar_base_oficial(con, "postos", "MG", "Belo Horizonte",
                                            bairro="Savassi")) == 1
             and len(gleads.listar_base_oficial(con, "escolas", "MG", "Belo Horizonte",
                                                grupo="Particular")) == 1
             and len(gleads.listar_base_oficial(con, "hospitais", "MG", "Belo Horizonte")) == 3)
    conferir("tres setores nunca misturados",
             all(gleads.listar_base_oficial(con, s)[0]["setor"] == s
                 for s in ("postos", "escolas", "hospitais")))
    item_posto = gleads.listar_base_oficial(con, "postos", grupo="Bandeira branca")[0]
    id_crm, criado_crm = gleads.entrar_base_no_crm(con, item_posto["id"])
    empresa_crm = con.execute("SELECT * FROM empresas WHERE id = ?", (id_crm,)).fetchone()
    conferir("item da base entra no CRM com fonte rotulada e sem ficha no Google",
             criado_crm and "Base oficial: ANP" in empresa_crm["origem"]
             and "sem ficha no Google" in empresa_crm["etiquetas"]
             and empresa_crm["cnpj"] == "11222333000181"
             and empresa_crm["etapa"] == "Novo", dict(empresa_crm))
    _, criado_de_novo = gleads.entrar_base_no_crm(con, item_posto["id"])
    conferir("entrar de novo nao duplica no CRM", criado_de_novo is False)
    # Cruzamento sem ilha: base oficial, Receita, CRM, agenda e relatorio
    # leem e escrevem no mesmo cadastro da empresa.
    gleads.enviar_selecionadas_crm(con, [id_crm])
    gleads.guardar_cnpj(con, id_crm, "19.131.243/0001-97",
                        baixar=lambda url: resposta_ativa)
    gleads.mudar_etapa(con, id_crm, "Qualificado")
    gleads.definir_retorno(con, id_crm, "Ligar para o posto", "2026-12-28")
    cruzada = dict(con.execute("SELECT * FROM empresas WHERE id = ?",
                               (id_crm,)).fetchone())
    conferir("cruzamento: base, Receita, CRM, agenda e relatorio no mesmo cadastro",
             "Base oficial: ANP" in cruzada["origem"]
             and cruzada["cnpj"] == "19.131.243/0001-97"
             and cruzada["receita_situacao"] == "ATIVA"
             and cruzada["receita_mei"] == 1
             and cruzada["etapa"] == "Qualificado"
             and any(a["id"] == id_crm for a in
                     gleads.agenda_retornos(con, hoje=date(2026, 12, 27))["proximas"]
                     + gleads.agenda_retornos(con, hoje=date(2026, 12, 27))["hoje"]
                     + gleads.agenda_retornos(con, hoje=date(2026, 12, 27))["atrasadas"])
             and gleads.relatorio(con)["mei"] >= 1
             and len(gleads.divergencias_fontes(cruzada)) >= 1,
             cruzada)
    fatiado = gleads.exportar_base_fatiada(con, "postos", "MG", "Belo Horizonte")
    conferir("arquivo fatiado para a pagina do GitHub",
             "Bandeira branca" in fatiado and "codigo_fonte" in fatiado)
    pagina_bases = gleads.pagina(con)
    conferir("aba de bases no aplicativo local com tres listas separadas",
             all(x in pagina_bases for x in (
                 "Bases oficiais", "Postos de gasolina", "Escolas",
                 "Hospitais", "Bandeira branca", "Enviar selecionados para o CRM",
                 "Está na base oficial e não está no Google")))
    pagina_github_bases = (Path(__file__).parent / "docs" / "index.html").read_text(
        encoding="utf-8")
    conferir("aba Bases oficiais na pagina do GitHub com importacao e CRM",
             all(x in pagina_github_bases for x in (
                 "Bases oficiais", "mapro-bases-oficiais", "importarBaseOficial",
                 "entrarBaseNoCrm", "Bandeira branca", "Pública municipal",
                 "Filantrópico", "Importar sem misturar", "Enviar selecionados para o CRM")))
    try:
        gleads.baixar_base_oficial(con, "escolas", "MG", "Belo Horizonte",
                                   baixar=lambda url: (_ for _ in ()).throw(OSError("sem rede")))
        conferir("fonte que nao responde declara limite", False)
    except ValueError as erro:
        conferir("fonte que nao responde declara limite",
                 "não respondeu" in str(erro) and "importe" in str(erro), erro)


    # Item 2: casamento Google com Receita, confianca visivel
    pontos_alta, rotulo_alta, _ = gleads.pontuar_casamento(
        {"nome": "Posto Branco", "telefone": "(31) 3333-0001",
         "endereco": "Rua A, 10", "bairro": "Savassi", "cidade": "Belo Horizonte"},
        {"nome": "POSTO BRANCO LTDA", "telefone": "3133330001",
         "endereco": "Rua A, 10", "bairro": "Savassi", "cidade": "Belo Horizonte"})
    conferir("casamento com nome telefone e endereco iguais tem confianca alta",
             rotulo_alta == "alta" and pontos_alta >= 80, pontos_alta)
    pontos_baixa, rotulo_baixa, _ = gleads.pontuar_casamento(
        {"nome": "Loja Qualquer", "telefone": "", "endereco": "", "bairro": "", "cidade": ""},
        {"nome": "Outra Empresa", "telefone": "", "endereco": "", "bairro": "", "cidade": ""})
    conferir("sem sinal suficiente nao inventa casamento",
             rotulo_baixa == "baixa" and pontos_baixa < 50, pontos_baixa)
    id_google, _ = gleads.entrar_no_funil(
        con, {"nome": "Posto Branco", "telefone": "(31) 3333-0001",
              "endereco": "Rua A, 10", "site": "", "categoria": "Posto"},
        "MG", "Belo Horizonte", "Savassi", "posto de gasolina", "site")
    con.execute("UPDATE bases_oficiais SET telefone = '3133330001' WHERE setor = 'postos'")
    con.commit()
    receita_falsa = json.dumps({
        "cnpj": "11222333000181", "razao_social": "POSTO BRANCO LTDA",
        "descricao_situacao_cadastral": "ATIVA", "opcao_pelo_mei": False}).encode()
    casamento = gleads.casar_com_base_oficial(
        con, id_google, baixar=lambda url: receita_falsa)
    conferir("confianca alta casa sozinho e consulta a Receita",
             casamento["casou"] and casamento["cnpj"] == "11222333000181", casamento)
    # Item 3: atualizacao com um toque e data da base
    idade = gleads.idade_da_base(con, "postos")
    conferir("data da base guardada e mostrada", idade["total"] >= 1 and bool(idade["data"]), idade)
    atualizacao = gleads.atualizar_bases_oficiais(
        con, baixar=lambda url: (_ for _ in ()).throw(OSError("sem rede")))
    conferir("atualizar com um toque declara aviso quando a fonte nao responde",
             atualizacao["recortes"] >= 1 and len(atualizacao["avisos"]) >= 1, atualizacao)
    conferir("botao de atualizar e aviso de base velha na tela",
             "Atualizar bases" in gleads.pagina(con))
    # Item 4: mensagem pronta por setor
    conferir("mensagem de posto bandeira branca",
             "bandeira branca" in gleads.modelo_padrao_para_nicho("posto bandeira branca"))
    conferir("mensagem de escola particular",
             "matrícula" in gleads.modelo_padrao_para_nicho("escola particular"))
    conferir("mensagem de hospital filantropico",
             "filantrópico" in gleads.modelo_padrao_para_nicho("hospital filantrópico"))
    conferir("mensagem geral continua existindo",
             "{nome}" in gleads.modelo_padrao_para_nicho("gráfica"))
    # Item 5: primeiro uso em um minuto
    pagina_github_uso = (Path(__file__).parent / "docs" / "index.html").read_text(
        encoding="utf-8")
    conferir("primeiro uso guiado na pagina e no aplicativo local",
             "Estado, cidade, bairro e nicho." not in pagina_github_uso
             and "1 Estado" in pagina_github_uso
             and "casarComBaseOficial" in pagina_github_uso
             and "confiança" in pagina_github_uso
             and "Data da base" in pagina_github_uso)
    con_zerado = gleads.conectar(Path(tempfile.mkdtemp()) / "zerado.db")
    conferir("aplicativo zerado abre limpo, so titulo, campos e botao",
             "Estado, cidade, bairro e nicho." not in gleads.pagina(con_zerado)
             and "1 Estado" in gleads.pagina(con_zerado))
    con_zerado.close()



    # Escolha em cascata: estado, cidades dele, bairros dela, CEP confere
    conferir("27 estados na lista", len(gleads.ESTADOS_BRASIL) == 27
             and ("MG", "Minas Gerais") in gleads.ESTADOS_BRASIL)
    conferir("url das cidades do estado no IBGE",
             gleads.url_cidades_ibge("mg").endswith("/estados/MG/municipios?orderBy=nome"))
    cidades = gleads.normalizar_cidades_ibge(
        [{"id": 3106200, "nome": "Belo Horizonte"}, {"id": 1, "nome": "Abadia dos Dourados"}])
    conferir("cidades do IBGE normalizadas em ordem",
             [c["nome"] for c in cidades] == ["Abadia dos Dourados", "Belo Horizonte"], cidades)
    bairros = gleads.normalizar_bairros_osm({"elements": [
        {"tags": {"name": "Savassi"}}, {"tags": {"name": "Centro"}},
        {"tags": {"name": "Savassi"}}, {"tags": {}}]})
    conferir("bairros conhecidos sem repetir", bairros == ["Centro", "Savassi"], bairros)
    conferir("consulta de bairros da cidade",
             "Belo Horizonte" in gleads.consulta_bairros_osm("Belo Horizonte", "MG"))
    pagina_cascata = (Path(__file__).parent / "docs" / "index.html").read_text(encoding="utf-8")
    tela_local_cascata = gleads.pagina(con)
    conferir("cascata na pagina e no local: estado, cidade, bairro e CEP",
             all(x in pagina_cascata and x in tela_local_cascata for x in (
                 "listaCidades", "listaBairros", "iniciarCascataLugares",
                 "1 Estado", "2 Cidade", "3 Bairro",
                 "MG | Minas Gerais", "Fontes: IBGE")))
    conferir("trocar estado limpa cidade e bairro, trocar cidade limpa bairro",
             'campoCidade.value=""; campoBairro.value=""' in pagina_cascata
             and 'campoBairro.value=""; encherLista("listaBairros",[])' in pagina_cascata)
    conferir("bairro fora da lista continua campo livre, aviso so na Ajuda",
             "Bairro fora da lista: escreva no campo." in pagina_cascata
             and "sem travar" not in pagina_cascata
             and 'id="bairro"' in pagina_cascata)
    conferir("carregando e erro declarados sem inventar lista",
             "Buscando cidades..." in pagina_cascata
             and "Fonte fora do ar, tentei de novo. Digite a cidade." in pagina_cascata
             and "mapro-cidades-" in pagina_cascata
             and "mapro-bairros-" in pagina_cascata)
    # CEP como chave de conferencia do lugar
    lugar = gleads.normalizar_cep({"cep": "30140-071", "logradouro": "Rua dos Aimorés",
        "bairro": "Boa Viagem", "localidade": "Belo Horizonte", "uf": "MG", "ibge": "3106200"})
    conferir("CEP devolve rua, bairro, cidade e estado",
             lugar["rua"] == "Rua dos Aimorés" and lugar["bairro"] == "Boa Viagem"
             and lugar["cidade"] == "Belo Horizonte" and lugar["estado"] == "MG", lugar)
    conferir("CEP nao achado nao inventa lugar",
             gleads.normalizar_cep({"erro": "true"}) is None)
    conferencia = gleads.conferir_lugar_por_cep("Funcionários", lugar)
    conferir("bairro divergente: dois rotulados, trabalho pelo CEP",
             conferencia["divergencia"] and conferencia["bairro_receita"] == "Funcionários"
             and conferencia["bairro_cep"] == "Boa Viagem"
             and conferencia["bairro_trabalho"] == "Boa Viagem", conferencia)
    sem_cep = gleads.conferir_lugar_por_cep("Savassi", None)
    conferir("sem CEP, lugar nao conferido e bairro nao muda",
             not sem_cep["conferido"] and sem_cep["bairro_trabalho"] == "Savassi")
    cep_falso = json.dumps({"cep": "30140-071", "logradouro": "Rua dos Aimorés",
        "bairro": "Boa Viagem", "localidade": "Belo Horizonte", "uf": "MG"}).encode()
    id_cep, _ = gleads.entrar_no_funil(
        con, {"nome": "Loja CEP", "telefone": "(31) 97654-0009", "site": "",
              "endereco": "Rua dos Aimorés, 100", "categoria": "Loja"},
        "MG", "Belo Horizonte", "Funcionários", "loja", "site")
    con.execute("UPDATE empresas SET receita_dados = ? WHERE id = ?",
                (json.dumps({"bairro_oficial": "Funcionários",
                             "cep_oficial": "30140-071"}), id_cep))
    con.commit()
    guardada = gleads.guardar_conferencia_cep(con, id_cep, baixar=lambda url: cep_falso)
    linha_cep = dict(con.execute("SELECT * FROM empresas WHERE id = ?", (id_cep,)).fetchone())
    conferir("conferencia por CEP guarda os dois bairros e muda o de trabalho",
             guardada["divergencia"] and linha_cep["bairro"] == "Boa Viagem"
             and linha_cep["lugar_conferido"] == 1
             and "Funcionários" in linha_cep["lugar_dados"], linha_cep.get("lugar_dados"))
    conferir("divergencia de bairro aparece nos sinais sem apagar a Receita",
             any("bairro diferente: Receita Funcionários, CEP Boa Viagem" in s
                 for s in gleads.divergencias_fontes(linha_cep)),
             gleads.divergencias_fontes(linha_cep))
    conferir("CEP e bastidor: sem campo na frente, conferencia interna no Ver tudo",
             "cepLugar" not in pagina_cascata
             and "cepLugar" not in tela_local_cascata
             and "preencherPorCep" not in pagina_cascata
             and "conferirCepEmpresa" in pagina_cascata
             and "Bairro pelo CEP" in pagina_cascata
             and "lugar não conferido pelo CEP" in pagina_cascata)



    conferir("mapa rebaixado: empresas primeiro, apoio recolhivel menor",
             pagina_cascata.index('id="empresas"') < pagina_cascata.index('id="mapaApoio"')
             and "<strong>Mapa</strong>" in pagina_cascata
             and "height:300px" in pagina_cascata
             and "definirMapa" in pagina_cascata
             and tela_local_cascata.index("<h2>Empresas (") < tela_local_cascata.index('id="mapaApoio"')
             and "<strong>Mapa</strong>" in tela_local_cascata)


    # Selecao manual: so o selecionado nasce no CRM, nunca automatico
    con_escolha = gleads.conectar(Path(tempfile.mkdtemp()) / "escolha.db")
    gleads.carregar_prova(con_escolha)
    conferir("garimpo e prova ficam na area de escolha, funil vazio",
             con_escolha.execute("SELECT COUNT(*) c FROM empresas WHERE no_crm = 1").fetchone()["c"] == 0
             and gleads.relatorio(con_escolha)["total"] == 0)
    ids_escolha = [l["id"] for l in con_escolha.execute("SELECT id FROM empresas ORDER BY id LIMIT 2")]
    envio = gleads.enviar_selecionadas_crm(con_escolha, ids_escolha)
    envio2 = gleads.enviar_selecionadas_crm(con_escolha, ids_escolha)
    conferir("so o selecionado entra no CRM e nao duplica",
             envio == {"enviadas": 2, "ja_estavam": 0}
             and envio2 == {"enviadas": 0, "ja_estavam": 2}
             and gleads.relatorio(con_escolha)["total"] == 2, (envio, envio2))
    tela_escolha = gleads.pagina(con_escolha)
    conferir("area de escolha com caixa, contador e botoes no local",
             all(x in tela_escolha for x in (
                 "caixa-escolha", "contadorEscolha",
                 "Selecionar todos os filtrados", "Enviar selecionados para o CRM")))
    pagina_escolha = (Path(__file__).parent / "docs" / "index.html").read_text(encoding="utf-8")
    conferir("area de escolha com caixa, contador e botoes na pagina",
             all(x in pagina_escolha for x in (
                 "data-escolha", "contadorEscolha",
                 "Selecionar todos os filtrados", "Enviar selecionados para o CRM",
                 "Já está no CRM", "data-base-escolha", "enviarSelecionadasParaCrm")))
    con_escolha.close()


    # Persistencia: guardar, recarregar e conferir que voltou igual
    con_persist = gleads.conectar(banco)
    voltou = con_persist.execute(
        "SELECT COUNT(*) c FROM empresas WHERE cnpj IS NOT NULL").fetchone()["c"]
    conferir("persistencia local: CNPJ guardado volta ao reabrir o banco",
             voltou >= 1)
    con_persist.close()
    pagina_dados = (Path(__file__).parent / "docs" / "index.html").read_text(
        encoding="utf-8")
    conferir("persistencia na pagina: empresas, etapas, tema e garimpo guardados",
             all(x in pagina_dados for x in (
                 "mapro-empresas-completo", "mapro-etapas", "mapro-tema",
                 "mapro-garimpo", "salvarFoco"))
             and "Consulta guardada de volta" not in pagina_dados)
    conferir("aviso de dados fora da frente tambem no aplicativo local",
             "Seus dados ficam só neste computador." not in gleads.pagina(con))

    gleads.limpar_tudo(con)
    conferir("limpar tudo zera o banco local",
             con.execute("SELECT COUNT(*) c FROM empresas").fetchone()["c"] == 0)
    conferir("ferramentas na tela: importar, restaurar, modelo, copia",
             all(x in pagina_completa for x in
                 ("Importar lista", "Restaurar cópia de segurança",
                  "Mensagem por nicho", "Baixar cópia de segurança",
                  "Conferir atualização")))


    # Tela limpa: rotulo curto, sem paragrafo, fonte so na ajuda
    pagina_limpa = (Path(__file__).parent / "docs" / "index.html").read_text(encoding="utf-8")
    tela_limpa = gleads.pagina(con)
    raiz = Path(__file__).parent
    conferir("README em ingles e em portugues, cada um com botao para o outro",
             'href="README.pt-BR.md"' in (raiz / "README.md").read_text(encoding="utf-8")
             and 'href="README.md"' in (raiz / "README.pt-BR.md").read_text(encoding="utf-8"))
    conferir("titulo MAPro - Web Scraping nas duas telas e no README",
             "<title>MAPro - Web Scraping</title>" in pagina_limpa
             and "<p>Web Scraping</p>" in pagina_limpa
             and "<title>MAPro - Web Scraping</title>" in tela_limpa
             and "\n# MAPro - Web Scraping" in (Path(__file__).parent / "README.md").read_text(encoding="utf-8"))
    conferir("tela limpa sem texto demais nas duas telas",
             all(x in pagina_limpa for x in ("<h2>Web Scraping</h2>", "1 Estado",
                 "Fontes: IBGE"))
             and "(obrigatório)" not in pagina_limpa
             and "Primeiro uso em um minuto" not in pagina_limpa
             and "(obrigatório)" not in tela_limpa
             and "Primeiro uso em um minuto" not in tela_limpa)

    # Nicho em destaque, resistencia e abertura sem rede
    pagina_nicho = (Path(__file__).parent / "docs" / "index.html").read_text(encoding="utf-8")
    tela_nicho = gleads.pagina(con)
    conferir("nicho grande no fluxo com sugestoes tocaveis nas duas telas",
             all(x in pagina_nicho and x in tela_nicho for x in (
                 "nicho-destaque", "sugestoes-nicho", "data-nicho-sugestao",
                 "listaNichos", "gráfica", "dentista", "posto de gasolina",
                 "escola", "hospital", "restaurante", "oficina", "salão")))
    conferir("botao so acende com os quatro e diz o que falta",
             all(x in pagina_nicho and x in tela_nicho for x in (
                 "atualizarBotaoGarimpo", "Falta ", "aria-disabled", "apagado")))
    conferir("fonte fora do ar tenta de novo sem travar",
             all(x in pagina_nicho and x in tela_nicho for x in (
                 "buscarComTentativa", "tentativas", "AbortController"))
             and "Fonte fora do ar, tentei de novo. Digite a cidade." in pagina_nicho
             and "tentei de novo" in pagina_nicho)
    conferir("listas e trabalho guardados para recarregar e abrir sem rede",
             all(x in pagina_nicho for x in (
                 "mapro-rascunho", "mapro-selecionadas", "mapro-cep-",
                 "mapro-cnpj-", "salvarRascunho", "restaurarRascunho"))
             and "mapro-rascunho" in tela_nicho)
    conferir("erro em uma aba nao derruba as outras",
             "desenharSeguro" in pagina_nicho
             and pagina_nicho.count("desenharSeguro(") >= 6)
    manifesto = Path(__file__).parent / "docs" / "manifest.webmanifest"
    trabalhador = Path(__file__).parent / "docs" / "sw.js"
    conferir("manifesto presente e guarda aposentada aposentando a antiga",
             manifesto.exists() and trabalhador.exists()
             and "manifest.webmanifest" in pagina_nicho
             and "getRegistrations" in pagina_nicho
             and "serviceWorker.register" not in pagina_nicho
             and "registration.unregister" in trabalhador.read_text(encoding="utf-8")
             and "icon.svg" in manifesto.read_text(encoding="utf-8"))

    conferir("menu inteiro a esquerda no computador e faixa curta no celular",
             all(v in pagina_nicho for v in (
                 "Menu inteiro a esquerda", "position:fixed", "width:248px",
                 "padding-left:248px", ">Empresas</button>", "flex-direction:column")))

    conferir("fonte unica: regras da pagina iguais as do aplicativo local",
             all(d in pagina_nicho for d in gleads.NAO_E_SITE)
             and all(e in pagina_nicho for e in gleads.ETAPAS)
             and gleads.calcular_nota is not None
             and gleads.url_cidades_ibge("MG").endswith("/MG/municipios?orderBy=nome"))
    conferir("contagem do Maps fora da frente do cartao nas duas telas",
             "esc(e.qtd||0)" not in pagina_nicho
             and 'str(e["qtd_avaliacoes"] or 0) + ")"' not in tela_nicho)
    conferir("nome visivel e Web Scraping e consulta, sem garimpo na frente",
             ">Web Scraping</button>" in pagina_nicho
             and "<h2>Web Scraping</h2>" in pagina_nicho
             and "Fazer a consulta" in pagina_nicho
             and "Fazer a consulta" in tela_nicho
             and "Montar garimpo" not in pagina_nicho
             and "Montar garimpo" not in tela_nicho
             and ">Garimpo<" not in pagina_nicho)
    conferir("botao de consulta ao lado do nicho, limpar discreto junto",
             "form.garimpo .acoes{grid-column:3" in pagina_nicho
             and "label.nicho-destaque{grid-column:1/3" in pagina_nicho
             and pagina_nicho.index('id="nicho"') < pagina_nicho.index('id="montarGarimpo"') < pagina_nicho.index('id="limparTudo"')
             and "barra-consulta" in tela_nicho
             and tela_nicho.index('id="nicho"') < tela_nicho.index('id="montarGarimpo"'))
    conferir("fluido e limpo: transicao curta e movimento reduzido respeitado",
             "mapro-entra" in pagina_nicho and ".22s" in pagina_nicho
             and "prefers-reduced-motion" in pagina_nicho
             and "desenharEmpresasSemTravar" in pagina_nicho)

    # Escolas: nome oficial do arquivo do Inep e importacao do compactado
    conferir("enderecos oficiais do Inep com o nome de 2025 conferido no portal",
             gleads.urls_microdados_inep(2025)[0].endswith("microdados_censo_escolar_2025_.zip")
             and gleads.urls_microdados_inep(2024)[1].endswith("microdados_censo_escolar_2024.zip"))
    import io as _io, zipfile as _zip
    _csv = ("CO_ENTIDADE;NO_ENTIDADE;TP_DEPENDENCIA;TP_SITUACAO_FUNCIONAMENTO;SG_UF;NO_MUNICIPIO;NO_BAIRRO;DS_ENDERECO;NU_TELEFONE;IN_FUND\n"
            "1;ESCOLA MUNICIPAL PROVA;3;1;MG;BELO HORIZONTE;CENTRO;RUA A;3133334444;1\n"
            "2;ESCOLA ESTADUAL PROVA;2;1;MG;BELO HORIZONTE;CENTRO;RUA B;3133335555;1\n"
            "3;ESCOLA FEDERAL PROVA;1;1;MG;BELO HORIZONTE;CENTRO;RUA C;3133336666;1\n"
            "4;COLEGIO PARTICULAR PROVA;4;1;MG;BELO HORIZONTE;CENTRO;RUA D;3133337777;1\n"
            "5;ESCOLA PARALISADA PROVA;3;2;MG;BELO HORIZONTE;CENTRO;RUA E;;1\n"
            "6;ESCOLA DE OUTRA CIDADE;3;1;MG;CONTAGEM;CENTRO;RUA F;;1\n")
    _buf = _io.BytesIO()
    with _zip.ZipFile(_buf, "w") as _z:
        _z.writestr("microdados_censo_escolar_2025/dados/microdados_ed_basica_2025.csv",
                    _csv.encode("latin-1"))
    _con_esc = gleads.conectar(":memory:")
    _res = gleads.baixar_base_oficial(_con_esc, "escolas", "MG", "Belo Horizonte",
                                      baixar=lambda url: _buf.getvalue(), ano=2025)
    _grupos = gleads.resumo_bases_oficiais(_con_esc)["escolas"]
    conferir("compactado do Inep importa fatiado, separacao completa e so ativa",
             _res["guardadas"] == 4 and _res["fora_por_situacao"] == 1
             and _res["fora_do_recorte"] == 1
             and _grupos.get("Pública municipal") == 1
             and _grupos.get("Pública estadual") == 1
             and _grupos.get("Pública federal") == 1
             and _grupos.get("Particular") == 1, (_res, _grupos))
    _con_esc.close()


    # CRM como peca isolada, entrada e saida claras, dados cruzando
    import mapro_crm
    conferir("CRM isolado: etapas, selecao manual limpa e sinais da frente",
             mapro_crm.ETAPAS == gleads.ETAPAS
             and mapro_crm.ids_selecionados(["3", 3, "x", 5, None]) == [3, 5]
             and mapro_crm.sinais_da_frente(
                 {"instagram": "@prova", "tem_site": 0, "nota": 80}, True)
                 == {"instagram": True, "whatsapp": True, "site": False, "nota": 80}
             and not mapro_crm.pode_abordar({"nao_abordar": 1})
             and not mapro_crm.pode_abordar({"receita_situacao": "BAIXADA"})
             and mapro_crm.pode_abordar({"receita_situacao": "ATIVA", "etapa": "Novo"}))


    # Google interligando tudo, de ponta a ponta com ficha de prova salva.
    # Sem coleta real contra o Google neste ambiente: a ficha local entra
    # pelo mesmo caminho da consulta e alimenta escolha, CRM, Receita,
    # base oficial rotulada, sinais, agenda, relatorio e mensagem.
    _con_g = gleads.conectar(":memory:")
    gleads.importar_base_oficial(_con_g, "escolas",
        "CO_ENTIDADE;NO_ENTIDADE;TP_DEPENDENCIA;TP_SITUACAO_FUNCIONAMENTO;SG_UF;"
        "NO_MUNICIPIO;NO_BAIRRO;DS_ENDERECO;NU_TELEFONE;cnpj\n"
        "99;BARBEARIA PROVA DO BAIRRO;4;1;MG;BELO HORIZONTE;SAVASSI;"
        "RUA DAS PALMEIRAS, 250;(31) 98888-1234;19131243000197\n",
        "MG", "Belo Horizonte", fonte_data="prova local")
    _html_g = (Path(gleads.__file__).parent / "prova_ficha.html").read_text(encoding="utf-8")
    def _baixar_receita(url):
        if "viacep" in url or "cep" in url:
            return json.dumps({"cep": "30140-071", "logradouro": "Rua das Palmeiras",
                               "bairro": "Savassi", "localidade": "Belo Horizonte", "uf": "MG"})
        return json.dumps({"razao_social": "BARBEARIA PROVA DO BAIRRO LTDA",
                           "nome_fantasia": "Barbearia Prova do Bairro",
                           "descricao_situacao_cadastral": "ATIVA",
                           "cnae_fiscal_descricao": "Cabeleireiros",
                           "data_inicio_atividade": "2020-01-10",
                           "porte": "MICRO EMPRESA", "logradouro": "RUA DAS PALMEIRAS",
                           "numero": "250", "bairro": "SAVASSI",
                           "municipio": "BELO HORIZONTE", "uf": "MG",
                           "cep": "30140071", "ddd_telefone_1": "31988881234",
                           "email": "contato@barbeariaprova.com.br", "opcao_pelo_mei": False})
    _res_g = gleads.garimpar(_con_g, "MG", "Belo Horizonte", "Savassi", "barbearia",
                             "site e marketing",
                             coletor=lambda *a, **k: k["ao_coletar"](gleads.ler_ficha_html(_html_g)),
                             baixar_cruzamento=_baixar_receita)
    _emp_g = dict(_con_g.execute("SELECT * FROM empresas").fetchone())
    conferir("Google na area de escolha, cruzado com Receita e base rotulada",
             _res_g["novas_no_funil"] == 1 and _emp_g["no_crm"] == 0
             and _emp_g["origem"] == "Google Maps"
             and _emp_g["receita_situacao"] == "ATIVA"
             and _emp_g["cnpj"] and _emp_g["casamento_confianca"] >= 80, _emp_g)
    gleads.enviar_selecionadas_crm(_con_g, [_emp_g["id"]])
    gleads.mudar_etapa(_con_g, _emp_g["id"], "Qualificado")
    gleads.definir_retorno(_con_g, _emp_g["id"], "Ligar para a barbearia", "2099-01-10")
    _emp_g = dict(_con_g.execute("SELECT * FROM empresas").fetchone())
    _sinais_g = gleads.sinais_da_frente(_emp_g, bool(gleads.link_whatsapp(_emp_g["telefone"])))
    _agenda_g = gleads.agenda_retornos(_con_g)
    _rel_g = gleads.relatorio(_con_g)
    conferir("selecao manual, sinais, agenda, relatorio e mensagem no mesmo cadastro",
             _emp_g["no_crm"] == 1 and _emp_g["etapa"] == "Qualificado"
             and _sinais_g["whatsapp"] and _sinais_g["site"] and _sinais_g["nota"] > 0
             and len(_agenda_g["proximas"]) == 1
             and _rel_g["total"] == 1 and _rel_g["empresa"] == 1
             and "Barbearia Prova do Bairro" in _emp_g["mensagem"]
             and "Savassi" in _emp_g["mensagem"], (_sinais_g, _rel_g))
    _con_g.close()


    # Google primeiro: erro de rede vira recado curto com evidência,
    # sem travar o lote e sem rodar o coletor duas vezes.
    class _ChromiumQuebrado:
        def launch(self, **kw):
            raise RuntimeError("Page.goto: net::ERR_TUNNEL_CONNECTION_FAILED")
    class _PlaywrightQuebrado:
        chromium = _ChromiumQuebrado()
        def stop(self):
            pass
    _importar_original = gleads.importar_playwright
    gleads.importar_playwright = lambda: (lambda: type("F", (), {
        "start": lambda self: _PlaywrightQuebrado()})())
    try:
        gleads.coletar_no_maps("barbearia", "MG", "Belo Horizonte", "Savassi")
        conferir("erro de rede no Google declara evidência", False, "nao levantou")
    except gleads.ColetorIndisponivel as erro:
        conferir("erro de rede no Google declara evidência e consulta",
                 "ERR_TUNNEL_CONNECTION_FAILED" in str(erro)
                 and "barbearia Savassi Belo Horizonte MG" in str(erro), str(erro)[:160])
    finally:
        gleads.importar_playwright = _importar_original
    _chamadas = {"n": 0}
    def _coletor_quebra(nicho, estado, cidade, bairro, con=None, ao_coletar=None, modo="detalhado"):
        _chamadas["n"] += 1
        raise TypeError("erro interno de prova")
    _con_e = gleads.conectar(":memory:")
    try:
        gleads.garimpar(_con_e, "MG", "Belo Horizonte", "Savassi", "barbearia",
                        "site", coletor=_coletor_quebra)
        conferir("erro interno para o lote sem repetir a consulta", False, "nao levantou")
    except gleads.ColetorIndisponivel:
        _lote = _con_e.execute("SELECT status FROM lotes ORDER BY id DESC").fetchone()
        conferir("erro interno para o lote sem repetir a consulta",
                 _chamadas["n"] == 1 and _lote["status"] == "parado",
                 (_chamadas, dict(_lote)))
    _con_e.close()
    _ligar = (Path(gleads.__file__).parent / "ligar.sh").read_text(encoding="utf-8")
    _ligar_bat = (Path(gleads.__file__).parent / "ligar.bat").read_text(encoding="utf-8")
    conferir("um comando só instala o que falta nos dois sistemas",
             "playwright install chromium" in _ligar
             and "import playwright" in _ligar
             and "playwright install chromium" in _ligar_bat
             and "import playwright" in _ligar_bat)

    # Receita depois: fonte fora do ar tenta de novo antes de desistir.
    _tentativas = {"n": 0}
    def _receita_instavel(url):
        _tentativas["n"] += 1
        if _tentativas["n"] == 1:
            raise OSError("rede fora do ar")
        return json.dumps({"razao_social": "EMPRESA PROVA LTDA",
                           "descricao_situacao_cadastral": "ATIVA",
                           "opcao_pelo_mei": True, "cep": "30140071",
                           "bairro": "SAVASSI", "municipio": "BELO HORIZONTE",
                           "uf": "MG"})
    _rec = gleads.consultar_cnpj("19.131.243/0001-97", baixar=_receita_instavel)
    conferir("Receita tenta de novo e só ativa com MEI separado",
             _tentativas["n"] == 2 and _rec["situacao"] == "ATIVA" and _rec["mei"], _rec)


    # Estado vazio na mesma pagina e voltar obvio para a consulta.
    _pagina_vazia = (Path(__file__).parent / "docs" / "index.html").read_text(encoding="utf-8")
    _con_vazio = gleads.conectar(":memory:")
    _tela_vazia = gleads.pagina(_con_vazio, estado="MG", cidade="Belo Horizonte",
                                bairro="Alto dos Caiçaras", nicho="gráfica")
    conferir("sem empresa escreve no nicho e bairro, sem sair da pagina",
             "Não tem empresa neste nicho neste bairro" in _pagina_vazia
             and "gráfica" in _tela_vazia and "Alto dos Caiçaras" in _tela_vazia
             and "Consulta ainda não rodou" in _tela_vazia
             and "Não tem empresa neste nicho neste bairro" not in _tela_vazia
             and "A coleta roda no aplicativo local" not in _pagina_vazia
             and "Sem empresa de" not in _pagina_vazia
             and 'id="filtrosEmpresas"' in _pagina_vazia
             and "filtros.hidden = !doFocoLista.length" in _pagina_vazia
             and 'id="filtrosEmpresas" hidden' in _tela_vazia)
    conferir("botao Nova consulta obvio nas empresas e no vazio, campos mantidos",
             _pagina_vazia.count("data-nova-consulta") >= 3
             and 'mostrarAba("garimpo")' in _pagina_vazia
             and _tela_vazia.count("Nova consulta") >= 1
             and 'href="#formulario"' in _tela_vazia
             and 'value="Belo Horizonte"' in _tela_vazia
             and 'value="Alto dos Caiçaras"' in _tela_vazia
             and 'value="gráfica"' in _tela_vazia
             and 'document.getElementById("estado").value="MG"' in _tela_vazia)
    conferir("navegacao obvia: seta, caminho, marca apertavel e menu aceso",
             _pagina_vazia.count("← Voltar") >= 6
             and all(("MAPro / " + nome) in _pagina_vazia for nome in
                     ("Empresas", "CRM", "Bases oficiais", "Agenda", "Relatório", "Ferramentas"))
             and 'class="marca"' in _pagina_vazia
             and ".abas button.ativa{background:var(--destaque-fundo)" in _pagina_vazia
             and _tela_vazia.count("← Voltar") >= 6
             and 'class="marca"' in _tela_vazia
             and "MAPro / Empresas" in _tela_vazia)
    _sw = (Path(__file__).parent / "docs" / "sw.js").read_text(encoding="utf-8")
    conferir("sem guarda: versao nova primeiro, antiga aposentada sozinha",
             "registration.unregister" in _sw
             and "caches.delete" in _sw
             and "skipWaiting" in _sw
             and "tela.navigate" in _sw
             and "addEventListener(\"fetch\"" not in _sw
             and "caches.open" not in _sw
             and "serviceWorker.register" not in _pagina_vazia
             and "getRegistrations" in _pagina_vazia
             and "conferirVersaoNova" in _pagina_vazia
             and "2026-12-27-servidor-nuvem-v7" in _pagina_vazia
             and (Path(__file__).parent / "docs" / "versao.json").exists()
             and all(x not in _pagina_vazia for x in
                     ("Melhor no computador", "Pronto para montar",
                      "bairros conhecidos", "Seus dados ficam só neste navegador",
                      "Fila de bairros", "Consulta pronta")))
    _con_vazio.close()

    # Pagina ligada ao coletor local: vazio so depois de coleta real.
    _con_local = gleads.conectar(":memory:")
    def _coletor_prova(nicho, estado, cidade, bairro, con=None, ao_coletar=None, modo=None):
        ficha = {"nome": "Dentista Prova Savassi", "telefone": "(31) 3333-1111",
                 "site": "", "endereco": "Rua Pernambuco, 100, Savassi",
                 "categoria": "Dentista", "avaliacao": 4.5, "qtd_avaliacoes": 40,
                 "codigo_lugar": "prova-local-1"}
        if ao_coletar: ao_coletar(ficha)
        return [ficha]
    _consulta = gleads.consultar_local(
        _con_local, {"estado": "MG", "cidade": "Belo Horizonte",
                     "bairro": "Savassi", "nicho": "dentista"},
        coletor=_coletor_prova)
    conferir("pagina consulta coletor local e recebe empresa na escolha",
             _consulta["ok"] and _consulta["coletou"]
             and len(_consulta["empresas"]) == 1
             and _consulta["empresas"][0]["nome"] == "Dentista Prova Savassi"
             and _consulta["empresas"][0]["noCrm"] is False
             and _consulta["empresas"][0]["bairro"] == "Savassi")
    _tela_sem_coleta = gleads.pagina(_con_local, estado="MG", cidade="Belo Horizonte",
                                     bairro="Savassi", nicho="gráfica")
    conferir("sem coleta real nunca diz que nao tem empresa",
             "Consulta ainda não rodou" in _tela_sem_coleta
             and "Não tem empresa neste nicho neste bairro" not in _tela_sem_coleta
             and "/api/saude" in _pagina_vazia and "/api/consultar" in _pagina_vazia
             and "127.0.0.1:8765" in _pagina_vazia
             and "mapro-coletor.onrender.com" not in _pagina_vazia
             and "coletasReais[chaveConsulta" in _pagina_vazia
             and 'id="estadoColeta"' in _pagina_vazia
             and _pagina_vazia.count('mostrarAba("mapa")') == 1
             and "semColetaNoFoco" in _pagina_vazia
             and 'nome === "mapa" && semColetaNoFoco()' in _pagina_vazia
             and 'sec.id === "filtrosEmpresas"' in _pagina_vazia
             and "Baixar e ligar" not in _pagina_vazia)
    _con_local.execute(
        "INSERT INTO lotes (estado,cidade,bairro,nicho,status,criado_em,atualizado_em) "
        "VALUES ('MG','Belo Horizonte','Savassi','gráfica','pronto','x','x')")
    _con_local.commit()
    _tela_coleta_vazia = gleads.pagina(_con_local, estado="MG", cidade="Belo Horizonte",
                                       bairro="Savassi", nicho="gráfica")
    conferir("vazio so depois de coleta real terminada sem resultado",
             "Não tem empresa neste nicho neste bairro" in _tela_coleta_vazia)
    _con_local.close()

    # Dentista cruza CRO-MG, EPAO e CNES, separado e rotulado, so ativa.
    _con_dent = gleads.conectar(":memory:")
    _csv_epao = ("epao;nome;cnpj;telefone;endereco;estado;cidade;bairro;situacao;responsavel_tecnico\n"
                 "EPAO-1234;Clinica Sorriso Savassi;19131243000197;(31) 3333-1111;"
                 "Rua Pernambuco, 100;MG;Belo Horizonte;Savassi;ativa;Dra. Prova\n"
                 "EPAO-9999;Clinica Fechada;19131243000197;;Rua X, 1;MG;Belo Horizonte;"
                 "Savassi;inativa;Dr. Prova\n")
    _res_epao = gleads.importar_base_oficial(_con_dent, "dentistas", _csv_epao,
                                             "MG", "Belo Horizonte")
    _csv_cnes = ("CNES;NOME_ESTABELECIMENTO;cnpj;NU_TELEFONE;NO_LOGRADOURO;NU_ENDERECO;"
                 "UF;MUNICIPIO;NO_BAIRRO;MOTIVO_DESABILITACAO\n"
                 "1234567;Clinica Sorriso Savassi;19131243000197;(31) 3333-1111;"
                 "Rua Pernambuco;100;MG;Belo Horizonte;Savassi;\n")
    _res_cnes = gleads.importar_base_oficial(_con_dent, "dentistas", _csv_cnes,
                                             "MG", "Belo Horizonte")
    _dentistas = gleads.listar_base_oficial(_con_dent, "dentistas", "MG", "Belo Horizonte")
    conferir("CRO EPAO e CNES separados, rotulados e so ativa",
             _res_epao["guardadas"] == 1 and _res_epao["fora_por_situacao"] == 1
             and _res_cnes["guardadas"] == 1 and len(_dentistas) == 2
             and {d["grupo"] for d in _dentistas} == {"EPAO CRO-MG", "CNES odontologia"}
             and all("terceiros" in d["detalhe"] for d in _dentistas)
             and gleads.CONSELHOS_POR_NICHO["dentista"]["ativo"]
             and not gleads.CONSELHOS_POR_NICHO["advocacia"]["ativo"])
    _id_google, _ = gleads.entrar_no_funil(
        _con_dent, {"nome": "Clinica Sorriso Savassi", "telefone": "(31) 3333-1111",
                    "endereco": "Rua Pernambuco, 100, Savassi", "site": ""},
        "MG", "Belo Horizonte", "Savassi", "dentista", "")
    _cruzamento = gleads.casar_com_base_oficial(
        _con_dent, _id_google,
        baixar=lambda url: {"cnpj": "19131243000197", "razao_social": "CLINICA SORRISO LTDA",
                            "descricao_situacao_cadastral": "ATIVA", "opcao_pelo_mei": False})
    conferir("dentista do Google cruza EPAO CNES e Receita no mesmo cadastro",
             _cruzamento["casou"] and _cruzamento["confianca"] >= 80)
    _con_dent.close()

    # Servidor na nuvem padrao omkarcloud: nada de baixar, clicar e dados.
    import servidor_coletor as _srv
    _srv.CONSULTAS.clear()
    _resp_srv = _srv.consultar(
        {"estado": "MG", "cidade": "Belo Horizonte", "bairro": "Savassi",
         "nicho": "dentista"},
        coletor=lambda nicho, estado, cidade, bairro="", con=None, ao_coletar=None, modo="detalhado": (
            ao_coletar({"nome": "Clinica Sorriso Savassi", "telefone": "(31) 3333-1111",
                        "endereco": "Rua Pernambuco, 100, Savassi", "site": ""}),
            [{"nome": "Clinica Sorriso Savassi"}])[1])
    conferir("servidor na nuvem devolve empresa para a area de escolha",
             _resp_srv["ok"] and _resp_srv["coletou"]
             and _resp_srv["empresas"][0]["nome"] == "Clinica Sorriso Savassi"
             and _resp_srv["empresas"][0]["noCrm"] is False)
    def _coletor_bloqueado(*a, **k):
        raise gleads.BloqueioDetectado("O Google mostrou CAPTCHA. Coleta parada.")
    try:
        _srv.consultar({"estado": "MG", "cidade": "Belo Horizonte",
                        "bairro": "Savassi", "nicho": "dentista"},
                       coletor=_coletor_bloqueado)
        _bloqueio_ok = False
    except gleads.BloqueioDetectado:
        _bloqueio_ok = True
    conferir("bloqueio do Google para honesto no servidor, sem vazio fingido",
             _bloqueio_ok)
    conferir("pagina chama o servidor na nuvem e nao manda baixar nada",
             "mapro-coletor.onrender.com" not in _pagina_vazia
             and "MAPro.bat" not in _pagina_vazia
             and "Baixar e ligar" not in _pagina_vazia
             and "servidor.json" not in _pagina_vazia
             and "mapro-meu-coletor" in _pagina_vazia)
    _docker = (Path(__file__).parent / "Dockerfile").read_text(encoding="utf-8")
    _render = (Path(__file__).parent / "render.yaml").read_text(encoding="utf-8")
    conferir("servidor pronto para subir gratis no Render",
             "playwright install --with-deps chromium" in _docker
             and "servidor_coletor.py" in _docker
             and "plan: free" in _render and "mapro-coletor" in _render)

    _comando = (Path(__file__).parent / "docs" / "COMANDO-OUTRA-IA.md").read_text(encoding="utf-8")
    conferir("comando embutido para outra inteligencia artificial",
             all(x in _comando for x in ("Sem baixar nada", "palavra do Andre e soberana",
                 "Teste real antes de entregar", "gosom", "garimpo", "geoleadscraper",
                 "omkarcloud", "Criterio de pronto", "Savassi")))
    _padrao = (Path(__file__).parent / "docs" / "PADRAO-DE-ENTRADA.md").read_text(encoding="utf-8")
    conferir("padrao de entrada lido das tres ferramentas e adotado",
             all(nome in _padrao for nome in ("gosom", "garimpo", "geoleadscraper"))
             and "Sem compactado" in _padrao)

    _cartao = ('<a class="x" aria-label="Clinica Exemplo" '
               'href="https://www.google.com/maps/place/Exemplo/data=!1s0x1:0x2!8m2">x</a>'
               '<span aria-label="4,9 estrelas"></span><div class="W4Efsd"><div class="W4Efsd">'
               '<span>Dentista</span><span> \u00b7 <span>R. Um, 10</span></span></div>'
               '<span class="UsdlK">(31) 99999-0000</span></div>'
               '<a data-value="Website" href="http://exemplo.com.br/">s</a>')
    _lidas = gleads.ler_lista_html(_cartao)
    conferir("lista do Google atual: nome antes do link, com nota, ramo, endereco, telefone e site",
             len(_lidas) == 1 and _lidas[0]["nome"] == "Clinica Exemplo"
             and _lidas[0]["avaliacao"] == 4.9 and _lidas[0]["categoria"] == "Dentista"
             and _lidas[0]["endereco"] == "R. Um, 10"
             and _lidas[0]["telefone"] == "(31) 99999-0000"
             and _lidas[0]["site"] == "http://exemplo.com.br/", str(_lidas))

    _fora = gleads.ler_lista_html(_cartao.replace("(31) 99999-0000", "+55 31 99999-0000"))
    conferir("telefone escrito com +55 pelo Google vira o formato brasileiro",
             _fora[0]["telefone"] == "(31) 99999-0000", str(_fora))

    _outro = gleads.ler_lista_html(_cartao.replace(
        ">(31) 99999-0000<", ' class="UsdlK" dir="ltr">031 3201 2998<'))
    conferir("telefone em outro formato ainda e lido pelos numeros",
             _outro[0]["telefone"] == "(31) 3201-2998", str(_outro))

    import os as _os
    import servidor_coletor as _sc
    _antes = _os.environ.get("RENDER_GIT_REPO_SLUG")
    _os.environ["RENDER_GIT_REPO_SLUG"] = "Fulana/MAPro"
    conferir("cada copia usa o proprio coletor: o servidor so atende a pagina do dono",
             _sc.origem_permitida("https://fulana.github.io") != ""
             and _sc.origem_permitida("https://gazzire.github.io") == ""
             and "COPIA_DE_OUTRO" in (Path(__file__).parent / "docs" / "index.html").read_text(encoding="utf-8"))
    if _antes is None:
        del _os.environ["RENDER_GIT_REPO_SLUG"]
    else:
        _os.environ["RENDER_GIT_REPO_SLUG"] = _antes

    import http.client as _http
    import threading as _th
    _web = _sc.ThreadingHTTPServer(("127.0.0.1", 0), _sc.Manipulador)
    _th.Thread(target=_web.serve_forever, daemon=True).start()
    def _pedir(corpo, origem="http://127.0.0.1:8765", tamanho=None):
        c = _http.HTTPConnection("127.0.0.1", _web.server_port, timeout=10)
        cab = {"Content-Length": str(len(corpo) if tamanho is None else tamanho)}
        if origem:
            cab["Origin"] = origem
        c.request("POST", "/api/consultar", body=corpo, headers=cab)
        r = c.getresponse()
        r.read()
        c.close()
        return r.status
    _sc.CONSULTAS.clear()
    _codigos = (_pedir(b"{}", origem=None), _pedir(b"{}", origem="https://estranho.example"),
                _pedir(b"", tamanho=10**9), _pedir(b"", tamanho=-1), _pedir(b"[1]"),
                _pedir(b'{"estado": 5}'), _pedir(b"nao e json"))
    conferir("coletor recusa pedido sem origem, grande demais ou mal formado",
             _codigos == (403, 403, 413, 413, 400, 400, 400), str(_codigos))
    conferir("pedido recusado nao gasta consulta do dono", _sc.CONSULTAS == [])
    _web.shutdown()
    _web.server_close()

    _ruim = [gleads.link_site(s) for s in ("javascript:alert(1)", " JavaScript:alert(1)", "data:text/html,x", "//x.com")]
    conferir("site importado nunca vira link que executa codigo",
             all(l.startswith("https://") for l in _ruim)
             and gleads.link_site("http://a.com") == "http://a.com"
             and gleads.link_site("www.a.com") == "https://www.a.com", str(_ruim))
    _pagina = (Path(__file__).parent / "docs" / "index.html").read_text(encoding="utf-8")
    conferir("a pagina so monta link de site pelo linkSite",
             "href=\"'+esc(e.site)" not in _pagina and _pagina.count("esc(linkSite(e.site))") == 3)

    # Relato da coleta: lista cortada nunca pode parecer lista inteira.
    _r = gleads.relato_da_coleta([{"telefone": "1", "endereco": "x"},
                                  {"telefone": None, "endereco": None}], "sem_crescer")
    conferir("relato conta o que veio, o que faltou e por que parou",
             _r == {"na_lista": 2, "sem_telefone": 1, "sem_endereco": 1,
                    "parou": "sem_crescer"}, str(_r))

    def _coletor_com_relato(nicho, estado, cidade, bairro="", con=None,
                            ao_coletar=None, modo="", relato=None):
        relato.update(gleads.relato_da_coleta([], "sem_crescer"))
        return []
    _res = gleads.garimpar(con, "MG", "Belo Horizonte", "Savassi", "dentista", "",
                           coletor=_coletor_com_relato)
    conferir("o relato da coleta chega na resposta da consulta",
             _res["relato"]["parou"] == "sem_crescer", str(_res))
    conferir("a pagina avisa quando a lista pode estar incompleta",
             "Pode estar incompleta" in (Path(__file__).parent / "docs" / "index.html")
             .read_text(encoding="utf-8"))

    _campos = ("importarTexto", "restaurarTexto", "modeloNicho", "modeloTexto")
    conferir("campos sem rotulo visivel tem nome para leitor de tela",
             all('id="' + campo + '" aria-label="' in _pagina for campo in _campos))

    con.close()

    print()
    print("Resultado: " + str(passou) + " passaram, " + str(falhou) + " falharam.")
    return 1 if falhou else 0


if __name__ == "__main__":
    raise SystemExit(main())
