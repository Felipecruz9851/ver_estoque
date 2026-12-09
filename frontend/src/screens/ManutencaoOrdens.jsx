import React, { useEffect, useId, useMemo, useRef, useState } from "react";
import { apiCall } from "../api";
import Topbar from "../components/Topbar";
import Icon from "../components/Icon";
import { formatarPerc, formatarQtd } from "../utils/formatters";

const STATUS_META = {
  PODE_POSTERGAR: {
    label: "Pode Postergar",
    badgeClass: "bg-[#EBF4EC] text-[#245D31] border-[#3B6E4C]/30",
    dotClass: "bg-[#3B6E4C]",
  },
  CRITICA: {
    label: "Crítica",
    badgeClass: "bg-[#FFEBEE] text-[#B84A39] border-[#B84A39]/30",
    dotClass: "bg-[#B84A39]",
  },
  MANTER: {
    label: "Manter",
    badgeClass: "bg-[#F5F5F5] text-[#424242] border-[#D4D4D4]",
    dotClass: "bg-[#757575]",
  },
  SEM_DEMANDA: {
    label: "Sem Demanda",
    badgeClass: "bg-[#F8FAFC] text-[#475569] border-[#CBD5E1]",
    dotClass: "bg-[#64748B]",
  },
  PRIORIDADE_2030: {
    label: "Prioridade 2030",
    badgeClass: "bg-[#FBF7F4] text-[#8B5A2B] border-[#8B5A2B]/35",
    dotClass: "bg-[#8B5A2B]",
  },
};

const CHIPS_STATUS = [
  { value: "todos", label: "Todos" },
  { value: "PODE_POSTERGAR", label: "Pode Postergar" },
  { value: "CRITICA", label: "Crítica" },
  { value: "MANTER", label: "Manter" },
  { value: "SEM_DEMANDA", label: "Sem Demanda" },
  { value: "PRIORIDADE_2030", label: "Prioridade 2030" },
];

const PRIORIDADE_BADGE = {
  ALTA: "bg-[#FFEBEE] text-[#B84A39] border-[#B84A39]/30",
  MEDIA: "bg-[#FEF3C7] text-[#92400E] border-[#F59E0B]/40",
  MÉDIA: "bg-[#FEF3C7] text-[#92400E] border-[#F59E0B]/40",
  BAIXA: "bg-[#F5F5F5] text-[#424242] border-[#D4D4D4]",
  DADOS: "bg-[#F8FAFC] text-[#475569] border-[#CBD5E1]",
};

function useLightDismissDialog(dialogRef, aberto, onFechar) {
  const closingProgrammaticallyRef = useRef(false);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (aberto && !dialog.open) {
      closingProgrammaticallyRef.current = false;
      dialog.showModal();
    } else if (!aberto && dialog.open) {
      closingProgrammaticallyRef.current = true;
      dialog.close();
    }
  }, [aberto, dialogRef]);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (!("closedBy" in HTMLDialogElement.prototype)) {
      const handleBackdropClick = (event) => {
        if (event.target !== dialog) return;
        const rect = dialog.getBoundingClientRect();
        const isDialogContent =
          rect.top <= event.clientY &&
          event.clientY <= rect.top + rect.height &&
          rect.left <= event.clientX &&
          event.clientX <= rect.left + rect.width;
        if (isDialogContent) return;
        dialog.close();
      };
      dialog.addEventListener("click", handleBackdropClick);
      return () => dialog.removeEventListener("click", handleBackdropClick);
    }
  }, [dialogRef]);

  const handleClose = () => {
    if (closingProgrammaticallyRef.current) {
      closingProgrammaticallyRef.current = false;
      return;
    }
    onFechar();
  };

  return handleClose;
}

function StatusBadge({ status }) {
  const meta = STATUS_META[status] || {
    label: status || "—",
    badgeClass: "bg-[#F5F5F5] text-[#424242] border-[#D4D4D4]",
    dotClass: "bg-[#757575]",
  };
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-xs border text-[11px] font-semibold whitespace-nowrap ${meta.badgeClass}`}
    >
      <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${meta.dotClass}`} aria-hidden="true" />
      {meta.label}
    </span>
  );
}

function formatarDataIsoCurta(iso) {
  if (!iso || typeof iso !== "string") return "";
  const m = iso.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  return m ? `${m[3]}/${m[2]}/${m[1]}` : iso;
}

function formatarSubregraResumo(sub) {
  const partesCodigo = [];
  const prefs = Array.isArray(sub.prefixos) && sub.prefixos.length > 0 ? sub.prefixos.join(", ") : "";
  if (prefs) partesCodigo.push(prefs);
  if (sub.sufixo) partesCodigo.push(`*${sub.sufixo}`);
  if (sub.len_min != null || sub.len_max != null) {
    partesCodigo.push(`[${sub.len_min ?? ""}..${sub.len_max ?? ""} chars]`);
  }
  if (Array.isArray(sub.excluir_prefixos) && sub.excluir_prefixos.length > 0) {
    partesCodigo.push(`(exceto ${sub.excluir_prefixos.join(", ")})`);
  }
  const blocoCodigo = partesCodigo.join(" ");

  const partesDesc = [];
  if (Array.isArray(sub.prefixos_descricao) && sub.prefixos_descricao.length > 0) {
    partesDesc.push(`desc inicia com ${sub.prefixos_descricao.join(", ")}`);
  }
  if (Array.isArray(sub.termos_descricao) && sub.termos_descricao.length > 0) {
    const alvo = sub.incluir_especificacao ? "desc/espf" : "desc";
    partesDesc.push(`${alvo} ∈ [${sub.termos_descricao.join(", ")}]`);
  }
  if (Array.isArray(sub.excluir_termos_descricao) && sub.excluir_termos_descricao.length > 0) {
    partesDesc.push(`sem [${sub.excluir_termos_descricao.join(", ")}]`);
  }
  const blocoDesc = partesDesc.join(" ");

  const blocos = [];
  if (blocoCodigo && (sub.prefixos_descricao?.length > 0 || sub.termos_descricao?.length > 0)) {
    const op = String(sub.modo_combinacao || "AND").toUpperCase() === "OR" ? " OU " : " E ";
    blocos.push(`${blocoCodigo}${op}${blocoDesc}`);
  } else if (blocoCodigo) {
    blocos.push(blocoDesc ? `${blocoCodigo} ${blocoDesc}` : blocoCodigo);
  } else if (blocoDesc) {
    blocos.push(blocoDesc);
  }

  if (sub.data_inicio || sub.data_fim) {
    const ini = formatarDataIsoCurta(sub.data_inicio) || "...";
    const fim = formatarDataIsoCurta(sub.data_fim) || "...";
    blocos.push(`abertura ${ini}..${fim}`);
  }
  if (sub.somente_sem_descricao) {
    blocos.push("(fallback sem descrição)");
  }

  return blocos.join(" • ") || "Regra condicional";
}

/**
 * Modal de Drill-Down da Cadeia de Impacto e Fatias da OP (<dialog closedby="any">).
 */
