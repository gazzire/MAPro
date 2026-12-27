# Versões do MAPro

## 1.3.0, 2026-12-27

- Tela limpa com menu inteiro à esquerda, nicho em destaque, botão de consulta sempre visível e Web Scraping no lugar de garimpo.
- CEP só no bastidor, conferindo o bairro por dentro, sem campo para o usuário.
- Seleção manual: só o selecionado nasce no CRM, nunca lista automática.
- Arquitetura em módulos que se cruzam no mesmo cadastro: Google, Receita, bases oficiais, CRM, agenda e relatório.
- Escolas pelo Inep com o nome oficial do arquivo de 2025 conferido no portal.
- Pacote instalável mapro pronto para publicar sem chave guardada, pelo publicador de confiança.
- Google primeiro, Receita depois: erro de rede na consulta vira recado curto com evidência e o lote para guardado, sem travar; ligar com um comando só instala o que falta; Receita e CEP tentam de novo uma vez antes de desistir.

## 1.2.0, 2026-12-26

- Bases oficiais separadas e nunca misturadas: postos pela ANP com bandeira branca própria, escolas pelo Inep públicas e particulares, hospitais pelo CNES públicos, filantrópicos e particulares.
- Casamento do Google com a Receita por nome, endereço e telefone, com grau de confiança visível e confirmação quando a confiança é média ou baixa.
- Atualização das bases oficiais com um toque no aplicativo local, data da base na tela e aviso de base velha.
- Mensagem pronta por setor: posto bandeira branca, escola particular, hospital filantrópico e nicho geral, sempre rascunho para revisão manual.
- Primeiro uso em um minuto, abertura zerada guiando estado, cidade, bairro e nicho.
- Pacote instalável mapro com comando de entrada mapro, licença MIT.
- 153 testes passando, 0 falhando.
