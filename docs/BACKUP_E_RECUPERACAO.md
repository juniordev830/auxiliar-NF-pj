# Instalação local e recuperação de bancos

Windows: na raiz, execute `scripts\\iniciar-local.cmd` em CMD ou PowerShell. O script restaura dependências, exige SDK 8, cria tokens efêmeros com gerador criptográfico e inicia a API. Copie o token administrador do terminal privado para o painel. Nunca registre ou compartilhe o token. A execução não modifica a política PowerShell.

## Backup novo: criptografado e autenticado

Backups novos exigem criptografia AES-256-GCM. O manifesto e cada banco são
autenticados, então mudanças nos arquivos ou no manifesto são detectadas. Gere
uma chave de 32 bytes e guarde-a em um local privado separado do diretório de
backup. Sem a chave, a recuperação não é possível.

Pare o servidor antes de copiar os bancos: os dois arquivos são independentes e
a consistência entre eles depende de não haver operações em curso. Localize os
arquivos reais (normalmente na pasta `ControladorGastos` ou nos caminhos
configurados pelas connection strings).

```bash
python -m pip install --require-hashes -r scripts/requirements-backup.lock.txt
python scripts/backup_sqlite.py gerar-chave --destino /caminho/privado/pj-backup.key
python scripts/backup_sqlite.py backup --residencial ControladorGastos/controlador-gastos.db --pj ControladorGastos/auxiliar-pj.db --destino backups/antes-da-atualizacao --chave-arquivo /caminho/privado/pj-backup.key
python scripts/backup_sqlite.py verify --origem backups/antes-da-atualizacao --chave-arquivo /caminho/privado/pj-backup.key
python scripts/backup_sqlite.py restore --origem backups/antes-da-atualizacao --destino recuperacao/teste --chave-arquivo /caminho/privado/pj-backup.key
```

O comando usa a API de backup do SQLite, verifica integridade e grava os
arquivos criptografados em um diretório novo. A recuperação recusa arquivos
alterados, destinos já existentes e chaves inválidas. Os bancos originais nunca
são substituídos automaticamente. A restauração recusa um destino dentro da origem, inclusive por caminhos indiretos, antes de criar pastas temporárias ou definitivas. Isso evita adicionar bancos em claro ao backup e invalidar sua verificação futura. O caminho de destino é resolvido antes de criar os pais; a checagem pressupõe diretórios confiáveis, sem trocas concorrentes de caminhos. Se uma etapa de cópia retornar SQLite BUSY ou LOCKED após a espera de acesso do SQLite, o comando aborta a criação em vez de repetir indefinidamente. A cópia temporária é removida, o destino não é publicado e os bancos originais são preservados. Pare a aplicação e outros gravadores e tente novamente. Esse tratamento não impõe prazo máximo a operações de disco nem garante consistência entre os dois bancos enquanto houver gravações concorrentes. A criação também compara identidade, permissões, tamanho e timestamps dos bancos de origem e dos arquivos WAL/journal antes da cópia e após cifrar os membros, imediatamente antes de publicar. Se detectar mudança, ou se os arquivos auxiliares forem links ou não regulares, recusa o backup e remove os temporários, preservando originais. O arquivo SHM não integra essa comparação por conter metadados de leitores SQLite. Essa conferência observável não constitui snapshot atômico nem protege contra todas as alterações concorrentes; mantenha a aplicação parada.

Na criação e na restauração, o script verifica se o banco residencial contém as tabelas de pessoas e transações, se o banco PJ contém a tabela de lançamentos e se as chaves estrangeiras declaradas estão íntegras. Isso ajuda a identificar bancos trocados ou relações inconsistentes, mas não substitui uma validação das migrações ou dos saldos. Em caso de erro, preserve os arquivos originais e confira os caminhos antes de tentar novamente. O diagnóstico de falhas de acesso, integridade ou leitura da chave evita imprimir os caminhos privados; identifica o tipo de arquivo ou a operação, e o comando concluído ainda informa o destino informado pelo usuário.

Para usar bancos recuperados: mantenha a API parada, preserve os arquivos originais e configure ConnectionStrings__DefaultConnection e ConnectionStrings__AuxiliarPj para os caminhos recuperados (Data Source=...). Inicie e confira totais com dados de teste. Não execute rollback destrutivo de migrações.

Guarde backups fora do Git, em armazenamento protegido. No Windows, restrinja o
acesso ao diretório de backups e ao arquivo de chave pelas permissões do
sistema. Faça testes periódicos de verificação e recuperação.

Os bancos de origem, os membros regulares do backup e a chave são recusados se tiverem múltiplos links físicos, inclusive em backups legados. Essa verificação ajuda a detectar arquivos que compartilham o mesmo conteúdo físico com outro caminho; a leitura da chave e dos membros compara a identidade, permissões, metadados e tamanho antes/depois da leitura, inclusive o caminho atual. Trocas ou alterações detectáveis são recusadas antes da publicação. Isso não constitui snapshot atômico nem garante proteção contra todas as trocas concorrentes de caminhos. Preserve originais, mantenha os diretórios privados e confiáveis e pare a aplicação durante a operação.

