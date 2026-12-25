using Microsoft.EntityFrameworkCore.Infrastructure;
using Microsoft.EntityFrameworkCore.Migrations;

namespace ControladorGastos.Data.Migrations;

[DbContext(typeof(ControladorGastosContext))]
[Migration("20261224220000_EscopoResidencial")]
public sealed class EscopoResidencial : Migration
{
    protected override void Up(MigrationBuilder migrationBuilder)
    {
        migrationBuilder.AddColumn<string>(
            name: "Residencia", table: "Pessoas", type: "TEXT", maxLength: 64,
            nullable: false, defaultValue: "@local");
        migrationBuilder.CreateIndex("IX_Pessoas_Residencia", "Pessoas", "Residencia");
    }

    protected override void Down(MigrationBuilder migrationBuilder)
    {
        throw new NotSupportedException("Restaurar um backup anterior evita misturar residências.");
    }
}
