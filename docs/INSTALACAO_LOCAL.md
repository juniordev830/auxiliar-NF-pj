# Auxiliar NF PJ — candidato local 1.1.0

Pacote demonstrativo para execução local, sem emissão fiscal nem exposição pública.
Requer .NET 8 ASP.NET Core Runtime atualizado (SDK apenas para construir),
Python 3 para empacotar e um navegador. Validar a plataforma antes de distribuir;
a verificação automatizada usa Linux. O banco ativo SQLite não é criptografado.

## Construção e verificação

Em uma cópia limpa, com o SDK .NET 8 e Python:

```bash
export NUGET_PACKAGES="$PWD/.nuget-package-cache"
dotnet restore ControladorGastos/ControladorGastos.csproj
dotnet publish ControladorGastos/ControladorGastos.csproj -c Release --no-restore --self-contained false -p:UseAppHost=false -p:PublishIISAssets=false -p:DebugType=None -p:ContinuousIntegrationBuild=true -p:PathMap="$PWD=/src" -o /tmp/auxiliar-publish
python3 scripts/package_local.py /tmp/auxiliar-publish "$NUGET_PACKAGES" /tmp/auxiliar-local.zip
```

Use diretórios novos e um destino ZIP inexistente. A lista de arquivos vem do
manifesto de dependências e dos assets conhecidos; arquivos extras são recusados.
A ausência de uma biblioteca de execução ou de um asset nativo declarado
também impede a criação do ZIP, mesmo quando o DLL principal está presente.
O único metadado opcional omitido é `ControladorGastos.staticwebassets.endpoints.json`,
gerado pelo SDK 8.0.428: a aplicação usa `UseDefaultFiles` e `UseStaticFiles`,
não `MapStaticAssets`. O arquivo nunca é lido ou incluído no ZIP; links simbólicos
ou arquivos não regulares com esse nome são recusados.
O ZIP inclui licenças/avisos encontrados nos pacotes NuGet e declarações dos
manifestos `.nuspec` para revisão. A presença dessa lista não comprova por si só
os direitos de redistribuição: revise as licenças e avisos de todos os componentes,
inclusive SQLite nativo, antes de qualquer distribuição comercial.

## Executar o pacote

Extraia em diretório novo. No Linux, confira `sha256sum -c SHA256SUMS` na raiz
extraída (integridade, não assinatura). Separe arquivos executáveis dos dados:

```bash
mkdir -p "$HOME/.local/share/auxiliar-nf-demo"
chmod 700 "$HOME/.local/share/auxiliar-nf-demo"
export ConnectionStrings__DefaultConnection="Data Source=$HOME/.local/share/auxiliar-nf-demo/residencial.db"
export ConnectionStrings__AuxiliarPj="Data Source=$HOME/.local/share/auxiliar-nf-demo/pj.db"
export GASTOS_READ_TOKEN="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
export GASTOS_ADMIN_TOKEN="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
cd app
dotnet ControladorGastos.dll
```

Em terminal privado, consulte o token de administração antes de abrir
http://127.0.0.1:5000 e informá-lo na interface; nunca compartilhe os tokens.
Credenciais são obrigatórias e distintas. Não configure encaminhamento de
porta nem `Kestrel:Endpoints` (inclusive a variável `Kestrel__Endpoints__...`);
a API recusa esse override antes de criar os bancos e não recarrega
dinamicamente os endereços de escuta.
Para uso residencial opcional via JWT, siga o README do código-fonte:
o emissor e a audiência são exatos, os vínculos são configurados no servidor
e o módulo PJ permanece indisponível nessa instância. Execute apenas um
modo por vez no mesmo computador, pois a porta local é fixa. O CI repete o teste
JWT com chave RSA temporária no pacote extraído, sem provedor externo.
No Linux, a aplicação restringe a `umask` do próprio processo (acrescenta `077`
à máscara herdada) antes de abrir o SQLite. Arquivos novos normalmente ficam
acessíveis apenas ao usuário do processo (bancos `0600`); isso é conferido no CI
com máscara inicial permissiva. Não corrige arquivos existentes nem substitui a
proteção do diretório: use um diretório privado (`0700`), fora de `wwwroot`, e
não escolha caminhos compartilhados, links simbólicos ou montagens públicas.
Com a API parada e backup verificado, confira as permissões dos bancos antigos,
revogações e auxiliares SQLite e restrinja-as explicitamente ao proprietário.
No Windows, configure as ACLs do diretório de dados para a conta que executa a
API; a proteção Linux não é aplicada nesse sistema. Isso não é criptografia:
administradores locais, processos da mesma conta, cópias antigas e backups em
claro continuam podendo ler os registros. Use disco criptografado quando
necessário e backups autenticados conforme o guia de recuperação.

O pacote não contém bancos, segredos, XMLs fiscais, relatórios reais ou backups. A criação é exclusiva e o empacotador recusa arquivos fonte, de publicação e de avisos NuGet com links simbólicos ou múltiplos links físicos, inclusive pela inspeção do descritor aberto. A leitura compara identidade, tamanho, quantidade de links e metadados de modificação do descritor aberto antes/depois e da entrada atual do caminho; mudanças detectadas abortam a criação. O manifesto de dependências também deve permanecer igual entre a inspeção inicial e a coleta. Antes de criar o ZIP, o empacotador reconfere identidade e metadados de todos os arquivos já lidos (publicação, fonte e avisos NuGet), recusando mudanças observáveis mesmo depois da leitura de um membro. Isso não bloqueia escritores externos nem garante visão atômica de todos os arquivos. Use diretórios de compilação, dependências e saída confiáveis; a checagem não isola trocas adversariais de caminhos.
Use exclusivamente dados fictícios neste candidato. Os scripts de backup e
relatórios offline ficam no projeto-fonte e não fazem parte do pacote web.

## Atualizar ou voltar à versão anterior

Pare o processo. Faça backup verificado dos dois bancos e das revogações
individuais (se configuradas), fora da pasta da aplicação. Preserve separadamente
uma cópia da versão anterior. Extraia a nova versão em outra pasta e teste com
cópias dos bancos. Para voltar, não tente reverter migrações sobre um banco novo:
use a versão anterior com backups compatíveis, nunca sobrescreva os originais.
A distribuição comercial continua pendente de revisão dos direitos, proteção
operacional dos dados, políticas de retenção/suporte e validação de plataforma.
