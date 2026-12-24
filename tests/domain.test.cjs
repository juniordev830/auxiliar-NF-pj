const test = require("node:test");
const assert = require("node:assert/strict");
const domain = require("../ControladorGastos/wwwroot/js/domain.js");

test("normaliza textos removendo espaços externos", () => {
  assert.equal(domain.normalizeText("  Desenvolvimento  "), "Desenvolvimento");
  assert.equal(domain.normalizeText(null), "");
  assert.equal(domain.normalizeText(42), "");
});

test("valida datas ISO em UTC", () => {
  assert.equal(domain.parseDate("2026-02-28").toISOString(), "2026-02-28T00:00:00.000Z");
  assert.equal(domain.parseDate("2024-02-29").toISOString(), "2024-02-29T00:00:00.000Z");
  for (const value of ["", "2026-2-01", "2026-02-30", "1999-12-31", "2201-01-01", "abc"]) {
    assert.equal(domain.parseDate(value), null);
  }
});

test("converte datas válidas para o formato ISO", () => {
  assert.equal(domain.toIsoDate(new Date("2026-12-23T18:30:00Z")), "2026-12-23");
});

test("valida períodos de competência", () => {
  assert.deepEqual(domain.parseMonth("2026-12"), { ano: 2026, mes: 12 });
  for (const value of ["", "2026-1", "2026-13", "1999-12", "2201-01"]) {
    assert.equal(domain.parseMonth(value), null);
  }
});

test("aceita valores monetários positivos com duas casas", () => {
  assert.equal(domain.moneyToCents(0.01), 1);
  assert.equal(domain.moneyToCents(12.34), 1234);
  assert.equal(domain.moneyToCents(100000000), 10000000000);
});

test("rejeita valores monetários inválidos", () => {
  for (const value of [0, -1, 12.345, Number.NaN, Number.POSITIVE_INFINITY, 100000001]) {
    assert.equal(domain.moneyToCents(value), null);
  }
});

test("formata valores em reais", () => {
  assert.match(domain.formatCents(1234), /12,34/);
  assert.match(domain.formatCents(1), /0,01/);
});

test("valida lançamento completo", () => {
  const result = domain.validateLancamento({
    descricao: "  Serviço de desenvolvimento  ",
    tipo: "receita",
    categoria: "  Serviços  ",
    contraparte: "  Cliente exemplo  ",
    valor: 1500,
    competencia: "2026-12-01",
    vencimento: "2026-12-10",
    dataPagamento: null,
  });
  assert.equal(result.descricao, "Serviço de desenvolvimento");
  assert.equal(result.tipo, "RECEITA");
  assert.equal(result.categoria, "Serviços");
  assert.equal(result.contraparte, "Cliente exemplo");
  assert.equal(result.valor, 1500);
  assert.equal(domain.toIsoDate(result.competencia), "2026-12-01");
});

test("rejeita descrição vazia ou longa", () => {
  for (const descricao of ["", "   ", "x".repeat(201)]) {
    assert.throws(() => domain.validateLancamento({
      descricao,
      tipo: "RECEITA",
      categoria: "Serviços",
      valor: 10,
      competencia: "2026-12-01",
    }));
  }
});

test("rejeita tipo e categoria inválidos", () => {
  assert.throws(() => domain.validateLancamento({
    descricao: "Teste",
    tipo: "OUTRO",
    categoria: "Serviços",
    valor: 10,
    competencia: "2026-12-01",
  }), /Tipo/);
  assert.throws(() => domain.validateLancamento({
    descricao: "Teste",
    tipo: "RECEITA",
    categoria: " ",
    valor: 10,
    competencia: "2026-12-01",
  }), /Categoria/);
});

test("rejeita contraparte longa", () => {
  assert.throws(() => domain.validateLancamento({
    descricao: "Teste",
    tipo: "DESPESA",
    categoria: "Software",
    contraparte: "x".repeat(121),
    valor: 10,
    competencia: "2026-12-01",
  }), /120/);
});

test("rejeita competência e vencimento inválidos", () => {
  assert.throws(() => domain.validateLancamento({
    descricao: "Teste",
    tipo: "RECEITA",
    categoria: "Serviços",
    valor: 10,
    competencia: "2026-02-30",
  }), /Competência/);
  assert.throws(() => domain.validateLancamento({
    descricao: "Teste",
    tipo: "RECEITA",
    categoria: "Serviços",
    valor: 10,
    competencia: "2026-12-01",
    vencimento: "2026-13-01",
  }), /Vencimento/);
});

test("calcula PAGO independentemente do vencimento", () => {
  assert.equal(domain.calculateStatus(
    new Date("2026-12-10T00:00:00Z"),
    new Date("2026-12-01T00:00:00Z"),
    new Date("2026-12-23T00:00:00Z"),
  ), "PAGO");
});

test("calcula ATRASADO antes do dia atual", () => {
  assert.equal(domain.calculateStatus(
    null,
    new Date("2026-12-22T00:00:00Z"),
    new Date("2026-12-23T00:00:00Z"),
  ), "ATRASADO");
});

test("calcula PENDENTE no vencimento ou sem vencimento", () => {
  assert.equal(domain.calculateStatus(
    null,
    new Date("2026-12-23T00:00:00Z"),
    new Date("2026-12-23T12:00:00Z"),
  ), "PENDENTE");
  assert.equal(domain.calculateStatus(
    null,
    null,
    new Date("2026-12-23T12:00:00Z"),
  ), "PENDENTE");
});

test("normaliza tipos e status aceitos", () => {
  assert.equal(domain.normalizeType(" receita "), "RECEITA");
  assert.equal(domain.normalizeType("DESPESA"), "DESPESA");
  assert.equal(domain.normalizeType("saldo"), null);
  assert.equal(domain.normalizeStatus(" atrasado "), "ATRASADO");
  assert.equal(domain.normalizeStatus("PAGO"), "PAGO");
  assert.equal(domain.normalizeStatus("outro"), null);
});

