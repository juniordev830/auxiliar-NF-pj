using Microsoft.AspNetCore.Authentication;
using Microsoft.AspNetCore.Authentication.JwtBearer;
using ControladorGastos.Data;
using ControladorGastos.Models;
using ControladorGastos.PJ;
using Microsoft.EntityFrameworkCore;
using System.Security.Cryptography;
using System.Text;

LocalFilePrivacy.RestrictNewFiles();
var builder = WebApplication.CreateBuilder(args);
// Configured Kestrel endpoints take precedence over app.Urls. Fail closed
// before opening any database instead of silently changing the fixed local bind.
if (builder.Configuration.GetSection("Kestrel:Endpoints").GetChildren().Any())
    throw new InvalidOperationException("Não configure Kestrel:Endpoints; a API usa somente 127.0.0.1:5000.");
// The listener is deliberately fixed; no configuration hot-reload may
// introduce additional endpoints after the startup validation.
builder.WebHost.ConfigureKestrel((context, options) =>
    options.Configure(context.Configuration.GetSection("Kestrel"), reloadOnChange: false));
var connectionString = builder.Configuration.GetConnectionString("DefaultConnection")
    ?? "Data Source=controlador-gastos.db";
var pjConnectionString = builder.Configuration.GetConnectionString("AuxiliarPj")
    ?? "Data Source=auxiliar-pj.db";
builder.Services.AddDbContext<ControladorGastosContext>(options => options.UseSqlite(connectionString));
builder.Services.AddDbContext<AuxiliarPjContext>(options => options.UseSqlite(pjConnectionString));

var residentialAccounts = ResidentialIdentity.Configure(builder);
var individualCredentials = new ApiCredentials(builder.Configuration);
individualCredentials.ValidateRevocationStorage(connectionString, pjConnectionString);
if (residentialAccounts is null && !individualCredentials.IsConfigured &&
    builder.Configuration.GetValue<bool>("GASTOS_REQUIRE_INDIVIDUAL_CREDENTIALS"))
{
    throw new InvalidOperationException("Configure pelo menos uma credencial individual em GASTOS_CREDENCIAIS.");
}
var readToken = builder.Configuration["GASTOS_READ_TOKEN"];
var adminToken = builder.Configuration["GASTOS_ADMIN_TOKEN"];
if (residentialAccounts is null && !individualCredentials.IsConfigured && (
    string.IsNullOrWhiteSpace(readToken) ||
    string.IsNullOrWhiteSpace(adminToken) ||
    Encoding.UTF8.GetByteCount(readToken) < 32 ||
    Encoding.UTF8.GetByteCount(adminToken) < 32 ||
    string.Equals(readToken, adminToken, StringComparison.Ordinal)))
{
    throw new InvalidOperationException(
        "Configure GASTOS_READ_TOKEN e GASTOS_ADMIN_TOKEN diferentes, com ao menos 32 bytes cada, ou configure credenciais individuais.");
}

static bool TokenMatches(string? provided, string expected)
{
    if (provided is null) return false;
    var providedBytes = Encoding.UTF8.GetBytes(provided);
    var expectedBytes = Encoding.UTF8.GetBytes(expected);
    return providedBytes.Length == expectedBytes.Length &&
        CryptographicOperations.FixedTimeEquals(providedBytes, expectedBytes);
}

var app = builder.Build();
app.Use(async (http, next) =>
{
    http.Response.Headers["X-Content-Type-Options"] = "nosniff";
    http.Response.Headers["Referrer-Policy"] = "no-referrer";
    http.Response.Headers["X-Frame-Options"] = "DENY";
    http.Response.Headers["Content-Security-Policy"] =
        "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; " +
        "connect-src 'self'; img-src 'self' data: blob:; base-uri 'none'; frame-ancestors 'none'; form-action 'none'";
    if (http.Request.Path.StartsWithSegments("/api"))
        http.Response.Headers.CacheControl = "no-store";
    try { await next(http); }
    catch (DbUpdateConcurrencyException) when (!http.Response.HasStarted)
    {
        http.Response.StatusCode = 409;
        await http.Response.WriteAsJsonAsync(new { error = "Registro alterado por outra operação. Atualize a página e tente novamente." });
    }
});
app.UseDefaultFiles();
app.UseStaticFiles();

