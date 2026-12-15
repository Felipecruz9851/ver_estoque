import React, {
  Suspense,
  lazy,
  useState,
  useEffect,
  useCallback,
  useRef,
  useId,
} from "react";
import { apiCall } from "./api";
import Sidebar from "./components/Sidebar";
import Toast from "./components/Toast";
import Icon from "./components/Icon";
import logoLider from "./components/logo_lider.png";
import DisponibilidadeEstoque from "./screens/DisponibilidadeEstoque";
import { useDebounce } from "./utils/useDebounce";
import {
  SESSION_USER_KEY,
  SESSION_PASS_KEY,
  criarLinhaPedidoVazia,
} from "./utils/formatters";

const MatrizFaltasProduzidos = lazy(() =>
  import("./screens/MatrizFaltasProduzidos")
);
const ResumoFaltantes = lazy(() => import("./screens/ResumoFaltantes"));
const ResumoPedido = lazy(() => import("./screens/ResumoPedido"));
const DetalhamentoInsumos = lazy(() => import("./screens/DetalhamentoInsumos"));
const ManutencaoOrdens = lazy(() => import("./screens/ManutencaoOrdens"));
const ConfiguracaoFabricas = lazy(() =>
  import("./screens/ConfiguracaoFabricas")
);
const SimuladorModal = lazy(() => import("./components/SimuladorModal"));
const ModalFiltroFabricaLocal = lazy(() =>
  import("./components/ModalFiltroFabricaLocal")
);
const ModalFiltroFamiliaComponente = lazy(() =>
  import("./components/ModalFiltroFamiliaComponente")
);

const SIDEBAR_COLLAPSE_KEY = "ver_estoque_sidebar_colapsada";

const TITULOS_TELA = {
  disponibilidade: "Disponibilidade de Estoque",
  matriz: "Faltas Produzidos (Matriz)",
  faltantes: "Itens Faltantes",
  resumo: "Resumo do Pedido",
  detalhes: "Detalhamento de Insumos",
  manutencao: "Manutenção de Ordens",
  manutencao_config: "Configuração de Fábricas",
};

const MANUT_FILTROS_INICIAIS = {
  local_producao: null,
  todos_locais: false,
  status: "todos",
  apenas_atrasadas: false,
  apenas_desdobramento: false,
  apenas_prazo_pendente: false,
  filtro_2030: "todos",
  origem_ancora: "todos",
  busca: "",
  tipo_data: "entrega_op",
  data_inicio: "",
  data_fim: "",
  ordenar_por: "impacto",
};

function CarregandoTela() {
  return (
    <div className="flex-1 flex flex-col items-center justify-center p-8 text-xs text-[#757575] gap-2.5 bg-[#F8F8F8]">
      <Icon name="progress_activity" className="w-6 h-6 animate-spin text-[#8B5A2B]" />
      <span>Carregando módulo...</span>
    </div>
  );
}

/**
 * Orquestrador Principal do Sistema Ver Estoque (Líder Design)
 * Gerencia o estado central da aplicação, comunicação com o backend (RPC),
 * e a navegação entre telas na área principal através da Sidebar persistente.
 */