function ModalDetalheOrdem({
  aberto,
  ordemAlvo,
  dados,
  carregando,
  erro,
  onFechar,
  onSelecionarOrdem,
}) {
  const dialogRef = useRef(null);
  const titleId = useId();
  const handleClose = useLightDismissDialog(dialogRef, aberto, onFechar);

  const resumo = dados?.resumo;
  const fatias = dados?.fatias || [];
  const arvore = dados?.arvore_impacto || [];
  const outrasOps = dados?.outras_ops_item || [];

  const saldoTotal = Number(resumo?.saldo || 0);
  const qtdCrit = Number(resumo?.qtd_critica || 0);
  const qtdPost = Number(resumo?.qtd_postergavel || 0);
  const qtdSemDem = Number(resumo?.qtd_sem_demanda || 0);
  const qtdPostFutura = Math.max(0, Number((qtdPost - qtdSemDem).toFixed(2)));
  const denom = saldoTotal > 0 ? saldoTotal : qtdCrit + qtdPostFutura + qtdSemDem || 1;
  const pctCrit = Math.min(100, (qtdCrit / denom) * 100);
  const pctPost = Math.min(100 - pctCrit, (qtdPostFutura / denom) * 100);
  const pctSemDem = Math.min(100 - pctCrit - pctPost, (qtdSemDem / denom) * 100);

  return (
    <dialog
      ref={dialogRef}
      closedby="any"
      aria-labelledby={titleId}
      onClose={handleClose}
      className="w-[calc(100%-1.5rem)] max-w-6xl bg-white rounded-sm border border-[#EAEAEA] shadow-2xl p-0 overflow-hidden m-auto max-h-[92vh] text-[#1A1A1A] backdrop:bg-black/55 backdrop:backdrop-blur-sm"
    >
      {aberto && (
        <div className="flex flex-col max-h-[92vh] overflow-hidden">
          <header className="px-5 py-4 bg-white border-b border-[#EAEAEA] flex items-start justify-between gap-3 shrink-0">
            <div className="min-w-0">
              <div className="flex items-center gap-2 text-[11px] uppercase tracking-wider text-[#8B5A2B] font-semibold">
                <Icon name="account_tree" className="w-4 h-4" />
                <span>Cadeia de Impacto e Desdobramento</span>
                {dados?.data_referencia && (
                  <span className="font-mono text-[#757575] font-normal">
                    • Ref: {dados.data_referencia}
                  </span>
                )}
              </div>
              <h2
                id={titleId}
                className="text-base sm:text-lg font-semibold text-[#1A1A1A] mt-0.5 flex flex-wrap items-center gap-2"
              >
                <span>Ordem</span>
                <span className="font-mono">{resumo?.ordem || ordemAlvo || "—"}</span>
                {resumo && <StatusBadge status={resumo.status} />}
                {resumo?.em_atraso && (
                  <span className="px-1.5 py-0.5 rounded-xs text-[10px] font-bold bg-[#B84A39] text-white">
                    ATRASO
                  </span>
                )}
                {(resumo?.eh_2030 || resumo?.origem_2030_cadeia) && (
                  <span className="px-1.5 py-0.5 rounded-xs text-[10px] font-bold bg-[#8B5A2B] text-white">
                    2030
                  </span>
                )}
              </h2>
              {resumo && (
                <p className="text-xs text-[#555555] mt-1 truncate">
                  <span className="font-mono font-semibold text-[#1A1A1A]">{resumo.item}</span> —{" "}
                  {resumo.descricao} • Fábrica:{" "}
                  <span className="font-mono font-semibold">{resumo.fabrica}</span> (Nível{" "}
                  {resumo.nivel_estrutura})
                </p>
              )}
            </div>

            <button
              type="button"
              onClick={onFechar}
              aria-label="Fechar detalhamento da cadeia"
              className="touch-target p-1.5 rounded-xs text-[#757575] hover:text-[#1A1A1A] hover:bg-[#F5F5F5] transition-colors cursor-pointer shrink-0"
            >
              <Icon name="close" className="w-5 h-5" />
            </button>
          </header>

          <div className="flex-1 overflow-y-auto p-5 space-y-5 bg-[#F8F8F8]">
            {carregando ? (
              <div className="py-16 flex flex-col items-center justify-center gap-2.5 text-xs text-[#757575]">
                <Icon name="progress_activity" className="w-6 h-6 animate-spin text-[#8B5A2B]" />
                <span>Carregando cadeia de impacto e fatias da ordem...</span>
              </div>
            ) : erro ? (
              <div className="p-4 bg-[#FFEBEE] border border-[#B84A39]/30 rounded-sm text-xs text-[#B84A39] flex items-center gap-2">
                <Icon name="error" className="w-4 h-4 shrink-0" />
                <span>{erro}</span>
              </div>
            ) : resumo ? (
              <>
                {/* Cards Resumo + Barra Proporcional */}
                <section className="bg-white border border-[#EAEAEA] rounded-sm p-4 space-y-4">
                  <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-3 text-xs">
                    <div>
                      <span className="text-[10px] uppercase tracking-wider text-[#757575] block">
                        Saldo OP / Est. L
                      </span>
                      <span className="font-mono font-semibold text-sm text-[#1A1A1A] tabular-nums">
                        {formatarQtd(resumo.saldo)}
                      </span>
                      <span className="text-[11px] text-[#757575] ml-1.5 font-mono tabular-nums">
                        (Est: {formatarQtd(resumo.estoque_item)})
                      </span>
                    </div>
                    <div>
                      <span className="text-[10px] uppercase tracking-wider text-[#757575] block">
                        Entrega Atual
                      </span>
                      <span
                        className={`font-mono font-semibold text-sm tabular-nums ${
                          resumo.em_atraso ? "text-[#B84A39]" : "text-[#1A1A1A]"
                        }`}
                      >
                        {resumo.data_entrega_atual || "—"}
                      </span>
                    </div>
                    <div>
                      <span className="text-[10px] uppercase tracking-wider text-[#757575] block">
                        Data Sugerida
                      </span>
                      <span className="font-mono font-semibold text-sm text-[#1A1A1A] tabular-nums">
                        {resumo.data_sugerida || "—"}
                      </span>
                      {resumo.data_limite_teorica &&
                        resumo.data_limite_teorica !== resumo.data_sugerida && (
                          <span className="block text-[10px] font-mono text-[#757575]">
                            Limite teór.: {resumo.data_limite_teorica}
                          </span>
                        )}
                    </div>
                    <div>
                      <span className="text-[10px] uppercase tracking-wider text-[#757575] block">
                        Variação (d.u. / d.c.)
                      </span>
                      <span className="font-mono font-semibold text-sm tabular-nums">
                        {resumo.variacao_dias_uteis !== null &&
                        resumo.variacao_dias_uteis !== undefined
                          ? `${resumo.variacao_dias_uteis > 0 ? "+" : ""}${resumo.variacao_dias_uteis} d.u.`
                          : "—"}
                      </span>
                      {resumo.variacao_dias_corridos !== null &&
                        resumo.variacao_dias_corridos !== undefined && (
                          <span className="text-[11px] text-[#757575] ml-1 font-mono tabular-nums">
                            ({resumo.variacao_dias_corridos > 0 ? "+" : ""}
                            {resumo.variacao_dias_corridos} d.c.)
                          </span>
                        )}
                    </div>
                    <div>
                      <span className="text-[10px] uppercase tracking-wider text-[#757575] block">
                        Prazo Próprio
                      </span>
                      <span className="font-mono font-semibold text-sm tabular-nums">
                        {resumo.prazo_proprio_du} d.u.
                      </span>
                      <span className="block text-[10px] text-[#757575] truncate" title={resumo.regra_prazo_propria}>
                        {resumo.regra_prazo_propria}
                      </span>
                    </div>
                    <div>
                      <span className="text-[10px] uppercase tracking-wider text-[#757575] block">
                        Abertura OP / Pedido
                      </span>
                      <span className="font-mono text-xs text-[#1A1A1A] tabular-nums">
                        {resumo.data_abertura || "—"}
                      </span>
                      {resumo.data_abertura_sugerida && (
                        <span
                          className="block text-[10px] font-mono text-[#8B5A2B] font-semibold"
                          title="Data de abertura sugerida pela configuração da fábrica"
                        >
                          Ab. sug.: {resumo.data_abertura_sugerida}
                        </span>
                      )}
                      <span className="block text-[10px] font-mono text-[#757575]">
                        {resumo.pedido_op ? `Ped. ${resumo.pedido_op}` : "Sem pedido OP"}
                      </span>
                    </div>
                  </div>

                  {/* Barra Proporcional Visual */}
                  <div className="pt-2 border-t border-[#EEEEEE] space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                      <span className="font-semibold text-[#1A1A1A] flex items-center gap-1.5">
                        <Icon name="call_split" className="w-4 h-4 text-[#8B5A2B]" />
                        Composição do Saldo da OP ({formatarQtd(saldoTotal)} un.)
                      </span>
                      <div className="flex flex-wrap items-center gap-3 text-[11px] font-mono tabular-nums">
                        <span className="inline-flex items-center gap-1.5">
                          <span className="w-2.5 h-2.5 rounded-xs bg-[#B84A39]" />
                          Crítica / Imediata: <strong>{formatarQtd(qtdCrit)}</strong> (
                          {formatarPerc(pctCrit)})
                        </span>
                        <span className="inline-flex items-center gap-1.5">
                          <span className="w-2.5 h-2.5 rounded-xs bg-[#3B6E4C]" />
                          Postergável (futuro): <strong>{formatarQtd(qtdPostFutura)}</strong> (
                          {formatarPerc(pctPost)})
                        </span>
                        <span className="inline-flex items-center gap-1.5">
                          <span className="w-2.5 h-2.5 rounded-xs bg-[#94A3B8]" />
                          Sem Demanda: <strong>{formatarQtd(qtdSemDem)}</strong> (
                          {formatarPerc(pctSemDem)})
                        </span>
                      </div>
                    </div>
                    <div
                      className="w-full h-3 bg-[#EEEEEE] rounded-xs overflow-hidden flex"
                      role="img"
                      aria-label={`Distribuição do saldo: ${formatarQtd(qtdCrit)} crítica, ${formatarQtd(qtdPostFutura)} postergável para datas futuras, ${formatarQtd(qtdSemDem)} sem demanda`}
                    >
                      {pctCrit > 0 && (
                        <div
                          className="bg-[#B84A39] h-full transition-all"
                          style={{ width: `${pctCrit}%` }}
                          title={`Crítica / Imediata: ${formatarQtd(qtdCrit)}`}
                        />
                      )}
                      {pctPost > 0 && (
                        <div
                          className="bg-[#3B6E4C] h-full transition-all"
                          style={{ width: `${pctPost}%` }}
                          title={`Postergável (futuro): ${formatarQtd(qtdPostFutura)}`}
                        />
                      )}
                      {pctSemDem > 0 && (
                        <div
                          className="bg-[#94A3B8] h-full transition-all"
                          style={{ width: `${pctSemDem}%` }}
                          title={`Sem Demanda: ${formatarQtd(qtdSemDem)}`}
                        />
                      )}
                    </div>
                  </div>
                </section>

                {/* Tabela de Fatias da OP */}
                <section className="bg-white border border-[#EAEAEA] rounded-sm overflow-hidden">
                  <div className="px-4 py-2.5 border-b border-[#EAEAEA] bg-[#FAFAFA] flex items-center justify-between">
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-[#1A1A1A]">
                      Fatias de Consumo Alocadas ({fatias.length})
                    </h3>
                    {resumo.pode_desdobrar && (
                      <span className="text-[11px] font-medium text-[#8B5A2B] bg-[#FBF7F4] border border-[#8B5A2B]/30 px-2 py-0.5 rounded-xs">
                        Desdobramento possível • Próx. fatia: {resumo.proxima_data_fatia || "—"}
                      </span>
                    )}
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-left border-separate border-spacing-0 text-xs">
                      <thead className="bg-[#F8F8F8] text-[10px] uppercase tracking-wider text-[#555555]">
                        <tr>
                          <th scope="col" className="px-3 py-2 border-b border-[#EAEAEA]">Tipo</th>
                          <th scope="col" className="px-3 py-2 border-b border-[#EAEAEA] text-right">Qtd</th>
                          <th scope="col" className="px-3 py-2 border-b border-[#EAEAEA]">OP Consumidora</th>
                          <th scope="col" className="px-3 py-2 border-b border-[#EAEAEA]">Item Consumidor</th>
                          <th scope="col" className="px-3 py-2 border-b border-[#EAEAEA]">Fábrica Cons.</th>
                          <th scope="col" className="px-3 py-2 border-b border-[#EAEAEA] text-right">LT Cons.</th>
                          <th scope="col" className="px-3 py-2 border-b border-[#EAEAEA]">Limite Teór.</th>
                          <th scope="col" className="px-3 py-2 border-b border-[#EAEAEA]">Data Sugerida</th>
                          <th scope="col" className="px-3 py-2 border-b border-[#EAEAEA]">Pedido Raiz</th>
                          <th scope="col" className="px-3 py-2 border-b border-[#EAEAEA]">Entrega Raiz</th>
                          <th scope="col" className="px-3 py-2 border-b border-[#EAEAEA]">Selos</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#EEEEEE]">
                        {fatias.map((f, idx) => (
                          <tr key={`${f.tipo}-${f.op_consumidora}-${idx}`} className="hover:bg-[#FAFAFA]">
                            <td className="px-3 py-2 font-medium">
                              {f.tipo === "ativa" ? (
                                <span className="px-1.5 py-0.5 rounded-xs bg-[#EBF4EC] text-[#245D31] text-[10px] font-semibold">
                                  Ativa
                                </span>
                              ) : (
                                <span className="px-1.5 py-0.5 rounded-xs bg-[#F1F5F9] text-[#475569] text-[10px] font-semibold">
                                  Sobra s/ demanda
                                </span>
                              )}
                            </td>
                            <td className="px-3 py-2 text-right font-mono font-semibold tabular-nums">
                              {formatarQtd(f.qtd)}
                            </td>
                            <td className="px-3 py-2 font-mono">{f.op_consumidora || "—"}</td>
                            <td className="px-3 py-2 font-mono">{f.item_consumidor || "—"}</td>
                            <td className="px-3 py-2">{f.fabrica_consumidora || "—"}</td>
                            <td className="px-3 py-2 text-right font-mono tabular-nums">
                              {f.lt_consumidor_du ? `${f.lt_consumidor_du} d.u.` : "—"}
                            </td>
                            <td className="px-3 py-2 font-mono tabular-nums">
                              {f.data_limite_teorica || "—"}
                            </td>
                            <td className="px-3 py-2 font-mono font-semibold tabular-nums">
                              {f.data_sugerida || "—"}
                            </td>
                            <td className="px-3 py-2 font-mono">{f.raiz_pedido || "—"}</td>
                            <td className="px-3 py-2 font-mono tabular-nums">
                              {f.raiz_entrega_pedido || "—"}
                            </td>
                            <td className="px-3 py-2">
                              <div className="flex flex-wrap gap-1">
                                {f.origem_2030 && (
                                  <span className="px-1.5 py-0.2 rounded-xs bg-[#8B5A2B] text-white text-[10px] font-bold">
                                    2030
                                  </span>
                                )}
                                {f.origem_ancora === "lote_estoque" && (
                                  <span className="px-1.5 py-0.2 rounded-xs bg-[#F5F5F5] border border-[#D4D4D4] text-[#424242] text-[10px]">
                                    Lote/Estoque
                                  </span>
                                )}
                                {f.origem_ancora === "entrega_pedido" && (
                                  <span className="px-1.5 py-0.2 rounded-xs bg-[#FBF7F4] border border-[#8B5A2B]/30 text-[#8B5A2B] text-[10px]">
                                    Entrega Pedido
                                  </span>
                                )}
                                {f.prazo_pendente_consumidor && (
                                  <span className="px-1.5 py-0.2 rounded-xs bg-[#FEF3C7] border border-[#F59E0B]/40 text-[#92400E] text-[10px]">
                                    Prazo prov.
                                  </span>
                                )}
                              </div>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </section>

                {/* Stepper Vertical: Árvore de Impacto (Nível a Nível) */}
                <section className="bg-white border border-[#EAEAEA] rounded-sm p-4 space-y-3">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-[#1A1A1A] flex items-center gap-1.5">
                    <Icon name="account_tree" className="w-4 h-4 text-[#8B5A2B]" />
                    Árvore de Impacto (Nível a Nível)
                  </h3>
                  {arvore.length === 0 ? (
                    <p className="text-xs text-[#757575]">
                      Sem cadeia ativa vinculada (ordem sem demanda ou totalmente coberta por estoque).
                    </p>
                  ) : (
                    <ol className="relative space-y-3 pl-5 before:content-[''] before:absolute before:left-[9px] before:top-2 before:bottom-2 before:w-px before:bg-[#E0E0E0]">
                      {arvore.map((elo, idx) => {
                        const isRaiz = elo.papel === "raiz";
                        const isAlvo = elo.papel === "alvo";
                        const expTotal =
                          Number(elo.prazo_expedicao || 0) + Number(elo.margem_expedicao || 0);
                        return (
                          <li key={`${elo.ordem}-${idx}`} className="relative pl-4">
                            <span
                              aria-hidden="true"
                              className={`absolute -left-[16px] top-1.5 w-3 h-3 rounded-full border-2 border-white shadow-xs ${
                                isAlvo
                                  ? "bg-[#8B5A2B]"
                                  : isRaiz
                                  ? "bg-[#1A1A1A]"
                                  : "bg-[#757575]"
                              }`}
                            />
                            <div
                              className={`p-3 rounded-sm border text-xs ${
                                isAlvo
                                  ? "bg-[#FBF7F4] border-[#8B5A2B]/40"
                                  : "bg-[#FAFAFA] border-[#EAEAEA]"
                              }`}
                            >
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <div className="flex flex-wrap items-center gap-2">
                                  <span
                                    className={`px-1.5 py-0.5 rounded-xs text-[10px] font-bold uppercase ${
                                      isRaiz
                                        ? "bg-[#1A1A1A] text-white"
                                        : isAlvo
                                        ? "bg-[#8B5A2B] text-white"
                                        : "bg-white border border-[#D4D4D4] text-[#424242]"
                                    }`}
                                  >
                                    {isRaiz ? "Raiz" : isAlvo ? "OP Alvo" : "Intermediária"} • Nível{" "}
                                    {elo.nivel}
                                  </span>
                                  <span className="font-mono font-bold text-[#1A1A1A]">
                                    OP {elo.ordem}
                                  </span>
                                  <span className="font-mono text-[#424242]">{elo.item}</span>
                                  <span className="text-[#555555] truncate max-w-[260px]" title={elo.descricao}>
                                    {elo.descricao}
                                  </span>
                                </div>
                                <div className="flex flex-wrap items-center gap-1.5">
                                  <span className="px-1.5 py-0.5 rounded-xs bg-white border border-[#E0E0E0] font-mono text-[11px]">
                                    {elo.fabrica}
                                  </span>
                                  {elo.modo_programacao === "paralela" && (
                                    <span className="px-1.5 py-0.5 rounded-xs bg-[#FBF7F4] border border-[#8B5A2B]/40 text-[#8B5A2B] text-[10px] font-semibold">
                                      Paralela
                                    </span>
                                  )}
                                  {elo.comportamento_2030_aplicado === "adotar_abertura_pai" && (
                                    <span className="px-1.5 py-0.5 rounded-xs bg-[#EBF4EC] border border-[#3B6E4C]/30 text-[#245D31] text-[10px] font-semibold">
                                      2030 → Adotou Abertura Pai
                                    </span>
                                  )}
                                  {elo.eh_2030 && (
                                    <span className="px-1.5 py-0.5 rounded-xs bg-[#8B5A2B] text-white text-[10px] font-bold">
                                      2030
                                    </span>
                                  )}
                                </div>
                              </div>

                              <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-[#424242] font-mono tabular-nums">
                                {elo.pedido && (
                                  <span>
                                    Pedido: <strong>{elo.pedido}</strong>
                                    {elo.cliente ? ` (${elo.cliente})` : ""}
                                  </span>
                                )}
                                {isRaiz && elo.entrega_pedido && (
                                  <span>
                                    Entrega Pedido: <strong>{elo.entrega_pedido}</strong>{" "}
                                    {expTotal > 0 && (
                                      <span className="text-[#757575]">
                                        − ({elo.prazo_expedicao || 0} + {elo.margem_expedicao || 0}{" "}
                                        d.u. exp.)
                                      </span>
                                    )}
                                  </span>
                                )}
                                <span>
                                  Alvo Pronto: <strong>{elo.data_alvo_pronto || "—"}</strong>
                                </span>
                                <span>
                                  − {elo.prazo_producao_du} d.u.{" "}
                                  <span className="text-[#757575] font-sans">
                                    ({elo.regra_prazo || "padrão"})
                                  </span>
                                </span>
                                {elo.data_abertura_teorica && (
                                  <span>
                                    Ab. Teór: <strong>{elo.data_abertura_teorica}</strong>
                                  </span>
                                )}
                                <span className="text-[#8B5A2B] font-semibold">
                                  → Nec. Componentes: {elo.data_nec_componentes || "—"}
                                </span>
                              </div>

                              {elo.prazo_pendente && (
                                <div className="mt-2 p-2 rounded-xs bg-[#FEF3C7] border border-[#F59E0B]/40 text-[#92400E] text-[11px] flex items-start gap-1.5">
                                  <Icon name="warning" className="w-4 h-4 shrink-0 mt-0.5" />
                                  <span>
                                    <strong>Prazo provisório:</strong>{" "}
                                    {elo.motivo_pendencia ||
                                      "Regra de lead time pendente de validação para esta fábrica/subgrupo."}
                                  </span>
                                </div>
                              )}
                            </div>
                          </li>
                        );
                      })}
                    </ol>
                  )}
                </section>

                {/* Demais OPs abertas do mesmo item em ordem FIFO */}
                <section className="bg-white border border-[#EAEAEA] rounded-sm overflow-hidden">
                  <div className="px-4 py-2.5 border-b border-[#EAEAEA] bg-[#FAFAFA] flex items-center justify-between">
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-[#1A1A1A]">
                      Demais OPs do Item {resumo.item} em Ordem FIFO ({outrasOps.length})
                    </h3>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-left border-separate border-spacing-0 text-xs">
                      <thead className="bg-[#F8F8F8] text-[10px] uppercase tracking-wider text-[#555555]">
                        <tr>
                          <th scope="col" className="px-3 py-2 border-b border-[#EAEAEA]">Ordem</th>
                          <th scope="col" className="px-3 py-2 border-b border-[#EAEAEA]">Fábrica</th>
                          <th scope="col" className="px-3 py-2 border-b border-[#EAEAEA]">Pedido OP</th>
                          <th scope="col" className="px-3 py-2 border-b border-[#EAEAEA] text-right">Saldo</th>
                          <th scope="col" className="px-3 py-2 border-b border-[#EAEAEA]">Abertura</th>
                          <th scope="col" className="px-3 py-2 border-b border-[#EAEAEA]">Entrega Atual</th>
                          <th scope="col" className="px-3 py-2 border-b border-[#EAEAEA]">Data Sugerida</th>
                          <th scope="col" className="px-3 py-2 border-b border-[#EAEAEA]">Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#EEEEEE]">
                        {outrasOps.map((op) => (
                          <tr
                            key={op.ordem}
                            className={op.atual ? "bg-[#FBF7F4]" : "hover:bg-[#FAFAFA]"}
                          >
                            <td className="px-3 py-2 font-mono font-semibold">
                              <div className="flex items-center gap-1.5">
                                {op.atual ? (
                                  <span>{op.ordem}</span>
                                ) : (
                                  <button
                                    type="button"
                                    onClick={() => onSelecionarOrdem(op.ordem)}
                                    className="text-[#8B5A2B] hover:underline cursor-pointer"
                                    title={`Abrir cadeia da OP ${op.ordem}`}
                                  >
                                    {op.ordem}
                                  </button>
                                )}
                                {op.atual && (
                                  <span className="px-1.5 py-0.2 rounded-xs bg-[#1A1A1A] text-white text-[10px]">
                                    Atual
                                  </span>
                                )}
                                {op.eh_2030 && (
                                  <span className="px-1 py-0.2 rounded-xs bg-[#8B5A2B] text-white text-[10px] font-bold">
                                    2030
                                  </span>
                                )}
                              </div>
                            </td>
                            <td className="px-3 py-2">{op.fabrica}</td>
                            <td className="px-3 py-2 font-mono">{op.pedido_op || "—"}</td>
                            <td className="px-3 py-2 text-right font-mono tabular-nums">
                              {formatarQtd(op.saldo)}
                            </td>
                            <td className="px-3 py-2 font-mono tabular-nums">{op.data_abertura || "—"}</td>
                            <td className="px-3 py-2 font-mono tabular-nums">
                              {op.data_entrega_atual || "—"}
                            </td>
                            <td className="px-3 py-2 font-mono font-semibold tabular-nums">
                              {op.data_sugerida || "—"}
                            </td>
                            <td className="px-3 py-2">
                              <StatusBadge status={op.status} />
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </section>
              </>
            ) : null}
          </div>
        </div>
      )}
    </dialog>
  );
}

/**
 * Modal de Documentação: Tabela de Prazos Nominais, Pendências e Guia de Status & Nomenclaturas (<dialog closedby="any">).
 */
function ModalRegrasPrazos({
  aberto,
  dados,
  carregando,
  erro,
  onFechar,
  abaAtiva: abaControlada,
  onMudarAba,
}) {
  const dialogRef = useRef(null);
  const tabRefs = useRef({});
  const titleId = useId();
  const tabRegrasId = useId();
  const tabPendId = useId();
  const tabGuiaId = useId();
  const handleClose = useLightDismissDialog(dialogRef, aberto, onFechar);

  const [abaLocal, setAbaLocal] = useState("regras"); // 'regras' | 'pendencias' | 'guia'
  const [buscaRegra, setBuscaRegra] = useState("");
  const abaAtiva = abaControlada ?? abaLocal;

  const selecionarAba = (chave, focar = false) => {
    if (onMudarAba) onMudarAba(chave);
    else setAbaLocal(chave);
    const el = tabRefs.current[chave];
    if (el) {
      if (focar) el.focus();
      el.scrollIntoView({ block: "nearest", inline: "nearest" });
    }
  };

  const handleTabKeyDown = (e) => {
    const ordem = ["regras", "pendencias", "guia"];
    const idxAtual = ordem.indexOf(abaAtiva);
    if (idxAtual === -1) return;
    let proxIdx = null;
    if (e.key === "ArrowRight") proxIdx = (idxAtual + 1) % ordem.length;
    else if (e.key === "ArrowLeft") proxIdx = (idxAtual - 1 + ordem.length) % ordem.length;
    else if (e.key === "Home") proxIdx = 0;
    else if (e.key === "End") proxIdx = ordem.length - 1;
    if (proxIdx !== null) {
      e.preventDefault();
      selecionarAba(ordem[proxIdx], true);
    }
  };

  const listaRegras = useMemo(() => {
    const mapa = dados?.regras || {};
    const q = buscaRegra.trim().toUpperCase();
    return Object.values(mapa)
      .filter((r) => {
        if (!q) return true;
        const subTxt = (r.subregras || [])
          .map((s) =>
            [
              ...(s.prefixos || []),
              s.sufixo || "",
              ...(s.prefixos_descricao || []),
              ...(s.termos_descricao || []),
              ...(s.excluir_termos_descricao || []),
              s.data_inicio || "",
              s.data_fim || "",
              s.descricao || "",
            ].join(" ")
          )
          .join(" ");
        const alvo = `${r.fabrica} ${r.status} ${r.observacao} ${r.motivo_pendencia || ""} ${subTxt}`.toUpperCase();
        return alvo.includes(q);
      })
      .sort((a, b) => a.fabrica.localeCompare(b.fabrica));
  }, [dados, buscaRegra]);

  const pendencias = dados?.pendencias || [];
  const margem = dados?.margem_expedicao_dias ?? 1;

  return (
    <dialog
      ref={dialogRef}
      closedby="any"
      aria-labelledby={titleId}
      onClose={handleClose}
      className="w-[calc(100%-1.5rem)] max-w-6xl bg-white rounded-sm border border-[#EAEAEA] shadow-2xl p-0 overflow-hidden m-auto max-h-[92vh] text-[#1A1A1A] backdrop:bg-black/55 backdrop:backdrop-blur-sm"
    >
      {aberto && (
        <div className="flex flex-col max-h-[92vh] overflow-hidden">
          <header className="px-5 pt-4 pb-0 bg-white border-b border-[#EAEAEA] shrink-0">
            <div className="flex items-start justify-between gap-3 pb-3">
              <div>
                <div className="flex items-center gap-2 text-[11px] uppercase tracking-wider text-[#8B5A2B] font-semibold">
                  <Icon name="rule" className="w-4 h-4" />
                  <span>Parâmetros Nominais de Engenharia &amp; Glossário</span>
                  <span className="px-1.5 py-0.2 rounded-xs bg-[#F8F8F8] border border-[#E0E0E0] font-mono text-[#424242] normal-case">
                    Margem expedição: +{margem} d.u.
                  </span>
                </div>
                <h2 id={titleId} className="text-base sm:text-lg font-semibold text-[#1A1A1A] mt-0.5">
                  Documentação: Prazos, Pendências &amp; Guia
                </h2>
              </div>
              <button
                type="button"
                onClick={onFechar}
                aria-label="Fechar documentação de prazos, pendências e guia"
                className="touch-target p-1.5 rounded-xs text-[#757575] hover:text-[#1A1A1A] hover:bg-[#F5F5F5] transition-colors cursor-pointer"
              >
                <Icon name="close" className="w-5 h-5" />
              </button>
            </div>

            <div
              role="tablist"
              aria-label="Documentação da manutenção de ordens"
              onKeyDown={handleTabKeyDown}
              className="flex flex-nowrap items-center gap-5 overflow-x-auto"
            >
              <button
                ref={(el) => {
                  tabRefs.current.regras = el;
                }}
                type="button"
                id={tabRegrasId}
                role="tab"
                aria-selected={abaAtiva === "regras"}
                tabIndex={abaAtiva === "regras" ? 0 : -1}
                onClick={() => selecionarAba("regras")}
                className="relative shrink-0 py-2.5 px-1 text-xs font-semibold whitespace-nowrap cursor-pointer transition-colors text-[#757575] hover:text-[#1A1A1A] aria-selected:text-[#8B5A2B] aria-selected:after:content-[''] aria-selected:after:absolute aria-selected:after:inset-x-0 aria-selected:after:bottom-0 aria-selected:after:border-b-2 aria-selected:after:border-[#8B5A2B]"
              >
                Regras por Fábrica ({Object.keys(dados?.regras || {}).length})
              </button>
              <button
                ref={(el) => {
                  tabRefs.current.pendencias = el;
                }}
                type="button"
                id={tabPendId}
                role="tab"
                aria-selected={abaAtiva === "pendencias"}
                tabIndex={abaAtiva === "pendencias" ? 0 : -1}
                onClick={() => selecionarAba("pendencias")}
                className="relative shrink-0 py-2.5 px-1 text-xs font-semibold whitespace-nowrap cursor-pointer transition-colors flex items-center gap-1.5 text-[#757575] hover:text-[#1A1A1A] aria-selected:text-[#8B5A2B] aria-selected:after:content-[''] aria-selected:after:absolute aria-selected:after:inset-x-0 aria-selected:after:bottom-0 aria-selected:after:border-b-2 aria-selected:after:border-[#8B5A2B]"
              >
                <span>Pendências (PEND-01..06)</span>
                <span className="px-1.5 py-0.2 rounded-full bg-[#FEF3C7] text-[#92400E] text-[10px] font-mono">
                  {pendencias.length}
                </span>
              </button>
              <button
                ref={(el) => {
                  tabRefs.current.guia = el;
                }}
                type="button"
                id={tabGuiaId}
                role="tab"
                aria-selected={abaAtiva === "guia"}
                tabIndex={abaAtiva === "guia" ? 0 : -1}
                onClick={() => selecionarAba("guia")}
                className="relative shrink-0 py-2.5 px-1 text-xs font-semibold whitespace-nowrap cursor-pointer transition-colors flex items-center gap-1.5 text-[#757575] hover:text-[#1A1A1A] aria-selected:text-[#8B5A2B] aria-selected:after:content-[''] aria-selected:after:absolute aria-selected:after:inset-x-0 aria-selected:after:bottom-0 aria-selected:after:border-b-2 aria-selected:after:border-[#8B5A2B]"
              >
                <Icon name="info" className="w-3.5 h-3.5" />
                <span>Guia de Status &amp; Nomenclaturas</span>
              </button>
            </div>
          </header>

          <div className="flex-1 overflow-y-auto p-5 bg-[#F8F8F8]">
            {abaAtiva !== "guia" && carregando ? (
              <div className="py-16 flex flex-col items-center justify-center gap-2.5 text-xs text-[#757575]">
                <Icon name="progress_activity" className="w-6 h-6 animate-spin text-[#8B5A2B]" />
                <span>Carregando tabela de prazos de produção...</span>
              </div>
            ) : abaAtiva !== "guia" && erro ? (
              <div className="p-4 bg-[#FFEBEE] border border-[#B84A39]/30 rounded-sm text-xs text-[#B84A39] flex items-center gap-2">
                <Icon name="error" className="w-4 h-4 shrink-0" />
                <span>{erro}</span>
              </div>
            ) : (
              <>
                {/* Painel 1: Regras por Fábrica */}
                <div role="tabpanel" aria-labelledby={tabRegrasId} hidden={abaAtiva !== "regras"}>
                  {abaAtiva === "regras" && (
                    <div className="space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <div className="relative flex-1 max-w-sm">
                          <span className="absolute inset-y-0 left-0 pl-2.5 flex items-center pointer-events-none text-[#757575]">
                            <Icon name="search" className="w-4 h-4" />
                          </span>
                          <input
                            type="text"
                            value={buscaRegra}
                            onChange={(e) => setBuscaRegra(e.target.value)}
                            placeholder="Filtrar fábrica, prefixo ou observação..."
                            aria-label="Filtrar regras por fábrica"
                            className="w-full pl-8 pr-7 py-1.5 text-xs bg-white border border-[#E0E0E0] rounded-sm focus:outline-none focus:border-[#8B5A2B]"
                          />
                          {buscaRegra && (
                            <button
                              type="button"
                              onClick={() => setBuscaRegra("")}
                              aria-label="Limpar busca de regras"
                              className="absolute inset-y-0 right-0 pr-2 flex items-center text-[#757575] hover:text-[#1A1A1A] cursor-pointer"
                            >
                              <Icon name="close" className="w-3.5 h-3.5" />
                            </button>
                          )}
                        </div>
                        <span className="text-[11px] font-mono text-[#757575]">
                          {listaRegras.length} fábrica(s) exibida(s)
                        </span>
                      </div>

                      <div className="bg-white border border-[#EAEAEA] rounded-sm overflow-auto max-h-[60vh]">
                        <table className="w-full text-left border-separate border-spacing-0 text-xs">
                          <thead className="bg-[#FAFAFA] sticky top-0 z-10 text-[10px] uppercase tracking-wider text-[#555555]">
                            <tr>
                              <th scope="col" className="px-3 py-2.5 border-b border-[#EAEAEA]">Fábrica</th>
                              <th scope="col" className="px-3 py-2.5 border-b border-[#EAEAEA]">Status</th>
                              <th scope="col" className="px-3 py-2.5 border-b border-[#EAEAEA] text-right">
                                Prazo Padrão
                              </th>
                              <th scope="col" className="px-3 py-2.5 border-b border-[#EAEAEA]">Sub-regras</th>
                              <th scope="col" className="px-3 py-2.5 border-b border-[#EAEAEA]">Observação</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-[#EEEEEE]">
                            {listaRegras.map((reg) => {
                              const isPend = reg.status === "pendente";
                              return (
                                <tr key={reg.fabrica} className="hover:bg-[#FAFAFA] align-top">
                                  <td className="px-3 py-2.5 font-mono font-semibold text-[#1A1A1A] whitespace-nowrap">
                                    {reg.fabrica}
                                  </td>
                                  <td className="px-3 py-2.5 whitespace-nowrap">
                                    <span
                                      className={`inline-flex items-center px-2 py-0.5 rounded-xs border text-[10px] font-semibold uppercase ${
                                        isPend
                                          ? "bg-[#FEF3C7] text-[#92400E] border-[#F59E0B]/40"
                                          : "bg-[#EBF4EC] text-[#245D31] border-[#3B6E4C]/30"
                                      }`}
                                    >
                                      {reg.status}
                                    </span>
                                  </td>
                                  <td className="px-3 py-2.5 text-right font-mono font-semibold tabular-nums whitespace-nowrap">
                                    {reg.prazo_padrao_du} d.u.
                                  </td>
                                  <td className="px-3 py-2.5 min-w-[240px]">
                                    {Array.isArray(reg.subregras) && reg.subregras.length > 0 ? (
                                      <ul className="space-y-1">
                                        {reg.subregras.map((sub, i) => (
                                          <li
                                            key={i}
                                            className="p-1.5 rounded-xs bg-[#F8F8F8] border border-[#EAEAEA] text-[11px]"
                                          >
                                            <div className="flex items-center justify-between gap-2">
                                              <span className="font-mono font-semibold text-[#1A1A1A] break-words">
                                                {formatarSubregraResumo(sub)}
                                              </span>
                                              <div className="flex items-center gap-1.5 shrink-0">
                                                {sub.status === "pendente" && (
                                                  <span className="px-1.5 py-0.2 rounded-xs bg-[#FEF3C7] text-[#92400E] border border-[#F59E0B]/40 text-[9px] font-semibold uppercase">
                                                    provisório
                                                  </span>
                                                )}
                                                <span className="font-mono font-bold text-[#8B5A2B]">
                                                  {sub.prazo_du} d.u.
                                                </span>
                                              </div>
                                            </div>
                                            {sub.descricao && (
                                              <p className="text-[10px] text-[#555555] mt-0.5">
                                                {sub.descricao}
                                              </p>
                                            )}
                                          </li>
                                        ))}
                                      </ul>
                                    ) : (
                                      <span className="text-[#9E9E9E]">—</span>
                                    )}
                                  </td>
                                  <td className="px-3 py-2.5 text-[#424242] min-w-[220px]">
                                    <p>{reg.observacao}</p>
                                    {reg.motivo_pendencia && (
                                      <p className="mt-1 text-[11px] text-[#92400E] bg-[#FEF3C7]/60 px-2 py-1 rounded-xs border border-[#F59E0B]/30">
                                        {reg.motivo_pendencia}
                                      </p>
                                    )}
                                  </td>
                                </tr>
                              );
                            })}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  )}
                </div>

                {/* Painel 2: Pendências */}
                <div
                  role="tabpanel"
                  aria-labelledby={tabPendId}
                  hidden={abaAtiva !== "pendencias"}
                  tabIndex={abaAtiva === "pendencias" ? 0 : undefined}
                >
                  {abaAtiva === "pendencias" && (
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
                      {pendencias.map((p) => (
                        <article
                          key={p.id}
                          className="bg-white border border-[#EAEAEA] rounded-sm p-4 flex flex-col justify-between gap-3"
                        >
                          <div className="space-y-2">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <div className="flex items-center gap-2">
                                <span className="font-mono font-bold text-xs px-2 py-0.5 rounded-xs bg-[#1A1A1A] text-white">
                                  {p.id}
                                </span>
                                <span
                                  className={`px-2 py-0.5 rounded-xs border text-[10px] font-bold uppercase ${
                                    PRIORIDADE_BADGE[p.prioridade] ||
                                    "bg-[#F5F5F5] text-[#424242] border-[#D4D4D4]"
                                  }`}
                                >
                                  {p.prioridade}
                                </span>
                              </div>
                              <span className="font-mono text-[11px] text-[#555555] tabular-nums">
                                {Number(p.volume_ordens || 0).toLocaleString("pt-BR")} ordens •{" "}
                                <strong>{p.prazo_provisorio_du} d.u.</strong> provisório
                              </span>
                            </div>

                            <div className="text-xs font-mono font-semibold text-[#8B5A2B]">
                              {p.local_producao}
                            </div>
                            <p className="text-xs text-[#424242] leading-relaxed">{p.descricao}</p>
                          </div>

                          <div className="pt-2.5 border-t border-[#EEEEEE] text-[11px] text-[#1A1A1A]">
                            <span className="font-semibold uppercase tracking-wider text-[10px] text-[#757575] block mb-0.5">
                              Ação Necessária
                            </span>
                            {p.acao_necessaria}
                          </div>
                        </article>
                      ))}
                    </div>
                  )}
                </div>

                {/* Painel 3: Guia de Status & Nomenclaturas */}
                <div
                  role="tabpanel"
                  aria-labelledby={tabGuiaId}
                  hidden={abaAtiva !== "guia"}
                  tabIndex={abaAtiva === "guia" ? 0 : undefined}
                >
                  {abaAtiva === "guia" && (
                    <div className="space-y-5">
                      {/* Seção 1: Status de Manutenção */}
                      <section className="bg-white border border-[#EAEAEA] rounded-sm overflow-hidden">
                        <div className="px-4 py-2.5 bg-[#FAFAFA] border-b border-[#EAEAEA] flex items-center justify-between gap-2">
                          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#1A1A1A] flex items-center gap-1.5">
                            <Icon name="rule" className="w-4 h-4 text-[#8B5A2B]" />
                            1. Status de Manutenção das Ordens
                          </h3>
                          <span className="text-[11px] text-[#757575]">
                            Comparação entre <strong>máx(Entrega Atual, Data Ref)</strong> e o{" "}
                            <strong>Limite Teórico</strong> da cadeia
                          </span>
                        </div>
                        <div className="overflow-x-auto">
                          <table className="w-full text-left border-separate border-spacing-0 text-xs">
                            <thead className="bg-[#F8F8F8] text-[10px] uppercase tracking-wider text-[#555555]">
                              <tr>
                                <th scope="col" className="px-3 py-2 border-b border-[#EAEAEA]">Status</th>
                                <th scope="col" className="px-3 py-2 border-b border-[#EAEAEA]">Condição / Regra</th>
                                <th scope="col" className="px-3 py-2 border-b border-[#EAEAEA]">Significado na Cadeia e Ação para o PCP</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-[#EEEEEE]">
                              <tr className="hover:bg-[#FAFAFA] align-top">
                                <td className="px-3 py-2.5 whitespace-nowrap">
                                  <StatusBadge status="PODE_POSTERGAR" />
                                </td>
                                <td className="px-3 py-2.5 font-mono text-[11px] whitespace-nowrap text-[#245D31]">
                                  Limite Teórico &gt; máx(Entrega Atual, Hoje) (+N d.u., sem 2030)
                                </td>
                                <td className="px-3 py-2.5 text-[#424242] leading-relaxed">
                                  A necessidade mais urgente que consome esta OP só exige o componente em data <strong>futura</strong> posterior tanto à Entrega Atual quanto à Data Ref (sem elos 2030 na cadeia).
                                  Mesmo que a OP esteja marcada como <span className="px-1 py-0.2 rounded-xs bg-[#B84A39] text-white text-[9px] font-bold">ATRASO</span> hoje,{" "}
                                  <strong>pode ser reprogramada (postergada) até a Data Sugerida</strong> sem atrasar os pedidos pais.
                                </td>
                              </tr>
                              <tr className="hover:bg-[#FAFAFA] align-top">
                                <td className="px-3 py-2.5 whitespace-nowrap">
                                  <StatusBadge status="CRITICA" />
                                </td>
                                <td className="px-3 py-2.5 font-mono text-[11px] whitespace-nowrap text-[#B84A39]">
                                  Limite Teórico &lt; máx(Entrega Atual, Hoje) ou Cadeia 2030 (-N / 0 d.u.)
                                </td>
                                <td className="px-3 py-2.5 text-[#424242] leading-relaxed">
                                  A entrega atual está depois da necessidade teórica, o limite teórico já venceu frente à Data Ref, a OP está em atraso sem folga futura, ou há consumidor <span className="px-1 py-0.2 rounded-xs bg-[#8B5A2B] text-white text-[9px] font-bold">2030</span> acima na cadeia (nunca posterga).{" "}
                                  <strong>Ação:</strong> antecipar ou priorizar a produção para não comprometer o gargalo acima na estrutura.
                                </td>
                              </tr>
                              <tr className="hover:bg-[#FAFAFA] align-top">
                                <td className="px-3 py-2.5 whitespace-nowrap">
                                  <StatusBadge status="MANTER" />
                                </td>
                                <td className="px-3 py-2.5 font-mono text-[11px] whitespace-nowrap text-[#424242]">
                                  Entrega Atual = Limite Teórico ≥ Hoje (0 d.u., sem 2030)
                                </td>
                                <td className="px-3 py-2.5 text-[#424242] leading-relaxed">
                                  A data programada coincide exatamente com a menor necessidade real da cadeia a partir de hoje, sem atraso nem cadeia 2030.{" "}
                                  <strong>Ação:</strong> manter a programação atual.
                                </td>
                              </tr>
                              <tr className="hover:bg-[#FAFAFA] align-top">
                                <td className="px-3 py-2.5 whitespace-nowrap">
                                  <StatusBadge status="SEM_DEMANDA" />
                                </td>
                                <td className="px-3 py-2.5 font-mono text-[11px] whitespace-nowrap text-[#475569]">
                                  0 fatias ativas alocadas
                                </td>
                                <td className="px-3 py-2.5 text-[#424242] leading-relaxed">
                                  Nenhuma necessidade ativa chegou a esta OP no FIFO porque: (a) o estoque físico em <em>Situação L</em> (sem TERCEIROS) já cobre as demandas, (b) OPs mais antigas já supriram todo o consumo, ou (c) não há OPs pai consumindo o item.{" "}
                                  <strong>Ação:</strong> avaliar postergação ampla, cancelamento ou manutenção para estoque.
                                </td>
                              </tr>
                              <tr className="hover:bg-[#FAFAFA] align-top">
                                <td className="px-3 py-2.5 whitespace-nowrap">
                                  <StatusBadge status="PRIORIDADE_2030" />
                                </td>
                                <td className="px-3 py-2.5 font-mono text-[11px] whitespace-nowrap text-[#8B5A2B]">
                                  Entrega Atual no ano 2030
                                </td>
                                <td className="px-3 py-2.5 text-[#424242] leading-relaxed">
                                  Convenção fabril do ERP para ordens de <strong>urgência máxima</strong>. Quando a própria OP está em 2030, ela não entra no fluxo comum de folga/atraso e exige atendimento imediato.
                                </td>
                              </tr>
                            </tbody>
                          </table>
                        </div>
                      </section>

                      {/* Seção 2: Desdobramento de Lote — Nomenclatura e Simbologia */}
                      <section className="bg-white border border-[#EAEAEA] rounded-sm overflow-hidden">
                        <div className="px-4 py-2.5 bg-[#FAFAFA] border-b border-[#EAEAEA] flex items-center justify-between gap-2">
                          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#1A1A1A] flex items-center gap-1.5">
                            <Icon name="call_split" className="w-4 h-4 text-[#8B5A2B]" />
                            2. Nomenclatura e Simbologia do Desdobramento de Lote
                          </h3>
                          <span className="text-[11px] text-[#757575]">
                            Como ler a fração na tabela e o fracionamento no modal <strong>Ver Cadeia</strong>
                          </span>
                        </div>
                        <div className="p-4 space-y-4">
                          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                            <div className="p-3 rounded-sm border border-[#EAEAEA] bg-[#FCFAF7] space-y-1.5">
                              <div className="flex items-center gap-1 font-mono font-semibold text-xs text-[#8B5A2B]">
                                <Icon name="call_split" className="w-3.5 h-3.5" />
                                <span>5 / 50</span>
                              </div>
                              <div className="text-[10px] font-mono text-[#555555]">+45 p/ 26/12/2026</div>
                              <p className="text-[11px] text-[#424242] leading-relaxed pt-1">
                                <strong>Desdobramento possível:</strong> de um lote de <strong>50</strong> un., apenas <strong>5</strong> são críticas na <em>Data Sugerida</em>; as outras <strong>45</strong> (datas futuras + sobra sem demanda) podem ser desdobradas em nova OP a partir de 26/12.
                              </p>
                            </div>

                            <div className="p-3 rounded-sm border border-[#EAEAEA] bg-white space-y-1.5">
                              <div className="font-mono font-semibold text-xs text-[#424242]">50 / 50</div>
                              <div className="text-[10px] font-mono text-[#757575]">Sem ícone de bifurcação</div>
                              <p className="text-[11px] text-[#424242] leading-relaxed pt-1">
                                <strong>Lote indivisível na data crítica:</strong> 100% do saldo da OP é exigido na mesma <em>Data Sugerida</em>; não há fatia posterior nem sobra para postergar separadamente.
                              </p>
                            </div>

                            <div className="p-3 rounded-sm border border-[#EAEAEA] bg-white space-y-1.5">
                              <div className="font-mono font-semibold text-xs text-[#757575]">0 / 50</div>
                              <div className="text-[10px] font-mono text-[#757575]">Sem demanda ativa</div>
                              <p className="text-[11px] text-[#424242] leading-relaxed pt-1">
                                <strong>Saldo ocioso:</strong> nenhuma unidade da OP recebeu alocação de consumo ativo (status <StatusBadge status="SEM_DEMANDA" />).
                              </p>
                            </div>
                          </div>

                          {/* Barra Proporcional Ilustrativa */}
                          <div className="p-3.5 rounded-sm border border-[#EAEAEA] bg-[#FAFAFA] space-y-2.5">
                            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                              <span className="font-semibold text-[#1A1A1A]">
                                Barra Proporcional de Composição do Saldo (Modal &ldquo;Ver Cadeia&rdquo;)
                              </span>
                              <div className="flex flex-wrap items-center gap-3 text-[11px] font-mono">
                                <span className="inline-flex items-center gap-1.5">
                                  <span className="w-2.5 h-2.5 rounded-xs bg-[#B84A39]" />
                                  Crítica / Imediata
                                </span>
                                <span className="inline-flex items-center gap-1.5">
                                  <span className="w-2.5 h-2.5 rounded-xs bg-[#3B6E4C]" />
                                  Postergável (datas futuras)
                                </span>
                                <span className="inline-flex items-center gap-1.5">
                                  <span className="w-2.5 h-2.5 rounded-xs bg-[#94A3B8]" />
                                  Sem Demanda (sobra)
                                </span>
                              </div>
                            </div>
                            <div
                              className="w-full h-3 rounded-xs overflow-hidden flex border border-[#E0E0E0]"
                              role="img"
                              aria-label="Exemplo ilustrativo de barra proporcional: 10% crítica, 30% postergável e 60% sem demanda"
                            >
                              <div className="bg-[#B84A39] h-full" style={{ width: "10%" }} title="Exemplo: 5 un. Crítica (10%)" />
                              <div className="bg-[#3B6E4C] h-full" style={{ width: "30%" }} title="Exemplo: 15 un. Postergável para data futura (30%)" />
                              <div className="bg-[#94A3B8] h-full" style={{ width: "60%" }} title="Exemplo: 30 un. Sem Demanda / Sobra (60%)" />
                            </div>
                            <p className="text-[11px] text-[#424242] leading-relaxed">
                              <strong>Exemplo prático (Pés de Cadeira):</strong> OP em atraso de <strong>50 pés</strong> onde apenas <strong>5 cadeiras</strong> vencem em <code>17/12</code>, <strong>15 cadeiras</strong> vencem em data futura e <strong>30 pés</strong> ficam sem pedido alocado. O sistema destaca <strong>5 / 50</strong> como críticos em <code>17/12 − LT da Cadeira</code> e libera as <strong>45</strong> unidades restantes (<strong>15</strong> futuras + <strong>30</strong> de sobra). Se esse pé também consumir matéria-prima/subcomponente abaixo dele, cada fatia propaga apenas sua fração proporcional (<span className="font-mono">5/50 = 10%</span>, <span className="font-mono">15/50 = 30%</span>).
                            </p>
                          </div>

                          {/* Tipos de Fatia */}
                          <div className="flex flex-wrap items-center gap-4 text-[11px] text-[#424242]">
                            <div className="flex items-center gap-2">
                              <span className="px-1.5 py-0.5 rounded-xs bg-[#EBF4EC] text-[#245D31] text-[10px] font-semibold">
                                Ativa
                              </span>
                              <span>Fatia vinculada a uma OP consumidora real na cadeia (propaga demanda aos níveis filhos).</span>
                            </div>
                            <div className="flex items-center gap-2">
                              <span className="px-1.5 py-0.5 rounded-xs bg-[#F1F5F9] text-[#475569] text-[10px] font-semibold">
                                Sobra s/ demanda
                              </span>
                              <span>Parcela remanescente do saldo da OP sem consumo ativo (não gera necessidade nos componentes filhos).</span>
                            </div>
                          </div>
                        </div>
                      </section>

                      {/* Seção 3: Selos e Badges Operacionais */}
                      <section className="bg-white border border-[#EAEAEA] rounded-sm overflow-hidden">
                        <div className="px-4 py-2.5 bg-[#FAFAFA] border-b border-[#EAEAEA]">
                          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#1A1A1A] flex items-center gap-1.5">
                            <Icon name="warning" className="w-4 h-4 text-[#8B5A2B]" />
                            3. Selos e Badges Operacionais
                          </h3>
                        </div>
                        <div className="p-4 grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                          <div className="p-3 rounded-sm border border-[#EAEAEA] space-y-1">
                            <div className="flex items-center gap-2">
                              <span className="px-1.5 py-0.2 rounded-xs bg-[#B84A39] text-white text-[10px] font-bold">
                                ATRASO
                              </span>
                              <span className="font-semibold text-[#1A1A1A]">Entrega Atual anterior à Data Ref</span>
                            </div>
                            <p className="text-[11px] text-[#555555] leading-relaxed">
                              Indica que a <em>Entrega Atual</em> no ERP já venceu em relação à data de referência do snapshot (não aplicado a OPs 2030). Pode aparecer junto com <em>Pode Postergar</em> quando o atraso aparente ainda tem folga real no pedido raiz.
                            </p>
                          </div>

                          <div className="p-3 rounded-sm border border-[#EAEAEA] space-y-1">
                            <div className="flex items-center gap-2">
                              <span className="px-1.5 py-0.2 rounded-xs bg-[#8B5A2B] text-white text-[10px] font-bold">
                                2030
                              </span>
                              <span className="font-semibold text-[#1A1A1A]">OP própria ou cadeia em 2030</span>
                            </div>
                            <p className="text-[11px] text-[#555555] leading-relaxed">
                              A própria OP possui data no ano 2030 (<em>Prioridade 2030</em>) ou alimenta uma OP acima na cadeia que está em 2030, puxando a necessidade limite do componente para a data de hoje (<em>Ref</em>).
                            </p>
                          </div>

                          <div className="p-3 rounded-sm border border-[#EAEAEA] space-y-1">
                            <div className="flex items-center gap-2">
                              <span className="px-1.5 py-0.2 rounded-xs bg-[#F5F5F5] border border-[#D4D4D4] text-[#424242] text-[10px] font-medium">
                                Lote/Estoque
                              </span>
                              <span className="text-[#9E9E9E]">vs</span>
                              <span className="px-1.5 py-0.2 rounded-xs bg-[#FBF7F4] border border-[#8B5A2B]/30 text-[#8B5A2B] text-[10px]">
                                Entrega Pedido
                              </span>
                            </div>
                            <p className="text-[11px] text-[#555555] leading-relaxed">
                              Define a âncora da cadeia na raiz: <strong>Entrega Pedido</strong> usa a data de entrega do pedido comercial descontando expedição (+{margem} d.u.); <strong>Lote/Estoque</strong> ocorre quando a OP raiz não possui entrega de pedido e ancora na própria entrega da OP raiz, sem descontar expedição.
                            </p>
                          </div>

                          <div className="p-3 rounded-sm border border-[#EAEAEA] space-y-1">
                            <div className="flex items-center gap-2">
                              <span className="px-1.5 py-0.2 rounded-xs bg-[#FEF3C7] border border-[#F59E0B]/40 text-[#92400E] text-[10px] font-medium">
                                Prazo provisório
                              </span>
                              <span className="font-semibold text-[#1A1A1A]">Regra pendente na cadeia</span>
                            </div>
                            <p className="text-[11px] text-[#555555] leading-relaxed">
                              A OP ou algum consumidor acima dela na estrutura pertence a uma fábrica com pendência aberta (ex.: <code>PEND-01</code>..<code>04</code>) e utiliza lead time provisório até confirmação do PCP na aba <em>Pendências</em>.
                            </p>
                          </div>
                        </div>
                      </section>

                      {/* Seção 4: Colunas, Datas e Árvore de Impacto */}
                      <section className="bg-white border border-[#EAEAEA] rounded-sm overflow-hidden">
                        <div className="px-4 py-2.5 bg-[#FAFAFA] border-b border-[#EAEAEA]">
                          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#1A1A1A] flex items-center gap-1.5">
                            <Icon name="account_tree" className="w-4 h-4 text-[#8B5A2B]" />
                            4. Colunas, Fórmulas de Cálculo e Árvore Multinível
                          </h3>
                        </div>
                        <div className="p-4 grid grid-cols-1 md:grid-cols-2 gap-4 text-[11px] text-[#424242] leading-relaxed">
                          <div className="space-y-2">
                            <div>
                              <span className="font-semibold text-[#1A1A1A] block">Saldo / Est. L</span>
                              Saldo aberto da OP em produção e estoque físico livre do item na <strong>Situação L</strong> (excluindo saldo em depósito <code>TERCEIROS</code>). Antes de alocar às OPs produtoras, o estoque físico abate primeiro as demandas em ordem FIFO.
                            </div>
                            <div>
                              <span className="font-semibold text-[#1A1A1A] block">Data Sugerida vs Teór.</span>
                              Calculada como <code className="font-mono bg-[#F5F5F5] px-1 rounded-xs">máx(Limite Teórico, Data Ref)</code>. Quando o limite teórico exigido pela cadeia já passou em relação à data de referência, exibe a sugestão no piso de hoje e mostra <code>Teór: DD/MM/AAAA</code> abaixo.
                            </div>
                            <div className="space-y-1">
                              <span className="font-semibold text-[#1A1A1A] block">Variação (d.u.)</span>
                              Diferença em <strong>dias úteis</strong> (descontando fins de semana e <code>feriados.txt</code>) entre a base efetiva <code className="font-mono bg-[#F5F5F5] px-1 rounded-xs">máx(Entrega Atual, Data Ref)</code> e o <em>Limite Teórico</em> (limitada a <code className="font-mono bg-[#F5F5F5] px-1 rounded-xs">≤ 0</code> em cadeia 2030):
                              <div className="flex flex-wrap items-center gap-3 pt-0.5 font-mono">
                                <span className="inline-flex items-center gap-1 font-semibold text-[#245D31]">
                                  <Icon name="trending_up" className="w-3.5 h-3.5" />+5 d.u. (folga real)
                                </span>
                                <span className="inline-flex items-center gap-1 font-semibold text-[#B84A39]">
                                  <Icon name="trending_down" className="w-3.5 h-3.5" />-3 d.u. (antecipar)
                                </span>
                                <span className="text-[#555555]">0 d.u. (na data / crítico)</span>
                              </div>
                            </div>
                          </div>

                          <div className="space-y-2">
                            <div>
                              <span className="font-semibold text-[#1A1A1A] block">Nível • Prazo Nominal</span>
                              Profundidade topológica da peça na estrutura do produto (<code>Nível 0</code> = item final/raiz; <code>Nível 1+</code> = componentes descendo em cascata) acompanhada do lead time nominal em dias úteis da fábrica do item.
                            </div>
                            <div>
                              <span className="font-semibold text-[#1A1A1A] block">Gargalo (Consumidora → Pedido Raiz)</span>
                              Identifica a OP consumidora imediata que define a data crítica do componente e rastreia até o pedido/OP raiz que originou a necessidade. Clique em <strong>Ver Cadeia</strong> para visualizar todos os elos nível a nível.
                            </div>
                            <div className="p-2.5 rounded-xs bg-[#FBF7F4] border border-[#8B5A2B]/30 space-y-1 font-mono text-[10px] text-[#1A1A1A]">
                              <div className="font-sans font-semibold text-[11px] text-[#8B5A2B]">
                                Fórmulas do Motor Top-Down (em dias úteis):
                              </div>
                              <div>• Raiz Pedido: Alvo Pronto = Entrega Pedido − (Prazo Exp. + {margem} d.u.)</div>
                              <div>• Cada Nível: Nec. Comp. = Alvo Pronto do Pai − Prazo Prod. do Pai</div>
                              <div>• Prioridade FIFO: 1º mesmo Pedido &gt; 2030 &gt; menor data nec. &gt; menor nº OP</div>
                            </div>
                          </div>
                        </div>
                      </section>

                      {/* Seção 5: Comportamento Configurável por Fábrica */}
                      <section className="bg-white border border-[#EAEAEA] rounded-sm overflow-hidden">
                        <div className="px-4 py-2.5 bg-[#FAFAFA] border-b border-[#EAEAEA] flex items-center justify-between gap-2">
                          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#1A1A1A] flex items-center gap-1.5">
                            <Icon name="settings" className="w-4 h-4 text-[#8B5A2B]" />
                            5. Comportamento Configurável por Fábrica
                          </h3>
                          <span className="text-[11px] text-[#757575]">
                            Ajustável no botão <strong>Configurar Fábricas</strong>
                          </span>
                        </div>
                        <div className="p-4 grid grid-cols-1 md:grid-cols-2 gap-3 text-[11px] text-[#424242] leading-relaxed">
                          <div className="p-3 rounded-sm border border-[#EAEAEA] space-y-1.5">
                            <div className="flex items-center gap-2">
                              <span className="px-1.5 py-0.5 rounded-xs bg-[#F5F5F5] border border-[#D4D4D4] text-[#424242] text-[10px] font-semibold">
                                Sequencial
                              </span>
                              <span className="text-[#9E9E9E]">vs</span>
                              <span className="px-1.5 py-0.5 rounded-xs bg-[#FBF7F4] border border-[#8B5A2B]/40 text-[#8B5A2B] text-[10px] font-semibold">
                                Paralela
                              </span>
                            </div>
                            <p>
                              No modo <strong>Sequencial</strong>, o componente desconta integralmente seu lead time antes da necessidade da fábrica consumidora. No modo <strong>Paralela</strong> (global ou para consumidoras específicas), a abertura sugerida acompanha a etapa consumidora em paralelo sem empilhar todo o lead time entre os níveis.
                            </p>
                          </div>

                          <div className="p-3 rounded-sm border border-[#EAEAEA] space-y-1.5">
                            <div className="flex items-center gap-2">
                              <span className="px-1.5 py-0.5 rounded-xs bg-[#EBF4EC] border border-[#3B6E4C]/30 text-[#245D31] text-[10px] font-semibold">
                                2030 → Pai
                              </span>
                              <span className="font-semibold text-[#1A1A1A]">
                                Adotar Abertura do Pai
                              </span>
                            </div>
                            <p>
                              Quando habilitado na fábrica e o item final da cadeia estiver no prazo, uma OP em <strong>2030</strong> adota a data de abertura teórica do pai (exibida em <code>Ab. sug</code>) em vez de propagar urgência imediata de 2030 pela estrutura.
                            </p>
                          </div>
                        </div>
                      </section>
                    </div>
                  )}
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </dialog>
  );
}

/**
 * Tela de Manutenção de Ordens de Componentes (Líder Design)
 */
export default function ManutencaoOrdens({
  itens = [],
  totalRegistros = 0,
  page = 0,
  pageSize = 50,
  metricas = {
    total_avaliadas: 0,
    total_em_atraso: 0,
    total_pode_postergar: 0,
    total_atrasadas_postergaveis: 0,
    total_criticas: 0,
    total_manter: 0,
    total_sem_demanda: 0,
    total_prioridade_2030: 0,
    total_desdobramento: 0,
    total_prazo_pendente: 0,
    saldo_avaliadas: 0,
    saldo_em_atraso: 0,
    saldo_pode_postergar: 0,
    saldo_atrasadas_postergaveis: 0,
    saldo_criticas: 0,
    saldo_manter: 0,
    saldo_sem_demanda: 0,
    saldo_prioridade_2030: 0,
    saldo_desdobramento: 0,
    saldo_prazo_pendente: 0,
  },
  dataReferencia = "",
  locaisPadrao = [],
  filtros,
  setFiltros,
  onLimparFiltros,
  carregando = false,
  carregandoMais = false,
  erro = "",
  exportando = false,
  onRecarregar,
  onExportar,
  onCarregarMais,
  onAbrirModalFiltroLocal,
  onAbrirConfigFabricas,
  configResumo = null,
  mostrarToast,
}) {
  const baseId = useId();
  const buscaId = `${baseId}-busca`;
  const filtro2030Id = `${baseId}-2030`;
  const ancoraId = `${baseId}-ancora`;
  const tipoDataId = `${baseId}-tipo-data`;
  const dtIniId = `${baseId}-dt-ini`;
  const dtFimId = `${baseId}-dt-fim`;
  const ordenarId = `${baseId}-ordenar`;

  // Modal Drill-Down da Cadeia de Impacto
  const [detalheAberto, setDetalheAberto] = useState(false);
  const [ordemDetalheAlvo, setOrdemDetalheAlvo] = useState("");
  const [detalheDados, setDetalheDados] = useState(null);
  const [carregandoDetalhe, setCarregandoDetalhe] = useState(false);
  const [erroDetalhe, setErroDetalhe] = useState("");

  // Modal Documentação (Tabela de Prazos, Pendências & Guia)
  const [regrasAberto, setRegrasAberto] = useState(false);
  const [abaDocAtiva, setAbaDocAtiva] = useState("regras");
  const [regrasDados, setRegrasDados] = useState(null);
  const [carregandoRegras, setCarregandoRegras] = useState(false);
  const [erroRegras, setErroRegras] = useState("");

  const atualizarFiltro = (patch) => {
    setFiltros((prev) => ({ ...prev, ...patch }));
  };

  const abrirDetalheOrdem = async (numOrdem) => {
    setOrdemDetalheAlvo(numOrdem);
    setDetalheAberto(true);
    setCarregandoDetalhe(true);
    setErroDetalhe("");
    try {
      const res = await apiCall("obter_detalhe_manutencao_ordem", { ordem: numOrdem });
      setDetalheDados(res);
    } catch (e) {
      const msg = e?.message || "Erro ao obter detalhamento da ordem.";
      setErroDetalhe(msg);
      mostrarToast?.(msg, "error");
    } finally {
      setCarregandoDetalhe(false);
    }
  };

  const abrirModalRegras = async (aba = "regras") => {
    setAbaDocAtiva(aba);
    setRegrasAberto(true);
    if (regrasDados) return;
    setCarregandoRegras(true);
    setErroRegras("");
    try {
      const res = await apiCall("obter_regras_prazos_producao", {});
      setRegrasDados(res);
    } catch (e) {
      const msg = e?.message || "Erro ao carregar tabela de prazos e pendências.";
      setErroRegras(msg);
      mostrarToast?.(msg, "error");
    } finally {
      setCarregandoRegras(false);
    }
  };

  const isInitialLoading = carregando && itens.length === 0;
  const hasMore = (page + 1) * pageSize < totalRegistros;

  const textoLocais = (() => {
    if (filtros.todos_locais || (Array.isArray(filtros.local_producao) && filtros.local_producao.length === 0)) {
      return "Todas";
    }
    if (Array.isArray(filtros.local_producao) && filtros.local_producao.length > 0) {
      const n = filtros.local_producao.length;
      return `${n} ${n === 1 ? "local" : "locais"}`;
    }
    if (locaisPadrao.length > 0) {
      return `${locaisPadrao.length} padrão`;
    }
    return "Padrão";
  })();

  const temFiltroAtivo =
    filtros.local_producao !== null ||
    Boolean(filtros.todos_locais) ||
    filtros.status !== "todos" ||
    Boolean(filtros.apenas_atrasadas) ||
    Boolean(filtros.apenas_desdobramento) ||
    Boolean(filtros.apenas_prazo_pendente) ||
    filtros.filtro_2030 !== "todos" ||
    filtros.origem_ancora !== "todos" ||
    Boolean(filtros.busca) ||
    Boolean(filtros.data_inicio) ||
    Boolean(filtros.data_fim) ||
    filtros.ordenar_por !== "impacto";

  return (
    <div className="flex-1 flex flex-col min-w-0 min-h-0 lg:h-screen lg:overflow-hidden">
      <Topbar
        titulo="Manutenção de Ordens"
        subtitulo="Reprogramação sugerida de componentes pela cadeia real de demanda (MRP Top-Down)"
        badgeStatus={
          dataReferencia ? (
            <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-xs bg-[#F8F8F8] border border-[#E0E0E0] text-[11px] font-mono text-[#424242]">
              <Icon name="schedule" className="w-3.5 h-3.5 text-[#8B5A2B]" />
              Ref: {dataReferencia}
            </span>
          ) : null
        }
        acoesDireita={
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => onAbrirConfigFabricas?.()}
              title="Configurar programação sequencial/paralela e comportamento 2030 por fábrica"
              className="touch-target h-8 px-2.5 bg-white border border-[#E0E0E0] hover:border-[#8B5A2B] hover:text-[#8B5A2B] text-[#1A1A1A] rounded-xs text-[11px] font-medium flex items-center gap-1.5 transition-colors cursor-pointer"
            >
              <Icon name="settings" className="w-4 h-4 text-[#8B5A2B]" />
              <span>Configurar Fábricas</span>
              {Number(configResumo?.total_customizadas || 0) > 0 && (
                <span className="px-1.5 py-0.2 rounded-full bg-[#8B5A2B] text-white text-[10px] font-mono font-bold leading-tight">
                  {configResumo.total_customizadas}
                </span>
              )}
            </button>
            <button
              type="button"
              onClick={() => abrirModalRegras("regras")}
              title="Tabela de prazos por fábrica, pendências e guia de status e desdobramento"
              className="touch-target h-8 px-2.5 bg-white border border-[#E0E0E0] hover:border-[#8B5A2B] hover:text-[#8B5A2B] text-[#1A1A1A] rounded-xs text-[11px] font-medium flex items-center gap-1.5 transition-colors cursor-pointer"
            >
              <Icon name="rule" className="w-4 h-4 text-[#8B5A2B]" />
              <span>Documentação &amp; Prazos</span>
            </button>
            <button
              type="button"
              onClick={onExportar}
              disabled={exportando || carregando}
              className="touch-target h-8 px-2.5 bg-white border border-[#E0E0E0] hover:border-[#1A1A1A] text-[#1A1A1A] rounded-xs text-[11px] font-medium flex items-center gap-1.5 transition-colors cursor-pointer disabled:opacity-50"
            >
              <Icon name={exportando ? "hourglass_top" : "download"} className="w-4 h-4 text-[#555]" />
              <span>{exportando ? "Exportando..." : "Exportar Excel"}</span>
            </button>
            <button
              type="button"
              onClick={onRecarregar}
              disabled={carregando}
              className="touch-target h-8 px-3 bg-[#1A1A1A] hover:bg-black text-white rounded-xs text-[11px] font-medium flex items-center gap-1.5 transition-colors cursor-pointer disabled:opacity-50"
            >
              <Icon name="sync" className={`w-3.5 h-3.5 -scale-x-100 ${carregando ? "animate-spin" : ""}`} />
              <span>{carregando ? "Recarregando..." : "Recarregar"}</span>
            </button>
          </div>
        }
      />

      <main
        id="conteudo-principal"
        tabIndex={-1}
        className="flex-1 flex flex-col px-4 lg:px-6 py-4 w-full max-w-full min-w-0 min-h-0 lg:overflow-hidden space-y-3.5 focus:outline-none"
      >
        {/* 1. 5 CARDS DE KPI CLICÁVEIS / INFORMATIVOS */}
        <section
          aria-label="Indicadores de manutenção de ordens"
          className="shrink-0 grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3"
        >
          {/* KPI 1: Ordens Avaliadas */}
          <button
            type="button"
            aria-pressed={
              filtros.status === "todos" &&
              !filtros.apenas_atrasadas &&
              !filtros.apenas_desdobramento
            }
            onClick={() =>
              atualizarFiltro({
                status: "todos",
                apenas_atrasadas: false,
                apenas_desdobramento: false,
              })
            }
            className={`text-left bg-white p-3.5 rounded-sm border shadow-[0_2px_12px_rgba(0,0,0,0.02)] flex flex-col justify-between transition-all cursor-pointer min-w-0 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#8B5A2B] ${
              filtros.status === "todos" && !filtros.apenas_atrasadas && !filtros.apenas_desdobramento
                ? "border-[#1A1A1A] ring-1 ring-[#1A1A1A]/15"
                : "border-[#EAEAEA] hover:border-[#D5D5D5]"
            }`}
          >
            <div className="flex items-center justify-between gap-2 w-full">
              <span className="text-[11px] uppercase tracking-widest text-[#757575] font-medium">
                Ordens Avaliadas
              </span>
              <Icon name="analytics" className="w-[18px] h-[18px] text-[#757575] shrink-0" />
            </div>
            <div className="mt-2.5">
              {isInitialLoading ? (
                <>
                  <div className="h-7 w-20 bg-[#EAEAEA] rounded-xs animate-pulse" />
                  <div className="h-4 w-24 bg-[#EFEFEF] rounded-xs animate-pulse mt-1" />
                  <div className="h-3 w-28 bg-[#F4F4F4] rounded-xs animate-pulse mt-1" />
                </>
              ) : (
                <>
                  <span className="text-2xl font-medium text-[#1A1A1A] tracking-tight tabular-nums">
                    {Number(metricas.total_avaliadas || 0).toLocaleString("pt-BR")}
                  </span>
                  <p className="text-xs font-mono font-semibold text-[#424242] mt-0.5 tabular-nums">
                    <span className="font-sans font-normal text-[#757575]">Saldo: </span>
                    {formatarQtd(metricas.saldo_avaliadas ?? 0)}
                  </p>
                  <p className="text-[11px] text-[#B84A39] mt-1 tabular-nums">
                    {Number(metricas.total_em_atraso || 0).toLocaleString("pt-BR")} em atraso • Saldo{" "}
                    {formatarQtd(metricas.saldo_em_atraso ?? 0)}
                  </p>
                </>
              )}
            </div>
          </button>

          {/* KPI 2: Podem Postergar */}
          <button
            type="button"
            aria-pressed={filtros.status === "PODE_POSTERGAR"}
            onClick={() =>
              atualizarFiltro({
                status: filtros.status === "PODE_POSTERGAR" ? "todos" : "PODE_POSTERGAR",
              })
            }
            className={`text-left bg-white p-3.5 rounded-sm border shadow-[0_2px_12px_rgba(0,0,0,0.02)] flex flex-col justify-between transition-all cursor-pointer min-w-0 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#8B5A2B] ${
              filtros.status === "PODE_POSTERGAR"
                ? "border-[#3B6E4C] ring-1 ring-[#3B6E4C]/30 bg-[#F9FCF9]"
                : "border-[#EAEAEA] hover:border-[#3B6E4C]/50"
            }`}
          >
            <div className="flex items-center justify-between gap-2 w-full">
              <span className="text-[11px] uppercase tracking-widest text-[#3B6E4C] font-medium">
                Podem Postergar
              </span>
              <Icon name="trending_up" className="w-[18px] h-[18px] text-[#3B6E4C] shrink-0" />
            </div>
            <div className="mt-2.5">
              {isInitialLoading ? (
                <>
                  <div className="h-7 w-20 bg-[#EAEAEA] rounded-xs animate-pulse" />
                  <div className="h-4 w-24 bg-[#EFEFEF] rounded-xs animate-pulse mt-1" />
                  <div className="h-3 w-28 bg-[#F4F4F4] rounded-xs animate-pulse mt-1" />
                </>
              ) : (
                <>
                  <span className="text-2xl font-medium text-[#1A1A1A] tracking-tight tabular-nums">
                    {Number(metricas.total_pode_postergar || 0).toLocaleString("pt-BR")}
                  </span>
                  <p className="text-xs font-mono font-semibold text-[#245D31] mt-0.5 tabular-nums">
                    <span className="font-sans font-normal text-[#757575]">Saldo: </span>
                    {formatarQtd(metricas.saldo_pode_postergar ?? 0)}
                  </p>
                  <p className="text-[11px] text-[#757575] mt-1 tabular-nums">
                    {Number(metricas.total_atrasadas_postergaveis || 0).toLocaleString("pt-BR")} em atraso c/ folga • Saldo{" "}
                    {formatarQtd(metricas.saldo_atrasadas_postergaveis ?? 0)}
                  </p>
                </>
              )}
            </div>
          </button>

          {/* KPI 3: Críticas */}
          <button
            type="button"
            aria-pressed={filtros.status === "CRITICA"}
            onClick={() =>
              atualizarFiltro({
                status: filtros.status === "CRITICA" ? "todos" : "CRITICA",
              })
            }
            className={`text-left bg-white p-3.5 rounded-sm border shadow-[0_2px_12px_rgba(0,0,0,0.02)] flex flex-col justify-between transition-all cursor-pointer min-w-0 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#8B5A2B] ${
              filtros.status === "CRITICA"
                ? "border-[#B84A39] ring-1 ring-[#B84A39]/30 bg-[#FFF9F8]"
                : "border-[#EAEAEA] hover:border-[#B84A39]/50"
            }`}
          >
            <div className="flex items-center justify-between gap-2 w-full">
              <span className="text-[11px] uppercase tracking-widest text-[#B84A39] font-medium">
                Críticas
              </span>
              <Icon name="trending_down" className="w-[18px] h-[18px] text-[#B84A39] shrink-0" />
            </div>
            <div className="mt-2.5">
              {isInitialLoading ? (
                <>
                  <div className="h-7 w-20 bg-[#EAEAEA] rounded-xs animate-pulse" />
                  <div className="h-4 w-24 bg-[#EFEFEF] rounded-xs animate-pulse mt-1" />
                  <div className="h-3 w-28 bg-[#F4F4F4] rounded-xs animate-pulse mt-1" />
                </>
              ) : (
                <>
                  <span className="text-2xl font-medium text-[#1A1A1A] tracking-tight tabular-nums">
                    {Number(metricas.total_criticas || 0).toLocaleString("pt-BR")}
                  </span>
                  <p className="text-xs font-mono font-semibold text-[#B84A39] mt-0.5 tabular-nums">
                    <span className="font-sans font-normal text-[#757575]">Saldo: </span>
                    {formatarQtd(metricas.saldo_criticas ?? 0)}
                  </p>
                  <p className="text-[11px] text-[#757575] mt-1">antecipar / priorizar</p>
                </>
              )}
            </div>
          </button>

          {/* KPI 4: Sem Demanda Ativa */}
          <button
            type="button"
            aria-pressed={filtros.status === "SEM_DEMANDA"}
            onClick={() =>
              atualizarFiltro({
                status: filtros.status === "SEM_DEMANDA" ? "todos" : "SEM_DEMANDA",
              })
            }
            className={`text-left bg-white p-3.5 rounded-sm border shadow-[0_2px_12px_rgba(0,0,0,0.02)] flex flex-col justify-between transition-all cursor-pointer min-w-0 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#8B5A2B] ${
              filtros.status === "SEM_DEMANDA"
                ? "border-[#475569] ring-1 ring-[#475569]/30 bg-[#F8FAFC]"
                : "border-[#EAEAEA] hover:border-[#94A3B8]"
            }`}
          >
            <div className="flex items-center justify-between gap-2 w-full">
              <span className="text-[11px] uppercase tracking-widest text-[#475569] font-medium">
                Sem Demanda Ativa
              </span>
              <Icon name="inventory_2" className="w-[18px] h-[18px] text-[#64748B] shrink-0" />
            </div>
            <div className="mt-2.5">
              {isInitialLoading ? (
                <>
                  <div className="h-7 w-20 bg-[#EAEAEA] rounded-xs animate-pulse" />
                  <div className="h-4 w-24 bg-[#EFEFEF] rounded-xs animate-pulse mt-1" />
                  <div className="h-3 w-28 bg-[#F4F4F4] rounded-xs animate-pulse mt-1" />
                </>
              ) : (
                <>
                  <span className="text-2xl font-medium text-[#1A1A1A] tracking-tight tabular-nums">
                    {Number(metricas.total_sem_demanda || 0).toLocaleString("pt-BR")}
                  </span>
                  <p className="text-xs font-mono font-semibold text-[#475569] mt-0.5 tabular-nums">
                    <span className="font-sans font-normal text-[#757575]">Saldo: </span>
                    {formatarQtd(metricas.saldo_sem_demanda ?? 0)}
                  </p>
                  <p className="text-[11px] text-[#757575] mt-1">cobertas por estoque/sem consumo</p>
                </>
              )}
            </div>
          </button>

          {/* KPI 5: Desdobramento Possível */}
          <button
            type="button"
            aria-pressed={Boolean(filtros.apenas_desdobramento)}
            onClick={() =>
              atualizarFiltro({
                apenas_desdobramento: !filtros.apenas_desdobramento,
              })
            }
            className={`col-span-2 sm:col-span-1 text-left bg-white p-3.5 rounded-sm border shadow-[0_2px_12px_rgba(0,0,0,0.02)] flex flex-col justify-between transition-all cursor-pointer min-w-0 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#8B5A2B] ${
              filtros.apenas_desdobramento
                ? "border-[#8B5A2B] ring-1 ring-[#8B5A2B]/30 bg-[#FBF7F4]"
                : "border-[#EAEAEA] hover:border-[#8B5A2B]/50"
            }`}
          >
            <div className="flex items-center justify-between gap-2 w-full">
              <span className="text-[11px] uppercase tracking-widest text-[#8B5A2B] font-medium">
                Desdobramento Possível
              </span>
              <Icon name="call_split" className="w-[18px] h-[18px] text-[#8B5A2B] shrink-0" />
            </div>
            <div className="mt-2.5">
              {isInitialLoading ? (
                <>
                  <div className="h-7 w-20 bg-[#EAEAEA] rounded-xs animate-pulse" />
                  <div className="h-4 w-24 bg-[#EFEFEF] rounded-xs animate-pulse mt-1" />
                  <div className="h-3 w-28 bg-[#F4F4F4] rounded-xs animate-pulse mt-1" />
                </>
              ) : (
                <>
                  <span className="text-2xl font-medium text-[#1A1A1A] tracking-tight tabular-nums">
                    {Number(metricas.total_desdobramento || 0).toLocaleString("pt-BR")}
                  </span>
                  <p className="text-xs font-mono font-semibold text-[#8B5A2B] mt-0.5 tabular-nums">
                    <span className="font-sans font-normal text-[#757575]">Saldo: </span>
                    {formatarQtd(metricas.saldo_desdobramento ?? 0)}
                  </p>
                  <p className="text-[11px] text-[#757575] mt-1">OPs com fatias em datas futuras</p>
                </>
              )}
            </div>
          </button>
        </section>

        {/* 2. BARRA DE FILTROS */}
        <search
          aria-label="Filtros de manutenção de ordens"
          className="shrink-0 w-full max-w-full min-w-0 bg-white rounded-sm border border-[#EAEAEA] shadow-[0_2px_12px_rgba(0,0,0,0.02)] p-3 space-y-2.5"
        >
          {/* Linha 1: Fábricas/Locais, Busca, Período, 2030, Origem Âncora, Ordenar, Limpar */}
          <div className="flex flex-wrap items-end gap-2.5">
            {/* Fábricas / Locais */}
            <div className="flex flex-col">
              <span className="text-[10px] uppercase tracking-wider text-[#757575] font-medium mb-0.5 leading-none">
                Fábricas / Locais
              </span>
              <button
                type="button"
                onClick={onAbrirModalFiltroLocal}
                className={`touch-target h-8 px-2.5 rounded-sm border text-[11px] flex items-center gap-1.5 cursor-pointer transition-colors ${
                  filtros.local_producao !== null
                    ? "bg-[#FCFAF7] border-[#8B5A2B] text-[#1A1A1A] font-semibold"
                    : "bg-white border-[#E0E0E0] text-[#424242] hover:border-[#1A1A1A]"
                }`}
                title="Selecionar fábricas e locais de produção"
              >
                <Icon name="factory" className="w-4 h-4 text-[#8B5A2B] shrink-0" />
                <span>{textoLocais}</span>
                <Icon name="tune" className="w-3.5 h-3.5 text-[#757575] shrink-0" />
              </button>
            </div>

            {/* Busca Livre */}
            <div className="flex flex-col flex-1 min-w-[200px] max-w-xs">
              <label
                htmlFor={buscaId}
                className="text-[10px] uppercase tracking-wider text-[#757575] font-medium mb-0.5 leading-none"
              >
                Busca Livre
              </label>
              <div className="relative flex items-center">
                <span className="absolute left-2 text-[#757575] pointer-events-none">
                  <Icon name="search" className="w-4 h-4" />
                </span>
                <input
                  id={buscaId}
                  type="text"
                  value={filtros.busca}
                  onChange={(e) => atualizarFiltro({ busca: e.target.value })}
                  placeholder="Ordem, Item, Descrição, Pedido Raiz..."
                  className="touch-target h-8 w-full pl-7 pr-7 text-[11px] bg-white border border-[#E0E0E0] rounded-sm focus:outline-none focus:border-[#8B5A2B]"
                />
                {filtros.busca && (
                  <button
                    type="button"
                    onClick={() => atualizarFiltro({ busca: "" })}
                    aria-label="Limpar busca"
                    className="absolute right-2 text-[#757575] hover:text-[#1A1A1A] cursor-pointer"
                  >
                    <Icon name="close" className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
            </div>

            {/* Período (Tipo Data + Início / Fim) */}
            <div className="flex flex-col min-w-0">
              <span className="text-[10px] uppercase tracking-wider text-[#757575] font-medium mb-0.5 leading-none">
                Período
              </span>
              <div
                className={`h-8 inline-flex items-center rounded-sm border overflow-hidden ${
                  filtros.data_inicio || filtros.data_fim
                    ? "border-[#8B5A2B] bg-[#FCFAF7]"
                    : "border-[#E0E0E0] bg-white"
                }`}
              >
                <div className="relative h-full flex items-center bg-[#F5F5F5] border-r border-[#E0E0E0]">
                  <select
                    id={tipoDataId}
                    name="tipo_data"
                    aria-label="Referência de data"
                    value={filtros.tipo_data}
                    onChange={(e) => atualizarFiltro({ tipo_data: e.target.value })}
                    className="select-custom h-full bg-transparent pl-2 pr-5 text-[11px] font-medium text-[#1A1A1A] cursor-pointer focus:outline-none"
                  >
                    <option value="abertura_op">Abertura da OP</option>
                    <option value="entrega_op">Entrega da OP</option>
                    <option value="entrega_pedido">Entrega do Pedido</option>
                    <option value="data_sugerida">Data Sugerida</option>
                  </select>
                  <Icon
                    name="expand_more"
                    className="pointer-events-none absolute right-0.5 w-3.5 h-3.5 text-[#757575]"
                  />
                </div>
                <input
                  id={dtIniId}
                  name="data_inicio"
                  type="date"
                  aria-label="Data inicial"
                  value={filtros.data_inicio}
                  onChange={(e) => atualizarFiltro({ data_inicio: e.target.value })}
                  className="h-full w-[104px] bg-transparent px-1 text-center text-[11px] text-[#1A1A1A] focus:outline-none"
                />
                <span className="text-[#9E9E9E] text-[10px] px-0.5" aria-hidden="true">
                  –
                </span>
                <input
                  id={dtFimId}
                  name="data_fim"
                  type="date"
                  aria-label="Data final"
                  value={filtros.data_fim}
                  onChange={(e) => atualizarFiltro({ data_fim: e.target.value })}
                  className="h-full w-[104px] bg-transparent px-1 text-center text-[11px] text-[#1A1A1A] focus:outline-none"
                />
              </div>
            </div>

            {/* Select Ordens 2030 */}
            <div className="flex flex-col">
              <label
                htmlFor={filtro2030Id}
                className="text-[10px] uppercase tracking-wider text-[#757575] font-medium mb-0.5 leading-none"
              >
                Ordens 2030
              </label>
              <div className="relative flex items-center">
                <select
                  id={filtro2030Id}
                  name="filtro_2030"
                  value={filtros.filtro_2030}
                  onChange={(e) => atualizarFiltro({ filtro_2030: e.target.value })}
                  title="Define como ordens em 2030 reagem ao filtro de período"
                  className={`select-custom touch-target h-8 rounded-sm border pl-2 pr-6 text-[11px] cursor-pointer focus:outline-none ${
                    filtros.filtro_2030 !== "todos"
                      ? "bg-[#FCFAF7] border-[#8B5A2B] font-semibold"
                      : "bg-white border-[#E0E0E0]"
                  }`}
                >
                  <option value="todos">No período</option>
                  <option value="incluir_fora_periodo">Sempre incluir</option>
                  <option value="excluir_2030">Ocultar 2030</option>
                  <option value="apenas_2030">Apenas 2030</option>
                </select>
                <Icon
                  name="expand_more"
                  className="pointer-events-none absolute right-1 w-4 h-4 text-[#757575]"
                />
              </div>
            </div>

            {/* Select Origem Âncora */}
            <div className="flex flex-col">
              <label
                htmlFor={ancoraId}
                className="text-[10px] uppercase tracking-wider text-[#757575] font-medium mb-0.5 leading-none"
              >
                Âncora
              </label>
              <div className="relative flex items-center">
                <select
                  id={ancoraId}
                  value={filtros.origem_ancora}
                  onChange={(e) => atualizarFiltro({ origem_ancora: e.target.value })}
                  className={`select-custom touch-target h-8 rounded-sm border pl-2 pr-6 text-[11px] cursor-pointer focus:outline-none ${
                    filtros.origem_ancora !== "todos"
                      ? "bg-[#FCFAF7] border-[#8B5A2B] font-semibold"
                      : "bg-white border-[#E0E0E0]"
                  }`}
                >
                  <option value="todos">Todas</option>
                  <option value="entrega_pedido">Entrega Pedido</option>
                  <option value="lote_estoque">Lote / Estoque</option>
                </select>
                <Icon
                  name="expand_more"
                  className="pointer-events-none absolute right-1 w-4 h-4 text-[#757575]"
                />
              </div>
            </div>

            {/* Ordenar por */}
            <div className="flex flex-col">
              <label
                htmlFor={ordenarId}
                className="text-[10px] uppercase tracking-wider text-[#757575] font-medium mb-0.5 leading-none"
              >
                Ordenar por
              </label>
              <div className="relative flex items-center">
                <select
                  id={ordenarId}
                  value={filtros.ordenar_por}
                  onChange={(e) => atualizarFiltro({ ordenar_por: e.target.value })}
                  className="select-custom touch-target h-8 rounded-sm border border-[#E0E0E0] bg-white pl-2 pr-6 text-[11px] cursor-pointer focus:outline-none"
                >
                  <option value="impacto">Impacto (Prioridade)</option>
                  <option value="entrega_atual">Entrega Atual</option>
                  <option value="data_sugerida">Data Sugerida</option>
                  <option value="variacao_dias">Variação (d.u.)</option>
                  <option value="ordem">Ordem (Número)</option>
                </select>
                <Icon
                  name="expand_more"
                  className="pointer-events-none absolute right-1 w-4 h-4 text-[#757575]"
                />
              </div>
            </div>

            {temFiltroAtivo && (
              <button
                type="button"
                onClick={onLimparFiltros}
                className="touch-target h-8 px-2.5 rounded-sm border border-[#E0E0E0] bg-white text-[#666666] hover:text-[#B84A39] hover:border-[#B84A39]/50 hover:bg-[#FFF5F5] text-[11px] font-medium transition-colors cursor-pointer ms-auto"
              >
                Limpar filtros
              </button>
            )}
          </div>

          {/* Linha 2: Chips de Status + Toggles */}
          <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-[#EEEEEE]">
            <div role="group" aria-label="Status da ordem" className="flex flex-wrap items-center gap-1.5">
              {CHIPS_STATUS.map((chip) => {
                const ativo = filtros.status === chip.value;
                const infoChip = {
                  todos: [metricas.total_avaliadas, metricas.saldo_avaliadas],
                  PODE_POSTERGAR: [metricas.total_pode_postergar, metricas.saldo_pode_postergar],
                  CRITICA: [metricas.total_criticas, metricas.saldo_criticas],
                  MANTER: [metricas.total_manter, metricas.saldo_manter],
                  SEM_DEMANDA: [metricas.total_sem_demanda, metricas.saldo_sem_demanda],
                  PRIORIDADE_2030: [metricas.total_prioridade_2030, metricas.saldo_prioridade_2030],
                }[chip.value] || [0, 0];
                const qtdChip = Number(infoChip[0] || 0);
                const saldoChip = Number(infoChip[1] || 0);
                return (
                  <button
                    key={chip.value}
                    type="button"
                    aria-pressed={ativo}
                    onClick={() => atualizarFiltro({ status: chip.value })}
                    title={`${chip.label}: ${qtdChip.toLocaleString("pt-BR")} ordens • Saldo ${formatarQtd(saldoChip)}`}
                    className={`touch-target px-2.5 py-1 rounded-xs border text-[11px] font-medium transition-colors cursor-pointer ${
                      ativo
                        ? "bg-[#1A1A1A] text-white border-[#1A1A1A]"
                        : "bg-white text-[#424242] border-[#E0E0E0] hover:border-[#8B5A2B]"
                    }`}
                  >
                    {chip.label}
                    {chip.value === "PRIORIDADE_2030" && metricas.total_prioridade_2030 > 0 && (
                      <span className="ml-1 font-mono text-[10px] opacity-80">
                        ({metricas.total_prioridade_2030})
                      </span>
                    )}
                  </button>
                );
              })}
            </div>

            <div className="flex flex-wrap items-center gap-1.5">
              <button
                type="button"
                aria-pressed={Boolean(filtros.apenas_atrasadas)}
                onClick={() =>
                  atualizarFiltro({ apenas_atrasadas: !filtros.apenas_atrasadas })
                }
                title={`Apenas Atrasadas: ${Number(metricas.total_em_atraso || 0).toLocaleString("pt-BR")} ordens • Saldo ${formatarQtd(metricas.saldo_em_atraso ?? 0)}`}
                className={`touch-target px-2.5 py-1 rounded-xs border text-[11px] font-medium flex items-center gap-1 transition-colors cursor-pointer ${
                  filtros.apenas_atrasadas
                    ? "bg-[#B84A39] text-white border-[#B84A39]"
                    : "bg-white text-[#424242] border-[#E0E0E0] hover:border-[#B84A39]"
                }`}
              >
                <span>Apenas Atrasadas</span>
                <span className="font-mono text-[10px] opacity-80">
                  ({metricas.total_em_atraso || 0})
                </span>
              </button>

              <button
                type="button"
                aria-pressed={Boolean(filtros.apenas_desdobramento)}
                onClick={() =>
                  atualizarFiltro({ apenas_desdobramento: !filtros.apenas_desdobramento })
                }
                title={`Com Desdobramento: ${Number(metricas.total_desdobramento || 0).toLocaleString("pt-BR")} ordens • Saldo ${formatarQtd(metricas.saldo_desdobramento ?? 0)}`}
                className={`touch-target px-2.5 py-1 rounded-xs border text-[11px] font-medium flex items-center gap-1 transition-colors cursor-pointer ${
                  filtros.apenas_desdobramento
                    ? "bg-[#8B5A2B] text-white border-[#8B5A2B]"
                    : "bg-white text-[#424242] border-[#E0E0E0] hover:border-[#8B5A2B]"
                }`}
              >
                <Icon name="call_split" className="w-3.5 h-3.5" />
                <span>Com Desdobramento</span>
                <span className="font-mono text-[10px] opacity-80">
                  ({metricas.total_desdobramento || 0})
                </span>
              </button>

              <button
                type="button"
                aria-pressed={Boolean(filtros.apenas_prazo_pendente)}
                onClick={() =>
                  atualizarFiltro({ apenas_prazo_pendente: !filtros.apenas_prazo_pendente })
                }
                title={`Prazo Provisório: ${Number(metricas.total_prazo_pendente || 0).toLocaleString("pt-BR")} ordens • Saldo ${formatarQtd(metricas.saldo_prazo_pendente ?? 0)}`}
                className={`touch-target px-2.5 py-1 rounded-xs border text-[11px] font-medium flex items-center gap-1 transition-colors cursor-pointer ${
                  filtros.apenas_prazo_pendente
                    ? "bg-[#92400E] text-white border-[#92400E]"
                    : "bg-white text-[#424242] border-[#E0E0E0] hover:border-[#F59E0B]"
                }`}
              >
                <Icon name="warning" className="w-3.5 h-3.5" />
                <span>Prazo Provisório</span>
                <span className="font-mono text-[10px] opacity-80">
                  ({metricas.total_prazo_pendente || 0})
                </span>
              </button>
            </div>
          </div>
        </search>

        {erro && (
          <div className="shrink-0 p-3 bg-[#FFEBEE] border border-[#B84A39]/30 rounded-sm text-xs text-[#B84A39] flex items-center justify-between gap-2">
            <span className="flex items-center gap-2">
              <Icon name="error" className="w-4 h-4 shrink-0" />
              {erro}
            </span>
            <button
              type="button"
              onClick={onRecarregar}
              className="underline font-semibold cursor-pointer"
            >
              Tentar novamente
            </button>
          </div>
        )}

        {/* 3. TABELA PRINCIPAL COM STICKY HEADER */}
        <section className="flex-1 min-h-0 flex flex-col bg-white border border-[#EAEAEA] rounded-sm shadow-[0_2px_12px_rgba(0,0,0,0.02)] overflow-hidden">
          <div
            tabIndex={0}
            role="region"
            aria-label="Ordens de componentes avaliadas para manutenção"
            className="flex-1 min-h-0 overflow-auto relative focus:outline-none"
          >
            <table className="w-full text-left border-separate border-spacing-0 text-xs">
              <thead className="sticky top-0 z-10 bg-[#FAFAFA] text-[10px] uppercase tracking-wider text-[#555555]">
                <tr>
                  <th scope="col" className="px-3 py-2.5 border-b border-[#EAEAEA] whitespace-nowrap">
                    Ordem
                  </th>
                  <th scope="col" className="px-3 py-2.5 border-b border-[#EAEAEA] whitespace-nowrap">
                    Fábrica / Nível
                  </th>
                  <th scope="col" className="px-3 py-2.5 border-b border-[#EAEAEA] whitespace-nowrap">
                    Item / Descrição
                  </th>
                  <th scope="col" className="px-3 py-2.5 border-b border-[#EAEAEA] text-right whitespace-nowrap">
                    Saldo / Est. L
                  </th>
                  <th scope="col" className="px-3 py-2.5 border-b border-[#EAEAEA] whitespace-nowrap">
                    Entrega Atual
                  </th>
                  <th scope="col" className="px-3 py-2.5 border-b border-[#EAEAEA] whitespace-nowrap">
                    Data Sugerida
                  </th>
                  <th scope="col" className="px-3 py-2.5 border-b border-[#EAEAEA] text-right whitespace-nowrap">
                    Variação (d.u.)
                  </th>
                  <th scope="col" className="px-3 py-2.5 border-b border-[#EAEAEA] whitespace-nowrap">
                    Status
                  </th>
                  <th scope="col" className="px-3 py-2.5 border-b border-[#EAEAEA] whitespace-nowrap">
                    Desdobramento
                  </th>
                  <th scope="col" className="px-3 py-2.5 border-b border-[#EAEAEA] whitespace-nowrap">
                    Gargalo (Consumidora → Pedido Raiz)
                  </th>
                  <th scope="col" className="px-3 py-2.5 border-b border-[#EAEAEA] text-right whitespace-nowrap">
                    Ação
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#EEEEEE]">
                {isInitialLoading ? (
                  Array.from({ length: 8 }).map((_, idx) => (
                    <tr key={idx}>
                      <td colSpan={11} className="px-3 py-3">
                        <div className="h-4 bg-[#F0F0F0] rounded-xs animate-pulse w-full" />
                      </td>
                    </tr>
                  ))
                ) : itens.length === 0 ? (
                  <tr>
                    <td colSpan={11} className="px-6 py-14 text-center text-[#757575]">
                      <Icon name="search_off" className="w-8 h-8 text-[#D4D4D4] mx-auto mb-2" />
                      <p className="text-sm font-medium text-[#424242]">
                        Nenhuma ordem encontrada para os filtros atuais.
                      </p>
                      <p className="text-xs mt-1">
                        Ajuste os filtros de fábrica, status ou período para visualizar outras ordens.
                      </p>
                    </td>
                  </tr>
                ) : (
                  itens.map((it) => {
                    const varDu = it.variacao_dias_uteis;
                    const temLimiteDiferente =
                      it.data_limite_teorica &&
                      it.data_sugerida &&
                      it.data_limite_teorica !== it.data_sugerida;
                    const garg = it.gargalo;

                    return (
                      <tr key={it.ordem} className="hover:bg-[#FAFAFA] align-top transition-colors">
                        {/* Ordem + badges */}
                        <td className="px-3 py-2.5 whitespace-nowrap">
                          <div className="font-mono font-semibold text-[#1A1A1A]">
                            {it.ordem}
                          </div>
                          {it.pedido_op && (
                            <div className="text-[10px] font-mono text-[#757575]">
                              Ped: {it.pedido_op}
                            </div>
                          )}
                          <div className="flex flex-wrap gap-1 mt-1">
                            {it.em_atraso && (
                              <span className="px-1 py-0.2 rounded-xs bg-[#B84A39] text-white text-[9px] font-bold">
                                ATRASO
                              </span>
                            )}
                            {(it.eh_2030 || it.origem_2030_cadeia) && (
                              <span
                                className="px-1 py-0.2 rounded-xs bg-[#8B5A2B] text-white text-[9px] font-bold"
                                title={
                                  it.eh_2030
                                    ? "Ordem com data em 2030 (prioridade máxima)"
                                    : "Consumida por ordem 2030 na cadeia"
                                }
                              >
                                2030
                              </span>
                            )}
                            {it.adotou_abertura_2030 && (
                              <span
                                className="px-1 py-0.2 rounded-xs bg-[#EBF4EC] border border-[#3B6E4C]/30 text-[#245D31] text-[9px] font-semibold"
                                title="OP 2030 adotou a abertura teórica do item final (sem propagar urgência 2030)"
                              >
                                2030 → Pai
                              </span>
                            )}
                            {it.origem_ancora === "lote_estoque" && (
                              <span className="px-1 py-0.2 rounded-xs bg-[#F5F5F5] border border-[#D4D4D4] text-[#424242] text-[9px] font-medium">
                                Lote/Estoque
                              </span>
                            )}
                            {it.cadeia_tem_prazo_pendente && (
                              <span
                                className="px-1 py-0.2 rounded-xs bg-[#FEF3C7] border border-[#F59E0B]/40 text-[#92400E] text-[9px] font-medium"
                                title={
                                  it.motivo_pendencia_proprio ||
                                  "Prazo provisório utilizado na cadeia"
                                }
                              >
                                Prazo provisório
                              </span>
                            )}
                          </div>
                        </td>

                        {/* Fábrica / Nível */}
                        <td className="px-3 py-2.5 whitespace-nowrap">
                          <div className="flex items-center gap-1.5">
                            <span className="font-mono font-medium text-[#1A1A1A]">
                              {it.fabrica}
                            </span>
                            {it.modo_programacao === "paralela" && (
                              <span
                                className="px-1.5 py-0.2 rounded-xs bg-[#FBF7F4] border border-[#8B5A2B]/35 text-[#8B5A2B] text-[9px] font-semibold"
                                title={
                                  it.data_abertura_sugerida
                                    ? `Programação paralela com consumidoras • Abertura sug.: ${it.data_abertura_sugerida}`
                                    : "Programação paralela com consumidoras"
                                }
                              >
                                Paralela
                              </span>
                            )}
                          </div>
                          <div className="text-[10px] text-[#757575] mt-0.5 flex items-center gap-1.5">
                            <span>Nível {it.nivel_estrutura}</span>
                            <span>•</span>
                            <span className="font-mono">{it.prazo_proprio_du} d.u.</span>
                          </div>
                        </td>

                        {/* Item / Descrição */}
                        <td className="px-3 py-2.5 max-w-[260px]">
                          <div className="font-mono font-medium text-[#1A1A1A]">
                            {it.item}
                          </div>
                          <div
                            className="text-[11px] text-[#555555] truncate"
                            title={it.descricao}
                          >
                            {it.descricao || "—"}
                          </div>
                        </td>

                        {/* Saldo / Est. L */}
                        <td className="px-3 py-2.5 text-right whitespace-nowrap font-mono tabular-nums">
                          <div className="font-semibold text-[#1A1A1A]">
                            {formatarQtd(it.saldo)}
                          </div>
                          <div className="text-[10px] text-[#757575]">
                            Est: {formatarQtd(it.estoque_item)}
                          </div>
                        </td>

                        {/* Entrega Atual */}
                        <td className="px-3 py-2.5 whitespace-nowrap font-mono tabular-nums">
                          <span className={it.em_atraso ? "text-[#B84A39] font-semibold" : "text-[#1A1A1A]"}>
                            {it.data_entrega_atual || "—"}
                          </span>
                        </td>

                        {/* Data Sugerida */}
                        <td className="px-3 py-2.5 whitespace-nowrap font-mono tabular-nums">
                          <div className="font-semibold text-[#1A1A1A]">
                            {it.data_sugerida || "—"}
                          </div>
                          {temLimiteDiferente && (
                            <div
                              className="text-[10px] text-[#757575]"
                              title="Data limite teórica anterior à data de referência (aplicado piso hoje)"
                            >
                              Teór: {it.data_limite_teorica}
                            </div>
                          )}
                          {it.data_abertura_sugerida &&
                            (it.adotou_abertura_2030 || it.modo_programacao === "paralela") && (
                              <div
                                className="text-[10px] text-[#8B5A2B]"
                                title="Data de abertura sugerida pela configuração da fábrica"
                              >
                                Ab. sug: {it.data_abertura_sugerida}
                              </div>
                            )}
                        </td>

                        {/* Variação (d.u.) */}
                        <td className="px-3 py-2.5 text-right whitespace-nowrap font-mono tabular-nums">
                          {varDu === null || varDu === undefined ? (
                            <span className="text-[#9E9E9E]">—</span>
                          ) : varDu > 0 ? (
                            <span className="inline-flex items-center gap-1 font-semibold text-[#245D31]">
                              <Icon name="trending_up" className="w-3.5 h-3.5" />+{varDu} d.u.
                            </span>
                          ) : varDu < 0 ? (
                            <span className="inline-flex items-center gap-1 font-semibold text-[#B84A39]">
                              <Icon name="trending_down" className="w-3.5 h-3.5" />
                              {varDu} d.u.
                            </span>
                          ) : (
                            <span className="text-[#555555]">0 d.u.</span>
                          )}
                        </td>

                        {/* Status */}
                        <td className="px-3 py-2.5 whitespace-nowrap">
                          <StatusBadge status={it.status} />
                        </td>

                        {/* Desdobramento */}
                        <td className="px-3 py-2.5 whitespace-nowrap font-mono tabular-nums">
                          {it.pode_desdobrar ? (
                            <div>
                              <div className="flex items-center gap-1 font-semibold text-[#8B5A2B]">
                                <Icon name="call_split" className="w-3.5 h-3.5" />
                                <span>
                                  {formatarQtd(it.qtd_critica)} / {formatarQtd(it.saldo)}
                                </span>
                              </div>
                              <div className="text-[10px] text-[#555555]">
                                +{formatarQtd(it.qtd_postergavel)} p/ {it.proxima_data_fatia || "postergar"}
                              </div>
                            </div>
                          ) : it.qtd_fatias_ativas > 0 ? (
                            <span className="text-[#424242]">
                              {formatarQtd(it.qtd_critica)} / {formatarQtd(it.saldo)}
                            </span>
                          ) : (
                            <span className="text-[#757575]">
                              0 / {formatarQtd(it.saldo)}
                            </span>
                          )}
                        </td>

                        {/* Gargalo (Consumidora -> Pedido Raiz) */}
                        <td className="px-3 py-2.5 max-w-[260px]">
                          {garg ? (
                            <div className="space-y-0.5">
                              <div className="text-[11px] font-mono text-[#1A1A1A] truncate">
                                OP {garg.op_consumidora || "—"} • {garg.fabrica_consumidora || "—"}
                              </div>
                              <div
                                className="text-[10px] text-[#555555] truncate"
                                title={`${garg.item_consumidor || ""} → Raiz: Ped. ${garg.raiz_pedido || "—"} (${garg.raiz_cliente || ""})`}
                              >
                                {garg.raiz_pedido
                                  ? `Ped. ${garg.raiz_pedido}`
                                  : garg.raiz_op
                                  ? `Raiz OP ${garg.raiz_op}`
                                  : "Lote/Estoque"}
                                {garg.raiz_entrega_pedido ? ` • Ent: ${garg.raiz_entrega_pedido}` : ""}
                              </div>
                            </div>
                          ) : (
                            <span className="text-[11px] text-[#9E9E9E]">Sem consumo ativo</span>
                          )}
                        </td>

                        {/* Ação */}
                        <td className="px-3 py-2.5 text-right whitespace-nowrap">
                          <button
                            type="button"
                            onClick={() => abrirDetalheOrdem(it.ordem)}
                            className="touch-target inline-flex items-center gap-1 px-2.5 py-1 rounded-xs border border-[#D4D4D4] bg-white hover:border-[#8B5A2B] hover:text-[#8B5A2B] text-[#1A1A1A] text-[11px] font-medium transition-colors cursor-pointer"
                          >
                            <Icon name="account_tree" className="w-3.5 h-3.5" />
                            <span>Ver Cadeia</span>
                          </button>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>

          {/* Rodapé com Paginação Incremental */}
          <footer className="px-4 py-2.5 border-t border-[#EAEAEA] bg-[#FAFAFA] flex flex-wrap items-center justify-between gap-3 text-xs shrink-0">
            <span className="text-[#555555] font-mono tabular-nums">
              Exibindo <strong>{itens.length.toLocaleString("pt-BR")}</strong> de{" "}
              <strong>{totalRegistros.toLocaleString("pt-BR")}</strong> ordens avaliadas
            </span>

            {hasMore && (
              <button
                type="button"
                onClick={onCarregarMais}
                disabled={carregandoMais || carregando}
                className="touch-target px-4 py-1.5 rounded-xs bg-[#1A1A1A] hover:bg-black text-white text-[11px] font-medium flex items-center gap-1.5 transition-colors cursor-pointer disabled:opacity-50"
              >
                {carregandoMais && (
                  <Icon name="progress_activity" className="w-3.5 h-3.5 animate-spin" />
                )}
                <span>{carregandoMais ? "Carregando..." : "Carregar mais ordens"}</span>
              </button>
            )}
          </footer>
        </section>
      </main>

      {/* MODAL DRILL-DOWN DA CADEIA DE IMPACTO */}
      <ModalDetalheOrdem
        aberto={detalheAberto}
        ordemAlvo={ordemDetalheAlvo}
        dados={detalheDados}
        carregando={carregandoDetalhe}
        erro={erroDetalhe}
        onFechar={() => setDetalheAberto(false)}
        onSelecionarOrdem={abrirDetalheOrdem}
      />

      {/* MODAL DOCUMENTAÇÃO: PRAZOS, PENDÊNCIAS & GUIA */}
      <ModalRegrasPrazos
        aberto={regrasAberto}
        dados={regrasDados}
        carregando={carregandoRegras}
        erro={erroRegras}
        abaAtiva={abaDocAtiva}
        onMudarAba={setAbaDocAtiva}
        onFechar={() => setRegrasAberto(false)}
      />
    </div>
  );
}
