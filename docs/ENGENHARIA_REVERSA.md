# Engenharia reversa e estudo — Auxiliar PJ

## Objetivo e fluxo

Gestão financeira PJ e controle residencial legado. A solução separa o módulo PJ do controle residencial. Compare os contextos EF Core e os modelos de lançamento antes de alterar um cálculo financeiro.

**Tecnologias identificadas** · C#, TypeScript, JavaScript, Swift, Python, .NET 8, SQLite, Node.js.

**Revisão de referência** · `989c29ccae74`.

```mermaid
flowchart TD
    Solution["Solução .NET"] --> PJ["Módulo PJ"]
    Solution --> Home["Controle residencial por residência"]
    Identity["Credenciais individuais ou JWT"] -->|"escopo no servidor"| Home
    PJ --> PData["Contexto EF Core PJ"]
    Home -->|"filtra pessoas e transações"| HData["Contexto EF Core residencial"]
```

## Mapa do código

| Caminho | Papel de leitura | Símbolos selecionados |
| --- | --- | --- |
| [ControladorGastos/Data/ResidentialIdentity.cs](../ControladorGastos/Data/ResidentialIdentity.cs) | Valida token RS256 e mapeia a residência do sujeito configurado | `ResidentialIdentity`, `Configure` |
| [ControladorGastos/Data/Migrations/20261224220000_EscopoResidencial.cs](../ControladorGastos/Data/Migrations/20261224220000_EscopoResidencial.cs) | Conserva registros legados em `@local` e cria índice por residência | `EscopoResidencial`, `Up` |
| [ControladorGastos/Data/ControladorGastosContext.cs](../ControladorGastos/Data/ControladorGastosContext.cs) | Implementação | `ControladorGastos.Data`, `ControladorGastosContext`, `OnModelCreating` |
| [ControladorGastos/Data/Migrations/20261119050108_BaselineResidencial.Designer.cs](../ControladorGastos/Data/Migrations/20261119050108_BaselineResidencial.Designer.cs) | Implementação | `ControladorGastos.Data.Migrations`, `BaselineResidencial`, `BuildTargetModel` |
| [ControladorGastos/Data/Migrations/20261119050108_BaselineResidencial.cs](../ControladorGastos/Data/Migrations/20261119050108_BaselineResidencial.cs) | Implementação | `ControladorGastos.Data.Migrations`, `BaselineResidencial`, `Up`, `Down` |
| [ControladorGastos/Data/Migrations/ControladorGastosContextModelSnapshot.cs](../ControladorGastos/Data/Migrations/ControladorGastosContextModelSnapshot.cs) | Implementação | `ControladorGastos.Data.Migrations`, `ControladorGastosContextModelSnapshot`, `BuildModel` |
| [ControladorGastos/Models/Pessoa.cs](../ControladorGastos/Models/Pessoa.cs) | Implementação | `ControladorGastos.Models`, `Pessoa` |
| [ControladorGastos/Models/Transacao.cs](../ControladorGastos/Models/Transacao.cs) | Implementação | `ControladorGastos.Models`, `Transacao` |
| [ControladorGastos/PJ/ApiCredentials.cs](../ControladorGastos/PJ/ApiCredentials.cs) | Implementação | `ControladorGastos.PJ`, `ApiCredential`, `ApiCredentials`, `InitializeRevocations`, `Authenticate` |
| [ControladorGastos/PJ/AuxiliarPjContext.cs](../ControladorGastos/PJ/AuxiliarPjContext.cs) | Implementação | `ControladorGastos.PJ`, `AuxiliarPjContext`, `OnModelCreating`, `LancamentoPj`, `LancamentoHistorico` |
| [ControladorGastos/PJ/AuxiliarPjEndpoints.cs](../ControladorGastos/PJ/AuxiliarPjEndpoints.cs) | Implementação | `ControladorGastos.PJ`, `AuxiliarPjEndpoints`, `MapAuxiliarPjEndpoints`, `Registrar`, `LancamentoPjInput` |
| [ControladorGastos/PJ/CredentialRevocations.cs](../ControladorGastos/PJ/CredentialRevocations.cs) | Implementação | `ControladorGastos.PJ`, `CredentialRevocations`, `Initialize`, `Contains`, `Add` |
| [ControladorGastos/PJ/Migrations/20261119050114_BaselineAuxiliarPj.Designer.cs](../ControladorGastos/PJ/Migrations/20261119050114_BaselineAuxiliarPj.Designer.cs) | Implementação | `ControladorGastos.PJ.Migrations`, `BaselineAuxiliarPj`, `BuildTargetModel` |
| [ControladorGastos/PJ/Migrations/20261119050114_BaselineAuxiliarPj.cs](../ControladorGastos/PJ/Migrations/20261119050114_BaselineAuxiliarPj.cs) | Implementação | `ControladorGastos.PJ.Migrations`, `BaselineAuxiliarPj`, `Up`, `Down` |
| [ControladorGastos/PJ/Migrations/20261125010000_AuditoriaPj.cs](../ControladorGastos/PJ/Migrations/20261125010000_AuditoriaPj.cs) | Implementação | `ControladorGastos.PJ.Migrations`, `AuditoriaPj`, `Up`, `Down` |
| [ControladorGastos/PJ/Migrations/20261127010000_CredenciaisPj.cs](../ControladorGastos/PJ/Migrations/20261127010000_CredenciaisPj.cs) | Implementação | `ControladorGastos.PJ.Migrations`, `CredenciaisPj`, `Up`, `Down` |
| [ControladorGastos/PJ/Migrations/AuxiliarPjContextModelSnapshot.cs](../ControladorGastos/PJ/Migrations/AuxiliarPjContextModelSnapshot.cs) | Implementação | `ControladorGastos.PJ.Migrations`, `AuxiliarPjContextModelSnapshot`, `BuildModel` |
| [ControladorGastos/Program.cs](../ControladorGastos/Program.cs) | Implementação | `PessoaInput`, `TransacaoInput`, `TokenMatches` |
| [ControladorGastos/wwwroot/js/app.js](../ControladorGastos/wwwroot/js/app.js) | Ponto de leitura para entrada ou composição | `resetForm`, `clearData`, `logout`, `touchSession`, `beginEdit` |
| [ControladorGastos/wwwroot/js/utils.js](../ControladorGastos/wwwroot/js/utils.js) | Implementação | `localDate`, `latestRequest` |
| [src/app.ts](../src/app.ts) | Fonte TypeScript do painel de lançamentos; gera `wwwroot/js/app.js` | `LancamentoPj`, `request`, `load`, `resetForm` |
| [src/domain.ts](../src/domain.ts) | Validação de domínio e operações monetárias | `validateLancamento`, `moneyToCents`, `paginate`, `categoryTotals` |
| [src/utils.ts](../src/utils.ts) | Fonte TypeScript de utilitários compartilhados | `localDate`, `latestRequest` |
| [src/financeiro-utils.ts](../src/financeiro-utils.ts) | Fonte TypeScript de formatação de fluxo e vencimentos | `periodQuery`, `dayRows`, `bucketRows` |
| [src/historico-utils.ts](../src/historico-utils.ts) | Fonte TypeScript para validar ID e comparar snapshots | `validId`, `differences` |
| [relatorios/gerar_relatorio.py](../relatorios/gerar_relatorio.py) | Implementação | `centavos`, `moeda`, `valores_exatos`, `carregar_dados`, `fig_para_base64` |
| [scripts/backup_crypto.py](../scripts/backup_crypto.py) | Implementação | `generate_key`, `_cipher`, `encrypt_member`, `decrypt_member` |
| [scripts/backup_sqlite.py](../scripts/backup_sqlite.py) | Implementação | `digest`, `check`, `copy_sqlite`, `prepare`, `publish` |
| [swift-client/Package.swift](../swift-client/Package.swift) | Implementação | — |
| [swift-client/Sources/GastosCLI/main.swift](../swift-client/Sources/GastosCLI/main.swift) | Ponto de leitura para entrada ou composição | `GastosCLI`, `main` |
| [swift-client/Sources/GastosClient/GastosClient.swift](../swift-client/Sources/GastosClient/GastosClient.swift) | Implementação | `NoRedirectDelegate`, `urlSession`, `Health`, `Pessoa`, `Resumo` |
| [swift-client/Sources/GastosClient/TransactionCSV.swift](../swift-client/Sources/GastosClient/TransactionCSV.swift) | Implementação | `TransactionCSV`, `render`, `escape` |
| [ControladorGastos/wwwroot/css/styles.css](../ControladorGastos/wwwroot/css/styles.css) | Marcação ou estilos da interface | — |
| [ControladorGastos/wwwroot/index.html](../ControladorGastos/wwwroot/index.html) | Marcação ou estilos da interface | — |

