declare const module: { exports: unknown } | undefined;

export type TipoLancamento = "RECEITA" | "DESPESA";
export type StatusLancamento = "PAGO" | "PENDENTE" | "ATRASADO";

export interface LancamentoDomain {
  descricao?: string;
  tipo?: string;
  categoria?: string;
  contraparte?: string;
  valor: number;
  competencia: string;
  vencimento?: string | null;
  dataPagamento?: string | null;
  versao?: number;
}

export interface LancamentoValidado {
  descricao: string;
  tipo: TipoLancamento;
  categoria: string;
  contraparte: string | null;
  valor: number;
  competencia: Date;
  vencimento: Date | null;
  dataPagamento: Date | null;
}

export interface PeriodoFiltro {
  ano: number;
  mes: number;
}

export interface Paginacao {
  page: number;
  limit: number;
  total: number;
  lastPage: number;
  offset: number;
}

const ISO_DATE = /^(\d{4})-(\d{2})-(\d{2})$/;
const ISO_MONTH = /^(\d{4})-(\d{2})$/;
const MONEY_LIMIT = 100_000_000;

export function normalizeText(value: unknown): string {
  return typeof value === "string" ? value.trim() : "";
}

export function parseDate(value: unknown): Date | null {
  const text = normalizeText(value);
  const match = ISO_DATE.exec(text);
  if (!match) return null;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  if (year < 2000 || year > 2200 || month < 1 || month > 12 || day < 1 || day > 31) {
    return null;
  }
  const date = new Date(Date.UTC(year, month - 1, day));
  if (
    date.getUTCFullYear() !== year ||
    date.getUTCMonth() !== month - 1 ||
    date.getUTCDate() !== day
  ) {
    return null;
  }
  return date;
}

export function parseMonth(value: unknown): PeriodoFiltro | null {
  const text = normalizeText(value);
  const match = ISO_MONTH.exec(text);
  if (!match) return null;
  const ano = Number(match[1]);
  const mes = Number(match[2]);
  if (ano < 2000 || ano > 2200 || mes < 1 || mes > 12) return null;
  return { ano, mes };
}

export function toIsoDate(date: Date): string {
  return [
    String(date.getUTCFullYear()),
    String(date.getUTCMonth() + 1).padStart(2, "0"),
    String(date.getUTCDate()).padStart(2, "0"),
  ].join("-");
}

export function moneyToCents(value: number): number | null {
  if (!Number.isFinite(value) || value <= 0 || value > MONEY_LIMIT) return null;
  const text = value.toFixed(10);
  const match = /^(\d+)\.(\d{10})$/.exec(text);
  if (!match) return null;
  const cents = Math.round(Number(match[1]) * 100 + Number(match[2].slice(0, 2)));
  const expected = Math.round(value * 100);
  if (cents !== expected) return null;
  if (!/^(\d+)\.(\d{2})0{8}$/.test(text)) {
    const scaled = Math.round(value * 100);
    if (Math.abs(value * 100 - scaled) > 1e-7) return null;
  }
  return cents;
}

export function formatCents(cents: number): string {
  const reais = cents / 100;
  return new Intl.NumberFormat("pt-BR", {
    style: "currency",
    currency: "BRL",
  }).format(reais);
}

