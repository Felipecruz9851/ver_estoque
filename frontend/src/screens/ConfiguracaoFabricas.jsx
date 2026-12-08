import React, { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import { apiCall } from "../api";
import Topbar from "../components/Topbar";
import Icon from "../components/Icon";

const REGRA_PADRAO_BASE = {
  modo_programacao: "sequencial",
  fabricas_consumidoras_paralelo: [],
  comportamento_2030: "prioridade_urgente",
  offset_dias_uteis: 0,
  observacao: "",
};

function normalizarRegra(item) {
  return {
    modo_programacao: item?.modo_programacao === "paralela" ? "paralela" : "sequencial",
    fabricas_consumidoras_paralelo: Array.isArray(item?.fabricas_consumidoras_paralelo)
      ? [...item.fabricas_consumidoras_paralelo].sort()
      : [],
    comportamento_2030:
      item?.comportamento_2030 === "adotar_abertura_pai"
        ? "adotar_abertura_pai"
        : "prioridade_urgente",
    offset_dias_uteis:
      item?.offset_dias_uteis !== undefined && item?.offset_dias_uteis !== null
        ? String(item.offset_dias_uteis)
        : "0",
    observacao: typeof item?.observacao === "string" ? item.observacao : "",
  };
}

function regrasIguais(a, b) {
  if (!a || !b) return false;
  if (a.modo_programacao !== b.modo_programacao) return false;
  if (a.comportamento_2030 !== b.comportamento_2030) return false;
  if (String(a.offset_dias_uteis).trim() !== String(b.offset_dias_uteis).trim()) return false;
  if ((a.observacao || "") !== (b.observacao || "")) return false;
  const arrA = [...(a.fabricas_consumidoras_paralelo || [])].sort();
  const arrB = [...(b.fabricas_consumidoras_paralelo || [])].sort();
  if (arrA.length !== arrB.length) return false;
  return arrA.every((v, idx) => v === arrB[idx]);
}

function formatarDataHora(iso) {
  if (!iso || typeof iso !== "string") return "";
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return iso;
  try {
    return new Intl.DateTimeFormat("pt-BR", {
      dateStyle: "short",
      timeStyle: "short",
    }).format(dt);
  } catch {
    return iso;
  }
}

function validarOffset(valorStr) {
  const txt = String(valorStr ?? "").trim();
  if (!txt) return "Informe um número inteiro entre -30 e +30 dias úteis.";
  if (!/^-?\d+$/.test(txt)) return "Use apenas números inteiros (ex.: 2, 0 ou -3).";
  const num = Number(txt);
  if (!Number.isInteger(num) || num < -30 || num > 30) {
    return "O offset deve estar entre -30 e +30 dias úteis.";
  }
  return "";
}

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

function DialogConfirmacao({
  aberto,
  titulo,
  descricao,
  textoConfirmar,
  variante = "neutro",
  carregando = false,
  onConfirmar,
  onFechar,
}) {
  const dialogRef = useRef(null);
  const titleId = useId();
  const handleClose = useLightDismissDialog(dialogRef, aberto, onFechar);

  const btnClass =
    variante === "perigo"
      ? "bg-[#B84A39] hover:bg-[#9E3C2D] text-white"
      : "bg-[#8B5A2B] hover:bg-[#74481E] text-white";

  return (
    <dialog
      ref={dialogRef}
      closedby="any"
      aria-labelledby={titleId}
      onClose={handleClose}
      className="w-[calc(100%-1.5rem)] max-w-md bg-white rounded-sm border border-[#EAEAEA] shadow-2xl p-0 overflow-hidden m-auto text-[#1A1A1A] backdrop:bg-black/55 backdrop:backdrop-blur-sm"
    >
      {aberto && (
        <div className="flex flex-col">
          <header className="px-5 py-3.5 border-b border-[#EAEAEA] flex items-center justify-between gap-3">
            <h2 id={titleId} className="text-sm font-semibold text-[#1A1A1A]">
              {titulo}
            </h2>
            <button
              type="button"
              onClick={onFechar}
              aria-label="Fechar caixa de confirmação"
              className="touch-target p-1 rounded-xs text-[#757575] hover:text-[#1A1A1A] hover:bg-[#F5F5F5] cursor-pointer"
            >
              <Icon name="close" className="w-4 h-4" />
            </button>
          </header>

          <div className="p-5 text-xs text-[#424242] leading-relaxed">{descricao}</div>

          <footer className="px-5 py-3 bg-[#FAFAFA] border-t border-[#EAEAEA] flex items-center justify-end gap-2">
            <button
              type="button"
              onClick={onFechar}
              disabled={carregando}
              className="touch-target h-8 px-3 rounded-xs border border-[#D4D4D4] bg-white hover:border-[#1A1A1A] text-[#424242] text-xs font-medium cursor-pointer disabled:opacity-50"
            >
              Cancelar
            </button>
            <button
              type="button"
              onClick={onConfirmar}
              disabled={carregando}
              className={`touch-target h-8 px-3.5 rounded-xs text-xs font-medium flex items-center gap-1.5 cursor-pointer disabled:opacity-50 ${btnClass}`}
            >
              {carregando && <Icon name="progress_activity" className="w-3.5 h-3.5 animate-spin" />}
              <span>{textoConfirmar}</span>
            </button>
          </footer>
        </div>
      )}
    </dialog>
  );
}

/**
 * Tela de Configuração de Comportamento das Fábricas (Líder Design)
 */
export default function ConfiguracaoFabricas({ onVoltar, onConfigSalva, mostrarToast }) {
  const baseId = useId();
  const formId = `${baseId}-form`;
  const formTitleId = `${baseId}-form-title`;
  const tabelaCaptionId = `${baseId}-table-caption`;
  const buscaId = `${baseId}-busca`;
  const grupoSelectId = `${baseId}-grupo`;
  const buscaConsId = `${baseId}-busca-cons`;
  const offsetId = `${baseId}-offset`;
  const offsetHelpId = `${baseId}-offset-help`;
  const offsetErrId = `${baseId}-offset-err`;
  const obsId = `${baseId}-obs`;

  const errorSummaryRef = useRef(null);
  const offsetInputRef = useRef(null);
  const consumidoresGroupRef = useRef(null);

  const [carregando, setCarregando] = useState(true);
  const [salvando, setSalvando] = useState(false);
  const [restaurando, setRestaurando] = useState(false);
  const [erroCarga, setErroCarga] = useState("");
  const [statusLive, setStatusLive] = useState("");

  const [itensOriginais, setItensOriginais] = useState([]);
  const [regrasBase, setRegrasBase] = useState({});
  const [regrasLocal, setRegrasLocal] = useState({});
  const [escopoEspecificoLocal, setEscopoEspecificoLocal] = useState({});
  const [fabricasDisponiveis, setFabricasDisponiveis] = useState([]);
  const [gruposDisponiveis, setGruposDisponiveis] = useState([]);
  const [atualizadoEm, setAtualizadoEm] = useState("");

  const [fabricaSelecionada, setFabricaSelecionada] = useState("");
  const [busca, setBusca] = useState("");
  const [grupoFiltro, setGrupoFiltro] = useState("todos");
  const [chipFiltro, setChipFiltro] = useState("todos"); // 'todos' | 'customizadas' | 'paralela' | 'adotar_2030'
  const [buscaConsumidora, setBuscaConsumidora] = useState("");

  // Validação por fábrica (offset + consumidoras especificas)
  const [errosCampos, setErrosCampos] = useState({});
  const [resumoErroSubmit, setResumoErroSubmit] = useState("");

  // Diálogos de confirmação
  const [dialogDescartarAberto, setDialogDescartarAberto] = useState(false);
  const [dialogRestaurarAberto, setDialogRestaurarAberto] = useState(false);

  const aplicarDadosServidor = useCallback((res, preservarSelecao = true) => {
    const lista = Array.isArray(res?.itens) ? res.itens : [];
    const baseMap = {};
    const localMap = {};
    const escopoMap = {};

    for (const it of lista) {
      const norm = normalizarRegra(it);
      baseMap[it.fabrica] = norm;
      localMap[it.fabrica] = {
        ...norm,
        fabricas_consumidoras_paralelo: [...norm.fabricas_consumidoras_paralelo],
      };
      escopoMap[it.fabrica] = norm.fabricas_consumidoras_paralelo.length > 0;
    }

    setItensOriginais(lista);
    setRegrasBase(baseMap);
    setRegrasLocal(localMap);
    setEscopoEspecificoLocal(escopoMap);
    setFabricasDisponiveis(
      Array.isArray(res?.fabricas_disponiveis) && res.fabricas_disponiveis.length > 0
        ? res.fabricas_disponiveis
        : lista.map((x) => x.fabrica)
    );
    setGruposDisponiveis(Array.isArray(res?.grupos_disponiveis) ? res.grupos_disponiveis : []);
    setAtualizadoEm(res?.atualizado_em || "");
    setErrosCampos({});
    setResumoErroSubmit("");

    setFabricaSelecionada((prev) => {
      if (preservarSelecao && prev && localMap[prev]) return prev;
      const pesAcaba = lista.find((x) => x.fabrica === "PES ACABA");
      if (pesAcaba) return pesAcaba.fabrica;
      return lista[0]?.fabrica || "";
    });
  }, []);

  const carregarConfiguracao = useCallback(async () => {
    setCarregando(true);
    setErroCarga("");
    try {
      const res = await apiCall("obter_configuracao_fabricas", {});
      aplicarDadosServidor(res, true);
    } catch (e) {
      const msg = e?.message || "Erro ao carregar configuração das fábricas.";
      setErroCarga(msg);
      mostrarToast?.(msg, "error");
    } finally {
      setCarregando(false);
    }
  }, [aplicarDadosServidor, mostrarToast]);

  useEffect(() => {
    let ativo = true;
    apiCall("obter_configuracao_fabricas", {})
      .then((res) => {
        if (!ativo) return;
        aplicarDadosServidor(res, true);
      })
      .catch((e) => {
        if (!ativo) return;
        const msg = e?.message || "Erro ao carregar configuração das fábricas.";
        setErroCarga(msg);
        mostrarToast?.(msg, "error");
      })
      .finally(() => {
        if (ativo) setCarregando(false);
      });
    return () => {
      ativo = false;
    };
  }, [aplicarDadosServidor, mostrarToast]);

  // Lista combinada com estado local
  const itensCombinados = useMemo(() => {
    return itensOriginais.map((it) => {
      const local = regrasLocal[it.fabrica] || normalizarRegra(it);
      const base = regrasBase[it.fabrica] || normalizarRegra(it);
      const alterada = !regrasIguais(local, base);
      const ehCustomLocal = alterada
        ? !regrasIguais(local, { ...REGRA_PADRAO_BASE, offset_dias_uteis: "0" })
        : Boolean(it.customizada);

      return {
        ...it,
        ...local,
        offsetNum: Number.isFinite(Number(local.offset_dias_uteis))
          ? Number(local.offset_dias_uteis)
          : 0,
        alterada,
        customizadaEfetiva: ehCustomLocal,
      };
    });
  }, [itensOriginais, regrasLocal, regrasBase]);

  const fabricasAlteradas = useMemo(
    () => itensCombinados.filter((x) => x.alterada),
    [itensCombinados]
  );
  const temAlteracoes = fabricasAlteradas.length > 0;

  // KPIs calculados dinamicamente a partir do estado atual
  const resumoKpis = useMemo(() => {
    let totalParalelas = 0;
    let totalAdotar2030 = 0;
    let totalCustomizadas = 0;

    for (const it of itensCombinados) {
      if (it.modo_programacao === "paralela") totalParalelas += 1;
      if (it.comportamento_2030 === "adotar_abertura_pai") totalAdotar2030 += 1;
      if (it.customizadaEfetiva) totalCustomizadas += 1;
    }

    return {
      total_fabricas: itensCombinados.length,
      total_paralelas: totalParalelas,
      total_adotar_2030: totalAdotar2030,
      total_customizadas: totalCustomizadas,
    };
  }, [itensCombinados]);

  // Lista filtrada para o Painel Esquerdo
  const itensFiltrados = useMemo(() => {
    const q = busca.trim().toUpperCase();
    return itensCombinados.filter((it) => {
      if (grupoFiltro !== "todos" && it.fabrica_grupo !== grupoFiltro) return false;
      if (chipFiltro === "customizadas" && !it.customizadaEfetiva) return false;
      if (chipFiltro === "paralela" && it.modo_programacao !== "paralela") return false;
      if (chipFiltro === "adotar_2030" && it.comportamento_2030 !== "adotar_abertura_pai") {
        return false;
      }
      if (q) {
        const alvo = `${it.fabrica} ${it.fabrica_grupo || ""} ${it.grupo_nome || ""} ${it.observacao || ""}`.toUpperCase();
        if (!alvo.includes(q)) return false;
      }
      return true;
    });
  }, [itensCombinados, busca, grupoFiltro, chipFiltro]);

  const gruposOrdenados = useMemo(() => {
    return [...gruposDisponiveis].sort((a, b) => (a.ordem ?? 999) - (b.ordem ?? 999));
  }, [gruposDisponiveis]);

  const itemSelecionado = useMemo(() => {
    return itensCombinados.find((x) => x.fabrica === fabricaSelecionada) || null;
  }, [itensCombinados, fabricaSelecionada]);

  const regraAtual = itemSelecionado ? regrasLocal[itemSelecionado.fabrica] : null;
  const usandoConsumidorasEspecificas = itemSelecionado
    ? Boolean(escopoEspecificoLocal[itemSelecionado.fabrica])
    : false;

  const consumidorasCandidatas = useMemo(() => {
    if (!itemSelecionado) return [];
    const q = buscaConsumidora.trim().toUpperCase();
    return fabricasDisponiveis.filter((fab) => {
      if (fab === itemSelecionado.fabrica) return false;
      if (!q) return true;
      return fab.toUpperCase().includes(q);
    });
  }, [fabricasDisponiveis, itemSelecionado, buscaConsumidora]);

  const atualizarRegraLocal = (fabrica, patch) => {
    setRegrasLocal((prev) => ({
      ...prev,
      [fabrica]: {
        ...(prev[fabrica] || { ...REGRA_PADRAO_BASE, offset_dias_uteis: "0" }),
        ...patch,
      },
    }));
    setResumoErroSubmit("");
  };

  const handleAlterarModo = (fabrica, novoModo) => {
    atualizarRegraLocal(fabrica, {
      modo_programacao: novoModo,
      fabricas_consumidoras_paralelo:
        novoModo === "sequencial"
          ? []
          : regrasLocal[fabrica]?.fabricas_consumidoras_paralelo || [],
    });
    if (novoModo === "sequencial") {
      setEscopoEspecificoLocal((prev) => ({ ...prev, [fabrica]: false }));
      setErrosCampos((prev) => {
        const next = { ...prev };
        delete next[`${fabrica}:consumidoras`];
        return next;
      });
    }
  };

  const handleAlterarEscopoConsumidoras = (fabrica, especifico) => {
    setEscopoEspecificoLocal((prev) => ({ ...prev, [fabrica]: especifico }));
    if (!especifico) {
      atualizarRegraLocal(fabrica, { fabricas_consumidoras_paralelo: [] });
      setErrosCampos((prev) => {
        const next = { ...prev };
        delete next[`${fabrica}:consumidoras`];
        return next;
      });
    }
  };

  const handleToggleConsumidora = (fabrica, fabConsumidora) => {
    const atual = regrasLocal[fabrica]?.fabricas_consumidoras_paralelo || [];
    const existe = atual.includes(fabConsumidora);
    const proxima = existe
      ? atual.filter((x) => x !== fabConsumidora)
      : [...atual, fabConsumidora].sort();
    atualizarRegraLocal(fabrica, { fabricas_consumidoras_paralelo: proxima });
    if (proxima.length > 0) {
      setErrosCampos((prev) => {
        const next = { ...prev };
        delete next[`${fabrica}:consumidoras`];
        return next;
      });
    }
  };

  const handleOffsetChange = (fabrica, val) => {
    atualizarRegraLocal(fabrica, { offset_dias_uteis: val });
    // Limpa erro assim que o usuário corrige durante a digitação
    if (!validarOffset(val)) {
      setErrosCampos((prev) => {
        const next = { ...prev };
        delete next[`${fabrica}:offset`];
        return next;
      });
    }
  };

  const handleOffsetBlur = (fabrica, val) => {
    const err = validarOffset(val);
    setErrosCampos((prev) => {
      const next = { ...prev };
      if (err) next[`${fabrica}:offset`] = err;
      else delete next[`${fabrica}:offset`];
      return next;
    });
  };

  const handleRedefinirFabrica = (fabrica) => {
    atualizarRegraLocal(fabrica, {
      ...REGRA_PADRAO_BASE,
      offset_dias_uteis: "0",
    });
    setEscopoEspecificoLocal((prev) => ({ ...prev, [fabrica]: false }));
    setErrosCampos((prev) => {
      const next = { ...prev };
      delete next[`${fabrica}:offset`];
      delete next[`${fabrica}:consumidoras`];
      return next;
    });
  };

  const handleDescartarAlteracoes = () => {
    const resetLocal = {};
    const resetEscopo = {};
    for (const [fab, base] of Object.entries(regrasBase)) {
      resetLocal[fab] = {
        ...base,
        fabricas_consumidoras_paralelo: [...base.fabricas_consumidoras_paralelo],
      };
      resetEscopo[fab] = base.fabricas_consumidoras_paralelo.length > 0;
    }
    setRegrasLocal(resetLocal);
    setEscopoEspecificoLocal(resetEscopo);
    setErrosCampos({});
    setResumoErroSubmit("");
  };

  const handleVoltarClick = () => {
    if (temAlteracoes) {
      setDialogDescartarAberto(true);
    } else {
      onVoltar?.();
    }
  };

  const handleConfirmarDescartarVoltar = () => {
    setDialogDescartarAberto(false);
    onVoltar?.();
  };

  const handleRestaurarPadrao = async () => {
    setRestaurando(true);
    try {
      const res = await apiCall("restaurar_configuracao_fabricas_padrao", {});
      aplicarDadosServidor(res, true);
      setDialogRestaurarAberto(false);
      setStatusLive("Configuração padrão das fábricas restaurada com sucesso.");
      mostrarToast?.("Configuração padrão restaurada (PES ACABA pré-configurada).", "success");
    } catch (e) {
      const msg = e?.message || "Erro ao restaurar configuração padrão.";
      setStatusLive(msg);
      mostrarToast?.(msg, "error");
    } finally {
      setRestaurando(false);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (salvando || restaurando || carregando) return;

    const novosErros = {};
    let primeiroErro = null;

    for (const it of itensOriginais) {
      const r = regrasLocal[it.fabrica] || normalizarRegra(it);
      const errOff = validarOffset(r.offset_dias_uteis);
      if (errOff) {
        novosErros[`${it.fabrica}:offset`] = errOff;
        if (!primeiroErro) {
          primeiroErro = { fabrica: it.fabrica, tipo: "offset", msg: `${it.fabrica}: ${errOff}` };
        }
      }
      if (
        r.modo_programacao === "paralela" &&
        escopoEspecificoLocal[it.fabrica] &&
        (!r.fabricas_consumidoras_paralelo || r.fabricas_consumidoras_paralelo.length === 0)
      ) {
        const msgCons =
          "Selecione ao menos uma fábrica consumidora ou escolha 'Todas as fábricas consumidoras'.";
        novosErros[`${it.fabrica}:consumidoras`] = msgCons;
        if (!primeiroErro) {
          primeiroErro = {
            fabrica: it.fabrica,
            tipo: "consumidoras",
            msg: `${it.fabrica}: ${msgCons}`,
          };
        }
      }
    }

    if (primeiroErro) {
      setErrosCampos(novosErros);
      setResumoErroSubmit(
        `Existem campos pendentes de correção (${Object.keys(novosErros).length}). Primeiro erro em ${primeiroErro.msg}`
      );
      setFabricaSelecionada(primeiroErro.fabrica);
      requestAnimationFrame(() => {
        if (primeiroErro.tipo === "offset" && offsetInputRef.current) {
          offsetInputRef.current.focus();
        } else if (primeiroErro.tipo === "consumidoras" && consumidoresGroupRef.current) {
          consumidoresGroupRef.current.focus();
        } else if (errorSummaryRef.current) {
          errorSummaryRef.current.focus();
        }
      });
      return;
    }

    const regrasPayload = {};
    for (const it of itensOriginais) {
      const r = regrasLocal[it.fabrica] || normalizarRegra(it);
      regrasPayload[it.fabrica] = {
        modo_programacao: r.modo_programacao,
        fabricas_consumidoras_paralelo:
          r.modo_programacao === "paralela" && escopoEspecificoLocal[it.fabrica]
            ? [...(r.fabricas_consumidoras_paralelo || [])]
            : [],
        comportamento_2030: r.comportamento_2030,
        offset_dias_uteis: Number(String(r.offset_dias_uteis).trim()),
        observacao: String(r.observacao || "").slice(0, 300),
      };
    }

    setSalvando(true);
    setResumoErroSubmit("");
    try {
      const res = await apiCall("salvar_configuracao_fabricas", { regras: regrasPayload });
      aplicarDadosServidor(res, true);
      setStatusLive("Configuração salva e cadeia de ordens recalculada com sucesso.");
      mostrarToast?.("Configuração das fábricas salva com sucesso.", "success");
      onConfigSalva?.(res);
    } catch (err) {
      const msg = err?.message || "Erro ao salvar configuração das fábricas.";
      setResumoErroSubmit(msg);
      setStatusLive(msg);
      mostrarToast?.(msg, "error");
      requestAnimationFrame(() => errorSummaryRef.current?.focus());
    } finally {
      setSalvando(false);
    }
  };

  const erroOffsetAtual = itemSelecionado
    ? errosCampos[`${itemSelecionado.fabrica}:offset`] || ""
    : "";
  const erroConsumidorasAtual = itemSelecionado
    ? errosCampos[`${itemSelecionado.fabrica}:consumidoras`] || ""
    : "";

  const textoPreview = useMemo(() => {
    if (!itemSelecionado || !regraAtual) return null;
    const isParalela = regraAtual.modo_programacao === "paralela";
    const cons = regraAtual.fabricas_consumidoras_paralelo || [];
    const escopoTexto = !isParalela
      ? "Modo Sequencial: desconta integralmente o lead time próprio em relação à OP consumidora."
      : usandoConsumidorasEspecificas
      ? cons.length > 0
        ? `Modo Paralela (seletiva): alinha a abertura em paralelo apenas quando consumida por ${cons.join(", ")}; para demais fábricas, segue sequencial.`
        : "Modo Paralela (seletiva): aguardando seleção de ao menos uma fábrica consumidora."
      : "Modo Paralela (global): alinha a abertura em paralelo para qualquer fábrica consumidora acima na cadeia.";

    const regra2030Texto =
      regraAtual.comportamento_2030 === "adotar_abertura_pai"
        ? "OPs em 2030: quando o item final da cadeia estiver dentro do prazo, adota a data de abertura teórica do pai sem propagar urgência 2030."
        : "OPs em 2030: mantém Prioridade Urgente padrão (puxa a necessidade da cadeia para a data de referência).";

    const offNum = Number(String(regraAtual.offset_dias_uteis).trim());
    let offsetTexto = "Margem adicional: 0 d.u. (sem deslocamento extra).";
    if (!validarOffset(regraAtual.offset_dias_uteis)) {
      if (offNum > 0) {
        offsetTexto = `Margem adicional: +${offNum} d.u. (antecipa a data sugerida em ${offNum} dia(s) útil(eis)).`;
      } else if (offNum < 0) {
        offsetTexto = `Margem adicional: ${offNum} d.u. (posterga a data sugerida em ${Math.abs(offNum)} dia(s) útil(eis)).`;
      }
    }

    return { escopoTexto, regra2030Texto, offsetTexto };
  }, [itemSelecionado, regraAtual, usandoConsumidorasEspecificas]);

  return (
    <div className="flex-1 flex flex-col min-w-0 min-h-0 lg:h-screen lg:overflow-hidden bg-[#F8F8F8]">
      <Topbar
        titulo="Configuração de Comportamento das Fábricas"
        subtitulo="Regras de programação sequencial/paralela, tratamento de OPs 2030 e margem em dias úteis por fábrica"
        badgeStatus={
          atualizadoEm ? (
            <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-xs bg-[#F8F8F8] border border-[#E0E0E0] text-[11px] font-mono text-[#424242]">
              <Icon name="schedule" className="w-3.5 h-3.5 text-[#8B5A2B]" />
              Salvo em {formatarDataHora(atualizadoEm)}
            </span>
          ) : null
        }
        acoesDireita={
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={handleVoltarClick}
              className="touch-target h-8 px-2.5 bg-white border border-[#E0E0E0] hover:border-[#1A1A1A] text-[#1A1A1A] rounded-xs text-[11px] font-medium flex items-center gap-1.5 transition-colors cursor-pointer"
            >
              <Icon name="arrow_back" className="w-4 h-4 text-[#555]" />
              <span>Voltar para Manutenção</span>
            </button>

            <button
              type="button"
              onClick={() => setDialogRestaurarAberto(true)}
              disabled={carregando || salvando || restaurando}
              className="touch-target h-8 px-2.5 bg-white border border-[#E0E0E0] hover:border-[#8B5A2B] hover:text-[#8B5A2B] text-[#1A1A1A] rounded-xs text-[11px] font-medium flex items-center gap-1.5 transition-colors cursor-pointer disabled:opacity-50"
            >
              <Icon name="restart_alt" className="w-4 h-4 text-[#8B5A2B]" />
              <span>Restaurar Padrão</span>
            </button>

            <button
              type="submit"
              form={formId}
              disabled={salvando || restaurando || carregando}
              className="touch-target h-8 px-3 bg-[#1A1A1A] hover:bg-black text-white rounded-xs text-[11px] font-medium flex items-center gap-1.5 transition-colors cursor-pointer disabled:opacity-50"
            >
              <Icon
                name={salvando ? "progress_activity" : "save"}
                className={`w-3.5 h-3.5 ${salvando ? "animate-spin" : ""}`}
              />
              <span>{salvando ? "Salvando e Recalculando..." : "Salvar e Recalcular"}</span>
            </button>
          </div>
        }
      />

      {/* Região viva acessível para anúncios de salvamento/restauração */}
      <div role="status" aria-live="polite" className="sr-only">
        {statusLive}
      </div>

      <main
        id="conteudo-principal"
        tabIndex={-1}
        className="flex-1 flex flex-col px-4 lg:px-6 py-4 w-full max-w-full min-w-0 min-h-0 lg:overflow-hidden space-y-3 focus:outline-none"
      >
        {/* 1. 4 CARDS KPI RESUMO */}
        <section
          aria-label="Indicadores de configuração das fábricas"
          className="shrink-0 grid grid-cols-2 lg:grid-cols-4 gap-3"
        >
          <button
            type="button"
            onClick={() => setChipFiltro("todos")}
            aria-pressed={chipFiltro === "todos"}
            className={`text-left bg-white p-3.5 rounded-sm border shadow-[0_2px_12px_rgba(0,0,0,0.02)] flex flex-col justify-between transition-all cursor-pointer min-w-0 ${
              chipFiltro === "todos"
                ? "border-[#1A1A1A]"
                : "border-[#EAEAEA] hover:border-[#D5D5D5]"
            }`}
          >
            <div className="flex items-center justify-between gap-2 w-full">
              <span className="text-[11px] uppercase tracking-widest text-[#757575] font-medium">
                Total de Fábricas
              </span>
              <Icon name="factory" className="w-[18px] h-[18px] text-[#757575] shrink-0" />
            </div>
            <div className="mt-2">
              <span className="text-2xl font-medium text-[#1A1A1A] tracking-tight tabular-nums">
                {resumoKpis.total_fabricas}
              </span>
              <p className="text-[11px] text-[#757575] mt-0.5">locais mapeados no motor</p>
            </div>
          </button>

          <button
            type="button"
            onClick={() => setChipFiltro((prev) => (prev === "paralela" ? "todos" : "paralela"))}
            aria-pressed={chipFiltro === "paralela"}
            className={`text-left bg-white p-3.5 rounded-sm border shadow-[0_2px_12px_rgba(0,0,0,0.02)] flex flex-col justify-between transition-all cursor-pointer min-w-0 ${
              chipFiltro === "paralela"
                ? "border-[#8B5A2B] ring-1 ring-[#8B5A2B]/30 bg-[#FBF7F4]"
                : "border-[#EAEAEA] hover:border-[#8B5A2B]/50"
            }`}
          >
            <div className="flex items-center justify-between gap-2 w-full">
              <span className="text-[11px] uppercase tracking-widest text-[#8B5A2B] font-medium">
                Programação Paralela
              </span>
              <Icon name="layers" className="w-[18px] h-[18px] text-[#8B5A2B] shrink-0" />
            </div>
            <div className="mt-2">
              <span className="text-2xl font-medium text-[#1A1A1A] tracking-tight tabular-nums">
                {resumoKpis.total_paralelas}
              </span>
              <p className="text-[11px] text-[#757575] mt-0.5">alinham abertura com o pai</p>
            </div>
          </button>

          <button
            type="button"
            onClick={() =>
              setChipFiltro((prev) => (prev === "adotar_2030" ? "todos" : "adotar_2030"))
            }
            aria-pressed={chipFiltro === "adotar_2030"}
            className={`text-left bg-white p-3.5 rounded-sm border shadow-[0_2px_12px_rgba(0,0,0,0.02)] flex flex-col justify-between transition-all cursor-pointer min-w-0 ${
              chipFiltro === "adotar_2030"
                ? "border-[#3B6E4C] ring-1 ring-[#3B6E4C]/30 bg-[#F9FCF9]"
                : "border-[#EAEAEA] hover:border-[#3B6E4C]/50"
            }`}
          >
            <div className="flex items-center justify-between gap-2 w-full">
              <span className="text-[11px] uppercase tracking-widest text-[#3B6E4C] font-medium">
                2030 Adota Abertura do Pai
              </span>
              <Icon name="linear_scale" className="w-[18px] h-[18px] text-[#3B6E4C] shrink-0" />
            </div>
            <div className="mt-2">
              <span className="text-2xl font-medium text-[#1A1A1A] tracking-tight tabular-nums">
                {resumoKpis.total_adotar_2030}
              </span>
              <p className="text-[11px] text-[#757575] mt-0.5">evitam urgência se pai no prazo</p>
            </div>
          </button>

          <button
            type="button"
            onClick={() =>
              setChipFiltro((prev) => (prev === "customizadas" ? "todos" : "customizadas"))
            }
            aria-pressed={chipFiltro === "customizadas"}
            className={`text-left bg-white p-3.5 rounded-sm border shadow-[0_2px_12px_rgba(0,0,0,0.02)] flex flex-col justify-between transition-all cursor-pointer min-w-0 ${
              chipFiltro === "customizadas"
                ? "border-[#1A1A1A] ring-1 ring-[#1A1A1A]/20 bg-[#FAFAFA]"
                : "border-[#EAEAEA] hover:border-[#1A1A1A]/50"
            }`}
          >
            <div className="flex items-center justify-between gap-2 w-full">
              <span className="text-[11px] uppercase tracking-widest text-[#424242] font-medium">
                Regras Personalizadas
              </span>
              <Icon name="settings" className="w-[18px] h-[18px] text-[#424242] shrink-0" />
            </div>
            <div className="mt-2">
              <span className="text-2xl font-medium text-[#1A1A1A] tracking-tight tabular-nums">
                {resumoKpis.total_customizadas}
              </span>
              <p className="text-[11px] text-[#757575] mt-0.5">diferem do sequencial padrão</p>
            </div>
          </button>
        </section>

        {/* 2. EXEMPLO ILUSTRADO DOBRÁVEL */}
        <details className="shrink-0 bg-white border border-[#EAEAEA] rounded-sm text-xs">
          <summary className="px-3.5 py-2 cursor-pointer font-medium text-[#1A1A1A] flex items-center justify-between gap-2 select-none hover:bg-[#FAFAFA]">
            <span className="flex items-center gap-2">
              <Icon name="info" className="w-4 h-4 text-[#8B5A2B] shrink-0" />
              <span>
                Como funciona na cadeia:{" "}
                <strong className="font-mono text-[#1A1A1A]">
                  PEZINHO (Sequencial) → PES ACABA (Paralela + 2030 adota abertura do pai) → LE FABRI02 (Item Final)
                </strong>
              </span>
            </span>
            <span className="text-[11px] text-[#8B5A2B] font-semibold shrink-0">Ver fluxo</span>
          </summary>
          <div className="px-4 pb-3.5 pt-2 border-t border-[#EEEEEE] grid grid-cols-1 md:grid-cols-3 gap-3 bg-[#FCFAF7]">
            <div className="p-2.5 bg-white border border-[#EAEAEA] rounded-xs space-y-1">
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono font-bold text-[#1A1A1A]">1. PEZINHO</span>
                <span className="px-1.5 py-0.2 rounded-xs bg-[#F5F5F5] border border-[#D4D4D4] text-[10px] font-semibold text-[#424242]">
                  Sequencial
                </span>
              </div>
              <p className="text-[11px] text-[#555555] leading-relaxed">
                Fornece componente bruto para <code>PES ACABA</code>. Mantém o encadeamento tradicional, descontando seu lead time a partir da necessidade da consumidora.
              </p>
            </div>

            <div className="p-2.5 bg-white border border-[#8B5A2B]/40 rounded-xs space-y-1">
              <div className="flex flex-wrap items-center justify-between gap-1">
                <span className="font-mono font-bold text-[#8B5A2B]">2. PES ACABA</span>
                <div className="flex items-center gap-1">
                  <span className="px-1.5 py-0.2 rounded-xs bg-[#FBF7F4] border border-[#8B5A2B]/40 text-[10px] font-semibold text-[#8B5A2B]">
                    Paralela
                  </span>
                  <span className="px-1.5 py-0.2 rounded-xs bg-[#EBF4EC] border border-[#3B6E4C]/30 text-[10px] font-semibold text-[#245D31]">
                    2030 → Pai
                  </span>
                </div>
              </div>
              <p className="text-[11px] text-[#555555] leading-relaxed">
                Acabamento em paralelo com <code>LE FABRI02</code>: alinha a abertura sugerida sem empilhar o LT completo, e se houver OP em 2030 adota a abertura teórica do item final quando ele estiver no prazo.
              </p>
            </div>

            <div className="p-2.5 bg-white border border-[#EAEAEA] rounded-xs space-y-1">
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono font-bold text-[#1A1A1A]">3. LE FABRI02</span>
                <span className="px-1.5 py-0.2 rounded-xs bg-[#1A1A1A] text-white text-[10px] font-semibold">
                  Item Final
                </span>
              </div>
              <p className="text-[11px] text-[#555555] leading-relaxed">
                OP raiz ancorada na entrega do pedido comercial ou lote. Define a data de abertura teórica usada como referência para <code>PES ACABA</code>.
              </p>
            </div>
          </div>
        </details>

        {/* 3. BARRA DE BUSCA E FILTROS EM <search> */}
        <search
          aria-label="Filtros da lista de fábricas"
          className="shrink-0 bg-white border border-[#EAEAEA] rounded-sm p-3 flex flex-wrap items-end justify-between gap-3 shadow-[0_2px_12px_rgba(0,0,0,0.02)]"
        >
          <div className="flex flex-wrap items-end gap-2.5 flex-1 min-w-0">
            <div className="flex flex-col flex-1 min-w-[200px] max-w-xs">
              <label
                htmlFor={buscaId}
                className="text-[10px] uppercase tracking-wider text-[#757575] font-medium mb-0.5 leading-none"
              >
                Buscar Fábrica / Grupo / Observação
              </label>
              <div className="relative flex items-center">
                <span className="absolute left-2 text-[#757575] pointer-events-none">
                  <Icon name="search" className="w-4 h-4" />
                </span>
                <input
                  id={buscaId}
                  name="busca_fabrica"
                  type="text"
                  value={busca}
                  onChange={(e) => setBusca(e.target.value)}
                  placeholder="Ex.: PES ACABA, Estofados..."
                  className="touch-target h-8 w-full pl-7 pr-7 text-[11px] bg-white border border-[#E0E0E0] rounded-sm focus:outline-none focus:border-[#8B5A2B]"
                />
                {busca && (
                  <button
                    type="button"
                    onClick={() => setBusca("")}
                    aria-label="Limpar busca de fábricas"
                    className="absolute right-2 text-[#757575] hover:text-[#1A1A1A] cursor-pointer"
                  >
                    <Icon name="close" className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
            </div>

            <div className="flex flex-col min-w-[180px]">
              <label
                htmlFor={grupoSelectId}
                className="text-[10px] uppercase tracking-wider text-[#757575] font-medium mb-0.5 leading-none"
              >
                Grupo de Fábrica
              </label>
              <div className="relative flex items-center">
                <select
                  id={grupoSelectId}
                  name="grupo_fabrica"
                  value={grupoFiltro}
                  onChange={(e) => setGrupoFiltro(e.target.value)}
                  className="select-custom touch-target h-8 w-full rounded-sm border border-[#E0E0E0] bg-white pl-2.5 pr-7 text-[11px] cursor-pointer focus:outline-none focus:border-[#8B5A2B]"
                >
                  <option value="todos">Todos os grupos</option>
                  {gruposOrdenados.map((g) => (
                    <option key={g.codigo} value={g.codigo}>
                      {g.nome}
                    </option>
                  ))}
                </select>
                <Icon
                  name="expand_more"
                  className="pointer-events-none absolute right-1.5 w-4 h-4 text-[#757575]"
                />
              </div>
            </div>
          </div>

          <div role="group" aria-label="Filtro rápido de regras" className="flex flex-wrap items-center gap-1.5">
            {[
              { id: "todos", label: "Todas" },
              { id: "customizadas", label: "Personalizadas" },
              { id: "paralela", label: "Paralela" },
              { id: "adotar_2030", label: "2030 Adota Pai" },
            ].map((chip) => {
              const ativo = chipFiltro === chip.id;
              return (
                <button
                  key={chip.id}
                  type="button"
                  aria-pressed={ativo}
                  onClick={() => setChipFiltro(chip.id)}
                  className={`touch-target px-2.5 py-1 rounded-xs border text-[11px] font-medium transition-colors cursor-pointer ${
                    ativo
                      ? "bg-[#1A1A1A] text-white border-[#1A1A1A]"
                      : "bg-white text-[#424242] border-[#E0E0E0] hover:border-[#8B5A2B]"
                  }`}
                >
                  {chip.label}
                </button>
              );
            })}
          </div>
        </search>

        {erroCarga && (
          <div className="shrink-0 p-3 bg-[#FFEBEE] border border-[#B84A39]/30 rounded-sm text-xs text-[#B84A39] flex items-center justify-between gap-2">
            <span className="flex items-center gap-2">
              <Icon name="error" className="w-4 h-4 shrink-0" />
              {erroCarga}
            </span>
            <button
              type="button"
              onClick={carregarConfiguracao}
              className="underline font-semibold cursor-pointer"
            >
              Tentar novamente
            </button>
          </div>
        )}

        {/* 4. LAYOUT MASTER-DETAIL DENTRO DE <form> */}
        <form
          id={formId}
          onSubmit={handleSubmit}
          aria-labelledby={formTitleId}
          noValidate
          className="config-fabricas-form flex-1 min-h-0 flex flex-col gap-3 overflow-hidden"
        >
          <h2 id={formTitleId} className="sr-only">
            Formulário de configuração de comportamento das fábricas
          </h2>

          {resumoErroSubmit && (
            <div
              ref={errorSummaryRef}
              tabIndex={-1}
              role="alert"
              className="shrink-0 p-3 bg-[#FFEBEE] border border-[#B84A39]/40 rounded-sm text-xs text-[#B84A39] flex items-center gap-2 focus:outline-none focus:ring-2 focus:ring-[#B84A39]"
            >
              <Icon name="error" className="w-4 h-4 shrink-0" />
              <span>{resumoErroSubmit}</span>
            </div>
          )}

          {carregando && itensOriginais.length === 0 ? (
            <div className="flex-1 bg-white border border-[#EAEAEA] rounded-sm flex flex-col items-center justify-center gap-2.5 text-xs text-[#757575] py-16">
              <Icon name="progress_activity" className="w-6 h-6 animate-spin text-[#8B5A2B]" />
              <span>Carregando regras das fábricas...</span>
            </div>
          ) : (
            <div className="flex-1 min-h-0 grid grid-cols-1 lg:grid-cols-12 gap-3.5 overflow-hidden">
              {/* PAINEL ESQUERDO: LISTA DE FÁBRICAS */}
              <section className="lg:col-span-6 xl:col-span-7 bg-white border border-[#EAEAEA] rounded-sm shadow-[0_2px_12px_rgba(0,0,0,0.02)] flex flex-col min-h-[280px] lg:min-h-0 overflow-hidden">
                <div className="px-4 py-2.5 border-b border-[#EAEAEA] bg-[#FAFAFA] flex items-center justify-between gap-2 shrink-0">
                  <h3 id={tabelaCaptionId} className="text-xs font-semibold uppercase tracking-wider text-[#1A1A1A]">
                    Fábricas Configuráveis ({itensFiltrados.length})
                  </h3>
                  <span className="text-[11px] text-[#757575]">
                    Selecione uma linha para editar
                  </span>
                </div>

                <div
                  tabIndex={0}
                  role="region"
                  aria-labelledby={tabelaCaptionId}
                  className="responsive-table flex-1 min-h-0 focus:outline-none focus-visible:ring-2 focus-visible:ring-[#8B5A2B]"
                >
                  <table className="w-full text-left text-xs">
                    <thead className="bg-[#FAFAFA] text-[10px] uppercase tracking-wider text-[#555555]">
                      <tr>
                        <th scope="col" className="px-3 py-2.5 border-b border-[#EAEAEA]">
                          Fábrica / Grupo
                        </th>
                        <th scope="col" className="px-3 py-2.5 border-b border-[#EAEAEA] text-right whitespace-nowrap">
                          LT Nominal
                        </th>
                        <th scope="col" className="px-3 py-2.5 border-b border-[#EAEAEA] whitespace-nowrap">
                          Programação
                        </th>
                        <th scope="col" className="px-3 py-2.5 border-b border-[#EAEAEA] whitespace-nowrap">
                          Regra 2030
                        </th>
                        <th scope="col" className="px-3 py-2.5 border-b border-[#EAEAEA] text-right whitespace-nowrap">
                          Offset
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#EEEEEE]">
                      {itensFiltrados.length === 0 ? (
                        <tr>
                          <td colSpan={5} className="px-4 py-12 text-center text-[#757575]">
                            Nenhuma fábrica encontrada para os filtros aplicados.
                          </td>
                        </tr>
                      ) : (
                        itensFiltrados.map((it) => {
                          const selecionada = it.fabrica === fabricaSelecionada;
                          const temErroLinha = Boolean(
                            errosCampos[`${it.fabrica}:offset`] ||
                              errosCampos[`${it.fabrica}:consumidoras`]
                          );
                          const offInt = it.offsetNum;
                          const bgSticky = selecionada ? "bg-[#FBF7F4]" : "bg-white group-hover:bg-[#FAFAFA]";

                          return (
                            <tr
                              key={it.fabrica}
                              onClick={() => setFabricaSelecionada(it.fabrica)}
                              className={`group cursor-pointer transition-colors ${
                                selecionada ? "bg-[#FBF7F4]" : "hover:bg-[#FAFAFA]"
                              }`}
                            >
                              <th
                                scope="row"
                                className={`px-3 py-2.5 font-normal text-left border-b border-[#EEEEEE]/70 ${bgSticky}`}
                              >
                                <button
                                  type="button"
                                  onClick={(ev) => {
                                    ev.stopPropagation();
                                    setFabricaSelecionada(it.fabrica);
                                  }}
                                  aria-current={selecionada ? "true" : undefined}
                                  className="text-left w-full focus:outline-none focus-visible:underline cursor-pointer"
                                >
                                  <div className="flex items-center gap-1.5 flex-wrap">
                                    <span
                                      className={`font-mono font-semibold ${
                                        selecionada ? "text-[#8B5A2B]" : "text-[#1A1A1A]"
                                      }`}
                                    >
                                      {it.fabrica}
                                    </span>
                                    {it.alterada && (
                                      <span
                                        className="px-1.5 py-0.2 rounded-xs bg-[#8B5A2B] text-white text-[9px] font-bold uppercase"
                                        title="Alteração pendente não salva"
                                      >
                                        Alterado
                                      </span>
                                    )}
                                    {temErroLinha && (
                                      <span
                                        className="px-1.5 py-0.2 rounded-xs bg-[#B84A39] text-white text-[9px] font-bold uppercase"
                                        title="Há erro de validação nesta fábrica"
                                      >
                                        Erro
                                      </span>
                                    )}
                                  </div>
                                  <div className="text-[10px] text-[#757575] mt-0.5">
                                    {it.grupo_nome || it.fabrica_grupo || "—"}
                                  </div>
                                </button>
                              </th>

                              <td
                                data-label="LT Nominal"
                                className="px-3 py-2.5 text-right font-mono tabular-nums whitespace-nowrap text-[#424242] border-b border-[#EEEEEE]/70"
                              >
                                {it.prazo_padrao_du !== null && it.prazo_padrao_du !== undefined
                                  ? `${it.prazo_padrao_du} d.u.`
                                  : "—"}
                              </td>

                              <td
                                data-label="Programação"
                                className="px-3 py-2.5 whitespace-nowrap border-b border-[#EEEEEE]/70"
                              >
                                {it.modo_programacao === "paralela" ? (
                                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-xs bg-[#FBF7F4] border border-[#8B5A2B]/40 text-[#8B5A2B] text-[10px] font-semibold">
                                    <Icon name="layers" className="w-3 h-3" />
                                    Paralela
                                    {escopoEspecificoLocal[it.fabrica] &&
                                      it.fabricas_consumidoras_paralelo?.length > 0 && (
                                        <span className="font-mono">
                                          ({it.fabricas_consumidoras_paralelo.length})
                                        </span>
                                      )}
                                  </span>
                                ) : (
                                  <span className="inline-flex items-center px-2 py-0.5 rounded-xs bg-[#F5F5F5] border border-[#E0E0E0] text-[#555555] text-[10px] font-medium">
                                    Sequencial
                                  </span>
                                )}
                              </td>

                              <td
                                data-label="Regra 2030"
                                className="px-3 py-2.5 whitespace-nowrap border-b border-[#EEEEEE]/70"
                              >
                                {it.comportamento_2030 === "adotar_abertura_pai" ? (
                                  <span className="inline-flex items-center px-2 py-0.5 rounded-xs bg-[#EBF4EC] border border-[#3B6E4C]/30 text-[#245D31] text-[10px] font-semibold">
                                    Adota Pai
                                  </span>
                                ) : (
                                  <span className="inline-flex items-center px-2 py-0.5 rounded-xs bg-[#FAFAFA] border border-[#E0E0E0] text-[#555555] text-[10px] font-medium">
                                    Urgente
                                  </span>
                                )}
                              </td>

                              <td
                                data-label="Offset"
                                className="px-3 py-2.5 text-right font-mono tabular-nums whitespace-nowrap border-b border-[#EEEEEE]/70"
                              >
                                <span
                                  className={
                                    offInt > 0
                                      ? "text-[#245D31] font-semibold"
                                      : offInt < 0
                                      ? "text-[#B84A39] font-semibold"
                                      : "text-[#757575]"
                                  }
                                >
                                  {offInt > 0 ? `+${offInt}` : offInt} d.u.
                                </span>
                              </td>
                            </tr>
                          );
                        })
                      )}
                    </tbody>
                  </table>
                </div>
              </section>

              {/* PAINEL DIREITO: EDITOR DA FÁBRICA SELECIONADA */}
              <section
                aria-label="Editor de regras da fábrica selecionada"
                className="lg:col-span-6 xl:col-span-5 bg-white border border-[#EAEAEA] rounded-sm shadow-[0_2px_12px_rgba(0,0,0,0.02)] flex flex-col min-h-0 overflow-hidden"
              >
                {!itemSelecionado || !regraAtual ? (
                  <div className="flex-1 flex flex-col items-center justify-center p-8 text-center text-xs text-[#757575]">
                    <Icon name="factory" className="w-8 h-8 text-[#D4D4D4] mb-2" />
                    <p>Selecione uma fábrica na tabela ao lado para editar suas regras.</p>
                  </div>
                ) : (
                  <div className="flex-1 min-h-0 overflow-y-auto p-4 space-y-4">
                    {/* Cabeçalho da Fábrica */}
                    <div className="pb-3 border-b border-[#EAEAEA] flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <div className="flex items-center gap-2">
                          <h3 className="text-base font-semibold font-mono text-[#1A1A1A]">
                            {itemSelecionado.fabrica}
                          </h3>
                          {itemSelecionado.alterada && (
                            <span className="px-1.5 py-0.2 rounded-xs bg-[#8B5A2B] text-white text-[10px] font-bold">
                              Não salvo
                            </span>
                          )}
                        </div>
                        <p className="text-[11px] text-[#555555] mt-0.5">
                          Grupo: <strong>{itemSelecionado.grupo_nome || itemSelecionado.fabrica_grupo || "—"}</strong>{" "}
                          • LT nominal:{" "}
                          <span className="font-mono font-semibold">
                            {itemSelecionado.prazo_padrao_du !== null &&
                            itemSelecionado.prazo_padrao_du !== undefined
                              ? `${itemSelecionado.prazo_padrao_du} d.u.`
                              : "—"}
                          </span>
                        </p>
                      </div>

                      <button
                        type="button"
                        onClick={() => handleRedefinirFabrica(itemSelecionado.fabrica)}
                        className="touch-target h-7 px-2.5 rounded-xs border border-[#E0E0E0] bg-white hover:border-[#8B5A2B] hover:text-[#8B5A2B] text-[11px] font-medium text-[#424242] transition-colors cursor-pointer"
                      >
                        Redefinir esta fábrica
                      </button>
                    </div>

                    {/* 1. Modo de Programação */}
                    <fieldset className="lider-fieldset space-y-2.5">
                      <legend className="lider-legend">Modo de Programação</legend>

                      <div className="flex items-start gap-2.5">
                        <input
                          type="radio"
                          id={`${baseId}-modo-seq`}
                          name={`modo_programacao_${itemSelecionado.fabrica}`}
                          value="sequencial"
                          checked={regraAtual.modo_programacao === "sequencial"}
                          onChange={() => handleAlterarModo(itemSelecionado.fabrica, "sequencial")}
                          className="config-check-input mt-0.5 shrink-0 cursor-pointer"
                        />
                        <label
                          htmlFor={`${baseId}-modo-seq`}
                          className="config-check-label text-xs cursor-pointer flex-1"
                        >
                          <span className="config-check-text block">
                            <span className="font-semibold text-[#1A1A1A] block">Sequencial</span>
                            <span className="text-[11px] text-[#555555] block mt-0.5">
                              Encadeamento tradicional: desconta o lead time completo da fábrica antes da necessidade da consumidora.
                            </span>
                          </span>
                        </label>
                      </div>

                      <div className="flex items-start gap-2.5">
                        <input
                          type="radio"
                          id={`${baseId}-modo-par`}
                          name={`modo_programacao_${itemSelecionado.fabrica}`}
                          value="paralela"
                          checked={regraAtual.modo_programacao === "paralela"}
                          onChange={() => handleAlterarModo(itemSelecionado.fabrica, "paralela")}
                          className="config-check-input mt-0.5 shrink-0 cursor-pointer"
                        />
                        <label
                          htmlFor={`${baseId}-modo-par`}
                          className="config-check-label text-xs cursor-pointer flex-1"
                        >
                          <span className="config-check-text block">
                            <span className="font-semibold text-[#8B5A2B] block">Paralela</span>
                            <span className="text-[11px] text-[#555555] block mt-0.5">
                              Execução em paralelo com a consumidora: alinha a abertura sugerida sem empilhar todo o lead time entre etapas.
                            </span>
                          </span>
                        </label>
                      </div>
                    </fieldset>

                    {/* 2. Fábricas Consumidoras em Paralelo (quando modo = paralela) */}
                    {regraAtual.modo_programacao === "paralela" && (
                      <fieldset
                        ref={consumidoresGroupRef}
                        tabIndex={-1}
                        className="lider-fieldset space-y-3 focus:outline-none"
                      >
                        <legend className="lider-legend">Fábricas Consumidoras em Paralelo</legend>

                        <div className="flex items-start gap-2.5">
                          <input
                            type="radio"
                            id={`${baseId}-cons-todas`}
                            name={`escopo_paralelo_${itemSelecionado.fabrica}`}
                            value="todas"
                            checked={!usandoConsumidorasEspecificas}
                            onChange={() =>
                              handleAlterarEscopoConsumidoras(itemSelecionado.fabrica, false)
                            }
                            className="config-check-input mt-0.5 shrink-0 cursor-pointer"
                          />
                          <label
                            htmlFor={`${baseId}-cons-todas`}
                            className="config-check-label text-xs cursor-pointer flex-1"
                          >
                            <span className="config-check-text font-medium text-[#1A1A1A]">
                              Todas as fábricas consumidoras
                            </span>
                          </label>
                        </div>

                        <div className="flex items-start gap-2.5">
                          <input
                            type="radio"
                            id={`${baseId}-cons-especificas`}
                            name={`escopo_paralelo_${itemSelecionado.fabrica}`}
                            value="especificas"
                            checked={usandoConsumidorasEspecificas}
                            onChange={() =>
                              handleAlterarEscopoConsumidoras(itemSelecionado.fabrica, true)
                            }
                            className="config-check-input mt-0.5 shrink-0 cursor-pointer"
                          />
                          <label
                            htmlFor={`${baseId}-cons-especificas`}
                            className="config-check-label text-xs cursor-pointer flex-1"
                          >
                            <span className="config-check-text font-medium text-[#1A1A1A]">
                              Apenas fábricas selecionadas (
                              {(regraAtual.fabricas_consumidoras_paralelo || []).length})
                            </span>
                          </label>
                        </div>

                        {erroConsumidorasAtual && (
                          <p role="alert" className="text-[11px] text-[#B84A39] font-medium">
                            {erroConsumidorasAtual}
                          </p>
                        )}

                        {usandoConsumidorasEspecificas && (
                          <div className="space-y-2 pt-1 border-t border-[#EEEEEE]">
                            <div className="flex flex-col">
                              <label
                                htmlFor={buscaConsId}
                                className="text-[10px] uppercase tracking-wider text-[#757575] font-medium mb-1"
                              >
                                Filtrar fábricas consumidoras
                              </label>
                              <input
                                id={buscaConsId}
                                name="busca_consumidora"
                                type="text"
                                value={buscaConsumidora}
                                onChange={(e) => setBuscaConsumidora(e.target.value)}
                                placeholder="Filtrar fábrica..."
                                className="h-7 px-2 text-[11px] bg-white border border-[#E0E0E0] rounded-xs focus:outline-none focus:border-[#8B5A2B]"
                              />
                            </div>

                            <div className="max-h-40 overflow-y-auto border border-[#EAEAEA] rounded-xs p-2 grid grid-cols-1 sm:grid-cols-2 gap-1.5 bg-[#FAFAFA]">
                              {consumidorasCandidatas.length === 0 ? (
                                <span className="text-[11px] text-[#757575] col-span-2 py-2 text-center">
                                  Nenhuma fábrica correspondente.
                                </span>
                              ) : (
                                consumidorasCandidatas.map((fabCons) => {
                                  const checked = (
                                    regraAtual.fabricas_consumidoras_paralelo || []
                                  ).includes(fabCons);
                                  const chkId = `${baseId}-chk-${fabCons.replace(/\W+/g, "_")}`;
                                  return (
                                    <div key={fabCons} className="flex items-center gap-2 py-0.5">
                                      <input
                                        type="checkbox"
                                        id={chkId}
                                        name={`cons_${itemSelecionado.fabrica}_${fabCons}`}
                                        value={fabCons}
                                        checked={checked}
                                        onChange={() =>
                                          handleToggleConsumidora(itemSelecionado.fabrica, fabCons)
                                        }
                                        className="config-check-input shrink-0 cursor-pointer"
                                      />
                                      <label
                                        htmlFor={chkId}
                                        className="config-check-label text-[11px] font-mono text-[#1A1A1A] cursor-pointer truncate"
                                      >
                                        <span className="config-check-text">{fabCons}</span>
                                      </label>
                                    </div>
                                  );
                                })
                              )}
                            </div>
                          </div>
                        )}
                      </fieldset>
                    )}

                    {/* 3. Comportamento para OPs em 2030 */}
                    <fieldset className="lider-fieldset space-y-2.5">
                      <legend className="lider-legend">Comportamento para OPs em 2030</legend>

                      <div className="flex items-start gap-2.5">
                        <input
                          type="radio"
                          id={`${baseId}-2030-urg`}
                          name={`comportamento_2030_${itemSelecionado.fabrica}`}
                          value="prioridade_urgente"
                          checked={regraAtual.comportamento_2030 === "prioridade_urgente"}
                          onChange={() =>
                            atualizarRegraLocal(itemSelecionado.fabrica, {
                              comportamento_2030: "prioridade_urgente",
                            })
                          }
                          className="config-check-input mt-0.5 shrink-0 cursor-pointer"
                        />
                        <label
                          htmlFor={`${baseId}-2030-urg`}
                          className="config-check-label text-xs cursor-pointer flex-1"
                        >
                          <span className="config-check-text block">
                            <span className="font-semibold text-[#1A1A1A] block">
                              Prioridade Urgente
                            </span>
                            <span className="text-[11px] text-[#555555] block mt-0.5">
                              Padrão ERP: OPs 2030 assumem urgência máxima e puxam a necessidade para a data de referência.
                            </span>
                          </span>
                        </label>
                      </div>

                      <div className="flex items-start gap-2.5">
                        <input
                          type="radio"
                          id={`${baseId}-2030-pai`}
                          name={`comportamento_2030_${itemSelecionado.fabrica}`}
                          value="adotar_abertura_pai"
                          checked={regraAtual.comportamento_2030 === "adotar_abertura_pai"}
                          onChange={() =>
                            atualizarRegraLocal(itemSelecionado.fabrica, {
                              comportamento_2030: "adotar_abertura_pai",
                            })
                          }
                          className="config-check-input mt-0.5 shrink-0 cursor-pointer"
                        />
                        <label
                          htmlFor={`${baseId}-2030-pai`}
                          className="config-check-label text-xs cursor-pointer flex-1"
                        >
                          <span className="config-check-text block">
                            <span className="font-semibold text-[#245D31] block">
                              Adotar Abertura do Pai (se item final no prazo)
                            </span>
                            <span className="text-[11px] text-[#555555] block mt-0.5">
                              Quando o item final da cadeia estiver dentro do prazo, adota a abertura teórica do pai sem propagar urgência 2030.
                            </span>
                          </span>
                        </label>
                      </div>
                    </fieldset>

                    {/* 4. Ajuste de Margem e Observações */}
                    <fieldset className="lider-fieldset space-y-3">
                      <legend className="lider-legend">Ajuste de Margem e Observações</legend>

                      <div className="flex flex-col gap-1">
                        <label
                          htmlFor={offsetId}
                          className="text-xs font-semibold text-[#1A1A1A]"
                        >
                          Offset em dias úteis (-30 a +30)
                        </label>
                        <input
                          ref={offsetInputRef}
                          id={offsetId}
                          name={`offset_${itemSelecionado.fabrica}`}
                          type="number"
                          min={-30}
                          max={30}
                          step={1}
                          inputMode="numeric"
                          value={regraAtual.offset_dias_uteis}
                          onChange={(e) =>
                            handleOffsetChange(itemSelecionado.fabrica, e.target.value)
                          }
                          onBlur={(e) => handleOffsetBlur(itemSelecionado.fabrica, e.target.value)}
                          aria-describedby={
                            erroOffsetAtual ? `${offsetHelpId} ${offsetErrId}` : offsetHelpId
                          }
                          aria-invalid={erroOffsetAtual ? "true" : undefined}
                          className={`h-8 w-36 px-2.5 text-xs font-mono bg-white border rounded-xs focus:outline-none ${
                            erroOffsetAtual
                              ? "border-[#B84A39] focus:border-[#B84A39]"
                              : "border-[#E0E0E0] focus:border-[#8B5A2B]"
                          }`}
                        />
                        <p id={offsetHelpId} className="text-[11px] text-[#555555]">
                          Valor positivo (+) antecipa a data sugerida; valor negativo (-) posterga. Faixa permitida: -30 a +30 d.u.
                        </p>
                        {erroOffsetAtual && (
                          <p
                            id={offsetErrId}
                            role="alert"
                            className="text-[11px] text-[#B84A39] font-medium"
                          >
                            {erroOffsetAtual}
                          </p>
                        )}
                      </div>

                      <div className="flex flex-col gap-1">
                        <div className="flex items-center justify-between gap-2">
                          <label
                            htmlFor={obsId}
                            className="text-xs font-semibold text-[#1A1A1A]"
                          >
                            Observação operacional
                          </label>
                          <span className="text-[10px] font-mono text-[#757575]">
                            {(regraAtual.observacao || "").length}/300
                          </span>
                        </div>
                        <textarea
                          id={obsId}
                          name={`observacao_${itemSelecionado.fabrica}`}
                          rows={3}
                          maxLength={300}
                          value={regraAtual.observacao}
                          onChange={(e) =>
                            atualizarRegraLocal(itemSelecionado.fabrica, {
                              observacao: e.target.value,
                            })
                          }
                          placeholder="Justificativa técnica ou acordo operacional com o PCP..."
                          className="w-full p-2 text-xs bg-white border border-[#E0E0E0] rounded-xs resize-y focus:outline-none focus:border-[#8B5A2B]"
                        />
                      </div>
                    </fieldset>

                    {/* 5. Card de Pré-visualização Dinâmica */}
                    {textoPreview && (
                      <section
                        aria-label="Pré-visualização do comportamento no motor"
                        className="p-3.5 rounded-sm border border-[#8B5A2B]/35 bg-[#FBF7F4] space-y-1.5 text-[11px] text-[#424242]"
                      >
                        <div className="flex items-center gap-1.5 text-xs font-semibold text-[#8B5A2B]">
                          <Icon name="visibility" className="w-4 h-4 shrink-0" />
                          <span>Efeito na Manutenção de Ordens ({itemSelecionado.fabrica})</span>
                        </div>
                        <p>• {textoPreview.escopoTexto}</p>
                        <p>• {textoPreview.regra2030Texto}</p>
                        <p>• {textoPreview.offsetTexto}</p>
                      </section>
                    )}
                  </div>
                )}
              </section>
            </div>
          )}

          {/* BARRA INFERIOR DE ALTERAÇÕES PENDENTES */}
          {temAlteracoes && (
            <div className="shrink-0 px-4 py-2.5 bg-[#1A1A1A] text-white rounded-sm flex flex-wrap items-center justify-between gap-3 text-xs shadow-lg">
              <div className="flex items-center gap-2">
                <span className="w-2 h-2 rounded-full bg-[#D99B52]" aria-hidden="true" />
                <span>
                  <strong>{fabricasAlteradas.length}</strong>{" "}
                  {fabricasAlteradas.length === 1
                    ? "fábrica com alteração pendente"
                    : "fábricas com alterações pendentes"}{" "}
                  ({fabricasAlteradas.map((f) => f.fabrica).slice(0, 4).join(", ")}
                  {fabricasAlteradas.length > 4 ? ` +${fabricasAlteradas.length - 4}` : ""})
                </span>
              </div>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={handleDescartarAlteracoes}
                  className="touch-target h-7 px-2.5 rounded-xs border border-white/30 hover:border-white text-white text-[11px] font-medium cursor-pointer"
                >
                  Descartar alterações locais
                </button>
                <button
                  type="submit"
                  disabled={salvando || restaurando}
                  className="touch-target h-7 px-3 rounded-xs bg-[#8B5A2B] hover:bg-[#A06A36] text-white text-[11px] font-semibold cursor-pointer disabled:opacity-50"
                >
                  {salvando ? "Salvando..." : "Salvar e Recalcular"}
                </button>
              </div>
            </div>
          )}
        </form>
      </main>

      {/* Dialog: Confirmar descarte ao voltar */}
      <DialogConfirmacao
        aberto={dialogDescartarAberto}
        titulo="Descartar alterações não salvas?"
        descricao={`Você alterou ${fabricasAlteradas.length} fábrica(s) e ainda não salvou. Se voltar agora para a Manutenção de Ordens, as alterações locais serão perdidas.`}
        textoConfirmar="Descartar e Voltar"
        variante="perigo"
        onConfirmar={handleConfirmarDescartarVoltar}
        onFechar={() => setDialogDescartarAberto(false)}
      />

      {/* Dialog: Confirmar restauração do padrão */}
      <DialogConfirmacao
        aberto={dialogRestaurarAberto}
        titulo="Restaurar configuração padrão?"
        descricao="Todas as regras personalizadas das fábricas serão substituídas pela configuração padrão do sistema (com PES ACABA pré-configurada em modo paralelo e 2030 adotando abertura do pai) e a cadeia será recalculada."
        textoConfirmar="Restaurar Padrão"
        variante="neutro"
        carregando={restaurando}
        onConfirmar={handleRestaurarPadrao}
        onFechar={() => setDialogRestaurarAberto(false)}
      />
    </div>
  );
}