export default function VerEstoque() {
  const tableId = useId();
  const simDialogTitleId = useId();
  const userFieldId = useId();
  const passFieldId = useId();

  const sentinelRef = useRef(null);
  const scrollContainerRef = useRef(null);
  const simDialogRef = useRef(null);
  const resetAbortRef = useRef(null);
  const appendAbortRef = useRef(null);
  const reqSeqRef = useRef(0);
  const loadingMoreRef = useRef(false);
  const faltantesAbortRef = useRef(null);
  const faltantesReqRef = useRef(0);
  const manutAbortRef = useRef(null);
  const manutReqRef = useRef(0);

  // Navegação da Área Principal
  // 'disponibilidade' | 'matriz' | 'resumo' | 'detalhes' | 'faltantes' | 'manutencao'
  const [telaAtiva, setTelaAtiva] = useState("disponibilidade");

  // Layout Sidebar Desktop + Drawer Mobile + Toast
  const [sidebarColapsada, setSidebarColapsada] = useState(() => {
    try {
      return localStorage.getItem(SIDEBAR_COLLAPSE_KEY) === "1";
    } catch {
      return false;
    }
  });
  const [menuMobileAberto, setMenuMobileAberto] = useState(false);
  const [toast, setToast] = useState(null);

  const mostrarToast = useCallback((message, type = "error") => {
    setToast({ id: Date.now(), message, type });
  }, []);

  const toggleSidebarColapso = useCallback(() => {
    setSidebarColapsada((prev) => {
      const next = !prev;
      try {
        localStorage.setItem(SIDEBAR_COLLAPSE_KEY, next ? "1" : "0");
      } catch {
        // Ignora caso localStorage esteja indisponível
      }
      return next;
    });
  }, []);

  // Atualiza document.title conforme a tela ativa
  useEffect(() => {
    const titulo = TITULOS_TELA[telaAtiva] || "Ver Estoque";
    document.title = `${titulo} — Ver Estoque`;
  }, [telaAtiva]);

  // Estados de dados da Disponibilidade de Estoque
  const [itens, setItens] = useState([]);
  const [metricas, setMetricas] = useState({
    total_itens_finais: 0,
    total_itens_avaliados: 0,
    total_disponiveis: 0,
    total_com_falta: 0,
    saldo_disponiveis: 0,
    saldo_com_falta: 0,
    total_pedidos: 0,
    total_simulados: 0,
  });
  const [pedidosSimuladosAtivos, setPedidosSimuladosAtivos] = useState([]);
  const [locaisProducao, setLocaisProducao] = useState([]);
  const [divisaoFabricas, setDivisaoFabricas] = useState(null);
  const [modalFiltroLocalAberto, setModalFiltroLocalAberto] = useState(false);
  const [modalLocalMontado, setModalLocalMontado] = useState(false);
  const [modalLocalAlvo, setModalLocalAlvo] = useState("principal"); // 'principal' | 'componente' | 'manutencao'
  const [modalFiltroFamiliaAberto, setModalFiltroFamiliaAberto] = useState(false);
  const [modalFamiliaMontado, setModalFamiliaMontado] = useState(false);
  const [familiasComponentes3, setFamiliasComponentes3] = useState([]);
  const [locaisComponentesP, setLocaisComponentesP] = useState([]);
  const [totalRegistros, setTotalRegistros] = useState(0);
  const [dataCarga, setDataCarga] = useState("");
  const [dataOc, setDataOc] = useState("");
  const [snapshotNome, setSnapshotNome] = useState("");
  const [sessionId, setSessionId] = useState("");

  // Paginação contínua (Infinite Scroll)
  const [page, setPage] = useState(0);
  const [pageSize] = useState(50);
  const [hasMore, setHasMore] = useState(true);
  const [loading, setLoading] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [loadingMsg, setLoadingMsg] = useState("");
  const [exportando, setExportando] = useState(false);

  // Filtros Globais da Disponibilidade
  const [filtroLocal, setFiltroLocal] = useState([]);
  const [filtroPedido, setFiltroPedido] = useState("");
  const [filtroCodigo, setFiltroCodigo] = useState("");
  const [filtroStatus, setFiltroStatus] = useState("todos"); // 'todos' | 'disponivel' | 'falta'
  const [filtroBaixa, setFiltroBaixa] = useState("todos"); // 'todos' | 'S' | 'N'
  const [filtroTipo, setFiltroTipo] = useState("todos"); // 'todos' | 'C' | 'P'
  const [filtroFamilias, setFiltroFamilias] = useState([]);
  const [filtroLocaisComponente, setFiltroLocaisComponente] = useState([]);
  const [filtroDataInicio, setFiltroDataInicio] = useState("");
  const [filtroDataFim, setFiltroDataFim] = useState("");
  const [filtroTipoData, setFiltroTipoData] = useState("abertura_op"); // 'abertura_op' | 'entrega_pedido'
  const [filtro2030, setFiltro2030] = useState("todos"); // 'todos' | 'incluir_fora_periodo' | 'excluir_2030' | 'apenas_2030'
  const [filtroApenasSimulados, setFiltroApenasSimulados] = useState(false);
  const [filtroTodasOps, setFiltroTodasOps] = useState(false);
  const [filtroEscopoAbatimento, setFiltroEscopoAbatimento] = useState("global"); // 'global' | 'filtrado'

  // Filtros em Títulos de Colunas (Backend)
  const [colFiltros, setColFiltros] = useState({});
  const [activeColMenu, setActiveColMenu] = useState(null);
  const [localColInput, setLocalColInput] = useState("");

  // Debounce automático para evitar requisições a cada tecla digitada
  const debouncedFiltroPedido = useDebounce(filtroPedido, 350);
  const debouncedFiltroCodigo = useDebounce(filtroCodigo, 350);
  const debouncedColFiltros = useDebounce(colFiltros, 350);
  const debouncedColFiltrosKey = JSON.stringify(debouncedColFiltros);

  // Modal do Simulador de Pedidos (Intranet)
  const [simuladorAberto, setSimuladorAberto] = useState(false);
  const [simuladorMontado, setSimuladorMontado] = useState(false);
  const [intranetUsuario, setIntranetUsuario] = useState(() => {
    try {
      return sessionStorage.getItem(SESSION_USER_KEY) || "";
    } catch {
      return "";
    }
  });
  const [intranetSenha, setIntranetSenha] = useState(() => {
    try {
      return sessionStorage.getItem(SESSION_PASS_KEY) || "";
    } catch {
      return "";
    }
  });
  const [mostrarSenha, setMostrarSenha] = useState(false);
  const [linhasSimulador, setLinhasSimulador] = useState(() => [criarLinhaPedidoVazia()]);
  const [simulando, setSimulando] = useState(false);
  const [erroSimulador, setErroSimulador] = useState("");
  const [avisoSimulador, setAvisoSimulador] = useState("");

  // Tela de Detalhes de Insumos
  const [itemSelecionado, setItemSelecionado] = useState(null);
  const [detalhesItem, setDetalhesItem] = useState(null);
  const [carregandoDetalhes, setCarregandoDetalhes] = useState(false);
  const [abaDetalhe, setAbaDetalhe] = useState("faltando"); // 'faltando' | 'disponiveis'
  const [modalBaixa, setModalBaixa] = useState("todos"); // 'todos' | 'S' | 'N'
  const [modalTipo, setModalTipo] = useState("todos"); // 'todos' | 'C' | 'P'

  // Tela de Resumo do Pedido ("O que falta para resolver o pedido ou o item")
  const [resumoPedidoInput, setResumoPedidoInput] = useState("");
  const [resumoDados, setResumoDados] = useState(null);
  const [carregandoResumo, setCarregandoResumo] = useState(false);
  const [erroResumo, setErroResumo] = useState("");
  const [abaResumo, setAbaResumo] = useState("faltando"); // 'faltando' | 'disponiveis'
  const [resumoBaixa, setResumoBaixa] = useState("todos"); // 'todos' | 'S' | 'N'
  const [resumoTipo, setResumoTipo] = useState("todos"); // 'todos' | 'C' | 'P'
  const [resumoItemEscopo, setResumoItemEscopo] = useState("TODOS");

  // Tela de Itens Faltantes (resumo por local de produção e tipo) — filtros espelhados com a tela principal
  const [faltantesDados, setFaltantesDados] = useState(null);
  const [carregandoFaltantes, setCarregandoFaltantes] = useState(false);
  const [erroFaltantes, setErroFaltantes] = useState("");
  const [abaFaltantes, setAbaFaltantes] = useState("todos"); // 'todos' | 'P' | 'C'
  const [visaoFaltantes, setVisaoFaltantes] = useState("por_insumo"); // 'por_insumo' | 'por_item_pedido'
  const [exportandoFaltantes, setExportandoFaltantes] = useState(false);

  // Tela de Matriz Pivot de Componentes Produzidos Faltantes
  const [opcoesMatriz, setOpcoesMatriz] = useState({
    locais_item_final: [],
    locais_componente: [],
    prazos_disponiveis: [3, 8, 10],
    prazos_colunas: [
      { prazo: 10, key: "10", label: "R. Multimarcas e Nordeste" },
      { prazo: 8, key: "8", label: "Fora de MG" },
      { prazo: 3, key: "3", label: "MG e franquia" },
    ],
  });
  const [matrizLocaisPaiSel, setMatrizLocaisPaiSel] = useState([]);
  const [matrizLocaisCompSel, setMatrizLocaisCompSel] = useState([]);
  const [matrizBuscaLocalPai, setMatrizBuscaLocalPai] = useState("");
  const [matrizBuscaLocalComp, setMatrizBuscaLocalComp] = useState("");
  const [matrizBaixa, setMatrizBaixa] = useState("todos"); // 'todos' | 'S' | 'N'
  const [matrizEscopoAbatimento, setMatrizEscopoAbatimento] = useState("global"); // 'global' | 'filtrado'
  const [matrizTipoData, setMatrizTipoData] = useState("entrega_pedido"); // 'entrega_pedido' | 'abertura_op' | 'entrega_op'
  const [matrizDataInicio, setMatrizDataInicio] = useState("");
  const [matrizDataFim, setMatrizDataFim] = useState("");
  const [matrizBuscaItem, setMatrizBuscaItem] = useState("");
  const [matrizMenuAberto, setMatrizMenuAberto] = useState(true);
  const [matrizDados, setMatrizDados] = useState(null);
  const [carregandoMatriz, setCarregandoMatriz] = useState(false);
  const [exportandoMatriz, setExportandoMatriz] = useState(false);
  const [erroMatriz, setErroMatriz] = useState("");
  const [gruposExpandidos, setGruposExpandidos] = useState({});

  // Tela de Manutenção de Ordens (Fábricas de Componentes)
  const [manutFiltros, setManutFiltros] = useState(MANUT_FILTROS_INICIAIS);
  const debouncedManutBusca = useDebounce(manutFiltros.busca, 350);
  const [manutItens, setManutItens] = useState([]);
  const [manutTotalRegistros, setManutTotalRegistros] = useState(0);
  const [manutPage, setManutPage] = useState(0);
  const manutPageSize = 50;
  const [manutMetricas, setManutMetricas] = useState({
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
  });
  const [manutDataReferencia, setManutDataReferencia] = useState("");
  const [manutLocaisDisponiveis, setManutLocaisDisponiveis] = useState([]);
  const [manutLocaisPadrao, setManutLocaisPadrao] = useState([]);
  const [manutDivisaoFabricas, setManutDivisaoFabricas] = useState(null);
  const [manutCarregando, setManutCarregando] = useState(false);
  const [manutCarregandoMais, setManutCarregandoMais] = useState(false);
  const [manutErro, setManutErro] = useState("");
  const [manutExportando, setManutExportando] = useState(false);
  const [manutConfigResumo, setManutConfigResumo] = useState(null);

  // Fecha menu de coluna ao clicar fora
  useEffect(() => {
    const handleClickOutside = (e) => {
      if (activeColMenu && !e.target.closest(".col-filter-popover")) {
        setActiveColMenu(null);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, [activeColMenu]);

  // Cancela requisições em andamento ao desmontar
  useEffect(() => {
    return () => {
      resetAbortRef.current?.abort();
      appendAbortRef.current?.abort();
      faltantesAbortRef.current?.abort();
      manutAbortRef.current?.abort();
    };
  }, []);

  // Função centralizada para carregar dados (reset ou append)
  const carregarDados = useCallback(
    async (isReset = true, paginaDestino = 0, recarregarCache = false) => {
      let controller = null;
      let seq = 0;

      if (isReset) {
        resetAbortRef.current?.abort();
        appendAbortRef.current?.abort();
        loadingMoreRef.current = false;
        controller = new AbortController();
        resetAbortRef.current = controller;
        seq = ++reqSeqRef.current;
        setLoadingMore(false);
      } else {
        if (loadingMoreRef.current) return;
        loadingMoreRef.current = true;
        controller = new AbortController();
        appendAbortRef.current = controller;
        seq = reqSeqRef.current;
      }

      let stepTimer = null;
      if (isReset) {
        setLoading(true);
        if (recarregarCache) {
          setLoadingMsg("1/2 Sincronizando Intranet (OCs e Tecidos em paralelo) e snapshots...");
          stepTimer = setTimeout(() => {
            setLoadingMsg("2/2 Recalculando fila de estoque e disponibilidades...");
          }, 5500);
        } else {
          setLoadingMsg("Calculando fila de estoque...");
        }
      } else {
        setLoadingMore(true);
      }

      try {
        const payload = {
          filtros: {
            local_producao: filtroLocal,
            pedido: recarregarCache ? filtroPedido : debouncedFiltroPedido,
            codigo: recarregarCache ? filtroCodigo : debouncedFiltroCodigo,
            status: filtroStatus,
            baixa: filtroBaixa,
            tipo: filtroTipo,
            familias: filtroFamilias,
            locais_componente: filtroLocaisComponente,
            todas_ops: filtroTodasOps,
            escopo_abatimento: filtroEscopoAbatimento,
            apenas_simulados: filtroApenasSimulados,
            col_filtros: recarregarCache ? colFiltros : debouncedColFiltros,
            data_inicio: filtroDataInicio,
            data_fim: filtroDataFim,
            tipo_data: filtroTipoData,
            filtro_2030: filtro2030,
          },
          page: paginaDestino,
          page_size: pageSize,
          recarregar: recarregarCache,
          forcar_oc: recarregarCache,
          sincronizar_snapshot: recarregarCache,
        };

        const res = await apiCall("obter_estoque_itens_finais", payload, {
          signal: controller.signal,
        });
        if (seq !== reqSeqRef.current) return;
        if (res && res.erro) throw new Error(res.erro);

        const novosItens = res.itens || [];
        const total = res.total_registros || 0;

        if (isReset) {
          setItens(novosItens);
          setPage(0);
          if (scrollContainerRef.current) {
            scrollContainerRef.current.scrollTop = 0;
          }
        } else {
          setItens((prev) => [...prev, ...novosItens]);
          setPage(paginaDestino);
        }

        setTotalRegistros(total);
        setHasMore((paginaDestino + 1) * pageSize < total);

        if (res.metricas) setMetricas(res.metricas);
        if (Array.isArray(res.pedidos_simulados_ativos)) {
          setPedidosSimuladosAtivos(res.pedidos_simulados_ativos);
        }
        if (res.locais_producao) setLocaisProducao(res.locais_producao);
        if (res.divisao_fabricas && isReset) setDivisaoFabricas(res.divisao_fabricas);
        if (Array.isArray(res.familias_componentes_3) && isReset) setFamiliasComponentes3(res.familias_componentes_3);
        if (Array.isArray(res.locais_componentes_p) && isReset) setLocaisComponentesP(res.locais_componentes_p);
        if (res.data_carga) setDataCarga(res.data_carga);
        if (res.data_oc) setDataOc(res.data_oc);
        if (res.snapshot) setSnapshotNome(res.snapshot);
        if (res.session_id) setSessionId(res.session_id);
      } catch (e) {
        if (e?.name === "AbortError" || controller.signal.aborted) return;
        mostrarToast("Erro ao carregar análise de estoque: " + e.message, "error");
      } finally {
        if (stepTimer) clearTimeout(stepTimer);
        if (isReset) {
          if (seq === reqSeqRef.current) {
            setLoading(false);
          }
        } else {
          loadingMoreRef.current = false;
          setLoadingMore(false);
        }
      }
    },
    [
      filtroLocal,
      debouncedFiltroPedido,
      debouncedFiltroCodigo,
      debouncedColFiltros,
      filtroPedido,
      filtroCodigo,
      colFiltros,
      filtroStatus,
      filtroBaixa,
      filtroTipo,
      filtroFamilias,
      filtroLocaisComponente,
      filtroTodasOps,
      filtroEscopoAbatimento,
      filtroApenasSimulados,
      filtroDataInicio,
      filtroDataFim,
      filtroTipoData,
      filtro2030,
      pageSize,
      mostrarToast,
    ]
  );

  // Recarrega do início sempre que qualquer filtro mudar (com debounce aplicado)
  useEffect(() => {
    carregarDados(true, 0);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    filtroLocal,
    debouncedFiltroPedido,
    debouncedFiltroCodigo,
    debouncedColFiltrosKey,
    filtroStatus,
    filtroBaixa,
    filtroTipo,
    filtroFamilias,
    filtroLocaisComponente,
    filtroTodasOps,
    filtroEscopoAbatimento,
    filtroApenasSimulados,
    filtroDataInicio,
    filtroDataFim,
    filtroTipoData,
    filtro2030,
  ]);

  // Infinite Scroll via IntersectionObserver (30 linhas antes do fim)
  useEffect(() => {
    if (!sentinelRef.current || loading || loadingMore || !hasMore) return;

    const observer = new IntersectionObserver(
      (entries) => {
        if (entries[0].isIntersecting && hasMore && !loading && !loadingMore) {
          carregarDados(false, page + 1);
        }
      },
      {
        root: scrollContainerRef.current,
        threshold: 0.1,
      }
    );

    observer.observe(sentinelRef.current);
    return () => observer.disconnect();
  }, [hasMore, loading, loadingMore, page, carregarDados, itens.length]);

  // Listener de Scroll no container interno da tabela
  const handleScrollContainer = (e) => {
    const { scrollTop, scrollHeight, clientHeight } = e.currentTarget;
    if (
      scrollHeight - scrollTop - clientHeight < 450 &&
      hasMore &&
      !loading &&
      !loadingMore
    ) {
      carregarDados(false, page + 1);
    }
  };

  // --- Ações do Modal Simulador de Pedidos ---
  const abrirModalSimulador = () => {
    setErroSimulador("");
    setAvisoSimulador("");
    if (linhasSimulador.length === 0) {
      setLinhasSimulador([criarLinhaPedidoVazia()]);
    }
    setSimuladorMontado(true);
    setSimuladorAberto(true);
    if (simDialogRef.current && !simDialogRef.current.open) {
      simDialogRef.current.showModal();
    }
  };

  const fecharModalSimulador = () => {
    setSimuladorAberto(false);
    if (simDialogRef.current && simDialogRef.current.open) {
      simDialogRef.current.close();
    }
  };

  const adicionarLinhaPedido = () => {
    setLinhasSimulador((prev) => [...prev, criarLinhaPedidoVazia()]);
  };

  const removerLinhaPedido = (id) => {
    setLinhasSimulador((prev) => {
      if (prev.length <= 1) {
        return [criarLinhaPedidoVazia()];
      }
      return prev.filter((l) => l.id !== id);
    });
  };

  const atualizarLinhaPedido = (id, campo, valor) => {
    setErroSimulador("");
    setLinhasSimulador((prev) =>
      prev.map((l) => (l.id === id ? { ...l, [campo]: valor } : l))
    );
  };

  const handleConfirmarSimulacao = async (e) => {
    e.preventDefault();
    setErroSimulador("");
    setAvisoSimulador("");

    const pedidosValidos = linhasSimulador
      .map((l) => ({
        pedido: l.pedido.trim(),
        data_entrega: l.data_entrega.trim(),
      }))
      .filter((l) => Boolean(l.pedido));

    if (pedidosValidos.length === 0) {
      setErroSimulador("Informe ao menos um número de pedido válido.");
      return;
    }

    setSimulando(true);
    try {
      try {
        sessionStorage.setItem(SESSION_USER_KEY, intranetUsuario.trim());
        sessionStorage.setItem(SESSION_PASS_KEY, intranetSenha);
      } catch {
        // Ignora caso sessionStorage esteja indisponível
      }

      const res = await apiCall("simular_pedidos", {
        usuario: intranetUsuario.trim(),
        senha: intranetSenha,
        pedidos: pedidosValidos,
      });

      if (Array.isArray(res.pedidos_simulados_ativos)) {
        setPedidosSimuladosAtivos(res.pedidos_simulados_ativos);
      }

      setLinhasSimulador([criarLinhaPedidoVazia()]);
      await carregarDados(true, 0, false);

      if (res.pedidos_nao_encontrados && res.pedidos_nao_encontrados.length > 0) {
        setAvisoSimulador(
          `Simulação aplicada, porém o(s) pedido(s) ${res.pedidos_nao_encontrados.join(", ")} não retornaram estrutura na Intranet.`
        );
      } else {
        fecharModalSimulador();
      }
    } catch (err) {
      setErroSimulador(err.message || "Falha ao consultar pedidos na Intranet.");
    } finally {
      setSimulando(false);
    }
  };

  const handleRemoverPedidoSimulado = async (numPedido) => {
    try {
      setLoading(true);
      const res = await apiCall("remover_pedido_simulado", { pedido: numPedido });
      const ativos = res.pedidos_simulados_ativos || [];
      setPedidosSimuladosAtivos(ativos);
      if (ativos.length === 0 && filtroApenasSimulados) {
        setFiltroApenasSimulados(false);
      } else {
        await carregarDados(true, 0, false);
      }
    } catch (err) {
      mostrarToast("Erro ao remover pedido simulado: " + err.message, "error");
      setLoading(false);
    }
  };

  const handleLimparSimulacao = async () => {
    try {
      setLoading(true);
      await apiCall("limpar_simulacao", {});
      setPedidosSimuladosAtivos([]);
      if (filtroApenasSimulados) {
        setFiltroApenasSimulados(false);
      } else {
        await carregarDados(true, 0, false);
      }
    } catch (err) {
      mostrarToast("Erro ao limpar simulação: " + err.message, "error");
      setLoading(false);
    }
  };

  const handleExportarExcel = async () => {
    try {
      setExportando(true);
      const res = await apiCall("exportar_analise_estoque", {
        filtros: {
          local_producao: filtroLocal,
          pedido: filtroPedido,
          codigo: filtroCodigo,
          status: filtroStatus,
          baixa: filtroBaixa,
          tipo: filtroTipo,
          familias: filtroFamilias,
          locais_componente: filtroLocaisComponente,
          todas_ops: filtroTodasOps,
          escopo_abatimento: filtroEscopoAbatimento,
          apenas_simulados: filtroApenasSimulados,
          col_filtros: colFiltros,
          data_inicio: filtroDataInicio,
          data_fim: filtroDataFim,
          tipo_data: filtroTipoData,
          filtro_2030: filtro2030,
        },
      });
      if (res && res.erro) throw new Error(res.erro);
      if (res.url) {
        const a = document.createElement("a");
        a.href = res.url;
        a.download = res.nome || "analise_estoque_itens_finais.xlsx";
        document.body.appendChild(a);
        a.click();
        a.remove();
      }
    } catch (e) {
      mostrarToast("Erro ao exportar Excel: " + e.message, "error");
    } finally {
      setExportando(false);
    }
  };

  const montarFiltrosEscopoAtual = () => ({
    local_producao: filtroLocal,
    pedido: filtroPedido,
    codigo: filtroCodigo,
    apenas_simulados: filtroApenasSimulados,
    data_inicio: filtroDataInicio,
    data_fim: filtroDataFim,
    tipo_data: filtroTipoData,
    filtro_2030: filtro2030,
    col_filtros: colFiltros,
  });

  // --- Ações da Tela de Detalhes de Insumos ---
  const carregarDetalhes = async (it, bFiltro = modalBaixa, tFiltro = modalTipo) => {
    setCarregandoDetalhes(true);
    try {
      const res = await apiCall("obter_detalhes_item_final", {
        item_final: it.item_final,
        pedido: it.pedido,
        fabrica: it.fabrica,
        baixa: bFiltro,
        tipo: tFiltro,
        familias: filtroFamilias,
        locais_componente: filtroLocaisComponente,
        ordem_op: it.ordem_op || "",
        todas_ops: Boolean(filtroTodasOps),
        escopo_abatimento: filtroEscopoAbatimento,
        filtros_escopo:
          filtroEscopoAbatimento === "filtrado" ? montarFiltrosEscopoAtual() : null,
      });
      if (res && res.erro) throw new Error(res.erro);
      setDetalhesItem(res);
    } catch (e) {
      const msg = String(e?.message || "");
      if (msg.toLowerCase().includes("não encontrado")) {
        setDetalhesItem({
          posicao_fila: it.posicao_fila,
          item_final: it.item_final,
          pedido: it.pedido,
          fabrica: it.fabrica,
          total_componentes: 0,
          total_faltando: 0,
          total_disponiveis: 0,
          faltando: [],
          disponiveis: [],
        });
      } else {
        mostrarToast("Erro ao obter detalhes do item: " + msg, "error");
      }
    } finally {
      setCarregandoDetalhes(false);
    }
  };

  const abrirDetalhes = (it) => {
    const baixaInicial = filtroBaixa;
    const tipoInicial = filtroTipo;
    const abaInicial =
      filtroStatus === "disponivel"
        ? "disponiveis"
        : filtroStatus === "falta"
        ? "faltando"
        : it.componentes_faltando > 0
        ? "faltando"
        : "disponiveis";

    setItemSelecionado(it);
    setDetalhesItem(null);
    setAbaDetalhe(abaInicial);
    setModalBaixa(baixaInicial);
    setModalTipo(tipoInicial);
    setTelaAtiva("detalhes");
    carregarDetalhes(it, baixaInicial, tipoInicial);
  };

  // --- Ações da Tela de Resumo do Pedido ---
  const carregarResumoPedido = async (
    numPed,
    itEscopo = "TODOS",
    bFiltro = resumoBaixa,
    tFiltro = resumoTipo,
    fabFiltro = ""
  ) => {
    const pedLimpo = String(numPed || "").trim();
    const itemLimpo = String(itEscopo || "TODOS").trim();
    if (!pedLimpo && (!itemLimpo || itemLimpo === "TODOS")) {
      setErroResumo("Informe o número de um pedido para consultar o resumo gerencial.");
      return;
    }

    setCarregandoResumo(true);
    setErroResumo("");
    try {
      const res = await apiCall("obter_resumo_pedido", {
        pedido: pedLimpo,
        item_final: itemLimpo === "TODOS" ? "" : itemLimpo,
        fabrica: fabFiltro,
        baixa: bFiltro,
        tipo: tFiltro,
        familias: filtroFamilias,
        locais_componente: filtroLocaisComponente,
        escopo_abatimento: filtroEscopoAbatimento,
        filtros_escopo:
          filtroEscopoAbatimento === "filtrado" ? montarFiltrosEscopoAtual() : null,
      });
      if (res && res.erro) throw new Error(res.erro);
      setResumoDados(res);
      if (res.pedido) {
        setResumoPedidoInput(res.pedido);
      }
      setResumoItemEscopo(res.escopo_item_final || "TODOS");
      if ((res.total_faltando || 0) === 0 && (res.total_disponiveis || 0) > 0) {
        setAbaResumo("disponiveis");
      } else {
        setAbaResumo("faltando");
      }
    } catch (e) {
      setErroResumo(e.message || "Não foi possível carregar o resumo do pedido.");
      setResumoDados(null);
    } finally {
      setCarregandoResumo(false);
    }
  };

  const abrirResumoPedido = (pedidoAlvo = "", itemEscopoInicial = "TODOS", fabricaAlvo = "") => {
    const pedEfetivo =
      String(pedidoAlvo || "").trim() ||
      String(filtroPedido || "").trim() ||
      (itens.find((x) => x.pedido)?.pedido || "");

    const bIni = filtroBaixa;
    const tIni = filtroTipo;
    setResumoBaixa(bIni);
    setResumoTipo(tIni);
    setResumoPedidoInput(pedEfetivo);
    setResumoItemEscopo(itemEscopoInicial || "TODOS");
    setErroResumo("");
    setTelaAtiva("resumo");

    if (pedEfetivo || (itemEscopoInicial && itemEscopoInicial !== "TODOS")) {
      carregarResumoPedido(pedEfetivo, itemEscopoInicial || "TODOS", bIni, tIni, fabricaAlvo);
    } else {
      setResumoDados(null);
    }
  };

  // --- Ações da Tela de Itens Faltantes ---
  const montarFiltrosFaltantes = () => ({
    local_producao: filtroLocal,
    pedido: debouncedFiltroPedido,
    codigo: debouncedFiltroCodigo,
    baixa: filtroBaixa,
    tipo: filtroTipo,
    familias: filtroFamilias,
    locais_componente: filtroLocaisComponente,
    todas_ops: filtroTodasOps,
    escopo_abatimento: filtroEscopoAbatimento,
    visao: visaoFaltantes,
    apenas_simulados: filtroApenasSimulados,
    col_filtros: debouncedColFiltros,
    data_inicio: filtroDataInicio,
    data_fim: filtroDataFim,
    tipo_data: filtroTipoData,
    filtro_2030: filtro2030,
  });

  const carregarFaltantes = async (forcarRecarga = false) => {
    faltantesAbortRef.current?.abort();
    const controller = new AbortController();
    faltantesAbortRef.current = controller;
    const req = ++faltantesReqRef.current;

    setCarregandoFaltantes(true);
    setErroFaltantes("");
    try {
      const res = await apiCall(
        "obter_resumo_faltantes",
        {
          filtros: montarFiltrosFaltantes(),
          recarregar: Boolean(forcarRecarga),
          forcar_oc: Boolean(forcarRecarga),
        },
        { signal: controller.signal }
      );
      if (req !== faltantesReqRef.current) return;
      if (res && res.erro) throw new Error(res.erro);
      if (res?.data_carga) setDataCarga(res.data_carga);
      if (res?.data_oc) setDataOc(res.data_oc);
      if (res?.snapshot) setSnapshotNome(res.snapshot);
      setFaltantesDados(res);
    } catch (e) {
      if (e?.name === "AbortError" || controller.signal.aborted) return;
      if (req !== faltantesReqRef.current) return;
      setErroFaltantes(e.message || "Não foi possível carregar os itens faltantes.");
    } finally {
      if (req === faltantesReqRef.current) setCarregandoFaltantes(false);
    }
  };

  // Recarrega o resumo ao entrar na tela ou quando qualquer filtro compartilhado mudar
  useEffect(() => {
    if (telaAtiva === "faltantes") carregarFaltantes(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    telaAtiva,
    filtroLocal,
    debouncedFiltroPedido,
    debouncedFiltroCodigo,
    filtroBaixa,
    filtroTipo,
    filtroFamilias,
    filtroLocaisComponente,
    filtroTodasOps,
    filtroEscopoAbatimento,
    visaoFaltantes,
    filtroApenasSimulados,
    filtroDataInicio,
    filtroDataFim,
    filtroTipoData,
    filtro2030,
    debouncedColFiltrosKey,
  ]);

  const handleExportarFaltantes = async () => {
    try {
      setExportandoFaltantes(true);
      const res = await apiCall("exportar_resumo_faltantes_excel", { filtros: montarFiltrosFaltantes() });
      if (res && res.erro) throw new Error(res.erro);
      if (res.url) {
        const a = document.createElement("a");
        a.href = res.url;
        a.download = res.nome || "resumo_faltantes.xlsx";
        document.body.appendChild(a);
        a.click();
        a.remove();
      }
    } catch (e) {
      mostrarToast("Erro ao exportar itens faltantes: " + e.message, "error");
    } finally {
      setExportandoFaltantes(false);
    }
  };

  // --- Ações da Tela de Matriz Pivot de Componentes Produzidos Faltantes ---
  const carregarMatrizFaltantes = async (overrideParams = {}) => {
    const locaisPai = overrideParams.locais_item_final ?? matrizLocaisPaiSel;
    const locaisComp = overrideParams.locais_componente ?? matrizLocaisCompSel;
    const bFiltro = overrideParams.baixa ?? matrizBaixa;
    const escopoAbat = overrideParams.escopo_abatimento ?? matrizEscopoAbatimento;
    const tipoData = overrideParams.tipo_data ?? matrizTipoData;
    const dtIni = overrideParams.data_inicio ?? matrizDataInicio;
    const dtFim = overrideParams.data_fim ?? matrizDataFim;
    const txtBusca = overrideParams.busca ?? matrizBuscaItem;

    setCarregandoMatriz(true);
    setErroMatriz("");
    try {
      const res = await apiCall("obter_matriz_faltantes_producao", {
        filtros: {
          locais_item_final: locaisPai,
          locais_componente: locaisComp,
          baixa: bFiltro,
          escopo_abatimento: escopoAbat,
          tipo_data: tipoData,
          data_inicio: dtIni,
          data_fim: dtFim,
          busca: txtBusca,
        },
      });
      if (res && res.erro) throw new Error(res.erro);
      setMatrizDados(res);
      if (res.opcoes_filtros) {
        setOpcoesMatriz(res.opcoes_filtros);
      }
      setGruposExpandidos({});
    } catch (e) {
      setErroMatriz(e.message || "Não foi possível calcular a matriz de componentes faltantes.");
    } finally {
      setCarregandoMatriz(false);
    }
  };

  const abrirMatrizFaltantes = async () => {
    setErroMatriz("");
    setMatrizMenuAberto(true);
    setTelaAtiva("matriz");

    try {
      const opRes = await apiCall("obter_opcoes_filtros_faltantes", {});
      if (opRes && !opRes.erro) {
        setOpcoesMatriz(opRes);
        const paiInicial =
          matrizLocaisPaiSel.length > 0
            ? matrizLocaisPaiSel
            : Array.isArray(filtroLocal) && filtroLocal.length > 0
            ? filtroLocal
            : filtroLocal && typeof filtroLocal === "string" && filtroLocal.trim()
            ? [filtroLocal.trim()]
            : opRes.locais_item_final || [];
        const compInicial =
          matrizLocaisCompSel.length > 0
            ? matrizLocaisCompSel
            : opRes.locais_componente || [];

        setMatrizLocaisPaiSel(paiInicial);
        setMatrizLocaisCompSel(compInicial);

        if (!matrizDados) {
          await carregarMatrizFaltantes({
            locais_item_final: paiInicial,
            locais_componente: compInicial,
            baixa: filtroBaixa,
            data_inicio: filtroDataInicio,
            data_fim: filtroDataFim,
          });
        }
      }
    } catch (e) {
      setErroMatriz(e.message || "Erro ao carregar opções de filtros.");
    }
  };

  const toggleLocalPaiMatriz = (local) => {
    setMatrizLocaisPaiSel((prev) =>
      prev.includes(local) ? prev.filter((x) => x !== local) : [...prev, local]
    );
  };

  const toggleLocalCompMatriz = (local) => {
    setMatrizLocaisCompSel((prev) =>
      prev.includes(local) ? prev.filter((x) => x !== local) : [...prev, local]
    );
  };

  const handleExportarMatrizExcel = async () => {
    try {
      setExportandoMatriz(true);
      const res = await apiCall("exportar_matriz_faltantes_excel", {
        filtros: {
          locais_item_final: matrizLocaisPaiSel,
          locais_componente: matrizLocaisCompSel,
          baixa: matrizBaixa,
          escopo_abatimento: matrizEscopoAbatimento,
          tipo_data: matrizTipoData,
          data_inicio: matrizDataInicio,
          data_fim: matrizDataFim,
          busca: matrizBuscaItem,
        },
      });
      if (res && res.erro) throw new Error(res.erro);
      if (res.url) {
        const a = document.createElement("a");
        a.href = res.url;
        a.download = res.nome || "matriz_faltantes_producao.xlsx";
        document.body.appendChild(a);
        a.click();
        a.remove();
      }
    } catch (e) {
      mostrarToast("Erro ao exportar Matriz Excel: " + e.message, "error");
    } finally {
      setExportandoMatriz(false);
    }
  };

  // Limpeza de Filtros
  const limparFiltros = () => {
    setFiltroLocal([]);
    setFiltroFamilias([]);
    setFiltroLocaisComponente([]);
    setFiltroPedido("");
    setFiltroCodigo("");
    setFiltroStatus("todos");
    setFiltroBaixa("todos");
    setFiltroTipo("todos");
    setFiltroApenasSimulados(false);
    setFiltroEscopoAbatimento("global");
    setFiltroDataInicio("");
    setFiltroDataFim("");
    setFiltro2030("todos");
    setColFiltros({});
  };

  const temFiltrosAtivos =
    Boolean(Array.isArray(filtroLocal) ? filtroLocal.length > 0 : filtroLocal) ||
    Boolean(Array.isArray(filtroFamilias) ? filtroFamilias.length > 0 : filtroFamilias) ||
    Boolean(Array.isArray(filtroLocaisComponente) ? filtroLocaisComponente.length > 0 : filtroLocaisComponente) ||
    Boolean(filtroPedido) ||
    Boolean(filtroCodigo) ||
    filtroStatus !== "todos" ||
    filtroBaixa !== "todos" ||
    filtroTipo !== "todos" ||
    filtroApenasSimulados ||
    filtroEscopoAbatimento === "filtrado" ||
    Boolean(filtroDataInicio) ||
    Boolean(filtroDataFim) ||
    filtro2030 !== "todos" ||
    Object.values(colFiltros).some((v) => Boolean(v && v.trim()));

  const handleAbrirModalFiltroLocal = () => {
    setModalLocalAlvo("principal");
    setModalLocalMontado(true);
    setModalFiltroLocalAberto(true);
  };

  const handleAbrirModalFiltroLocalComponente = async () => {
    setModalLocalAlvo("componente");
    setModalLocalMontado(true);
    setModalFiltroLocalAberto(true);
    if (!locaisComponentesP || locaisComponentesP.length === 0) {
      try {
        const res = await apiCall("obter_locais_componentes_p", {});
        if (res && Array.isArray(res.locais)) {
          setLocaisComponentesP(res.locais);
        }
      } catch (err) {
        console.warn("Erro ao buscar locais de componentes produzidos:", err);
      }
    }
  };

  const handleAbrirModalFiltroLocalManut = () => {
    setModalLocalAlvo("manutencao");
    setModalLocalMontado(true);
    setModalFiltroLocalAberto(true);
  };

  // --- Ações da Tela de Manutenção de Ordens ---
  const carregarManutencaoOrdens = useCallback(
    async (isReset = true, paginaDestino = 0, recarregarCache = false) => {
      let controller = null;
      let seq = 0;

      if (isReset) {
        manutAbortRef.current?.abort();
        controller = new AbortController();
        manutAbortRef.current = controller;
        seq = ++manutReqRef.current;
        setManutCarregando(true);
        setManutCarregandoMais(false);
        setManutErro("");
      } else {
        controller = new AbortController();
        manutAbortRef.current = controller;
        seq = manutReqRef.current;
        setManutCarregandoMais(true);
      }

      try {
        const res = await apiCall(
          "obter_manutencao_ordens",
          {
            filtros: {
              ...manutFiltros,
              busca: recarregarCache ? manutFiltros.busca : debouncedManutBusca,
            },
            page: paginaDestino,
            page_size: manutPageSize,
            recarregar: Boolean(recarregarCache),
          },
          { signal: controller.signal }
        );
        if (seq !== manutReqRef.current) return;
        if (res && res.erro) throw new Error(res.erro);

        const novos = res.itens || [];
        if (isReset) {
          setManutItens(novos);
          setManutPage(0);
        } else {
          setManutItens((prev) => [...prev, ...novos]);
          setManutPage(paginaDestino);
        }

        setManutTotalRegistros(res.total_registros || 0);
        if (res.metricas) setManutMetricas(res.metricas);
        if (res.data_referencia) setManutDataReferencia(res.data_referencia);
        if (Array.isArray(res.locais_disponiveis)) {
          setManutLocaisDisponiveis(res.locais_disponiveis);
        }
        if (Array.isArray(res.locais_padrao_componentes)) {
          setManutLocaisPadrao(res.locais_padrao_componentes);
        }
        if (res.divisao_fabricas) setManutDivisaoFabricas(res.divisao_fabricas);
        if (res.config_fabricas_resumo) {
          setManutConfigResumo(res.config_fabricas_resumo);
        }
        if (res.data_carga) setDataCarga(res.data_carga);
        if (res.snapshot) setSnapshotNome(res.snapshot);
        if (res.session_id) setSessionId(res.session_id);
      } catch (e) {
        if (e?.name === "AbortError" || controller.signal.aborted) return;
        if (seq !== manutReqRef.current) return;
        const msg = e?.message || "Erro ao carregar manutenção de ordens.";
        setManutErro(msg);
        mostrarToast("Erro na Manutenção de Ordens: " + msg, "error");
      } finally {
        if (seq === manutReqRef.current) {
          if (isReset) setManutCarregando(false);
          else setManutCarregandoMais(false);
        }
      }
    },
    [manutFiltros, debouncedManutBusca, manutPageSize, mostrarToast]
  );

  useEffect(() => {
    if (telaAtiva === "manutencao") {
      carregarManutencaoOrdens(true, 0, false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    telaAtiva,
    manutFiltros.local_producao,
    manutFiltros.todos_locais,
    manutFiltros.status,
    manutFiltros.apenas_atrasadas,
    manutFiltros.apenas_desdobramento,
    manutFiltros.apenas_prazo_pendente,
    manutFiltros.filtro_2030,
    manutFiltros.origem_ancora,
    debouncedManutBusca,
    manutFiltros.tipo_data,
    manutFiltros.data_inicio,
    manutFiltros.data_fim,
    manutFiltros.ordenar_por,
  ]);

  const handleExportarManutencao = async () => {
    try {
      setManutExportando(true);
      const res = await apiCall("exportar_manutencao_ordens_excel", {
        filtros: {
          ...manutFiltros,
          busca: debouncedManutBusca,
        },
      });
      if (res && res.erro) throw new Error(res.erro);
      if (res.url) {
        const a = document.createElement("a");
        a.href = res.url;
        a.download = res.nome || "manutencao_ordens.xlsx";
        document.body.appendChild(a);
        a.click();
        a.remove();
      }
    } catch (e) {
      mostrarToast("Erro ao exportar Manutenção de Ordens: " + e.message, "error");
    } finally {
      setManutExportando(false);
    }
  };

  const handleAbrirModalFiltroFamilia = async () => {
    setModalFamiliaMontado(true);
    setModalFiltroFamiliaAberto(true);
    if (!familiasComponentes3 || familiasComponentes3.length === 0) {
      try {
        const res = await apiCall("obter_familias_componentes_3", {});
        if (res && res.familias) {
          setFamiliasComponentes3(res.familias);
        }
      } catch (err) {
        console.warn("Erro ao buscar famílias de componentes:", err);
      }
    }
  };

  // Aplica filtro digitado no título da coluna no Backend
  const aplicarFiltroColuna = (colKey) => {
    const val = localColInput.trim();
    setColFiltros((prev) => {
      const novo = { ...prev };
      if (val) {
        novo[colKey] = val;
      } else {
        delete novo[colKey];
      }
      return novo;
    });
    setActiveColMenu(null);
  };

  const limparFiltroColuna = (colKey) => {
    setColFiltros((prev) => {
      const novo = { ...prev };
      delete novo[colKey];
      return novo;
    });
    setActiveColMenu(null);
  };

  // Roteamento da Sidebar
  const handleNavegar = (tela) => {
    if (tela === "matriz") {
      abrirMatrizFaltantes();
    } else if (tela === "resumo") {
      abrirResumoPedido(filtroPedido);
    } else {
      setTelaAtiva(tela);
    }
  };

  const handleRecarregarGlobal = async () => {
    await carregarDados(true, 0, true);
    if (telaAtiva === "faltantes") {
      await carregarFaltantes(false);
    } else if (telaAtiva === "manutencao") {
      await carregarManutencaoOrdens(true, 0, true);
    } else if (telaAtiva === "detalhes" && itemSelecionado) {
      await carregarDetalhes(itemSelecionado);
    } else if (
      telaAtiva === "resumo" &&
      (resumoPedidoInput || (resumoItemEscopo && resumoItemEscopo !== "TODOS"))
    ) {
      await carregarResumoPedido(resumoPedidoInput, resumoItemEscopo);
    }
  };

  return (
    <div className="min-h-screen lg:h-screen lg:max-h-screen w-full max-w-full overflow-x-hidden lg:overflow-hidden flex flex-col lg:flex-row bg-[#F8F8F8] text-[#1A1A1A] font-sans">
      <a href="#conteudo-principal" className="skip-link">
        Pular para o conteúdo principal
      </a>

      {/* SIDEBAR FIXA E PERSISTENTE (DESKTOP COLAPSÁVEL + DRAWER MOBILE) */}
      <Sidebar
        telaAtiva={telaAtiva}
        onNavegar={handleNavegar}
        pedidosSimuladosAtivos={pedidosSimuladosAtivos}
        onAbrirSimulador={abrirModalSimulador}
        onLimparSimulacao={handleLimparSimulacao}
        onRecarregar={handleRecarregarGlobal}
        onExportarExcel={
          telaAtiva === "manutencao"
            ? handleExportarManutencao
            : telaAtiva === "faltantes"
            ? handleExportarFaltantes
            : telaAtiva === "matriz"
            ? handleExportarMatrizExcel
            : handleExportarExcel
        }
        loading={loading || manutCarregando}
        exportando={exportando || manutExportando}
        sessionId={sessionId}
        dataCarregamento={dataCarga}
        dataOc={dataOc}
        snapshotNome={snapshotNome}
        colapsada={sidebarColapsada}
        onToggleColapso={toggleSidebarColapso}
        menuMobileAberto={menuMobileAberto}
        onFecharMobile={() => setMenuMobileAberto(false)}
      />

      {/* COLUNA PRINCIPAL */}
      <div className="flex-1 min-w-0 flex flex-col min-h-0 overflow-x-hidden lg:overflow-hidden">
        {/* Barra móvel compacta (< 1024px) */}
        <div className="lg:hidden flex items-center justify-between gap-3 px-4 py-2 bg-white border-b border-[#EAEAEA] shrink-0">
          <div className="flex items-center gap-2.5 min-w-0">
            <button
              type="button"
              onClick={() => setMenuMobileAberto(true)}
              aria-label="Abrir menu de navegação"
              aria-expanded={menuMobileAberto}
              className="min-h-[44px] min-w-[44px] -ml-2 flex items-center justify-center rounded-xs text-[#1A1A1A] hover:bg-[#F2F2F2] transition-colors cursor-pointer shrink-0"
            >
              <Icon name="menu" className="w-5 h-5" />
            </button>
            <img
              src={logoLider}
              alt="Líder Design"
              width={88}
              height={24}
              className="h-5 w-auto brightness-50 contrast-125 shrink-0"
            />
            <span className="text-xs font-medium text-[#757575] truncate">
              • {TITULOS_TELA[telaAtiva] || "Ver Estoque"}
            </span>
          </div>
        </div>

        {/* ÁREA PRINCIPAL DA APLICAÇÃO */}
        {telaAtiva === "disponibilidade" && (
          <DisponibilidadeEstoque
            metricas={metricas}
            filtroLocal={filtroLocal}
            setFiltroLocal={setFiltroLocal}
            locaisProducao={locaisProducao}
            filtroPedido={filtroPedido}
            setFiltroPedido={setFiltroPedido}
            filtroCodigo={filtroCodigo}
            setFiltroCodigo={setFiltroCodigo}
            filtroTipoData={filtroTipoData}
            setFiltroTipoData={setFiltroTipoData}
            filtroDataInicio={filtroDataInicio}
            setFiltroDataInicio={setFiltroDataInicio}
            filtroDataFim={filtroDataFim}
            setFiltroDataFim={setFiltroDataFim}
            filtro2030={filtro2030}
            setFiltro2030={setFiltro2030}
            filtroBaixa={filtroBaixa}
            setFiltroBaixa={setFiltroBaixa}
            filtroTipo={filtroTipo}
            setFiltroTipo={setFiltroTipo}
            filtroStatus={filtroStatus}
            setFiltroStatus={setFiltroStatus}
            filtroApenasSimulados={filtroApenasSimulados}
            setFiltroApenasSimulados={setFiltroApenasSimulados}
            filtroTodasOps={filtroTodasOps}
            setFiltroTodasOps={setFiltroTodasOps}
            filtroEscopoAbatimento={filtroEscopoAbatimento}
            setFiltroEscopoAbatimento={setFiltroEscopoAbatimento}
            temFiltrosAtivos={temFiltrosAtivos}
            limparFiltros={limparFiltros}
            pedidosSimuladosAtivos={pedidosSimuladosAtivos}
            handleRemoverPedidoSimulado={handleRemoverPedidoSimulado}
            colFiltros={colFiltros}
            limparFiltroColuna={limparFiltroColuna}
            aplicarFiltroColuna={aplicarFiltroColuna}
            activeColMenu={activeColMenu}
            setActiveColMenu={setActiveColMenu}
            localColInput={localColInput}
            setLocalColInput={setLocalColInput}
            scrollContainerRef={scrollContainerRef}
            handleScrollContainer={handleScrollContainer}
            tableId={tableId}
            itens={itens}
            loading={loading}
            loadingMsg={loadingMsg}
            loadingMore={loadingMore}
            hasMore={hasMore}
            sentinelRef={sentinelRef}
            totalRegistros={totalRegistros}
            onAbrirDetalhes={abrirDetalhes}
            onAbrirResumoPedido={abrirResumoPedido}
            onAbrirSimulador={abrirModalSimulador}
            onAbrirModalFiltroLocal={handleAbrirModalFiltroLocal}
            filtroFamilias={filtroFamilias}
            setFiltroFamilias={setFiltroFamilias}
            familiasDisponiveis={familiasComponentes3}
            onAbrirModalFiltroFamilia={handleAbrirModalFiltroFamilia}
            filtroLocaisComponente={filtroLocaisComponente}
            setFiltroLocaisComponente={setFiltroLocaisComponente}
            onAbrirModalFiltroLocalComponente={handleAbrirModalFiltroLocalComponente}
            onAbrirFaltantes={() => setTelaAtiva("faltantes")}
          />
        )}

        <Suspense fallback={<CarregandoTela />}>
          {telaAtiva === "faltantes" && (
            <ResumoFaltantes
              dados={faltantesDados}
              carregando={carregandoFaltantes}
              erro={erroFaltantes}
              exportando={exportandoFaltantes}
              aba={abaFaltantes}
              setAba={setAbaFaltantes}
              visao={visaoFaltantes}
              setVisao={setVisaoFaltantes}
              filtroTodasOps={filtroTodasOps}
              setFiltroTodasOps={setFiltroTodasOps}
              filtroEscopoAbatimento={filtroEscopoAbatimento}
              setFiltroEscopoAbatimento={setFiltroEscopoAbatimento}
              onRecarregar={() => carregarFaltantes(true)}
              onExportar={handleExportarFaltantes}
              onAbrirDetalhes={abrirDetalhes}
              onAbrirResumoPedido={abrirResumoPedido}
              onVoltar={() => setTelaAtiva("disponibilidade")}
              filtroLocal={filtroLocal}
              setFiltroLocal={setFiltroLocal}
              filtroFamilias={filtroFamilias}
              setFiltroFamilias={setFiltroFamilias}
              filtroLocaisComponente={filtroLocaisComponente}
              setFiltroLocaisComponente={setFiltroLocaisComponente}
              filtroPedido={filtroPedido}
              setFiltroPedido={setFiltroPedido}
              filtroCodigo={filtroCodigo}
              setFiltroCodigo={setFiltroCodigo}
              filtroBaixa={filtroBaixa}
              setFiltroBaixa={setFiltroBaixa}
              filtroTipoData={filtroTipoData}
              setFiltroTipoData={setFiltroTipoData}
              filtroDataInicio={filtroDataInicio}
              setFiltroDataInicio={setFiltroDataInicio}
              filtroDataFim={filtroDataFim}
              setFiltroDataFim={setFiltroDataFim}
              filtro2030={filtro2030}
              setFiltro2030={setFiltro2030}
              onAbrirModalFiltroLocal={handleAbrirModalFiltroLocal}
              onAbrirModalFiltroFamilia={handleAbrirModalFiltroFamilia}
              onAbrirModalFiltroLocalComponente={handleAbrirModalFiltroLocalComponente}
              limparFiltros={limparFiltros}
              temFiltrosAtivos={temFiltrosAtivos}
            />
          )}

          {telaAtiva === "matriz" && (
            <MatrizFaltasProduzidos
              matrizDados={matrizDados}
              carregandoMatriz={carregandoMatriz}
              erroMatriz={erroMatriz}
              opcoesMatriz={opcoesMatriz}
              matrizMenuAberto={matrizMenuAberto}
              setMatrizMenuAberto={setMatrizMenuAberto}
              matrizLocaisPaiSel={matrizLocaisPaiSel}
              setMatrizLocaisPaiSel={setMatrizLocaisPaiSel}
              toggleLocalPaiMatriz={toggleLocalPaiMatriz}
              matrizLocaisCompSel={matrizLocaisCompSel}
              setMatrizLocaisCompSel={setMatrizLocaisCompSel}
              toggleLocalCompMatriz={toggleLocalCompMatriz}
              matrizBuscaLocalPai={matrizBuscaLocalPai}
              setMatrizBuscaLocalPai={setMatrizBuscaLocalPai}
              matrizBuscaLocalComp={matrizBuscaLocalComp}
              setMatrizBuscaLocalComp={setMatrizBuscaLocalComp}
              matrizEscopoAbatimento={matrizEscopoAbatimento}
              setMatrizEscopoAbatimento={setMatrizEscopoAbatimento}
              matrizBaixa={matrizBaixa}
              setMatrizBaixa={setMatrizBaixa}
              matrizTipoData={matrizTipoData}
              setMatrizTipoData={setMatrizTipoData}
              matrizDataInicio={matrizDataInicio}
              setMatrizDataInicio={setMatrizDataInicio}
              matrizDataFim={matrizDataFim}
              setMatrizDataFim={setMatrizDataFim}
              matrizBuscaItem={matrizBuscaItem}
              setMatrizBuscaItem={setMatrizBuscaItem}
              gruposExpandidos={gruposExpandidos}
              setGruposExpandidos={setGruposExpandidos}
              exportandoMatriz={exportandoMatriz}
              carregarMatrizFaltantes={carregarMatrizFaltantes}
              handleExportarMatrizExcel={handleExportarMatrizExcel}
              onVoltar={() => setTelaAtiva("disponibilidade")}
            />
          )}

          {telaAtiva === "resumo" && (
            <ResumoPedido
              resumoDados={resumoDados}
              carregandoResumo={carregandoResumo}
              erroResumo={erroResumo}
              resumoPedidoInput={resumoPedidoInput}
              setResumoPedidoInput={setResumoPedidoInput}
              resumoItemEscopo={resumoItemEscopo}
              resumoBaixa={resumoBaixa}
              setResumoBaixa={setResumoBaixa}
              resumoTipo={resumoTipo}
              setResumoTipo={setResumoTipo}
              abaResumo={abaResumo}
              setAbaResumo={setAbaResumo}
              carregarResumoPedido={carregarResumoPedido}
              onVoltar={() => setTelaAtiva("disponibilidade")}
            />
          )}

          {telaAtiva === "detalhes" && (
            <DetalhamentoInsumos
              itemSelecionado={itemSelecionado}
              detalhesItem={detalhesItem}
              carregandoDetalhes={carregandoDetalhes}
              abaDetalhe={abaDetalhe}
              setAbaDetalhe={setAbaDetalhe}
              modalBaixa={modalBaixa}
              setModalBaixa={setModalBaixa}
              modalTipo={modalTipo}
              setModalTipo={setModalTipo}
              filtroTodasOps={filtroTodasOps}
              filtroEscopoAbatimento={filtroEscopoAbatimento}
              carregarDetalhes={carregarDetalhes}
              onAbrirResumoPedido={abrirResumoPedido}
              onVoltar={() => setTelaAtiva("disponibilidade")}
            />
          )}

          {telaAtiva === "manutencao" && (
            <ManutencaoOrdens
              itens={manutItens}
              totalRegistros={manutTotalRegistros}
              page={manutPage}
              pageSize={manutPageSize}
              metricas={manutMetricas}
              dataReferencia={manutDataReferencia}
              locaisPadrao={manutLocaisPadrao}
              filtros={manutFiltros}
              setFiltros={setManutFiltros}
              onLimparFiltros={() => setManutFiltros(MANUT_FILTROS_INICIAIS)}
              carregando={manutCarregando}
              carregandoMais={manutCarregandoMais}
              erro={manutErro}
              exportando={manutExportando}
              onRecarregar={() => carregarManutencaoOrdens(true, 0, true)}
              onExportar={handleExportarManutencao}
              onCarregarMais={() => carregarManutencaoOrdens(false, manutPage + 1, false)}
              onAbrirModalFiltroLocal={handleAbrirModalFiltroLocalManut}
              onAbrirConfigFabricas={() => setTelaAtiva("manutencao_config")}
              configResumo={manutConfigResumo}
              mostrarToast={mostrarToast}
            />
          )}

          {telaAtiva === "manutencao_config" && (
            <ConfiguracaoFabricas
              onVoltar={() => setTelaAtiva("manutencao")}
              onConfigSalva={(dados) => {
                if (dados?.resumo) setManutConfigResumo(dados.resumo);
                setTelaAtiva("manutencao");
                carregarManutencaoOrdens(true, 0, false);
              }}
              mostrarToast={mostrarToast}
            />
          )}
        </Suspense>
      </div>

      {/* MODAL NATIVO <dialog> DO SIMULADOR DE PEDIDOS (INTRANET) */}
      <Suspense fallback={null}>
        {simuladorMontado && (
          <SimuladorModal
            aberto={simuladorAberto}
            dialogRef={simDialogRef}
            dialogTitleId={simDialogTitleId}
            titleId={simDialogTitleId}
            userFieldId={userFieldId}
            passFieldId={passFieldId}
            intranetUsuario={intranetUsuario}
            setIntranetUsuario={setIntranetUsuario}
            intranetSenha={intranetSenha}
            setIntranetSenha={setIntranetSenha}
            mostrarSenha={mostrarSenha}
            setMostrarSenha={setMostrarSenha}
            linhasSimulador={linhasSimulador}
            onAdicionarLinha={adicionarLinhaPedido}
            adicionarLinhaPedido={adicionarLinhaPedido}
            onRemoverLinha={removerLinhaPedido}
            removerLinhaPedido={removerLinhaPedido}
            onAtualizarLinha={atualizarLinhaPedido}
            atualizarLinhaPedido={atualizarLinhaPedido}
            onConfirmarSimulacao={handleConfirmarSimulacao}
            handleConfirmarSimulacao={handleConfirmarSimulacao}
            onFecharModal={fecharModalSimulador}
            fecharModalSimulador={fecharModalSimulador}
            simulando={simulando}
            erroSimulador={erroSimulador}
            avisoSimulador={avisoSimulador}
            pedidosSimuladosAtivos={pedidosSimuladosAtivos}
            onRemoverPedidoSimulado={handleRemoverPedidoSimulado}
            handleRemoverPedidoSimulado={handleRemoverPedidoSimulado}
            onLimparSimulacao={handleLimparSimulacao}
            handleLimparSimulacao={handleLimparSimulacao}
          />
        )}

        {/* MODAL DE FILTRO DE FÁBRICAS E LOCAIS DE PRODUÇÃO (LÍDER DESIGN) */}
        {modalLocalMontado && (
          <ModalFiltroFabricaLocal
            aberto={modalFiltroLocalAberto}
            onFechar={() => setModalFiltroLocalAberto(false)}
            locaisDisponiveis={
              modalLocalAlvo === "manutencao"
                ? manutLocaisDisponiveis
                : modalLocalAlvo === "componente"
                ? locaisComponentesP
                : locaisProducao
            }
            divisaoFabricas={
              modalLocalAlvo === "manutencao"
                ? manutDivisaoFabricas || divisaoFabricas
                : divisaoFabricas
            }
            locaisSelecionados={
              modalLocalAlvo === "manutencao"
                ? manutFiltros.local_producao === null
                  ? manutLocaisPadrao
                  : manutFiltros.local_producao || []
                : modalLocalAlvo === "componente"
                ? filtroLocaisComponente
                : filtroLocal
            }
            titulo={
              modalLocalAlvo === "componente"
                ? "Filtrar por Fábrica do Componente"
                : "Fábricas e Locais de Produção"
            }
            badge={modalLocalAlvo === "componente" ? "Produzidos (P)" : ""}
            subtitulo={
              modalLocalAlvo === "componente"
                ? "Recalcula e avalia a disponibilidade exclusivamente para os componentes produzidos (Tipo P) das fábricas/locais selecionados."
                : ""
            }
            kicker={
              modalLocalAlvo === "componente"
                ? "Líder Design • Componentes Produzidos (Tipo P)"
                : "Líder Design • Centros Industriais"
            }
            placeholderBusca={
              modalLocalAlvo === "componente"
                ? "Buscar fábrica ou local do componente (ex: CADEIRAS, METALURGIA, VIDRACARIA)..."
                : "Buscar diretamente locais de produção ou fábricas..."
            }
            onAplicar={(novosLocais) => {
              if (modalLocalAlvo === "manutencao") {
                setManutFiltros((prev) => ({
                  ...prev,
                  local_producao: novosLocais,
                  todos_locais: Array.isArray(novosLocais) && novosLocais.length === 0,
                }));
              } else if (modalLocalAlvo === "componente") {
                setFiltroLocaisComponente(novosLocais);
              } else {
                setFiltroLocal(novosLocais);
              }
            }}
          />
        )}

        {/* MODAL DE FILTRO DE FAMÍLIAS DE COMPONENTES (ITENS INICIADOS EM 3) */}
        {modalFamiliaMontado && (
          <ModalFiltroFamiliaComponente
            aberto={modalFiltroFamiliaAberto}
            onFechar={() => setModalFiltroFamiliaAberto(false)}
            familiasDisponiveis={familiasComponentes3}
            familiasSelecionadas={filtroFamilias}
            onAplicar={(novasFamilias) => setFiltroFamilias(novasFamilias)}
          />
        )}
      </Suspense>

      <Toast toast={toast} onClose={() => setToast(null)} />
    </div>
  );
}
