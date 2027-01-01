# Servidor coletor do MAPro

Padrao omkarcloud: a pessoa nao baixa nada. Aperta **Fazer a consulta**
na pagina, o servidor coleta no Google por tras e as empresas aparecem
na area de escolha. Selecao manual entra no CRM, que fica no navegador
da pessoa.

## Hospedagem gratuita conferida em 2026-12-27

Render, servico web gratis, sem cartao para o plano gratis: 512 MB de
memoria, dorme depois de 15 minutos sem uso e acorda na consulta
seguinte, levando cerca de um minuto. A pagina espera acordar.
Hugging Face nao serve mais para conta gratis nova com Docker e o
Koyeb passou a pedir cartao e plano pago para conta nova, conferidos
na mesma data.

## Toque do dono, uma vez so

1. Criar conta no Render entrando com o GitHub.
2. New, Blueprint, escolher o repositorio da sua copia do MAPro.
3. Confirmar o servico `mapro-coletor` no plano Free e aplicar.
4. Esperar ficar Live e copiar o endereco que o Render mostrar.
5. Na pagina, apertar **Fazer a consulta**, colar o endereco e guardar.
   Nenhum endereco vem de fabrica: cada pessoa cola o seu, em cada
   navegador que usar.

O coletor so atende a pagina do proprio dono (`SEUUSUARIO.github.io`).
Para usar a sua pagina em outro endereco, criar no Render a variavel
`MAPRO_ORIGENS` com esse endereco.

Sem chave guardada, sem segredo em conversa. Cada usuario com a sua
copia sobe o seu servidor do mesmo jeito, no endereco dele.

## Limites honestos

Um bairro por vez, 60 fichas por hora, 6 consultas por hora no
servidor, uma coleta de cada vez. Bloqueio ou CAPTCHA do Google para
na hora e a pagina mostra o motivo, sem vazio fingido. O servidor nao
guarda dado de ninguem: o banco de cada consulta morre no pedido.
