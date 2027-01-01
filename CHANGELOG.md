# Histórico

## Não publicado

- O painel financeiro recusa respostas inconsistentes por período, datas, faixas, contagens e valores em centavos antes de exibir os resultados.

- O painel cancela exportações CSV pendentes ao trocar de mês, iniciar outra exportação ou encerrar a sessão; o nome do arquivo identifica o mês consultado.

- A verificação e a restauração reconferem o conjunto e os metadados de todos os membros antes de publicar, recusando alterações detectáveis depois da leitura individual e removendo a recuperação temporária.

- A cópia offline recusa alterações detectáveis nos dois bancos de origem e seus arquivos WAL/journal antes de publicar, preservando os originais e eliminando a cópia temporária.

- O pacote local reconfere os metadados dos arquivos coletados antes de criar o ZIP, rejeitando alterações detectáveis em membros já lidos (DLL, assets-fonte e avisos NuGet).

- A restauração recusa destinos dentro do backup, inclusive por aliases, antes de criar diretórios.

- Diagnósticos de falhas do backup não exibem caminhos privados de bancos ou chaves.

- O formulário de lançamentos preserva novos rascunhos durante salvamentos pendentes e ignora envios repetidos.
- O pacote local recusa arquivos com múltiplos links físicos e alterações detectadas durante a leitura, inclusive divergência do manifesto de dependências durante o empacotamento.

## 1.1.0 – candidato local

- Escopo residencial por credencial individual ou identidade JWT RS256, com separação do legado `@local` e vínculos definidos no servidor.
- Audiência JWT exata (incluindo barra final); tokens compartilhados não são aceitos quando o modo JWT está habilitado.
- Inicialização recusa endpoints Kestrel configurados e não recarrega seus endereços de escuta dinamicamente.
- Regressões de isolamento, totais, recuperação após reinício e exclusão em cascata também verificadas no candidato extraído.

Sem publicação comercial, serviço fiscal, login próprio ou exposição externa.

## 1.0.1 – candidato local

- Empacotamento de publicação .NET com arquivos permitidos, hashes e inventário de dependências.
- Verificação automatizada de instalação limpa, autenticação e persistência após reinício.
- Orientações para separar código, bancos e backups e retornar à versão anterior.

Sem alteração de regras fiscais, sem publicação comercial ou exposição externa.
