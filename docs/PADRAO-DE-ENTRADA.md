# Padrão de entrada do MAPro

Leitura completa feita em 2026-12-27 dos documentos principais de três ferramentas.

## gosom/google-maps-scraper
Entrega executável único por sistema nas versões publicadas, sem exigir a linguagem instalada. No Windows é um arquivo executável. Rodando sem argumentos, abre a tela local no navegador. Também tem comando, Docker e agente. A primeira execução baixa o navegador de coleta.

## matheusmongarde/garimpo
Entrega sistema local completo: baixar o código, instalar dependências, rodar a instalação guiada e subir tudo com um comando. Depois a pessoa abre a tela local e entra. Funciona, mas pede comandos e instalação antes do uso.

## ozhehkovski/geoleadscraper
Entrega extensão de navegador: baixar o pacote pronto, extrair, abrir a página de extensões, ligar o modo desenvolvedor e carregar a pasta. Depois usa dentro do Google Maps e exporta. A instalação é o caminho recusado pelo André.

## Padrão adotado no MAPro
O padrão do gosom, com a tela local do garimpo: um arquivo só no Windows, baixar e clicar duas vezes. Ele instala o que falta, liga o coletor e volta para a página consultar. Sem compactado, sem extrair, sem lista de arquivos e sem comandos para o usuário.
