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

  // Reject inconsistent API representations before presenting any totals.
  // Bound the amount to a range in which adjacent cent values stay distinct.
  function invalid(): never { throw new Error("Relatórios inconsistentes. Atualize a consulta."); }
  function object(value: unknown): Record<string, unknown> {
    if (!value || typeof value !== "object" || Array.isArray(value)) return invalid();
    return value as Record<string, unknown>;
  }
  function cents(value: unknown, signed = false): number {
    if (typeof value !== "number" || !Number.isFinite(value) ||
        Math.abs(value) > 10_000_000_000_000 || (!signed && value < 0)) return invalid();
    const n = Math.round(value * 100);
    if (!Number.isSafeInteger(n) || n / 100 !== value) return invalid();
    return n;
  }
  function count(value: unknown): number {
    if (typeof value !== "number" || !Number.isSafeInteger(value) || value < 0 || value > 2_147_483_647) return invalid();
    return value;
  }
  function validateReports(cashValue: unknown, billsValue: unknown, month: string, reference: string): void {
    const cash = object(cashValue), bills = object(billsValue);
    const period = periodQuery(month);
    const year = Number(period.get("ano")), mon = Number(period.get("mes"));
    if (cash.ano !== year || cash.mes !== mon || bills.referencia !== reference ||
        !Array.isArray(cash.dias) || !Array.isArray(bills.faixas) ||
        cash.dias.length > 31 || bills.faixas.length !== Object.keys(labels).length) invalid();

    function reconcile(rows: unknown[], names: [string, string, string], totals: Record<string, unknown>,
                       identity: (row: Record<string, unknown>) => string, totalSaldo?: string) {
      const seen = new Set<string>();
      let income = 0, expense = 0, items = 0;
      for (const value of rows) {
        const row = object(value), key = identity(row);
        if (seen.has(key)) invalid();
        seen.add(key);
        const i = cents(row[names[0]]), e = cents(row[names[1]]), n = count(row.quantidade);
        if (cents(row[names[2]], true) !== i - e || (n === 0 && (i !== 0 || e !== 0))) invalid();
        income += i; expense += e; items += n;
        if (![income, expense, items].every(Number.isSafeInteger)) invalid();
      }
      if (income !== cents(totals[names[0]]) || expense !== cents(totals[names[1]]) ||
          items !== count(totals.quantidade) || (totalSaldo && cents(totals[totalSaldo], true) !== income - expense)) invalid();
    }
    reconcile(cash.dias, ["receitas", "despesas", "saldo"], cash, row => {
      if (typeof row.data !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(row.data) ||
          !row.data.startsWith(month + "-") || count(row.quantidade) < 1) return invalid();
      const day = Number(row.data.slice(8));
      if (day < 1 || day > new Date(Date.UTC(year, mon, 0)).getUTCDate()) return invalid();
      return row.data;
    }, "saldo");
    reconcile(bills.faixas, ["aReceber", "aPagar", "saldoPrevisto"], bills, row => {
      if (typeof row.nome !== "string" || !Object.hasOwn(labels, row.nome)) return invalid();
      return row.nome;
    });
  }

  const api = { periodQuery, dateLabel, money, dayRows, bucketRows, validateReports };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else (root as typeof globalThis & { FinanceiroUtils: typeof api }).FinanceiroUtils = api;
})(globalThis);
