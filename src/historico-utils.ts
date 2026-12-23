(function (root: typeof globalThis) {
  function validId(value: unknown): number {
    const raw = String(value ?? "");
    if (!/^[1-9]\d{0,9}$/.test(raw)) {
      throw new Error("Informe um ID inteiro positivo.");
    }
    const id = Number(raw);
    if (id > 2147483647) {
      throw new Error("ID fora do intervalo permitido.");
    }
    return id;
  }

  const keys = ["Descricao", "Tipo", "Categoria", "Contraparte", "Valor", "Competencia", "Vencimento", "DataPagamento", "ExcluidoEm", "Versao"];
  const labels = ["Descrição", "Tipo", "Categoria", "Cliente / fornecedor", "Valor", "Competência", "Vencimento", "Pagamento", "Exclusão", "Versão"];

  function snapshot(raw: string | null | undefined): Record<string, unknown> {
    if (raw == null) return {};
    const parsed: unknown = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      throw new Error("Registro de histórico inválido.");
    }
    return parsed as Record<string, unknown>;
  }

  function differences(before: string | null | undefined, after: string | null | undefined) {
    const oldSnapshot = snapshot(before);
    const newSnapshot = snapshot(after);
    return keys.flatMap((key, index) => {
      const from = oldSnapshot[key] ?? null;
      const to = newSnapshot[key] ?? null;
      if (Object.is(from, to)) return [];
      return [{
        field: labels[index],
        from: from === null ? "—" : String(from),
        to: to === null ? "—" : String(to),
      }];
    });
  }

  const api = { validId, differences };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else (root as typeof globalThis & { HistoricoUtils: typeof api }).HistoricoUtils = api;
})(globalThis);
