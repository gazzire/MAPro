# MAPro - Web Scraping

<a href="README.md"><img src="https://img.shields.io/badge/Read%20in-English-1f6feb?style=for-the-badge" alt="Read in English"></a>

Web Scraping de empresas no Google Maps por estado, cidade, bairro e nicho, com CRM próprio: o resultado fica na área de escolha e só o selecionado nasce no funil da ferramenta.

[![Usar agora](https://img.shields.io/badge/Usar%20agora-abrir%20o%20MAPro-2ea44f?style=for-the-badge)](https://mapro.gazire.com.br/)

Endereço para entrar e já usar, sem instalar nada: https://mapro.gazire.com.br/

![Tela visual do MAPro: mapa com o contorno do bairro à esquerda e empresas com a informação separada à direita](prova-mapa.png)

## Tenha o seu

Cada usuário com o seu MAPro, pelo próprio GitHub:

1. Abra https://github.com/gazzire/MAPro
2. Aperte **Fork** para copiar o MAPro para a sua própria conta do GitHub.
3. No seu repositório, em configurações, ligue o **Pages** no ramo **main**, pasta **docs**.
4. Apague o arquivo **docs/CNAME** da sua cópia: ele guarda o endereço do autor.
5. O seu endereço fica **usuario.github.io/MAPro**, com o seu nome de usuário no lugar de usuario.

Cada pessoa tem a própria cópia e os próprios dados, guardados no navegador e na máquina dela, sem conta no MAPro e sem misturar com os dados de ninguém.

## Como funciona

Prioridade: primeiro o Google, depois a Receita. Você preenche estado, cidade, bairro e nicho, os quatro obrigatórios juntos, e o MAPro consulta o Google Maps um bairro por vez. O resultado fica na área de escolha e só o selecionado nasce no CRM da própria ferramenta. Depois, a Receita cruza no mesmo cadastro. Sem planilha no meio: planilha só pelo botão Baixar planilha, quando a pessoa quiser.

O arquivo principal se chama gleads.py por dentro, nome interno da primeira versão. A marca da ferramenta é MAPro.

## A localização e o nicho: estado, cidade, bairro e nicho

Os quatro são obrigatórios juntos, não pode separar. A consulta é por nicho também: sem nicho preenchido, não começa, com aviso claro na tela. O nicho fica registrado em cada empresa e o funil filtra também por nicho. Bairro sozinho não situa ninguém, então primeiro
você se situa no estado e na cidade, e depois escolhe o bairro.

O foco principal é o bairro: ele é o recorte da consulta. A coleta trabalha
fatiada por bairro, um bairro por vez, em vez de vir tudo bruto com muita
informação. Sem estado, cidade e bairro preenchidos, a consulta não começa.

Para varrer vários bairros da mesma cidade, separe por vírgula no campo do
bairro, por exemplo: Savassi, Lourdes, Centro. Ela varre um depois do outro
e cada lote entra no funil marcado com seu bairro.

A escolha é em cascata: colocou o estado, aparecem as cidades dele pelo
IBGE; escolheu a cidade, aparecem os bairros conhecidos dela pelo
OpenStreetMap, com campo livre para bairro fora da lista, sem travar.
Trocar o estado limpa cidade e bairro, trocar a cidade limpa o bairro.
As listas ficam guardadas no navegador para não buscar toda hora.

CEP é bastidor, sem campo para o usuário. Ele confere o lugar da empresa
por dentro: na Receita existe bairro com nome errado, então quando o
bairro da Receita diverge do bairro do CEP, o cartão mostra os dois com
rótulo e trabalha com o bairro do CEP, sem apagar o da Receita. Empresa
sem CEP ou CEP não achado fica marcada lugar não conferido.

A lista de empresas, os cartões e o CRM mandam na tela. O mapa é apoio
menor e recolhível, fora do caminho principal, e só carrega quando a
pessoa abre o apoio. O contorno do bairro continua lá para quem quiser.

A busca no Google Maps é montada assim: nicho, bairro, cidade e estado.
Exemplo: clínica odontológica Savassi Belo Horizonte MG.

## Como ligar

Um comando só, na pasta do projeto. Ele instala o que falta, grátis, e
liga a tela local com o coletor do Google:

Linux:

```
bash ligar.sh
```

Windows: clique duas vezes em `ligar.bat`.

Depois abra no navegador: http://127.0.0.1:8765

Para desligar, aperte Ctrl+C no terminal.

Para carregar os dados de prova (empresas de exemplo, marcadas como prova):

```
python3 gleads.py prova
```

## Como fazer a primeira consulta

1. Preencha o estado, por exemplo MG.
2. Preencha a cidade, por exemplo Belo Horizonte.
3. Preencha o bairro, o recorte principal, por exemplo Savassi. Pode
   enfileirar vários com vírgula.
4. Preencha o nicho, o que procurar no bairro, por exemplo clínica odontológica. Estado, cidade, bairro e nicho são os quatro obrigatórios juntos.
5. Preencha o que você quer vender, por exemplo site e marketing para
   clínicas.
6. Aperte o botão Fazer a consulta. Cada empresa encontrada entra sozinha no
   funil, na etapa Novo, já com nota e motivo.

Você pode filtrar o funil por estado, cidade e bairro nos campos de filtro.

As mensagens prontas não levam o nome de ninguém. Escreva o seu uma vez em **Como você se apresenta**, junto dos modelos de mensagem.

Nenhum endereço de coletor vem de fábrica. Cada pessoa cria o seu (`docs/SERVIDOR.md`) e cola o endereço na página, uma vez em cada navegador.

## A tela visual: mapa de um lado, empresas do outro

A consulta é bem visual. Do lado esquerdo fica o mapa do Google embutido,
sem chave paga, buscando bairro, cidade e estado. É essa busca que faz o
Google desenhar o contorno do bairro quando ele reconhece o bairro como
lugar.

Limite honesto do contorno: sem chave paga, o contorno não é garantido em
todo bairro. Se o Google não reconhecer aquele bairro como lugar, o mapa
mostra a região do bairro do mesmo jeito, só sem a linha do contorno. A
própria tela declara isso embaixo do mapa, sem fingir.

Do lado direito ficam as empresas do bairro, cada uma com a informação
separada em blocos claros e rotulados, que é o mais importante:

- Site: tem, com o endereço tocável, ou não tem, ou só rede social, que
  não conta como site.
- Telefone.
- WhatsApp: sim quando o telefone é celular, com link para abrir conversa
  manual. Nunca disparo automático.
- Mídia social: Instagram, Facebook e outras achadas, ou não achado.
- E-mail, ou não achado.
- Avaliação com a quantidade de avaliações.
- Nota de oportunidade com os motivos.
- Etapa no funil e marcação de não abordar, quando houver.

Clicar numa empresa da direita destaca o cartão e aponta o mapa para ela,
pelo endereço dela.

## O funil

Etapas: Novo, Qualificado, Abordado, Respondeu, Reunião, Cliente, Descartado.

Cada cartão guarda: nome, telefone, site, e-mail e Instagram quando achados,
endereço, categoria, avaliação, quantidade de avaliações, estado, cidade,
bairro, nicho, origem, data da coleta, nota de oportunidade, motivo da nota,
próxima ação, mensagem de abordagem preparada e histórico completo.

A nota vai de 0 a 100 e o motivo fica visível no cartão: sem site de verdade
(Instagram, Facebook, Linktree e WhatsApp não contam como site), avaliação
fraca, poucas avaliações, sem Instagram achado e celular para WhatsApp.

Repetido não entra duas vezes: antes de criar o cartão, ela confere pelo
código do lugar no Maps e pelo telefone. Se a empresa já existe, só registra
no histórico que ela apareceu de novo.

Quem pediu para não ser abordado fica marcado como não abordar e sai de
qualquer lista de abordagem.

A mensagem de abordagem vem preparada em cada cartão, mas só sai depois da
sua revisão manual. Não existe disparo automático nem WhatsApp em massa.

## O coletor: robô local, navegador de verdade, um bairro por vez

O desenho aprovado é o usual das ferramentas do raio x, com o risco cortado
onde dá:

- Navegador real e visível por padrão, deslogado, sem entrar em conta
  Google. Não há conta em risco.
- Um bairro por vez, com fila de bairros um depois do outro.
- Limite por hora baixo por padrão: 60 fichas abertas por hora. Para mudar,
  defina MAPRO_LIMITE_HORA antes de ligar. Atingiu o limite, o lote para,
  o que já entrou fica guardado e rodar de novo retoma sem rebuscar quem
  já está no funil.
- Pausa de ritmo humano entre uma ficha e outra.
- CAPTCHA ou tela de bloqueio: para na hora, mostra a janela, registra o
  motivo no lote e espera a pessoa. Nunca contorna, nunca usa disfarce
  anti-robô, endereço rotativo ou conta falsa.
- Empresa já conhecida pelo código do lugar não é rebuscada.
- Só os campos necessários: nome, telefone, site, endereço, categoria,
  avaliação, quantidade de avaliações e link do lugar. Nada de avaliação
  escrita em massa nem foto.
- Modo rápido lê só a lista de resultados. Modo detalhado abre cada ficha
  e ainda visita o site da empresa para achar e-mail, Instagram e Facebook.
- Progresso guardado: a tela mostra as últimas consultas com coletadas,
  novas, repetidas e motivo de parada.

## Planilha só como escolha da pessoa

O fluxo continua direto para o CRM próprio, sem planilha no meio. No canto
da tela há um botão discreto, Baixar planilha, que baixa as empresas do
filtro atual em arquivo que abre no Excel, com os campos separados: nome,
telefone, WhatsApp, site, tem site ou não, Instagram, Facebook, e-mail,
avaliação, quantidade de avaliações, nota de oportunidade, motivos, estado,
cidade, bairro, etapa no funil e data da coleta. Quem decide baixar é a
pessoa. Nada é gerado automaticamente no caminho da consulta.

## O melhor de cada ferramenta, o que já tem e o que fica para depois

Já tem nesta versão: grade e fila de bairros, modo rápido e detalhado,
e-mail e redes do site da empresa, sinal de sem site de verdade, nota de
oportunidade com motivo, progresso guardado e retomada, campos separados,
mensagem preparada com revisão manual, histórico e próxima ação, trava
contra repetido e não abordar, mapa com contorno à esquerda e empresas à
direita, limite por hora e parada no CAPTCHA, planilha só por escolha.

Fica para depois, sem fingir que existe: amostra de site gerada com o nome
do negócio, coleta programada por horário e aplicativo de celular.
Foco só no Google: nada de raspagem de Instagram.

## Limites honestos

- Raspar o Google Maps pode ir contra os termos do Google. Não existe
  promessa de risco zero em nenhum desenho que pegue dado do Google em
  lote. Este desenho fica no uso mais leve e mais comum: deslogado, um
  bairro por vez, limite baixo, pausa humana e parada no CAPTCHA. O risco
  que sobra é bloqueio temporário do endereço de internet, que se resolve
  esperando e diminuindo o lote.
- Neste ambiente de construção, o Playwright e o Chromium gratuitos foram
  instalados e a janela do navegador abriu, mas a rede daqui bloqueou a
  navegação direta ao Google Maps. A leitura de ficha foi provada com
  página de prova salva localmente e o fluxo completo com dados de prova.
  Na máquina do André, com a instalação acima, o coletor liga de verdade.
- Telefone e e-mail de empresa são dados pessoais pela LGPD: use só para
  abordagem comercial legítima, respeite quem pedir para sair e guarde a
  origem e a data de cada coleta, como o cartão já faz.
- Os dados ficam num arquivo local, gleads.db, na pasta do projeto. Faça
  cópia desse arquivo para guardar seu funil.

## Arquivos

- gleads.py: a ferramenta inteira, coleta, conferência, nota, CRM e tela.
- testes.py: testes automatizados. Rodar com python3 testes.py.
- gerar_prova.py: gera a imagem prova.png a partir dos dados do banco.
- prova.png: imagem do funil com os dados de prova.
- gerar_prova_mapa.py: gera a imagem prova-mapa.png, desenho da tela
  visual a partir dos dados do banco.
- prova-mapa.png: desenho da tela visual, mapa à esquerda e empresas com
  a informação separada à direita. É desenho a partir dos dados, não é
  foto de navegador nem do Google Maps.
- gleads.db: o banco local com as empresas, o histórico e os lotes.
- prova_ficha.html: página de prova de uma ficha, usada nos testes de leitura.
- requirements.txt: a única dependência, Playwright, gratuita.
- ligar.sh e ligar.bat: instalação com um comando e ligação da tela local.
- docs/index.html: interface ativa para o GitHub Pages, celular e computador.

## Interface no GitHub Pages

A interface também vive em docs/index.html, para abrir no celular e no
computador pelo GitHub Pages. Quando o Pages estiver ligado nas
configurações do repositório, escolhendo a pasta docs do ramo main, o
endereço da interface é https://mapro.gazire.com.br/

## Licença

MIT, uso livre para todos. Veja o arquivo LICENSE.

## Tenha o seu MAPro

Cada usuário com o seu, pelo próprio GitHub:

1. Abra https://github.com/gazzire/MAPro
2. Aperte Fork para copiar o MAPro para a sua própria conta do GitHub.
3. No seu repositório, em configurações, ligue o Pages no ramo main, pasta docs.
4. Apague o arquivo docs/CNAME da sua cópia: ele guarda o endereço do autor.
5. O seu endereço fica usuario.github.io/MAPro, com o seu nome de usuário no lugar de usuario.

Cada pessoa tem a própria cópia, os próprios dados guardados no navegador e
na máquina dela, sem conta no MAPro e sem misturar com os dados de ninguém.

## Instalação com um comando

Na pasta do projeto, um comando só instala o que falta, uma vez, e liga:

- Linux: `bash ligar.sh`
- Windows: clique duas vezes em `ligar.bat`, ou rode `ligar.bat` no terminal.

Depois abra http://127.0.0.1:8765 no navegador. Ctrl+C desliga.

## Tudo que o usuário tem no MAPro completo

- Web Scraping por estado, cidade, bairro e nicho obrigatórios juntos, fila de
  bairros, modo rápido e detalhado, robô local deslogado, limite por hora,
  pausa humana, parada no CAPTCHA e progresso guardado com retomada.
- Mapa com contorno do bairro à esquerda e empresas à direita, informação
  separada em blocos: site, telefone, WhatsApp, mídia social, e-mail,
  avaliação, nota de oportunidade com motivos, horário de funcionamento e
  sinal de quem anuncia quando a ficha mostra, sem inventar dado.
- CRM próprio com funil completo, histórico, próxima ação, etiquetas e
  responsável por empresa, com filtro.
- Agenda de retorno: próxima ação com data, lista de atrasadas, de hoje e
  das próximas, com aviso na tela.
- Busca por nome e telefone e filtros combinados por estado, cidade, bairro,
  nicho, etapa, sem site, só rede social, tem site, avaliação, nota, etiqueta
  e responsável.
- Importação de lista existente em arquivo de planilha texto, sem duplicar
  pela trava de código do lugar e telefone.
- Cópia de segurança dos dados com um toque, baixar e restaurar.
- Relatório simples: empresas por bairro e nicho, sem site, abordadas,
  responderam, viraram cliente e o bairro que mais rende.
- Mensagem preparada por nicho, com modelos editáveis guardados, sempre para
  revisão manual. Nenhum disparo automático.
- Botão Baixar planilha no canto, só quando a pessoa quiser.
- Ajuda dentro da tela, letras grandes e modo claro ou escuro.
- Atualização avisada: conferência de versão nova no repositório quando
  houver rede, sem baixar nada sozinho.
- Tudo local e grátis, sem conta no MAPro e sem chave paga. Foco só no
  Google, nada de raspagem de Instagram.

## CNPJ na Receita, dentro do cartão

No **Ver tudo** de cada empresa, informe o CNPJ e aperte **Consultar na Receita**. A consulta é gratuita, sem chave, na BrasilAPI, que serve os dados abertos de CNPJ da Receita Federal. O cartão separa as fontes lado a lado: **Google, a vitrine do cliente**, com nome que o cliente vê, avaliação, horário, site, telefone e endereço da ficha; e **Receita Federal, o oficial**, com razão social, nome fantasia, situação, atividade, abertura, porte, endereço e contato oficiais. Divergência entre os dois aparece sinalizada, sem misturar as fontes. Nenhum dado de sócio nem CPF é mostrado.

Regra da casa: **só entra empresa ativa**. Situação diferente de ativa, baixada, inapta, suspensa ou nula, sai do funil e da lista de abordagem e fica numa lista separada de fora por situação, com o motivo. Empresa ainda sem CNPJ consultado entra marcada como situação não conferida.

A consulta também separa **MEI** de **empresa de outro porte**: selo discreto no cartão, filtro por porte e contagem separada no relatório, junto de ainda não conferido.

## Sinais na frente do cartão

Sem abrir o Ver tudo, cada cartão mostra quatro sinais: **Instagram**, **WhatsApp**, **site** e **pontuação** de oportunidade com motivo curto. Tem aparece em verde com certo, não tem em vermelho contido riscado. Instagram, Facebook e Linktree continuam não contando como site. Os filtros combinam tem ou não tem Instagram, WhatsApp e site, porte MEI ou empresa e pontuação mínima, junto dos demais.

## Aplicativo completo, o que tem e o limite honesto

Consultar por estado, cidade, bairro e nicho, enxergar no mapa com empresas separadas, qualificar com Google e Receita lado a lado, só empresa ativa no funil, MEI separado de empresa, vender com mensagem preparada para revisão manual, organizar no CRM arrastando, agenda de retorno, relatório, importar lista, cópia de segurança, ajuda na tela e cada usuário com o seu pelo Fork, sem servidor e sem custo.

Limites: a coleta de verdade no Google roda no aplicativo local, na máquina da pessoa, com navegador de verdade, um bairro por vez e parada no CAPTCHA. A página do GitHub guarda os dados no navegador da pessoa e consulta o CNPJ na fonte gratuita. Nada disso foi prometido além do que os testes provam.

## Seus dados ficam só com você

Na página, empresas, etapas do CRM, CNPJ consultado, etiquetas, responsável, próxima ação, histórico, tema e consulta montada ficam guardados no navegador daquela pessoa e voltam ao reabrir, sem conta e sem servidor recebendo dado. No aplicativo local, tudo fica no banco da máquina dela. Cada um com os seus dados, ninguém vê nada de ninguém. Para levar para outro aparelho, baixe a cópia de segurança em Ferramentas e restaure lá.

## Bases oficiais, tudo separado

A aba **Bases oficiais** traz três listas separadas e nunca misturadas, cada uma com sua fonte oficial gratuita:

- **Postos de gasolina**, pela ANP, separados por bandeira, com **bandeira branca** como categoria própria, Vibra, Ipiranga, Raízen e outras bandeiras. Na Receita, a atividade é a 4731-8/00.
- **Escolas**, pelo Inep, Censo Escolar e Catálogo de Escolas, públicas e particulares separadas, municipal, estadual e federal dentro da pública, com etapa de ensino.
- **Hospitais**, pelo CNES do Ministério da Saúde, públicos, filantrópicos e particulares separados, com leitos e UTI.

A base nacional é grande demais para a página do GitHub. O desenho é simples: o aplicativo local baixa a fonte oficial, fatia por estado e cidade e guarda local, só com você. A página do GitHub importa o arquivo fatiado que a pessoa baixar e trabalha igual, com instrução curta dentro da aba.

Item de base oficial selecionado entra no CRM próprio, nasce no funil com fonte rotulada, Google de um lado e Receita do outro quando consultar o CNPJ, sinais de Instagram, WhatsApp, site e pontuação na frente, e marca de **está na base oficial e não está no Google** quando não há ficha ligada. MEI continua separado de empresa e só entra ativa.

Fontes: [ANP, revendedores de combustíveis](https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/dados-cadastrais-dos-revendedores-varejistas-de-combustiveis-automotivos), [Inep, Catálogo de Escolas](https://www.gov.br/inep/pt-br/acesso-a-informacao/dados-abertos/inep-data/catalogo-de-escolas) e [CNES, dados abertos do SUS](https://dadosabertos.saude.gov.br/dataset?tags=CNES). Se uma fonte não responder, o MAPro declara o limite e o caminho de importação do arquivo continua funcionando.

## Pacote instalável

O MAPro também é pacote Python, nome `mapro`, conferido livre no índice de
pacotes em 2026-12-26. Depois da publicação pelo dono da conta:

```bash
pip install mapro
mapro
```

O comando `mapro` abre o aplicativo local. O coletor do navegador é
opcional: `pip install "mapro[coletor]"` e depois
`playwright install chromium`. O caminho de publicação, sem chave guardada,
está em `docs/PUBLICACAO.md`.

## Ideia e caminho

A ideia do MAPro, registrada para quem chegar: Web Scraping por estado, cidade, bairro e nicho, com CRM dentro da própria ferramenta, Google e Receita lado a lado no cartão, só empresa ativa, MEI separado de empresa, sinais de Instagram, WhatsApp, site e pontuação na frente, planilha só pelo botão e cada usuário com os seus dados, ninguém vê nada de ninguém. Por cima disso, as bases oficiais separadas: postos pela ANP com bandeira branca como categoria própria, escolas pelo Inep públicas e particulares, hospitais pelo CNES públicos, filantrópicos e particulares.

O caminho, de 1 a 6, com o estado de cada item:

1. Primeira consulta real contra o Google: caminho pronto, robô local deslogado, um bairro por vez e parada no CAPTCHA. Falta a escolha de estado, cidade, bairro e nicho e a máquina de quem vai coletar.
2. Casar Google com Receita sozinho, por nome, endereço e telefone, com grau de confiança visível e confirmação da pessoa quando a confiança for baixa ou média: feito, sem inventar casamento.
3. Atualização das bases oficiais com um toque no aplicativo local, data da base na tela e aviso quando estiver velha: feito.
4. Mensagem pronta por setor, posto bandeira branca, escola particular, hospital filantrópico e nicho geral, sempre rascunho para revisão manual: feito.
5. Primeiro uso em um minuto, abertura zerada guiando estado, cidade, bairro e nicho em passos curtos até o primeiro resultado: feito.
6. Caso real de uso, com resultado medido: depende do item 1 e do caso de quem usar. Nenhum caso nem resultado inventado aqui.

## Arquitetura, sem ilha

O aplicativo local é separado em módulos claros que se cruzam: `mapro_regras.py`
com as regras puras, site de verdade, celular, CNPJ, CEP interno e nota;
`mapro_fontes.py` com IBGE, OpenStreetMap e ViaCEP; e `gleads.py` com coleta,
CRM, bases oficiais e tela. Google, Receita, bases oficiais, CRM, agenda e
relatório leem e escrevem no mesmo cadastro da empresa: achada num lado, ela
aparece enriquecida no outro, e divergência continua sinal visível. A página e
o aplicativo local seguem as mesmas regras, conferidas por teste de fonte única.