app.Use(async (context, next) =>
{
    if (!context.Request.Path.StartsWithSegments("/api") ||
        context.Request.Path.Equals("/api/health", StringComparison.OrdinalIgnoreCase))
    {
        await next(context);
        return;
    }

    var headers = context.Request.Headers.Authorization;
    var authHeader = headers.Count == 1 ? headers[0] : null;
    var bearer = authHeader?.StartsWith("Bearer ", StringComparison.OrdinalIgnoreCase) == true
        ? authHeader["Bearer ".Length..] : null;
    var logout = ApiCredentials.IsLogout(context.Request);
    bool isAdmin, isReader;
    if (residentialAccounts is not null)
    {
        // Exclusive mode: no shared token fallback, including for unknown subjects.
        var auth = headers.Count == 1
            ? await context.AuthenticateAsync(JwtBearerDefaults.AuthenticationScheme) : null;
        var subjects = auth?.Principal?.FindAll("sub").ToArray();
        if (auth?.Succeeded != true || subjects is not { Length: 1 } ||
            auth.Principal?.FindFirst("iss")?.Value != builder.Configuration["GASTOS_JWT:Issuer"])
        {
            context.Response.Headers["WWW-Authenticate"] = "Bearer";
            context.Response.StatusCode = StatusCodes.Status401Unauthorized;
            return;
        }
        if (!residentialAccounts.TryGetValue(subjects[0].Value, out var account) ||
            !(context.Request.Path.StartsWithSegments("/api/pessoas") ||
              context.Request.Path.StartsWithSegments("/api/transacoes")))
        {
            context.Response.StatusCode = StatusCodes.Status403Forbidden;
            return;
        }
        context.RequestServices.GetRequiredService<ControladorGastosContext>().Residencia = account.Household;
        isReader = true;
        isAdmin = account.CanWrite;
    }
    else if (individualCredentials.IsConfigured)
    {
        var db = context.RequestServices.GetRequiredService<AuxiliarPjContext>();
        var credential = await individualCredentials.Authenticate(bearer, db, context.RequestAborted);
        if (credential is not null && logout)
        {
            await individualCredentials.Revoke(credential, db, context.RequestAborted);
            context.Response.StatusCode = StatusCodes.Status204NoContent;
            return;
        }

        isAdmin = credential?.CanWrite == true;
        isReader = credential is not null;
        if (credential is not null) context.Items[ApiCredentials.ActorItem] = credential.UserId;
        if (credential?.Household is string household)
        {
            if (!context.Request.Path.StartsWithSegments("/api/pessoas") &&
                !context.Request.Path.StartsWithSegments("/api/transacoes"))
            {
                context.Response.StatusCode = StatusCodes.Status403Forbidden;
                return;
            }
            context.RequestServices.GetRequiredService<ControladorGastosContext>().Residencia = household;
        }
    }
    else
    {
        isAdmin = TokenMatches(bearer, adminToken!);
        isReader = TokenMatches(bearer, readToken!);
    }

    if (!isAdmin && !isReader)
    {
        context.Response.Headers["WWW-Authenticate"] = "Bearer";
        context.Response.StatusCode = StatusCodes.Status401Unauthorized;
        await context.Response.WriteAsJsonAsync(new { error = "Token de acesso ausente ou inválido." });
        return;
    }

    if (!isAdmin && !HttpMethods.IsGet(context.Request.Method) && !HttpMethods.IsHead(context.Request.Method))
    {
        context.Response.StatusCode = StatusCodes.Status403Forbidden;
        await context.Response.WriteAsJsonAsync(new { error = "Operação exige permissão de administração." });
        return;
    }

    await next(context);
});

