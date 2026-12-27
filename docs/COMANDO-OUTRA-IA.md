# Comando para outra inteligencia artificial

Copie tudo abaixo da linha e cole na outra inteligencia artificial.

---

Voce vai continuar o MAPro, aplicativo do Andre Luiz Gazire Maia em
github.com/gazzire/MAPro, ativo em https://gazzire.github.io/MAPro/

## Objetivo, sem negociar

Sem baixar nada: a pessoa entra na pagina, preenche estado, cidade,
bairro e nicho, aperta **Fazer a consulta** e as empresas do Google
aparecem na tela, na area de escolha. Ela seleciona so quem vai para
o CRM embutido. Nada de pacote compactado, nada de extrair pasta,
nada de lista de arquivos, nada de comando para o usuario.

## Regras do Andre, soberanas

- A palavra do Andre e soberana em qualquer situacao. Se ele diz que
  nao funciona, nao funciona. Nunca diga que funciona sem teste real,
  nunca peca prova para ele. Quem prova e voce.
- Teste real antes de entregar qualquer coisa: fluxo inteiro na tela
  renderizada, olhando a imagem, computador e celular.
- Falar e alinhar antes de executar; executar so com ordem dele.
  Responder so o que foi perguntado. Portugues claro e direto, sem
  abreviacao desnecessaria, nunca travessao longo.
- Tela limpa, pouco texto, menos e igual a mais. Menu inteiro a
  esquerda no computador. Nicho em destaque com altura normal.
  Botao Fazer a consulta do lado do nicho, Limpar do lado tambem,
  sempre visiveis sem rolar.
- Estado, cidade, bairro e nicho obrigatorios juntos, em cascata:
  estado puxa cidades, cidade puxa bairros. CEP e bastidor, nunca
  campo do usuario, so aparece no Ver tudo como dado conferido.
- Google e o coracao e interliga tudo. Depois a Receita Federal.
  Dado de terceiros e separado e rotulado, nunca misturado como
  Google. So entra empresa ativa, MEI separado de empresa, sinais
  na frente: Instagram, WhatsApp, site e pontuacao.
- Sem coleta real nunca dizer que nao tem empresa e nunca ir para
  pagina de vazio. Vazio so depois de coleta real terminada sem
  resultado, escrevendo: nao tem empresa neste nicho neste bairro.
- Copie o padrao provado das outras ferramentas se for necessario.
  Leia totalmente pelo menos 3 ferramentas antes de executar.
- So gratis, salvo custo aprovado por ele. Nada enviado, publicado
  ou fundido sem ordem dele. Criacao de repositorio e toque dele:
  diga "Andre, tem que voce mesmo criar la" e guie um toque por vez.
- Copia de seguranca datada antes de mexer. Projetos separados,
  nunca cruzar um com outro. So o MAPro no GitHub, mais outro
  aplicativo que ele criar junto com voce por ordem dele.
- Trabalho em pedacos reais com pedido de fusao proprio e coautoria
  declarada, nada de enchimento para pontuacao.

## Arquitetura atual

- Pagina no GitHub Pages, arquivo unico docs/index.html, sem
  servidor dele, dados no navegador da pessoa, cada usuario com o
  seu pelo Fork, licenca MIT.
- Aplicativo local em Python, gleads.py, banco local, coletor com
  navegador real deslogado, um bairro por vez, limite de 60 fichas
  por hora, pausa de ritmo humano, para no CAPTCHA sem contornar.
- Modulos que se cruzam no mesmo cadastro: mapro_regras.py,
  mapro_fontes.py, mapro_crm.py. Google, Receita e bases oficiais
  separadas: postos ANP com bandeira branca propria, escolas Inep,
  hospitais CNES, dentista CRO EPAO CNES, oculista CRM RQE CBO.
- Servidor coletor na nuvem, servidor_coletor.py com Dockerfile e
  render.yaml: a pagina chama o servidor ao apertar Fazer a
  consulta, espera acordar, recebe empresas na escolha. Limite de
  6 consultas por hora, uma coleta de cada vez, bloqueio do Google
  para honesto com motivo, banco da consulta morre no pedido.
  Endereco esperado: https://mapro-coletor.onrender.com, trocavel
  em docs/servidor.json. Passo do dono em docs/SERVIDOR.md.

## Padrao das tres ferramentas lidas por inteiro

- gosom/google-maps-scraper: executavel unico por sistema, sem
  exigir linguagem instalada, rodando sem argumentos abre a tela
  local, primeira execucao baixa o navegador de coleta.
- matheusmongarde/garimpo: sistema local completo, instalar
  dependencias, instalacao guiada, subir tudo com um comando e
  abrir a tela local. Funciona, mas pede comandos antes do uso.
- ozhehkovski/geoleadscraper: extensao de navegador, mas pede
  baixar pacote, extrair, modo desenvolvedor e carregar pasta.
  Esse caminho o Andre recusou de forma alguma.
- omkarcloud/google-maps-scraper: servidor na nuvem deles, pessoa
  entra e usa, plano gratis limitado. E o padrao que atende ao
  objetivo sem baixar nada.
Registro completo em docs/PADRAO-DE-ENTRADA.md.

## O que ja foi tentado e falhou, nao repita

- Pagina so filtrando o guardado: dentista na Savassi, com dezenas
  de perfis reais, aparecia vazio. Vazio fingido.
- Botao Baixar e ligar com pacote compactado: abriu lista de
  arquivos no computador dele. Recusado.
- Arquivo unico para baixar e clicar duas vezes: recusado tambem.
  Ele nao tem que baixar nada.
- Guarda da pagina segurando versao velha na tela dele varias
  vezes. Guarda aposentada: versao nova primeiro, antiga se
  aposenta sozinha.
- Consulta caindo em pagina Empresas vazia com filtros aparecendo
  e botao sobreposto ao texto. Layout quebrado e erro em cadeia.
- Coleta real contra o Google nao roda no ambiente da Muse: a
  rede bloqueia o Maps com erro de tunel, conferido com evidencia.
  Nao invente resultado nem caso real.
- Escolas: servidor de microdados do Inep fecha a conexao naquele
  ambiente, amostra real baixada ainda nao provada. Hospitais:
  amostra provada foi CNES Leitos 2025, arquivo 2026 deu 403.
- Hospedagem conferida em 2026-12-27: Render gratis sem cartao,
  512 MB, dorme apos 15 minutos e acorda em cerca de um minuto.
  Hugging Face exige plano pago para Docker em conta nova. Koyeb
  passou a pedir cartao e plano pago para conta nova.

## Criterio de pronto

1. Dentista, Savassi, Belo Horizonte, MG: apertar Fazer a consulta
   sem baixar nada e empresas reais aparecerem na area de escolha.
2. Selecionar uma e ela nascer no CRM, arrastando entre etapas.
3. Receita cruzando no mesmo cadastro, so ativa, MEI separado,
   divergencia visivel, CEP so no bastidor.
4. Bloqueio do Google mostra motivo na mesma pagina, sem vazio
   fingido, sem sair da pagina, voltar obvio.
5. Teste real renderizado passado antes de entregar, testes
   verdes com numeros, endereco ativo conferido na fonte no turno.
6. Andre testou na tela dele e disse que funciona. A palavra dele
   fecha. Se ele disser que nao funciona, volte ao passo 1.