test("calcula paginação dentro dos limites", () => {
  assert.deepEqual(domain.paginate(2, 10, 21), {
    page: 2,
    limit: 10,
    total: 21,
    lastPage: 3,
    offset: 10,
  });
  assert.equal(domain.paginate(1, 10, 0).lastPage, 1);
  assert.equal(domain.clampPage(20, 10, 25), 3);
});

test("rejeita paginação fora dos limites", () => {
  assert.throws(() => domain.paginate(0, 10, 20), /Página/);
  assert.throws(() => domain.paginate(100001, 10, 20), /Página/);
  assert.throws(() => domain.paginate(1, 0, 20), /Limite/);
  assert.throws(() => domain.paginate(1, 101, 20), /Limite/);
  assert.throws(() => domain.paginate(1, 10, -1), /Total/);
});

test("protege texto CSV de fórmulas de planilha", () => {
  assert.equal(domain.escapeCsvFormula("=SOMA(A1:A2)"), "'=SOMA(A1:A2)");
  assert.equal(domain.escapeCsvFormula("+123"), "'+123");
  assert.equal(domain.escapeCsvFormula("@cliente"), "'@cliente");
  assert.equal(domain.escapeCsvFormula("\ttexto"), "'\ttexto");
  assert.equal(domain.escapeCsvFormula("Serviço"), "Serviço");
  assert.equal(domain.escapeCsvFormula(null), "");
});

test("soma valores monetários em centavos", () => {
  assert.equal(domain.sumMoney([0.10, 0.20, 0.01]), 0.31);
  assert.equal(domain.sumMoney([]), 0);
  assert.throws(() => domain.sumMoney([12.345]), /inválido/);
});

test("agrupa receitas e despesas por categoria", () => {
  const totals = domain.categoryTotals([
    { categoria: "Serviços", tipo: "RECEITA", valor: 10.50 },
    { categoria: "Serviços", tipo: "DESPESA", valor: 2.25 },
    { categoria: "Software", tipo: "DESPESA", valor: 0.75 },
  ]);
  assert.deepEqual(totals, {
    Serviços: { receita: 10.5, despesa: 2.25, saldo: 8.25 },
    Software: { receita: 0, despesa: 0.75, saldo: -0.75 },
  });
});

test("rejeita data de pagamento inválida", () => {
  assert.throws(() => domain.validateLancamento({
    descricao: "Teste",
    tipo: "RECEITA",
    categoria: "Serviços",
    valor: 10,
    competencia: "2026-12-01",
    dataPagamento: "2026-12-32",
  }), /pagamento/);
});

test("limita página solicitada ao último resultado", () => {
  assert.equal(domain.clampPage(1, 10, 100), 1);
  assert.equal(domain.clampPage(50, 10, 100), 10);
  assert.equal(domain.clampPage(50, 10, 0), 1);
});

test("aceita limites monetários e categorias sem movimento", () => {
  assert.equal(domain.moneyToCents(100_000_000), 10_000_000_000);
  assert.deepEqual(domain.categoryTotals([]), {});
  assert.throws(() => domain.categoryTotals([
    { categoria: "Teste", tipo: "RECEITA", valor: 1.001 },
  ]), /inválido/);
});

test("protege caracteres de controle no início do CSV", () => {
  assert.equal(domain.escapeCsvFormula(" \ntexto"), "' \ntexto");
  assert.equal(domain.escapeCsvFormula("  -texto"), "'  -texto");
  assert.equal(domain.escapeCsvFormula("-texto"), "'-texto");
  assert.equal(domain.escapeCsvFormula("texto seguro"), "texto seguro");
});

test("preserva precisão ao somar vários centavos", () => {
  const values = [0.01, 0.02, 0.03, 0.04, 0.05, 0.06, 0.07];
  assert.equal(domain.sumMoney(values), 0.28);
  assert.match(domain.formatCents(28), /0,28/);
});

test("valida corretamente anos bissextos", () => {
  assert.notEqual(domain.parseDate("2024-02-29"), null);
  assert.equal(domain.parseDate("2023-02-29"), null);
  assert.equal(domain.parseDate("2100-02-29"), null);
  assert.notEqual(domain.parseDate("2000-02-29"), null);
  assert.notEqual(domain.parseDate("2026-12-31"), null);
  assert.notEqual(domain.parseDate("2028-02-29"), null);
});

test("agrupa categorias literais que coincidem com propriedades de objetos", () => {
  const totals = domain.categoryTotals([
    { categoria: "constructor", tipo: "RECEITA", valor: 1.50 },
    { categoria: "constructor", tipo: "DESPESA", valor: 0.25 },
    { categoria: "toString", tipo: "DESPESA", valor: 0.50 },
    { categoria: "__proto__", tipo: "RECEITA", valor: 0.10 },
  ]);
  assert.equal(Object.getPrototypeOf(totals), Object.prototype);
  assert.deepEqual(totals, {
    constructor: { receita: 1.5, despesa: 0.25, saldo: 1.25 },
    toString: { receita: 0, despesa: 0.5, saldo: -0.5 },
    ["__proto__"]: { receita: 0.1, despesa: 0, saldo: 0.1 },
  });
});

test("não arredonda frações de centavos para valores válidos", () => {
  for (const value of [1e-12, 0.01000000001, 0.01999999999]) {
    assert.equal(domain.moneyToCents(value), null);
  }
  assert.equal(domain.moneyToCents(0.29), 29);
  assert.equal(domain.moneyToCents(99_999_999.99), 9999999999);
});