export function validateLancamento(input: LancamentoDomain): LancamentoValidado {
  const descricao = normalizeText(input.descricao);
  if (descricao.length < 1 || descricao.length > 200) {
    throw new Error("Descrição deve ter entre 1 e 200 caracteres.");
  }

  const tipo = normalizeText(input.tipo).toUpperCase();
  if (tipo !== "RECEITA" && tipo !== "DESPESA") {
    throw new Error("Tipo deve ser RECEITA ou DESPESA.");
  }

  const categoria = normalizeText(input.categoria);
  if (categoria.length < 1 || categoria.length > 80) {
    throw new Error("Categoria deve ter entre 1 e 80 caracteres.");
  }

  const contraparte = normalizeText(input.contraparte);
  if (contraparte.length > 120) {
    throw new Error("Cliente/fornecedor deve ter até 120 caracteres.");
  }

  const cents = moneyToCents(input.valor);
  if (cents === null) {
    throw new Error("Valor inválido: use um valor positivo com até duas casas decimais.");
  }

  const competencia = parseDate(input.competencia);
  if (!competencia) throw new Error("Competência inválida.");

  const vencimento = input.vencimento ? parseDate(input.vencimento) : null;
  if (input.vencimento && !vencimento) throw new Error("Vencimento inválido.");

  const dataPagamento = input.dataPagamento ? parseDate(input.dataPagamento) : null;
  if (input.dataPagamento && !dataPagamento) throw new Error("Data de pagamento inválida.");

  return {
    descricao,
    tipo,
    categoria,
    contraparte: contraparte || null,
    valor: cents / 100,
    competencia,
    vencimento,
    dataPagamento,
  };
}

export function calculateStatus(
  dataPagamento: Date | null,
  vencimento: Date | null,
  reference: Date = new Date(),
): StatusLancamento {
  if (dataPagamento) return "PAGO";
  if (!vencimento) return "PENDENTE";
  const today = Date.UTC(
    reference.getUTCFullYear(),
    reference.getUTCMonth(),
    reference.getUTCDate(),
  );
  return vencimento.getTime() < today ? "ATRASADO" : "PENDENTE";
}

export function normalizeType(value: unknown): TipoLancamento | null {
  const tipo = normalizeText(value).toUpperCase();
  if (tipo === "RECEITA" || tipo === "DESPESA") return tipo;
  return null;
}

export function normalizeStatus(value: unknown): StatusLancamento | null {
  const status = normalizeText(value).toUpperCase();
  if (status === "PAGO" || status === "PENDENTE" || status === "ATRASADO") return status;
  return null;
}

export function paginate(page: number, limit: number, total: number): Paginacao {
  if (!Number.isInteger(page) || page < 1 || page > 100_000) {
    throw new Error("Página inválida.");
  }
  if (!Number.isInteger(limit) || limit < 1 || limit > 100) {
    throw new Error("Limite inválido.");
  }
  if (!Number.isInteger(total) || total < 0) {
    throw new Error("Total inválido.");
  }
  const lastPage = Math.max(1, Math.ceil(total / limit));
  return {
    page,
    limit,
    total,
    lastPage,
    offset: (page - 1) * limit,
  };
}

export function clampPage(page: number, limit: number, total: number): number {
  const pagination = paginate(page, limit, total);
  return Math.min(pagination.page, pagination.lastPage);
}

export function escapeCsvFormula(value: unknown): string {
  const text = String(value ?? "");
  const dangerous = /^[\t\r\n =+\-@]/.test(text);
  return dangerous ? `'${text}` : text;
}

export function sumMoney(values: readonly number[]): number {
  let cents = 0;
  for (const value of values) {
    const converted = moneyToCents(value);
    if (converted === null) throw new Error("Valor monetário inválido.");
    cents += converted;
  }
  return cents / 100;
}

export function categoryTotals(
  rows: readonly { categoria: string; tipo: TipoLancamento; valor: number }[],
): Record<string, { receita: number; despesa: number; saldo: number }> {
  const totals: Record<string, { receita: number; despesa: number; saldo: number }> = {};
  for (const row of rows) {
    const cents = moneyToCents(row.valor);
    if (cents === null) throw new Error("Valor monetário inválido.");
    const total = totals[row.categoria] ?? { receita: 0, despesa: 0, saldo: 0 };
    if (row.tipo === "RECEITA") total.receita += cents;
    else total.despesa += cents;
    total.saldo = total.receita - total.despesa;
    totals[row.categoria] = total;
  }
  for (const total of Object.values(totals)) {
    total.receita /= 100;
    total.despesa /= 100;
    total.saldo /= 100;
  }
  return totals;
}
