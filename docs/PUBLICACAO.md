# Publicar o pacote mapro

Nome conferido livre no índice de pacotes Python em 2026-12-27: a consulta
ao pacote mapro respondeu 404, ou seja, ainda não existe pacote com esse
nome. Versão pronta: 1.3.0, licença MIT, comando de entrada mapro, notas
no CHANGELOG.md e fluxo de publicação em .github/workflows/publicar-pypi.yml.

## Toque do dono da conta, uma vez só, sem chave guardada

1. Criar conta em pypi.org e ligar a verificação em duas etapas.
2. Na conta, em Publishing, cadastrar o publicador de confiança pendente:
   projeto mapro, dono gazzire, repositório MAPro, fluxo publicar-pypi.yml,
   ambiente pypi.
3. No GitHub, em Releases, criar a versão v1.3.0 com as notas do
   CHANGELOG.md e publicar.
4. O fluxo monta o pacote e publica sozinho pelo caminho de confiança.
   Nenhuma chave em conversa, nenhum segredo guardado no repositório.

Depois de publicado, qualquer pessoa instala com: pip install mapro
e abre com o comando: mapro

## Se o fluxo não estiver no repositório

A integração atual não tem permissão para subir arquivos de fluxo, erro 403
conferido de novo em 2026-12-27. Nesse caso, o dono cria o arquivo
.github/workflows/publicar-pypi.yml no GitHub com este conteúdo:

```yaml
name: Publicar no índice de pacotes Python
on:
  release:
    types: [published]
jobs:
  publicar:
    runs-on: ubuntu-latest
    environment: pypi
    permissions:
      id-token: write
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install build
      - run: python -m build
      - uses: pypa/gh-action-pypi-publish@release/v1
```