using (var scope = app.Services.CreateScope())
{
    var db = scope.ServiceProvider.GetRequiredService<ControladorGastosContext>();
    db.Database.Migrate();
    var pj = scope.ServiceProvider.GetRequiredService<AuxiliarPjContext>();
    pj.Database.Migrate();
    await individualCredentials.InitializeRevocations(pj);
}

app.MapGet("/api/health", () => Results.Ok(new { status = "ok" }));
app.MapAuxiliarPjEndpoints();
app.MapFluxoCaixaEndpoints();
app.MapContasAVencerEndpoints();

// Residential timestamps are generated in UTC. SQLite keeps the wall-clock
// value but not DateTimeKind, so restore the UTC marker when projecting reads.
app.MapGet("/api/pessoas", async (ControladorGastosContext db) =>
    Results.Ok(await db.Pessoas.AsNoTracking()
        .OrderBy(x => x.Nome)
        .Select(x => new { x.Id, x.Nome, x.Idade, DataCriacao = DateTime.SpecifyKind(x.DataCriacao, DateTimeKind.Utc) })
        .ToListAsync()));

app.MapGet("/api/pessoas/{id:int}", async Task<IResult> (
    int id, ControladorGastosContext db, CancellationToken cancellationToken) =>
{
    var pessoa = await db.Pessoas.AsNoTracking()
        .Where(x => x.Id == id)
        .Select(x => new { x.Id, x.Nome, x.Idade, DataCriacao = DateTime.SpecifyKind(x.DataCriacao, DateTimeKind.Utc) })
        .SingleOrDefaultAsync(cancellationToken);
    return pessoa is null
        ? Results.NotFound(new { error = "Pessoa não encontrada." })
        : Results.Ok(pessoa);
});

app.MapPost("/api/pessoas", async Task<IResult> (PessoaInput input, ControladorGastosContext db) =>
{
    var nome = input.Nome?.Trim();
    if (string.IsNullOrWhiteSpace(nome) || nome.Length > 100)
        return Results.BadRequest(new { error = "O nome deve ter entre 1 e 100 caracteres." });
    if (input.Idade is null or < 0 or > 120)
        return Results.BadRequest(new { error = "A idade deve estar entre 0 e 120." });

    var pessoa = new Pessoa { Residencia = db.Residencia, Nome = nome, Idade = input.Idade.Value };
    db.Pessoas.Add(pessoa);
    await db.SaveChangesAsync();
    return Results.Created($"/api/pessoas/{pessoa.Id}",
        new { pessoa.Id, pessoa.Nome, pessoa.Idade, pessoa.DataCriacao });
});

app.MapDelete("/api/pessoas/{id:int}", async Task<IResult> (int id, ControladorGastosContext db) =>
{
    var pessoa = await db.Pessoas.SingleOrDefaultAsync(p => p.Id == id);
    if (pessoa is null) return Results.NotFound(new { error = "Pessoa não encontrada." });
    db.Pessoas.Remove(pessoa);
    await db.SaveChangesAsync();
    return Results.NoContent();
});

