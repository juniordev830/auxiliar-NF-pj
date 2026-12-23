(function (root: typeof globalThis) {
  const labels = Object.freeze({
    ATRASADO: "Vencido",
    HOJE: "Hoje",
    ATE_7_DIAS: "1 a 7 dias",
    ATE_30_DIAS: "8 a 30 dias",
    MAIS_DE_30_DIAS: "Mais de 30 dias",
    SEM_VENCIMENTO: "Sem vencimento",
  } as const);

  const formatter = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
  const money = (value: number) => formatter.format(value);

  function periodQuery(month: string): URLSearchParams {
    const match = /^(\d{4})-(0[1-9]|1[0-2])$/.exec(month);
    if (!match || Number(match[1]) < 2000 || Number(match[1]) > 2200) {
      throw new Error("Selecione um mês válido.");
    }
    return new URLSearchParams({ ano: match[1], mes: match[2] });
  }

  function dateLabel(date: string): string {
    const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(date);
    return match ? [match[3], match[2], match[1]].join("/") : date;
  }

  type DayRow = { data: string; receitas: number; despesas: number; saldo: number; quantidade: number };
  type BucketRow = { nome: keyof typeof labels | string; aReceber: number; aPagar: number; saldoPrevisto: number; quantidade: number };

  function dayRows(days: DayRow[]): string[][] {
    return days.map(day => [
      dateLabel(day.data),
      money(day.receitas),
      money(day.despesas),
      money(day.saldo),
      String(day.quantidade),
    ]);
  }

  function bucketRows(rows: BucketRow[]): string[][] {
    return rows.map(row => [
      Object.hasOwn(labels, row.nome) ? labels[row.nome as keyof typeof labels] : row.nome,
      money(row.aReceber),
      money(row.aPagar),
      money(row.saldoPrevisto),
      String(row.quantidade),
    ]);
  }

  const api = { periodQuery, dateLabel, money, dayRows, bucketRows };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else (root as typeof globalThis & { FinanceiroUtils: typeof api }).FinanceiroUtils = api;
})(globalThis);
