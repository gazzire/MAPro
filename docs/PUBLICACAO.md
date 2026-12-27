# Publicar o pacote mapro

O nome mapro foi conferido livre no índice de pacotes Python em 2026-12-26.
O pacote já está estruturado: pyproject.toml, licença MIT, documento e
comando de entrada mapro.

## Toque do dono da conta, uma vez só

Publicação sem chave guardada, pelo caminho de confiança entre o GitHub e o
índice de pacotes:

1. Criar conta no índice de pacotes Python e ligar a verificação em duas etapas.
2. Na conta, cadastrar o publicador de confiança: dono gazzire, repositório
   MAPro, fluxo publicar-pypi.yml, ambiente pypi.
3. No GitHub, criar a versão marcada v1.2.0 com as notas do CHANGELOG.md.
4. Publicar a versão: o fluxo monta o pacote e publica sozinho, sem chave
   em conversa, sem segredo guardado no repositório.

Limite declarado: a integração atual não tem permissão para subir arquivos
de fluxo do GitHub Actions, erro 403 conferido em 2026-12-26. O arquivo do
fluxo precisa entrar pelo toque do dono ou por permissão nova da integração.