app.MapGet("/api/transacoes", async Task<IResult> (
    int? page,
    int? limit,
    string? tipo,
    int? pessoaId,
    DateTime? de,
    DateTime? ate,
    ControladorGastosContext db) =>
{
    // Keep the response as a JSON array for existing clients, with bounded reads.
    var selectedPage = page ?? 1;
    var selectedLimit = limit ?? 50;
    if (selectedPage < 1 || selectedPage > 100_000 || selectedLimit < 1 || selectedLimit > 100)
        return Results.BadRequest(new { error = "Use page entre 1 e 100000 e limit entre 1 e 100." });

    var normalizedTipo = tipo?.Trim().ToUpperInvariant();
    if (normalizedTipo is not null and not ("RECEITA" or "DESPESA"))
        return Results.BadRequest(new { error = "O filtro tipo deve ser RECEITA ou DESPESA." });
    if ((de.HasValue && (de.Value.Year < 2000 || de.Value.Year > 2200)) ||
        (ate.HasValue && (ate.Value.Year < 2000 || ate.Value.Year > 2200)))
        return Results.BadRequest(new { error = "Datas devem estar entre 2000 e 2200." });
    if (de.HasValue && ate.HasValue && de.Value.Date > ate.Value.Date)
        return Results.BadRequest(new { error = "O período inicial não pode ser posterior ao final." });

    var query = db.Transacoes.AsNoTracking().AsQueryable();
    if (normalizedTipo is not null) query = query.Where(x => x.Tipo == normalizedTipo);
    if (pessoaId.HasValue) query = query.Where(x => x.PessoaId == pessoaId.Value);
    if (de.HasValue) query = query.Where(x => x.DataCriacao >= de.Value.Date);
    if (ate.HasValue) query = query.Where(x => x.DataCriacao < ate.Value.Date.AddDays(1));

    var rows = await query
        .OrderByDescending(x => x.DataCriacao)
        .ThenByDescending(x => x.Id)
        .Skip((selectedPage - 1) * selectedLimit)
        .Take(selectedLimit)
        .Select(x => new { x.Id, x.Descricao, x.Valor, x.Tipo, x.PessoaId, PessoaNome = x.Pessoa.Nome, DataCriacao = DateTime.SpecifyKind(x.DataCriacao, DateTimeKind.Utc) })
        .ToListAsync();
    return Results.Ok(rows);
});

app.MapGet("/api/transacoes/{id:int}", async Task<IResult> (
    int id, ControladorGastosContext db, CancellationToken cancellationToken) =>
{
    var transacao = await db.Transacoes.AsNoTracking()
        .Where(x => x.Id == id)
        .Select(x => new { x.Id, x.Descricao, x.Valor, x.Tipo, x.PessoaId, PessoaNome = x.Pessoa.Nome, DataCriacao = DateTime.SpecifyKind(x.DataCriacao, DateTimeKind.Utc) })
        .SingleOrDefaultAsync(cancellationToken);
    return transacao is null
        ? Results.NotFound(new { error = "Transação não encontrada." })
        : Results.Ok(transacao);
});

app.MapPost("/api/transacoes", async Task<IResult> (TransacaoInput input, ControladorGastosContext db) =>
{
    var descricao = input.Descricao?.Trim();
    if (string.IsNullOrWhiteSpace(descricao) || descricao.Length > 200)
        return Results.BadRequest(new { error = "A descrição deve ter entre 1 e 200 caracteres." });
    if (input.Valor <= 0 || input.Valor > 100_000_000m)
        return Results.BadRequest(new { error = "O valor deve ser positivo e não pode exceder 100.000.000." });
    if (input.Valor != decimal.Round(input.Valor, 2, MidpointRounding.ToEven))
        return Results.BadRequest(new { error = "O valor deve ter no máximo duas casas decimais." });

    var tipo = input.Tipo?.Trim().ToUpperInvariant();
    if (tipo is not ("RECEITA" or "DESPESA"))
        return Results.BadRequest(new { error = "O tipo deve ser RECEITA ou DESPESA." });

    var pessoa = await db.Pessoas.SingleOrDefaultAsync(p => p.Id == input.PessoaId);
    if (pessoa is null) return Results.BadRequest(new { error = "Pessoa não encontrada." });
    if (pessoa.Idade < 18 && tipo == "RECEITA")
        return Results.BadRequest(new { error = "Menores de idade não podem registrar receitas." });

    var transacao = new Transacao { Descricao = descricao, Valor = decimal.Round(input.Valor, 2), Tipo = tipo, PessoaId = pessoa.Id };
    db.Transacoes.Add(transacao);
    await db.SaveChangesAsync();
    return Results.Created($"/api/transacoes/{transacao.Id}",
        new { transacao.Id, transacao.Descricao, transacao.Valor, transacao.Tipo, transacao.PessoaId, PessoaNome = pessoa.Nome, transacao.DataCriacao });
});