## Configuração e referências

A [modelagem e persistência](BANCO_DE_DADOS.md) detalha as responsabilidades e os vínculos do sistema.

Ambiente e dependências: [ControladorGastos/ControladorGastos.csproj](../ControladorGastos/ControladorGastos.csproj), [relatorios/requirements.txt](../relatorios/requirements.txt), [scripts/requirements-backup.txt](../scripts/requirements-backup.txt).

Para compilar o frontend e gerar os JavaScript servidos pela API, execute `npm ci` e `npm run build:frontend` na raiz do repositório. As fontes TypeScript devem ser editadas em `src/`; os arquivos gerados em `ControladorGastos/wwwroot/js/` são os artefatos consumidos diretamente pelo navegador.

Referências existentes: [GUIA_RAPIDO.md](../GUIA_RAPIDO.md), [docs/API_PJ_AUDITORIA.md](API_PJ_AUDITORIA.md), [docs/BACKUP_E_RECUPERACAO.md](BACKUP_E_RECUPERACAO.md), [docs/GUIA_DE_VALIDACAO.md](GUIA_DE_VALIDACAO.md), [docs/REVISAO_SEGURANCA.md](REVISAO_SEGURANCA.md), [relatorios/README.md](../relatorios/README.md), [swift-client/README.md](../swift-client/README.md).