Na criação, a contagem lógica de páginas SQLite (inclusive WAL) é comparada ao limite do formato, antes e durante a cópia incremental, e o tamanho do arquivo temporário é conferido antes de cifrar. A recusa não publica o destino; o limite não reserva espaço em disco. A verificação e a restauração limitam cada banco legado em claro ao mesmo máximo por membro do formato criptografado (64 GiB menos 32 bytes), tanto pelo tamanho inicial do arquivo aberto quanto durante a cópia. A recusa não publica o destino, mesmo quando o limite é excedido durante a leitura. Esse teto é do formato, não uma garantia de espaço disponível. A verificação e a restauração validam o tamanho e a estrutura do manifesto e recusam links simbólicos e arquivos auxiliares SQLite no diretório de cópia. Use um diretório dedicado: no formato criptografado, devem existir somente `controlador-gastos.db.enc`, `auxiliar-pj.db.enc` e `manifest.json.enc`; no legado, somente os três nomes sem `.enc`. A presença de membros adicionais (inclusive bancos em claro, chaves, notas ou outra cópia misturada) provoca recusa antes de decifrar ou copiar. Nenhum arquivo inesperado é excluído ou tem seu nome exibido no diagnóstico. Inspecione e preserve o diretório original; se necessário, separe uma cópia dos três membros esperados em uma nova pasta privada, sem alterações concorrentes, para validar a recuperação. Além da conferência individual de cada membro, o conjunto de nomes, a identidade e os metadados do diretório e de seus membros são comparados antes de ler e imediatamente antes de publicar a recuperação (inclusive na verificação temporária). Alterações detectáveis em membros já lidos ou inclusão de outro membro abortam a operação, eliminando os temporários sem remover arquivos da origem. A comparação não é um bloqueio de diretório nem um snapshot atômico; mantenha a origem privada, estável e sem edições simultâneas. Essa checagem não certifica a segurança de todo o volume ou de diretórios vizinhos. Após recuperar uma cópia anterior, rotacione as credenciais individuais que estavam ativas no momento do backup. O banco recuperado contém o estado de revogação da data da cópia.


## Compatibilidade com backups antigos sem criptografia

Versões anteriores do utilitário podiam criar cópias sem criptografia. Esses
backups têm hashes SHA-256 sem autenticação: os hashes detectam corrupção
acidental, mas não provam que o backup veio de uma origem confiável. A partir
desta versão, o utilitário não cria backups novos nesse formato e não restaura
um backup legado sem uma confirmação explícita.

```bash
python scripts/backup_sqlite.py verify --origem backups/legado --allow-legacy-plaintext
python scripts/backup_sqlite.py restore --origem backups/legado --destino recuperacao/legado --allow-legacy-plaintext
```

Use `--allow-legacy-plaintext` somente se tiver confiança independente na
origem e na integridade do diretório. Não use esta opção para backups recebidos
de terceiros ou armazenados em local que possa ter sido alterado. A opção
permite a compatibilidade; ela não transforma um backup antigo em autenticado.

Mesmo para cópias criptografadas, o diretório temporário de recuperação contém
bancos em claro. Use um volume local protegido e limpe cópias recuperadas de
forma segura quando não forem mais necessárias.


## Verificar sem restaurar

O subcomando `verify` executa as mesmas verificações prévias da restauração,
sem criar um destino permanente ou modificar o diretório de backup:

```bash
python scripts/backup_sqlite.py verify --origem backups/antes-da-atualizacao --chave-arquivo /caminho/privado/pj-backup.key
python scripts/backup_sqlite.py verify --origem backups/legado --allow-legacy-plaintext
```

A verificação usa o diretório temporário do sistema (por exemplo, `TMPDIR`
no Linux ou `TEMP` no Windows). Os bancos são copiados ou decifrados ali em
um diretório privado e temporário e removidos ao término normal, inclusive
em caso de erro. Use um volume temporário protegido para backups sensíveis.
esse comando não substitui um teste de recuperação com a aplicação.

### Verificações de segregação

O backup e a restauração exigem os esquemas correspondentes ao banco residencial e ao PJ e recusam tabelas de negócio do outro domínio, ainda que o arquivo seja um SQLite íntegro e o manifesto tenha checksums corretos. Tabelas técnicas ou extensões não conflitantes continuam permitidas. Manifestos JSON de qualquer versão devem conter somente os campos `version` e `files`, com os dois nomes de banco e seus hashes. Campos extras, chaves repetidas ou estrutura inválida são recusados com diagnóstico genérico, sem reproduzir valores nem caminhos privados. Backups gerados pelo utilitário mantêm o formato; manifestos estendidos manualmente não são aceitos. Uma falha não publica a cópia em destino novo nem altera os bancos originais. Não use a ferramenta para corrigir automaticamente um banco misto: investigue a origem e a migração em uma cópia isolada.