app.MapGet("/api/transacoes/totais/mensal", async Task<IResult> (
    int ano,
    int mes,
    ControladorGastosContext db) =>
{
    if (ano < 2000 || ano > 2200 || mes < 1 || mes > 12)
        return Results.BadRequest(new { error = "Informe ano entre 2000 e 2200 e mes entre 1 e 12." });

    var inicio = new DateTime(ano, mes, 1, 0, 0, 0, DateTimeKind.Utc);
    var fim = inicio.AddMonths(1);
    var transacoes = await db.Transacoes.AsNoTracking()
        .Where(x => x.DataCriacao >= inicio && x.DataCriacao < fim)
        .Select(x => new { x.Valor, x.Tipo, x.PessoaId, PessoaNome = x.Pessoa.Nome })
        .ToListAsync();

    var receitas = transacoes.Where(x => x.Tipo == "RECEITA").Sum(x => x.Valor);
    var despesas = transacoes.Where(x => x.Tipo == "DESPESA").Sum(x => x.Valor);
    var porPessoa = transacoes.GroupBy(x => new { x.PessoaId, x.PessoaNome })
        .Select(g => new {
            g.Key.PessoaId,
            g.Key.PessoaNome,
            Receitas = g.Where(x => x.Tipo == "RECEITA").Sum(x => x.Valor),
            Despesas = g.Where(x => x.Tipo == "DESPESA").Sum(x => x.Valor),
            Saldo = g.Where(x => x.Tipo == "RECEITA").Sum(x => x.Valor)
                - g.Where(x => x.Tipo == "DESPESA").Sum(x => x.Valor)
        }).OrderBy(x => x.PessoaNome).ToList();

    return Results.Ok(new {
        ano,
        mes,
        totalReceitas = receitas,
        totalDespesas = despesas,
        saldoGeral = receitas - despesas,
        quantidade = transacoes.Count,
        porPessoa
    });
});

app.MapGet("/api/transacoes/totais/resumo", async (ControladorGastosContext db) =>
{
    var transacoes = await db.Transacoes.AsNoTracking()
        .Select(x => new { x.Valor, x.Tipo, x.PessoaId, PessoaNome = x.Pessoa.Nome })
        .ToListAsync();
    var receitas = transacoes.Where(x => x.Tipo == "RECEITA").Sum(x => x.Valor);
    var despesas = transacoes.Where(x => x.Tipo == "DESPESA").Sum(x => x.Valor);
    var porPessoa = transacoes.GroupBy(x => new { x.PessoaId, x.PessoaNome })
        .Select(g => new {
            g.Key.PessoaId,
            g.Key.PessoaNome,
            Receitas = g.Where(x => x.Tipo == "RECEITA").Sum(x => x.Valor),
            Despesas = g.Where(x => x.Tipo == "DESPESA").Sum(x => x.Valor),
            Saldo = g.Where(x => x.Tipo == "RECEITA").Sum(x => x.Valor)
                - g.Where(x => x.Tipo == "DESPESA").Sum(x => x.Valor)
        }).OrderBy(x => x.PessoaNome).ToList();
    return Results.Ok(new { totalReceitas = receitas, totalDespesas = despesas, saldoGeral = receitas - despesas, porPessoa });
});

// Tokens de operador não fornecem identidade individual; mantenha a API restrita ao loopback.
app.Urls.Clear();
app.Urls.Add("http://127.0.0.1:5000");

app.Run();

public sealed record PessoaInput(string? Nome, int? Idade);
public sealed record TransacaoInput(string? Descricao, decimal Valor, string? Tipo, int PessoaId);
