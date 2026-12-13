from pathlib import Path
import sys
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gerar_relatorio import carregar_dados, montar_html, centavos, moeda

def test_exact_centavos_and_brazilian_format(tmp_path):
    source = tmp_path / "exato.csv"
    source.write_text("Data;Categoria;Valor;Tipo\n2026-11-01;A;0.10;RECEITA\n2026-11-01;A;0.20;RECEITA\n2026-11-01;B;0.01;DESPESA\n", encoding="utf-8")
    df = carregar_dados(str(source), 0)
    html = montar_html(df, {})
    assert "R$ 0,30" in html and "R$ 0,29" in html
    assert moeda(123456789) == "R$ 1.234.567,89"
    assert centavos("1.001") is None

def test_report_discloses_rejected_records_and_dates(tmp_path):
    source = tmp_path / "rejeitados.csv"
    source.write_text("Data;Categoria;Valor;Tipo\n2026-11-01;A;1.001;RECEITA\nsem data;B;0.20;RECEITA\n2026-11-01;C;0.20;OUTRO\n", encoding="utf-8")
    with pytest.warns(UserWarning):
        df = carregar_dados(str(source), 0)
    assert len(df) == 1
    html = montar_html(df, {})
    assert "2 registro(s) rejeitado(s)" in html
    assert "Registro 1:" in html and "Registro 3:" in html
    assert "1 data(s)" in html


@pytest.mark.parametrize("extensao", ["csv", "xlsx"])
def test_relatorio_preserva_categorias_que_parecem_marcadores_de_ausencia(tmp_path, extensao):
    source = tmp_path / f"categorias.{extensao}"
    rows = [
        ["2026-11-01", "NA", "12.34", "RECEITA"],
        ["2026-11-02", "NULL", "0.34", "DESPESA"],
        ["2026-11-03", "", "90.00", "RECEITA"],
    ]
    columns = ["Data", "Categoria", "Valor", "Tipo"]
    if extensao == "csv":
        import csv

        with source.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, delimiter=";")
            writer.writerow(columns)
            writer.writerows(rows)
    else:
        import pandas as pd

        pd.DataFrame(rows, columns=columns).to_excel(source, index=False)

    with pytest.warns(UserWarning, match=r"1 registro\(s\) rejeitado\(s\)"):
        df = carregar_dados(str(source), 0)

    assert df["Categoria"].tolist() == ["NA", "NULL"]
    assert "R$ 12,00" in montar_html(df, {})


@pytest.mark.parametrize("extensao", ["csv", "xlsx"])
def test_relatorio_nao_funde_codigos_textuais_com_zeros_a_esquerda(tmp_path, extensao):
    import pandas as pd

    source = tmp_path / f"codigos.{extensao}"
    rows = [
        ["2026-11-01", "001", "12.34", "RECEITA"],
        ["2026-11-02", "1", "0.34", "DESPESA"],
        ["2026-11-03", "", "90.00", "RECEITA"],
    ]
    frame = pd.DataFrame(rows, columns=["Data", "Categoria", "Valor", "Tipo"])
    if extensao == "csv":
        frame.to_csv(source, sep=";", index=False)
    else:
        frame.to_excel(source, index=False)

    with pytest.warns(UserWarning, match=r"1 registro\(s\) rejeitado\(s\)"):
        cleaned = carregar_dados(str(source), 0)

    assert cleaned["Categoria"].tolist() == ["001", "1"]
    html = montar_html(cleaned, {})
    assert "<td>001</td>\n      <td>R$ 12,34</td>" in html
    assert "<td>1</td>\n      <td>R$ 0,34</td>" in html
    assert "R$ 12,00" in html  # Saldo preservado.


@pytest.mark.parametrize("value", ["0.01" + "0" * 50 + "1", "100000000." + "0" * 50 + "1", "1e-1000100"])
def test_centavos_rejeita_fracoes_abaixo_da_precisao_decimal(value):
    assert centavos(value) is None


@pytest.mark.parametrize("extensao", ["csv", "xlsx"])
def test_relatorio_nao_arredonda_centavos_digitados_como_texto(tmp_path, extensao):
    import pandas as pd

    source = tmp_path / f"fracao.{extensao}"
    frame = pd.DataFrame([
        ["2026-11-01", "Aceita", "1.23" + "0" * 50, "RECEITA"],
        ["2026-11-02", "Recusada", "1.23" + "0" * 50 + "1", "RECEITA"],
    ], columns=["Data", "Categoria", "Valor", "Tipo"])
    if extensao == "csv":
        frame.to_csv(source, sep=";", index=False)
    else:
        frame.to_excel(source, index=False)

    with pytest.warns(UserWarning, match=r"1 registro\(s\) rejeitado\(s\)"):
        cleaned = carregar_dados(str(source), 0)

    assert cleaned["Categoria"].tolist() == ["Aceita"]
    assert "R$ 1,23" in montar_html(cleaned, {})
