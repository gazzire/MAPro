# MAPro

O arquivo principal se chama gleads.py por dentro, nome interno da primeira versão. A marca da ferramenta é MAPro.

Garimpo no Google Maps com o CRM dentro da própria ferramenta.

Uma ferramenta só: você faz o garimpo por nicho e cada empresa encontrada já
nasce automática no funil dela, com nota de oportunidade e o motivo da nota.
Sem planilha no meio, sem exportar para outro CRM, sem depender de site
nenhum. Tudo local, gratuito, sem chave paga.

## A localização e o nicho: estado, cidade, bairro e nicho

Os quatro são obrigatórios juntos, não pode separar. O garimpo é por nicho também: sem nicho preenchido, não começa, com aviso claro na tela. O nicho fica registrado em cada empresa e o funil filtra também por nicho. Bairro sozinho não situa ninguém, então primeiro
você se situa no estado e na cidade, e depois escolhe o bairro.

O foco principal é o bairro: ele é o recorte do garimpo. A coleta trabalha
fatiada por bairro, um bairro por vez, em vez de vir tudo bruto com muita
informação. Sem estado, cidade e bairro preenchidos, o garimpo não começa.

Para varrer vários bairros da mesma cidade, separe por vírgula no campo do
bairro, por exemplo: Savassi, Lourdes, Centro. Ela varre um depois do outro
e cada lote entra no funil marcado com seu bairro.

A busca no Google Maps é montada assim: nicho, bairro, cidade e estado.
Exemplo: clínica odontológica Savassi Belo Horizonte MG.

## Como ligar

Instalação gratuita, uma vez só, na pasta do projeto:

```
python3 -m venv .venv
.venv/bin/pip install playwright
.venv/bin/playwright install chromium
```

No Windows, troque .venv/bin por .venv\Scripts nos comandos.

Para ligar:

```
.venv/bin/python gleads.py
```

Depois abra no navegador: http://127.0.0.1:8765

Para desligar, aperte Ctrl+C no terminal.

Para carregar os dados de prova (empresas de exemplo, marcadas como prova):

```
python3 gleads.py prova
```

## Como fazer o primeiro garimpo

1. Preencha o estado, por exemplo MG.
2. Preencha a cidade, por exemplo Belo Horizonte.
3. Preencha o bairro, o recorte principal, por exemplo Savassi. Pode
   enfileirar vários com vírgula.
4. Preencha o nicho, o que procurar no bairro, por exemplo clínica odontológica. Estado, cidade, bairro e nicho são os quatro obrigatórios juntos.
5. Preencha o que você quer vender, por exemplo site e marketing para
   clínicas.
6. Aperte o botão de garimpar. Cada empresa encontrada entra sozinha no
   funil, na etapa Novo, já com nota e motivo.

Você pode filtrar o funil por estado, cidade e bairro nos campos de filtro.

## A tela visual: mapa de um lado, empresas do outro

O garimpo é bem visual. Do lado esquerdo fica o mapa do Google embutido,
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
- Progresso guardado: a tela mostra os últimos garimpos com coletadas,
  novas, repetidas e motivo de parada.

## Planilha só como escolha da pessoa

O fluxo continua direto para o CRM próprio, sem planilha no meio. No canto
da tela há um botão discreto, Baixar planilha, que baixa as empresas do
filtro atual em arquivo que abre no Excel, com os campos separados: nome,
telefone, WhatsApp, site, tem site ou não, Instagram, Facebook, e-mail,
avaliação, quantidade de avaliações, nota de oportunidade, motivos, estado,
cidade, bairro, etapa no funil e data da coleta. Quem decide baixar é a
pessoa. Nada é gerado automaticamente no caminho do garimpo.

## O melhor de cada ferramenta, o que já tem e o que fica para depois

Já tem nesta versão: grade e fila de bairros, modo rápido e detalhado,
e-mail e redes do site da empresa, sinal de sem site de verdade, nota de
oportunidade com motivo, progresso guardado e retomada, campos separados,
mensagem preparada com revisão manual, histórico e próxima ação, trava
contra repetido e não abordar, mapa com contorno à esquerda e empresas à
direita, limite por hora e parada no CAPTCHA, planilha só por escolha.

Fica para depois, sem fingir que existe: amostra de site gerada com o nome
do negócio, agenda de retorno automática, coleta programada por horário,
sinal de quem já anuncia, leitura de horário de funcionamento e aplicativo
de celular. Foco só no Google: nada de raspagem de Instagram.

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

## Interface no GitHub Pages

A interface também vive em docs/index.html, para abrir no celular e no
computador pelo GitHub Pages. Quando o Pages estiver ligado nas
configurações do repositório, escolhendo a pasta docs do ramo main, o
endereço da interface é https://gazzire.github.io/MAPro/

## Licença

MIT, uso livre para todos. Veja o arquivo LICENSE.
