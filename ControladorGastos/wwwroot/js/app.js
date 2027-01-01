"use strict";
(function () {
    const $ = (id) => document.getElementById(id);
    const money = (value) => new Intl.NumberFormat("pt-BR", {
        style: "currency",
        currency: "BRL",
    }).format(Number(value || 0));
    const pjUtils = globalThis.PjUtils;
    const { localDate, latestRequest } = pjUtils;
    const periodo = $("periodo");
    const competencia = $("competencia");
    const accessTokenInput = $("access-token");
    const filtro = $("filtro");
    const form = $("form");
    const cancelEdit = $("cancel-edit");
    const saveButton = $("save");
    const anterior = $("anterior");
    const proximo = $("proximo");
    const loads = latestRequest();
    const exports = latestRequest();
    periodo.value = localDate().slice(0, 7);
    competencia.value = localDate();
    let page = 1;
    let total = 0;
    const limit = 10;
    let accessToken = "";
    let editId = null;
    let editVersion = null;
    let sessionVersion = 0;
    let draftVersion = 0;
    let sessionTimer;
    function resetForm() {
        draftVersion++;
        editId = null;
        editVersion = null;
        form.reset();
        competencia.value = localDate();
        $("form-title").textContent = "Novo lançamento";
        cancelEdit.hidden = true;
    }
    function clearData() {
        for (const id of ["receitas", "despesas", "saldo", "realizado"]) {
            $(id).textContent = "—";
        }
        $("pendencias").textContent = "Pagamentos registrados";
        $("tabela").replaceChildren();
        $("vazio").hidden = true;
        $("paginacao").textContent = "";
        $("contagem").textContent = "Informe seu token de acesso.";
        anterior.disabled = true;
        proximo.disabled = true;
        page = 1;
        total = 0;
    }
    function notify(message, error = false) {
        const notice = $("notice");
        notice.textContent = message;
        notice.className = `notice ${error ? "error" : "success"}`;
    }
    function logout(message = "Sessão encerrada.") {
        accessToken = "";
        sessionVersion++;
        loads.cancel();
        exports.cancel();
        clearTimeout(sessionTimer);
        accessTokenInput.value = "";
        clearData();
        resetForm();
        saveButton.disabled = false;
        notify(message);
    }
    function touchSession() {
        clearTimeout(sessionTimer);
        if (accessToken) {
            sessionTimer = setTimeout(() => logout("Sessão encerrada por inatividade."), 15 * 60 * 1000);
        }
    }
    function openEntryForm(item, mode) {
        draftVersion++;
        const copying = mode === "copy";
        editId = copying ? null : item.id;
        editVersion = copying ? null : item.versao;
        $("form-title").textContent = copying ? "Duplicar lançamento" : "Editar lançamento";
        cancelEdit.hidden = false;
        for (const id of ["descricao", "tipo", "categoria", "contraparte", "valor"]) {
            const field = $(id);
            const key = id;
            field.value = (item[key] ?? "");
        }
        const vencimento = $("vencimento");
        const pagamento = $("pagamento");
        competencia.value = copying ? localDate() : item.competencia.slice(0, 10);
        vencimento.value = copying ? "" : (item.vencimento ?? "").slice(0, 10);
        pagamento.value = copying ? "" : (item.dataPagamento ?? "").slice(0, 10);
        $("descricao").focus();
    }
    function period() {
        const [ano, mes] = periodo.value.split("-");
        return new URLSearchParams({ ano, mes });
    }
    async function request(url, options = {}) {
        if (!accessToken) {
            throw new Error("Informe o token de acesso antes de continuar.");
        }
        const version = sessionVersion;
        touchSession();
        const ensureSession = () => {
            if (version !== sessionVersion)
                throw new DOMException("Sessão alterada", "AbortError");
        };
        try {
            const response = await fetch(url, {
                ...options,
                headers: { ...options.headers, Authorization: `Bearer ${accessToken}` },
            });
            ensureSession();
            if (response.status === 401) {
                logout("Token inválido. Acesse novamente.");
                throw new DOMException("Sessão inválida", "AbortError");
            }
            if (!response.ok) {
                const body = await response.json().catch(() => ({}));
                ensureSession();
                throw new Error(body.error || `Não foi possível completar a operação (${response.status}).`);
            }
            if (response.status === 204)
                return null;
            const data = await response.json();
            ensureSession();
            return data;
        }
        catch (error) {
            // Fetch/body failures from an earlier login must not surface in the new session.
            ensureSession();
            throw error;
        }
    }
    function cell(row, text, className = "") {
        const td = document.createElement("td");
        td.textContent = String(text ?? "");
        if (className)
            td.className = className;
        row.append(td);
        return td;
    }
    function row(item) {
        const tr = document.createElement("tr");
        const description = cell(tr, item.descricao, "desc");
        if (item.contraparte) {
            const counterpart = document.createElement("div");
            counterpart.className = "muted";
            counterpart.textContent = item.contraparte;
            description.append(counterpart);
        }
        cell(tr, item.tipo === "RECEITA" ? "Receita" : "Despesa");
        cell(tr, money(item.valor));
        const statusCell = cell(tr, "");
        const tag = document.createElement("span");
        tag.className = `tag ${item.status.toLowerCase()}`;
        tag.textContent = item.status;
        statusCell.append(tag);
        const actionCell = cell(tr, "");
        const payment = document.createElement("button");
        payment.type = "button";
        payment.className = "btn small ghost";
        payment.textContent = item.status === "PAGO" ? "Reabrir" : "Marcar pago";
        payment.addEventListener("click", async () => {
            payment.disabled = true;
            try {
                await request(`/api/pj/lancamentos/${item.id}/pagamento`, {
                    method: "PUT",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        dataPagamento: item.status === "PAGO" ? null : `${localDate()}T00:00:00`,
                        versao: item.versao,
                    }),
                });
                await load();
            }
            catch (error) {
                if (!(error instanceof DOMException && error.name === "AbortError")) {
                    notify(error instanceof Error ? error.message : "Falha ao atualizar pagamento.", true);
                }
            }
            finally {
                payment.disabled = false;
            }
        });
        const edit = document.createElement("button");
        edit.type = "button";
        edit.className = "btn small ghost";
        edit.textContent = "Editar";
        edit.addEventListener("click", () => openEntryForm(item, "edit"));
        const copy = document.createElement("button");
        copy.type = "button";
        copy.className = "btn small ghost";
        copy.textContent = "Duplicar";
        copy.addEventListener("click", () => openEntryForm(item, "copy"));
        const remove = document.createElement("button");
        remove.type = "button";
        remove.className = "btn small ghost";
        remove.textContent = "Excluir";
        remove.addEventListener("click", async () => {
            if (!confirm("Excluir este lançamento? A ação ficará registrada no histórico."))
                return;
            remove.disabled = true;
            try {
                await request(`/api/pj/lancamentos/${item.id}?versao=${encodeURIComponent(item.versao)}`, {
                    method: "DELETE",
                });
                await load();
            }
            catch (error) {
                if (!(error instanceof DOMException && error.name === "AbortError")) {
                    notify(error instanceof Error ? error.message : "Falha ao excluir lançamento.", true);
                }
            }
            finally {
                remove.disabled = false;
            }
        });
        const history = document.createElement("a");
        history.className = "btn small ghost";
        history.textContent = "Histórico";
        history.href = `/historico.html?id=${encodeURIComponent(item.id)}`;
        actionCell.append(payment, edit, copy, remove, history);
        return tr;
    }
    async function load() {
        if (!accessToken)
            return;
        const requestSet = loads.begin();
        const selected = period();
        const currentPage = page;
        try {
            const params = new URLSearchParams(selected);
            params.set("page", String(currentPage));
            params.set("limit", String(limit));
            if (filtro.value)
                params.set("status", filtro.value);
            const [summaryResponse, dataResponse] = await Promise.all([
                fetch(`/api/pj/resumo?${selected}`, {
                    signal: requestSet.signal,
                    headers: { Authorization: `Bearer ${accessToken}` },
                }),
                fetch(`/api/pj/lancamentos?${params}`, {
                    signal: requestSet.signal,
                    headers: { Authorization: `Bearer ${accessToken}` },
                }),
            ]);
            if (!requestSet.current())
                return;
            if (summaryResponse.status === 401 || dataResponse.status === 401) {
                logout("Token inválido. Acesse novamente.");
                return;
            }
            if (!summaryResponse.ok || !dataResponse.ok) {
                throw new Error("Não foi possível carregar os lançamentos.");
            }
            const summary = await summaryResponse.json();
            const data = await dataResponse.json();
            if (!requestSet.current())
                return;
            $("receitas").textContent = money(summary.receitasPrevistas);
            $("despesas").textContent = money(summary.despesasPrevistas);
            $("saldo").textContent = money(summary.saldoPrevisto);
            $("realizado").textContent = money(summary.saldoRealizado);
            $("pendencias").textContent = `${summary.quantidadeAtrasada} compromisso(s) em atraso`;
            total = data.total;
            const last = Math.max(1, Math.ceil(total / limit));
            if (currentPage > last) {
                page = last;
                await load();
                return;
            }
            $("tabela").replaceChildren(...data.items.map(row));
            $("contagem").textContent = `${total} lançamento(s) encontrado(s)`;
            $("vazio").hidden = total !== 0;
            anterior.disabled = page <= 1;
            proximo.disabled = page * limit >= total;
            $("paginacao").textContent = `Página ${page} de ${last}`;
            $("exportar").href = `/api/pj/exportar.csv?${period()}`;
        }
        catch (error) {
            if (requestSet.current() && !(error instanceof DOMException && error.name === "AbortError")) {
                clearData();
                const message = error instanceof Error ? error.message : "Falha ao carregar.";
                notify(message, true);
                $("contagem").textContent = "Falha ao carregar";
            }
        }
    }
    $("authorize").addEventListener("click", () => {
        const candidate = accessTokenInput.value.trim();
        logout("");
        if (!candidate) {
            notify("Informe um token de acesso válido.", true);
            return;
        }
        accessToken = candidate;
        touchSession();
        void load();
    });
    accessTokenInput.addEventListener("keydown", event => {
        if (event.key === "Enter") {
            event.preventDefault();
            $("authorize").click();
        }
    });
    $("logout").addEventListener("click", () => logout());
    cancelEdit.addEventListener("click", resetForm);
    $("exportar").addEventListener("click", async (event) => {
        event.preventDefault();
        if (!accessToken) {
            notify("Informe o token antes de exportar.", true);
            return;
        }
        const selectedMonth = periodo.value;
        const selected = period();
        const exportRequest = exports.begin();
        const stillCurrent = () => exportRequest.current() && periodo.value === selectedMonth;
        try {
            touchSession();
            const response = await fetch(`/api/pj/exportar.csv?${selected}`, {
                signal: exportRequest.signal,
                headers: { Authorization: `Bearer ${accessToken}` },
            });
            if (!stillCurrent())
                return;
            if (response.status === 401) {
                logout("Token inválido.");
                return;
            }
            if (!response.ok) {
                throw new Error(`Exportação não autorizada (${response.status}).`);
            }
            const blob = await response.blob();
            if (!stillCurrent())
                return;
            const fileUrl = URL.createObjectURL(blob);
            const anchor = document.createElement("a");
            try {
                anchor.href = fileUrl;
                anchor.download = `lancamentos-pj-${selectedMonth}.csv`;
                document.body.append(anchor);
                anchor.click();
            }
            finally {
                try {
                    anchor.remove();
                }
                finally {
                    setTimeout(() => URL.revokeObjectURL(fileUrl), 1000);
                }
            }
        }
        catch (error) {
            if (stillCurrent())
                notify(error instanceof Error ? error.message : "Falha ao exportar.", true);
        }
    });
    periodo.addEventListener("change", () => {
        exports.cancel();
        page = 1;
        void load();
    });
    filtro.addEventListener("change", () => {
        page = 1;
        void load();
    });
    anterior.addEventListener("click", () => {
        if (page > 1) {
            page--;
            void load();
        }
    });
    proximo.addEventListener("click", () => {
        if (page * limit < total) {
            page++;
            void load();
        }
    });
    form.addEventListener("input", () => { draftVersion++; });
    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (saveButton.disabled)
            return;
        saveButton.disabled = true;
        const version = sessionVersion;
        const submittedDraft = draftVersion;
        const target = editId;
        const body = {
            ...(target === null ? {} : { versao: editVersion }),
            descricao: $("descricao").value,
            tipo: $("tipo").value,
            categoria: $("categoria").value,
            contraparte: $("contraparte").value,
            valor: Number($("valor").value),
            competencia: `${competencia.value}T00:00:00`,
            vencimento: $("vencimento").value
                ? `${$("vencimento").value}T00:00:00`
                : null,
            dataPagamento: $("pagamento").value
                ? `${$("pagamento").value}T00:00:00`
                : null,
        };
        try {
            await request(`/api/pj/lancamentos${target === null ? "" : `/${target}`}`, {
                method: target === null ? "POST" : "PUT",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(body),
            });
            // A user can start another entry while the request is in progress.
            // Preserve that newer draft and the chosen period; only reset the
            // submitted form if it is still the same revision.
            if (submittedDraft === draftVersion) {
                resetForm();
                page = 1;
                periodo.value = body.competencia.slice(0, 7);
                notify("Lançamento salvo com sucesso.");
            }
            else {
                notify("Lançamento salvo com sucesso. Rascunho atual preservado.");
            }
            await load();
        }
        catch (error) {
            if (!(error instanceof DOMException && error.name === "AbortError")) {
                notify(error instanceof Error ? error.message : "Falha ao salvar lançamento.", true);
            }
        }
        finally {
            if (version === sessionVersion)
                saveButton.disabled = false;
        }
    });
    clearData();
})();