## Roteiro de estudo e desenvolvimento

1. Comece pelo fluxo descrito acima e localize seus pontos de entrada no mapa. Acompanhe uma entrada válida até a transformação ou a resposta.
2. Abra um teste relacionado ao fluxo e descreva qual regra ele protege. Compare o tratamento esperado para entradas válidas, inválidas e nos limites.
3. Ao adicionar uma regra, determine qual módulo controla o dado e cubra o caso nesse nível. Em seguida, confira o efeito no comando, na API ou na interface de entrada.

**Pergunta de entrevista**

Como manter a mesma precisão entre a persistência, os relatórios e o valor apresentado?

## Testes versionados

Arquivos para começar a leitura dos cenários de teste: [relatorios/tests/test_chart_edge_cases.py](../relatorios/tests/test_chart_edge_cases.py), [relatorios/tests/test_csv_pj.py](../relatorios/tests/test_csv_pj.py), [relatorios/tests/test_gerar_relatorio.py](../relatorios/tests/test_gerar_relatorio.py), [relatorios/tests/test_precisao.py](../relatorios/tests/test_precisao.py), [swift-client/Tests/GastosClientTests/GastosClientTests.swift](../swift-client/Tests/GastosClientTests/GastosClientTests.swift), [swift-client/Tests/GastosClientTests/TransactionCSVTests.swift](../swift-client/Tests/GastosClientTests/TransactionCSVTests.swift), [tests/frontend.test.cjs](../tests/frontend.test.cjs).

Os comandos e versões de runtime usados no CI ficam em [.github/workflows/backup.yml](../.github/workflows/backup.yml), [.github/workflows/ci.yml](../.github/workflows/ci.yml), [.github/workflows/frontend.yml](../.github/workflows/frontend.yml), [.github/workflows/report-precision.yml](../.github/workflows/report-precision.yml).

[Voltar ao README](../README.md).
