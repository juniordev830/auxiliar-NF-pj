from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gerar_relatorio as report


def test_atomic_publish(tmp_path):
    output = tmp_path / "report.html"
    output.write_text("anterior", encoding="utf-8")
    report.salvar_html(output, "novo relatório")
    assert output.read_text(encoding="utf-8") == "novo relatório"
    assert list(tmp_path.iterdir()) == [output]


def test_failed_publish_preserves_previous_report(tmp_path, monkeypatch):
    output = tmp_path / "report.html"
    output.write_text("anterior", encoding="utf-8")

    def fail(*args):
        raise OSError("falha simulada")

    monkeypatch.setattr(report.os, "replace", fail)
    with pytest.raises(OSError, match="falha simulada"):
        report.salvar_html(output, "incompleto")
    assert output.read_text(encoding="utf-8") == "anterior"
    assert list(tmp_path.iterdir()) == [output]


def test_unreadable_xlsx_keeps_previous_report_without_traceback(tmp_path):
    source = tmp_path / "ficticio.xlsx"
    source.write_bytes(b"PK\x03\x04dados incompletos")
    output = tmp_path / "relatorio.html"
    output.write_bytes(b"relatorio anterior")

    result = subprocess.run(
        [sys.executable, str(Path(report.__file__)), str(source), "--saida", str(output)],
        capture_output=True, encoding="utf-8", timeout=30,
    )

    assert result.returncode == 2
    assert "planilha XLSX está corrompida ou incompleta" in result.stderr
    assert "Traceback" not in result.stderr
    assert output.read_bytes() == b"relatorio anterior"
    assert source.read_bytes() == b"PK\x03\x04dados incompletos"
    assert set(tmp_path.iterdir()) == {output, source}
