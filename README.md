# Auxiliar PJ

**Navegação** · [Funcionalidades](#funcionalidades) · [Tecnologias e arquitetura](#tecnologias-e-arquitetura) · [Executar localmente](#executar-localmente) · [Código e estudo](docs/ENGENHARIA_REVERSA.md)

Sistema local de gestão financeira para profissionais PJ, freelancers e pequenas empresas, com um módulo legado de controle residencial.

[![CI](https://github.com/juniordev830/auxiliar-NF-pj/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/juniordev830/auxiliar-NF-pj/actions/workflows/ci.yml)

> **Status:** protótipo em desenvolvimento, restrito ao computador local. Use dados fictícios. Não emite notas fiscais (NFS-e/NF-e), não calcula tributos e não está pronto para produção.

## Funcionalidades

| Módulo | Recursos atuais |
| --- | --- |
| Financeiro PJ | Receitas e despesas, categoria, cliente/fornecedor por lançamento, competência, vencimento e pagamento |
| Painel web | Resumo mensal, saldo previsto e realizado, filtro por status, paginação, registro e reabertura de pagamento, edição de lançamento, encerramento da sessão local, exportação CSV |
| Residencial | API para cadastro e exclusão de pessoas, transações, filtros e totais gerais e mensais |
| Relatórios | Conversão de CSV ou XLSX em HTML com indicadores e gráficos |
| Cliente Swift | Terminal experimental somente leitura para a API residencial |

### Detalhamento das funcionalidades

#### Gestão financeira PJ

- Cadastro de receitas e despesas com descrição, categoria, contraparte, competência, vencimento e data de pagamento.
- Controle dos estados PAGO, PENDENTE e ATRASADO.
- Duplicação de lançamentos para reaproveitar os dados e iniciar uma nova competência.
- Edição de lançamentos e exclusão lógica.
- Consulta do histórico de alterações.
- Paginação e filtros por ano, mês, tipo e status.
- Resumo mensal com saldo previsto, saldo realizado, valores a receber e a pagar.
- Consultas por API do [fluxo de caixa realizado pela data de pagamento](docs/FLUXO_CAIXA.md) e das [contas a vencer por data de referência](docs/CONTAS_A_VENCER.md), independentemente da competência.
- Registro e reabertura de pagamentos.
- Exportação dos lançamentos em CSV do mês selecionado, com mês no nome do arquivo. Alterar o período, iniciar outra exportação ou encerrar a sessão cancela o download pendente; arquivos já baixados continuam no dispositivo.

#### Painel web

- Interface em HTML, CSS e JavaScript nativos.
- Painéis financeiro e histórico.
- Filtros, paginação e consulta de vencimentos atrasados.
- Acesso ao painel pela própria API, sem Node.js, React ou Vite.
- Sessão mantida apenas na memória do navegador.
- Encerramento automático após 15 minutos sem requisições.

#### Segurança e credenciais

- Serviço restrito ao endereço local `127.0.0.1:5000`.
- Token separado para leitura e token separado para administração.
- Suporte a credenciais individuais com papel `read` ou `admin` e data de validade.
- Revogação de credenciais individuais.
- Retorno `401` para token ausente ou inválido e `403` para operações sem autorização.
- Banco separado opcional para preservar revogações ao recuperar backups antigos.

#### Módulo residencial legado

- Cadastro e exclusão de pessoas.
- Cadastro de receitas e despesas domésticas.
- Associação de transações a pessoas.
- Filtros por tipo, pessoa e período.
- Totais gerais, mensais e por pessoa.
- Exclusão em cascata da pessoa e de suas transações.
- API separada do módulo financeiro PJ.

#### Relatórios

- Conversão de CSV ou XLSX em relatório HTML.
- Indicadores financeiros e gráficos.
- Geração de relatório a partir do CSV exportado pelo painel.
- Validação de registros e frações inválidas de centavo.
- Cálculos inteiros em centavos para evitar divergências entre valores exibidos e persistidos.

#### Persistência e operação

- Bancos SQLite independentes para os módulos PJ e residencial.
- Migração automática do esquema na inicialização.
- Backup manual e recuperação em destino separado; a cópia offline aborta em caso de bloqueio SQLite ou alteração detectável nos bancos de origem e arquivos WAL/journal, sem publicar o destino.
- Criptografia AES-256-GCM obrigatória para novos backups; a chave deve ser guardada separadamente.
- Scripts de diagnóstico e inicialização no Windows.
- Testes em C#, Python e Swift.
- Pipelines de compilação e testes no GitHub Actions.

> O projeto é um protótipo local: não emite notas fiscais, não calcula tributos, não integra contas bancárias e não está preparado para produção.

Na lista do painel PJ, use **Duplicar** para reaproveitar a descrição, o tipo, a categoria, o cliente ou fornecedor e o valor de um lançamento. A cópia abre com a competência de hoje e com vencimento e pagamento em branco. Revise os campos e clique em **Salvar lançamento** para criar o novo registro. A exclusão lógica e a consulta do histórico estão disponíveis pela API. O histórico registra alterações após a migração. O módulo residencial não possui interface web própria.

## Candidato de distribuição local (1.1.0)

O [guia de instalação local](docs/INSTALACAO_LOCAL.md) descreve como criar e conferir
um ZIP determinístico a partir de duas publicações .NET 8, extrair e executar
sem misturar código com bancos de dados. O pacote contém somente os arquivos
previstos pelo manifesto de execução e assets web (todos os membros declarados são obrigatórios), além dos avisos e inventário
de dependências. O empacotador rejeita mudanças detectadas na origem durante a
leitura ou divergência do manifesto de dependências entre a inspeção e a coleta.
Antes de criar o ZIP, reconfere os metadados de todos os inputs coletados, inclusive
assets-fonte e avisos NuGet, recusando alterações detectáveis em membros já lidos.
A verificação é pontual, não uma captura transacional: use diretórios estáveis.
O CI valida instalação isolada, autenticação (incluindo JWT residencial com emissor de teste) e persistência.
Não é uma distribuição comercial aprovada: dados financeiros ativos não são
criptografados, e os direitos de redistribuição dos componentes precisam de revisão.
Consulte [histórico](CHANGELOG.md) e instruções de backup/retorno antes de atualizar.

## Tecnologias e arquitetura

- C# / .NET 8, ASP.NET Core Minimal APIs e Entity Framework Core 8.
- SQLite: bancos separados para PJ e residencial.
- HTML, CSS e JavaScript nativos, servidos pela própria API; não é necessário Node.js, React ou Vite.
- TypeScript para os utilitários de painel; a compilação gera os JavaScript consumidos pelo navegador.
- Python, Pandas, openpyxl, Matplotlib e pytest para relatórios.
- Swift 5.9+ para o cliente de terminal opcional.
- GitHub Actions para compilação, auditoria de dependências e testes.

### Mapa da arquitetura local

```mermaid
flowchart TD
  subgraph U["Interfaces"]
    W("Painéis PJ<br/>Sessão, rascunhos, exportação cancelável<br/>e conciliação da resposta · wwwroot")
    S("CLI residencial<br/>swift-client")
  end
  subgraph P["Servidor local .NET 8"]
    A("Autenticação e rotas<br/>Program.cs")
    L("Tokens locais / individuais<br/>PJ/ApiCredentials.cs")
    J("JWT residencial opcional<br/>Data/ResidentialIdentity.cs")
    PJ("Gestão PJ e histórico<br/>PJ/AuxiliarPjEndpoints.cs")
    C("Fluxo de caixa e contas<br/>PJ/*Endpoints.cs")
    R("API residencial<br/>Program.cs")
    H("Filtro de residência<br/>Data/ControladorGastosContext.cs")
  end
  subgraph D["Persistência e resultados"]
    PD[("SQLite PJ")]
    RD[("SQLite residencial")]
    CSV("CSV")
    PY("Relatório HTML<br/>relatorios")
    B("Backup AES-GCM<br/>cópia limitada; origem revalidada; restauração externa · backup_sqlite.py")
    V("Verificação / recuperação<br/>membros exatos, sem links físicos múltiplos e integridade")
  end
  subgraph PKG["Distribuição local (sem os bancos)"]
    PUB("Publicação .NET e avisos NuGet")
    PK("Empacotador · completude, coleta e reconferência<br/>scripts/package_local.py")
    ZIP("ZIP local · inventário e SHA256SUMS")
    PUB -->|"inspeciona e coleta"| PK
    PK -->|"reconfere antes de criar o ZIP"| ZIP
  end
  W -->|"consulta e registra"| A
  S -->|"consulta"| A
  A -->|"modo local"| L
  A -->|"modo JWT exclusivo"| J
  L -->|"somente sem residência"| PJ
  L -->|"somente sem residência"| C
  L -->|"residência da credencial ou local"| R
  J -->|"vínculo do servidor"| R
  PJ -->|"lê e grava"| PD
  C -->|"agrega"| PD
  R -->|"escopo da requisição"| H
  H -->|"lê e grava"| RD
  PJ -->|"exporta mês"| CSV
  W -->|"baixa somente solicitação atual"| CSV
  CSV -->|"processa localmente"| PY
  PD -->|"cópia com API parada"| B
  RD -->|"cópia com API parada"| B
  B -->|"valida diretório e autentica"| V
  classDef c fill:#f1f3ff,stroke:#8b80ad,color:#222440
  classDef d fill:#e5f1e7,stroke:#72977b,color:#203925
  class W,S,A,L,J,PJ,C,R,H c
  class PD,RD,CSV,PY,B,V,PUB,PK,ZIP d
  style U fill:#e4e8fb,stroke:#9b8cba,color:#232642
  style P fill:#e4e8fb,stroke:#9b8cba,color:#232642
  style D fill:#e4e8fb,stroke:#9b8cba,color:#232642
  linkStyle default stroke:#51466e,stroke-width:2px
```

Implementação: [servidor e autenticação](ControladorGastos/Program.cs), [identidade JWT](ControladorGastos/Data/ResidentialIdentity.cs), [filtros residenciais](ControladorGastos/Data/ControladorGastosContext.cs), [endpoints PJ](ControladorGastos/PJ/AuxiliarPjEndpoints.cs), [fluxo de caixa](ControladorGastos/PJ/FluxoCaixaEndpoints.cs), [contas a vencer](ControladorGastos/PJ/ContasAVencerEndpoints.cs), [painel](ControladorGastos/wwwroot), [relatórios](relatorios) e [cliente Swift](swift-client).

### Histórico Git

```mermaid
%%{init: {
  "theme": "base",
  "themeVariables": {
    "git0": "#2563eb",
    "gitBranchLabel0": "#ffffff",
    "gitBranchLabel1": "#ffffff",
    "commitLabelColor": "#172554",
    "commitLabelBackground": "#dbeafe",
    "tagLabelColor": "#ffffff",
    "tagLabelBackground": "#2563eb",
    "tagLabelBorder": "#1d4ed8",
    "lineColor": "#64748b"
  }
}}%%
gitGraph
    commit id: "0ceb617" tag: "main · PR #68" type: HIGHLIGHT
```

## Executar localmente

Pré-requisitos: Git e SDK .NET 8. Python e Swift são necessários somente para seus módulos opcionais.

```bash
git clone https://github.com/juniordev830/auxiliar-NF-pj.git
cd auxiliar-NF-pj
dotnet restore ControladorGastos/ControladorGastos.csproj
```

### Windows (PowerShell 5.1 ou superior)

```powershell
$rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
$bytes = New-Object byte[] 32
$rng.GetBytes($bytes)
$env:GASTOS_READ_TOKEN = [Convert]::ToBase64String($bytes)
$rng.GetBytes($bytes)
$env:GASTOS_ADMIN_TOKEN = [Convert]::ToBase64String($bytes)
$rng.Dispose()
dotnet run --project ControladorGastos/ControladorGastos.csproj
```

### Linux/macOS (shell com OpenSSL)

```bash
export GASTOS_READ_TOKEN="$(openssl rand -hex 32)"
export GASTOS_ADMIN_TOKEN="$(openssl rand -hex 32)"
dotnet run --project ControladorGastos/ControladorGastos.csproj
```

Abra [http://127.0.0.1:5000/](http://127.0.0.1:5000/) e informe o token de administração para cadastrar lançamentos. Para consultar o token local, antes de iniciar o servidor use `$env:GASTOS_ADMIN_TOKEN` no PowerShell ou `printf '%s\n' "$GASTOS_ADMIN_TOKEN"` no shell, em terminal privado. Não compartilhe o valor. Mantenha o servidor em execução.

O endpoint [de saúde](http://127.0.0.1:5000/api/health) retorna `{"status":"ok"}` sem autenticação. Para diagnóstico no Windows, execute `scripts\diagnosticar-conexao.cmd` a partir da raiz em outro terminal.

### Atalho de inicialização e recuperação

No Windows, execute `scripts\\iniciar-local.cmd` a partir da raiz, em CMD ou PowerShell. O script verifica o SDK .NET 8, restaura dependências, gera tokens efêmeros e inicia a API sem alterar a política de execução do PowerShell. Consulte o [guia de recuperação](docs/BACKUP_E_RECUPERACAO.md) para fazer backup dos bancos antes de qualquer migração.

O guia explica como gerar a chave de 32 bytes e criar backups autenticados AES-256-GCM. Backups antigos sem criptografia só podem ser verificados ou restaurados com uma opção explícita de compatibilidade e não devem ser considerados autenticados. A recuperação ocorre em um destino novo, fora do diretório de backup (inclusive quando um caminho indireto aponta para ele), sem substituir os bancos originais. A verificação rejeita bancos com tabelas do outro domínio (residencial/PJ), mesmo que as tabelas esperadas estejam presentes, e manifestos com chaves JSON repetidas, campos inesperados ou estrutura inválida. Na criação, a contagem lógica de páginas SQLite (inclusive WAL) é comparada ao limite do formato, antes e durante a cópia incremental, e o tamanho do arquivo temporário é conferido antes de cifrar. A recusa não publica o destino; o limite não reserva espaço em disco. Os bancos legados em claro têm o mesmo limite por membro do formato criptografado (64 GiB menos 32 bytes), aplicado antes e durante a cópia. Os bancos de origem, a chave e os membros do backup não podem ter múltiplos links físicos. Trocas detectáveis do caminho ou alterações de metadados enquanto lemos a chave ou membros da cópia provocam recusa, antes de publicar o destino; isso não é uma garantia de snapshot atômico. Na verificação e na restauração, o conjunto de membros, a identidade e os metadados de todo o diretório são conferidos novamente imediatamente antes de publicar; alterações detectáveis em membros já lidos, inclusive inclusão de outro arquivo, provocam recusa e limpeza dos temporários. Mantenha a origem estável e privada durante a operação. O diretório deve conter exatamente os três membros esperados do formato escolhido; arquivos adicionais, inclusive cópias em claro ou chaves colocadas junto ao backup, são recusados sem imprimir seus nomes. As mensagens de falha de acesso ou integridade do utilitário de backup descrevem a operação sem imprimir caminhos de arquivos privados. Proteja o diretório recuperado, pois seus arquivos ficam em claro. A criptografia de backup não significa que os bancos ativos estejam criptografados. No Linux, o processo restringe a máscara de criação de arquivos antes de abrir o SQLite, evitando permissões de grupo/outros em novos bancos. Dados legados e ACLs Windows exigem configuração explícita; veja [instalação local](docs/INSTALACAO_LOCAL.md).

## API

Todas as rotas abaixo, exceto saúde, exigem o cabeçalho `Authorization: Bearer <token>`. O token leitor permite GET/HEAD; o administrador permite operações de escrita.

| Método | Rota | Descrição |
| --- | --- | --- |
| GET | /api/health | Disponibilidade |
| GET | /api/pj/resumo | Resumo por competência |
| GET | /api/pj/lancamentos | Listagem paginada e filtros |
| GET | /api/pj/lancamentos/{id} | Consultar lançamento ativo |
| GET | /api/pj/fluxo-caixa | Receitas, despesas e saldo pela data de pagamento |
| GET | /api/pj/contas-a-vencer | Valores a receber e pagar por faixa de vencimento |
| POST | /api/pj/lancamentos | Criar lançamento |
| PUT | /api/pj/lancamentos/{id}/pagamento | Registrar/reabrir pagamento |
| PUT | /api/pj/lancamentos/{id} | Editar lançamento |
| GET | /api/pj/lancamentos/{id}/historico | Histórico de alterações |
| DELETE | /api/pj/lancamentos/{id} | Exclusão lógica |
| GET | /api/pj/exportar.csv | Exportar lançamentos |
| GET | /api/pessoas | Listar pessoas |
| GET | /api/pessoas/{id} | Consultar uma pessoa |
| POST | /api/pessoas | Cadastrar pessoa |
| DELETE | /api/pessoas/{id} | Excluir pessoa e transações |
| GET | /api/transacoes | Listar transações residenciais |
| GET | /api/transacoes/{id} | Consultar uma transação residencial |
| POST | /api/transacoes | Criar transação residencial |
| GET | /api/transacoes/totais/mensal | Totais por mês |
| GET | /api/transacoes/totais/resumo | Totais gerais e por pessoa |

Os dois GETs por ID seguem o cabeçalho `Location` recebido ao criar o
registro. Eles aceitam a credencial de leitura ou de administração já
configurada, retornam os mesmos campos da listagem e respondem `404`
quando o ID não existe. A política de escrita não muda.

Consulte os parâmetros, regras e exemplos na [documentação técnica](DOCUMENTACAO.md) e os guias de [fluxo de caixa](docs/FLUXO_CAIXA.md) e [contas a vencer](docs/CONTAS_A_VENCER.md). Essas duas consultas exigem parâmetros explícitos e estão disponíveis pela API; o resumo da interface continua organizado por competência.

## Dados e segurança

A API escuta exclusivamente em `127.0.0.1:5000` e exige autenticação em todas as rotas `/api`, exceto `/api/health`. No modo local padrão, configure dois tokens compartilhados diferentes, com pelo menos 32 bytes UTF-8: um para leitura e outro para administração. Também é possível configurar [credenciais individuais com papel e validade](docs/API_PJ_AUDITORIA.md#credenciais-individuais); nesse modo, os tokens compartilhados deixam de ser aceitos. Para exigir esse modo mesmo se a lista de credenciais estiver vazia, use `GASTOS_REQUIRE_INDIVIDUAL_CREDENTIALS=true`.

Acesso ausente ou inválido retorna 401; um leitor tentando escrever recebe 403. O painel mantém o token apenas em memória e limpa a sessão local após 15 minutos sem requisições. Enquanto um lançamento está sendo salvo, novos envios do formulário são ignorados. Se o usuário começar ou modificar outro rascunho durante a espera, a resposta não apagará esse rascunho nem mudará o período selecionado. Respostas atrasadas de uma sessão anterior não alteram o formulário nem exibem erros na sessão seguinte; uma escrita já recebida pelo servidor pode ter sido concluída antes da troca de sessão. Sair do painel remove o token do navegador, mas não revoga a credencial no servidor. Com credenciais individuais, `POST /api/session/logout` revoga a credencial apresentada; para preservar a revogação após recuperar um banco financeiro antigo, configure um [banco de revogações separado](docs/API_PJ_AUDITORIA.md#revogações-fora-do-backup-financeiro). Os papéis `read` e `admin` ainda não restringem registros por empresa ou proprietário. Não publique a aplicação na internet nem use dados financeiros reais nesta fase.

Os bancos `controlador-gastos.db` e `auxiliar-pj.db` são independentes; não há transferência automática de dados residenciais para PJ. As migrações do EF Core são aplicadas na inicialização. Antes de atualizar, pare o servidor e faça backup dos dois bancos (e de eventuais arquivos auxiliares SQLite); confira os dados após reiniciar. Não exclua o banco para resolver falhas. Use o [guia de backup e recuperação](docs/BACKUP_E_RECUPERACAO.md).

O painel de fluxo de caixa valida os períodos, faixas, datas, centavos e totais da resposta antes de exibir os relatórios; se houver divergência, oculta os resultados e solicita atualização. A validação local limita valores a R$ 10 trilhões para preservar distinção entre centavos e não comprova a correção dos registros do servidor. O resumo PJ usa competência, não a data do movimento bancário. O saldo realizado considera os lançamentos da competência com data de pagamento preenchida; o atraso usa a data UTC do servidor.

## Relatórios e testes

Na raiz, com Python instalado:

```bash
python -m pip install --require-hashes -r relatorios/requirements.lock.txt
python relatorios/gerar_relatorio.py relatorios/exemplo-pj.csv --saida relatorio-pj.html
python -m pytest relatorios/tests -q
dotnet build ControladorGastos/ControladorGastos.csproj
```

Abra o HTML gerado no navegador. Para usar lançamentos fictícios do painel, exporte CSV e informe o caminho desse arquivo ao script. Os totais do relatório usam centavos inteiros e exibem valores em reais; registros inválidos são sinalizados. Não versione relatórios ou CSV com dados pessoais.

As dependências Python estão travadas com versões e hashes. Para auditar os pacotes do relatório, instale o auditor com `python -m pip install --require-hashes -r requirements-audit.lock.txt` e execute `pip-audit -r relatorios/requirements.lock.txt --ignore-vuln CVE-2026-137940`; o CI também executa `npm audit` para o frontend. Essa exceção temporária cobre apenas a vulnerabilidade de `ImageMath` no Pillow, sem versão corrigida publicada no momento: o gerador usa entrada CSV e não chama essa funcionalidade. Remova a exceção assim que houver uma versão corrigida e evite adicionar processamento de imagens sem reavaliar o risco.

Consulte [relatórios](relatorios/README.md), [cliente Swift](swift-client/README.md) e [validação técnica](docs/GUIA_DE_VALIDACAO.md). O CI cobre build, auditoria NuGet, migração de bancos legados, verificações básicas da API, testes Python e a suíte TypeScript/JavaScript, incluindo a validação de centavos e de categorias. Testes de integração mais amplos ainda são necessários. Para executar a suíte de frontend localmente (Node.js), use `npm ci` e `npm run test:frontend`; o navegador usa os arquivos JavaScript compilados.

## Estrutura

```text
ControladorGastos/
  Program.cs                  # API residencial, autenticação, startup
  Data/                       # Contexto residencial e migrações
  Models/                     # Pessoas e transações
  PJ/                         # Contexto, entidades, endpoints e migrações PJ
  wwwroot/                     # Painel web PJ (HTML, CSS, JS)
relatorios/                   # Gerador Python, exemplo e testes
swift-client/                 # Cliente CLI e testes Swift
tests/                        # Regressão de atualização SQLite
scripts/                      # Diagnóstico Windows
docs/                         # Validação, auditoria PJ, segurança e recuperação
.github/workflows/            # CI
```

## Documentação

- [Índice explicado da documentação](docs/README.md)
- [Guia rápido](GUIA_RAPIDO.md)
- [Documentação técnica](DOCUMENTACAO.md)
- [Configuração do VS Code](VSCODE_SETUP.md)
- [Validação e manutenção](docs/GUIA_DE_VALIDACAO.md)
- [Credenciais individuais, edição e histórico PJ](docs/API_PJ_AUDITORIA.md)
- [Backup e recuperação](docs/BACKUP_E_RECUPERACAO.md)
- [Revisão de segurança](docs/REVISAO_SEGURANCA.md)

## Próximos passos

Validar em cenários integrados as credenciais individuais já implementadas, adicionar autorização por empresa e recurso, testar periodicamente os procedimentos de backup e recuperação, ampliar testes de integração e revisar segurança e retenção antes de uso profissional. Cadastro de CNPJ, emissão fiscal, impostos e integração bancária são possibilidades futuras, não funcionalidades existentes. Funções fiscais exigem validação contábil.

O módulo de relatórios foi incorporado de [relatorio-altomatizado-de-contas-](https://github.com/juniordev830/relatorio-altomatizado-de-contas-), preservando o repositório original.

## Código e roteiro de estudo

Como manter a mesma precisão entre a persistência, os relatórios e o valor apresentado? O [guia de engenharia reversa](docs/ENGENHARIA_REVERSA.md) reúne o mapa dos módulos e uma pergunta técnica baseada no projeto.

Mantido por [João Junior](https://github.com/juniordev830).

### Credenciais restritas a uma residência

Antes da atualização faça um backup verificado dos dois bancos. A migração de Pessoas conserva os registros existentes no escopo local reservado. A transação herda a residência da pessoa vinculada por chave estrangeira. Não há atribuição automática de registros antigos a novas contas.

Em uma credencial individual, configure `GASTOS_CREDENCIAIS__operador01__Household` com um identificador estável de 1 a 64 letras ASCII, números, hifens ou sublinhados. As credenciais da mesma residência compartilham as pessoas, transações e totais, respeitando os papéis read e admin. Essas credenciais não acessam o módulo PJ. Um registro enviado pelo cliente não define a residência. Nunca reutilize identificadores de residências.

Credenciais sem Household continuam no espaço local original e mantêm as permissões PJ anteriores. Para impedir o retorno aos tokens compartilhados sem credenciais individuais ou JWT configurado, defina `GASTOS_REQUIRE_INDIVIDUAL_CREDENTIALS=true`. Os arquivos SQLite e backups podem conter várias residências. Mantenha-os sob acesso exclusivo do responsável pelo sistema. O serviço continua local; não oferece tela de login federado nem exposição pública.

### Identidade JWT para a API residencial

A seção GASTOS_JWT ativa o modo exclusivo para a API residencial. Obtenha um token de acesso RS256 de curta duração pelo fluxo de login do seu provedor. A API não emite credenciais. Esse modo desativa o acesso pelos tokens locais, inclusive às rotas PJ. Use uma instância separada para o módulo PJ (no mesmo computador, execute apenas uma por vez, pois a porta é fixa).

- Defina `GASTOS_JWT__Issuer` com o emissor HTTPS exato e `GASTOS_JWT__Audience` com a audiência exclusiva desta API. A comparação é exata, inclusive maiúsculas e barra final; uma lista `aud` deve conter uma entrada exatamente igual à configuração.
- Para cada vínculo, configure `GASTOS_JWT__Accounts__0__Subject`, `GASTOS_JWT__Accounts__0__Household` e `GASTOS_JWT__Accounts__0__Role`. Use um índice diferente por conta. O papel deve ser read ou admin. A residência e o papel vêm do servidor, inclusive quando o token contém campos de nomes semelhantes.
- A descoberta das chaves do emissor usa HTTPS. Em laboratório isolado, `GASTOS_JWT__PublicKeyFile` aceita o caminho de uma chave pública PEM RSA de pelo menos 2048 bits. Ao trocar a chave fixada, substitua o arquivo e reinicie. Não copie a chave privada para a API.
- Envie o token em Authorization com o esquema Bearer. Tokens inválidos recebem 401. Contas sem vínculo e operações sem permissão recebem 403. Para revogar o vínculo, retire a conta da configuração e reinicie. Encerre a sessão no provedor.

Mantenha a API no endereço local. A inicialização recusa a configuração `Kestrel:Endpoints` (inclusive por variáveis `Kestrel__Endpoints__...`) antes de abrir bancos, pois ela poderia substituir o endereço fixo. O servidor também desativa a atualização dinâmica dos endpoints de escuta. Antes de qualquer exposição externa, valide o provedor real, o encerramento de sessão, a rotação de chaves, a rede e o TLS. O teste de integração usa um emissor temporário e dados fictícios.
