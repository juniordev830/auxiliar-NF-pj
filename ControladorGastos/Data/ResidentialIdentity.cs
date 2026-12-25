using Microsoft.AspNetCore.Authentication.JwtBearer;
using Microsoft.IdentityModel.Tokens;
using System.Security.Cryptography;

namespace ControladorGastos.Data;

internal sealed record ResidentialIdentity(string Household, bool CanWrite)
{
    public static Dictionary<string, ResidentialIdentity>? Configure(WebApplicationBuilder builder)
    {
        var config = builder.Configuration.GetSection("GASTOS_JWT");
        if (!config.Exists()) return null;
        var issuer = config["Issuer"];
        var audience = config["Audience"];
        if (!Uri.TryCreate(issuer, UriKind.Absolute, out var uri) || uri.Scheme != Uri.UriSchemeHttps ||
            !string.IsNullOrEmpty(uri.UserInfo) || !string.IsNullOrEmpty(uri.Query) ||
            !string.IsNullOrEmpty(uri.Fragment) || string.IsNullOrWhiteSpace(audience))
            throw new InvalidOperationException("Configure emissor HTTPS e audiência em GASTOS_JWT.");

        var accounts = new Dictionary<string, ResidentialIdentity>(StringComparer.Ordinal);
        foreach (var item in config.GetSection("Accounts").GetChildren())
        {
            var subject = item["Subject"];
            var household = item["Household"];
            var role = item["Role"];
            if (string.IsNullOrWhiteSpace(subject) || subject.Length > 256 ||
                string.IsNullOrEmpty(household) || household.Length > 64 ||
                !household.All(c => char.IsAsciiLetterOrDigit(c) || c is '-' or '_') ||
                role is not ("read" or "admin") ||
                !accounts.TryAdd(subject, new ResidentialIdentity(household, role == "admin")))
                throw new InvalidOperationException("Conta de residência inválida ou duplicada.");
        }
        if (accounts.Count == 0) throw new InvalidOperationException("Configure contas em GASTOS_JWT.");

        // A pinned public key supports offline validation. Otherwise use discovery over HTTPS.
        RsaSecurityKey? key = null;
        if (config["PublicKeyFile"] is string file)
        {
            var pem = File.ReadAllText(file).Trim();
            if (!pem.StartsWith("-----BEGIN PUBLIC KEY-----", StringComparison.Ordinal))
                throw new InvalidOperationException("Forneça somente a chave pública do emissor.");
            using var rsa = RSA.Create();
            rsa.ImportFromPem(pem);
            if (rsa.KeySize < 2048) throw new InvalidOperationException("Chave pública insuficiente.");
            key = new RsaSecurityKey(rsa.ExportParameters(false));
        }
        builder.Services.AddAuthentication(JwtBearerDefaults.AuthenticationScheme).AddJwtBearer(options =>
        {
            options.MapInboundClaims = false;
            options.IncludeErrorDetails = false;
            if (key is null) options.Authority = issuer;
            options.TokenValidationParameters = new TokenValidationParameters
            {
                RequireSignedTokens = true, RequireExpirationTime = true,
                ValidateIssuer = true, ValidIssuer = issuer,
                ValidateAudience = true, ValidAudience = audience,
                IgnoreTrailingSlashWhenValidatingAudience = false,
                ValidateLifetime = true, ClockSkew = TimeSpan.FromSeconds(15),
                ValidateIssuerSigningKey = true, IssuerSigningKey = key,
                ValidAlgorithms = new[] { SecurityAlgorithms.RsaSha256 }
            };
        });
        return accounts;
    }
}
