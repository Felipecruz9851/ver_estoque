"""Motor de avaliação multinível da rotina de Manutenção de Ordens (Fábricas de Componentes).

Avalia ordem a ordem se a data de entrega atual pode ser postergada, mantida,
se está crítica (atrasando a cadeia) ou sem demanda ativa, propagando datas
limites teóricas top-down ao longo de toda a árvore de estruturas (`cons` Tipo 'P'),
descontando estoque físico válido (Situação L sem TERCEIROS) em FIFO e
utilizando os prazos nominais de produção de `backend/prazos_producao.py`.
"""

from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import date, datetime
import re
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import numpy as np
import pandas as pd
import polars as pl

if __package__:
    from . import calculo, comportamento_fabricas, prazos_producao, scraper, settings
else:
    import calculo
    import comportamento_fabricas
    import prazos_producao
    import scraper
    import settings

_PEDIDOS_IGNORADOS_INT = getattr(settings, "PEDIDOS_DESCONSIDERADOS_INT", frozenset({0, 100, 1000}))
_MARGEM_EXPEDICAO_DIAS = int(getattr(settings, "MARGEM_EXPEDICAO_DIAS", 1))
_FABRICAS_COMPONENTES_PADRAO = frozenset(
    getattr(
        settings,
        "FABRICAS_COMPONENTES_PADRAO",
        frozenset({"UNILIDER COMPONENTES", "ESTOFADOS COMPONENTES", "SALA DE JANTAR"}),
    )
)
_EPS = 1e-6


def _normalizar_ordem(valor: Any) -> str:
    s = str(valor or "").strip().removesuffix(".0")
    if not s or s.lower() in ("nan", "none", "nat"):
        return ""
    digits = re.sub(r"[^\d]", "", s)
    return str(int(digits)) if digits else s


def _normalizar_pedido(valor: Any) -> str:
    ped = scraper.normalizar_numero_pedido(valor)
    if not ped:
        return ""
    try:
        if int(ped) in _PEDIDOS_IGNORADOS_INT:
            return ""
    except ValueError:
        pass
    return ped


def _parse_data_date(valor: Any) -> Optional[date]:
    if valor is None:
        return None
    if isinstance(valor, float) and np.isnan(valor):
        return None
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    if isinstance(valor, pd.Timestamp):
        return None if pd.isna(valor) else valor.date()

    s = str(valor).strip().rstrip(".")
    if not s or s.lower() in ("nan", "nat", "none", "0"):
        return None

    m_br = re.match(r"^(\d{2})/(\d{2})/(\d{4})", s)
    if m_br:
        try:
            return date(int(m_br.group(3)), int(m_br.group(2)), int(m_br.group(1)))
        except ValueError:
            return None

    m_iso = re.match(r"^(\d{4})-(\d{2})-(\d{2})", s)
    if m_iso:
        try:
            return date(int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3)))
        except ValueError:
            return None

    dig = re.sub(r"[^\d]", "", s)
    if len(dig) == 8:
        try:
            return date(int(dig[4:8]), int(dig[2:4]), int(dig[:2]))
        except ValueError:
            return None

    dt = pd.to_datetime(s, errors="coerce", dayfirst=True)
    return None if pd.isna(dt) else dt.date()


def _fmt_br(dt: Optional[date]) -> str:
    return dt.strftime("%d/%m/%Y") if dt is not None else ""


def _fmt_iso(dt: Optional[date]) -> str:
    return dt.isoformat() if dt is not None else ""


class _CalendarioFabril:
    """Calendário fabril memoizado sobre `numpy.busday_offset` / `numpy.busday_count`."""

    def __init__(self, feriados: Sequence[str]):
        self._holidays = sorted({str(f).strip() for f in feriados if str(f).strip()})
        self._cache_sub: Dict[Tuple[str, int], date] = {}
        self._cache_add: Dict[Tuple[str, int], date] = {}
        self._cache_cnt: Dict[Tuple[str, str], int] = {}

    def subtrair_du(self, dt: date, dias: int) -> date:
        d = max(0, int(dias))
        if d == 0:
            return dt
        key = (dt.isoformat(), d)
        res = self._cache_sub.get(key)
        if res is None:
            out = np.busday_offset(key[0], -d, roll="backward", holidays=self._holidays)
            res = date.fromisoformat(str(out))
            self._cache_sub[key] = res
        return res

    def somar_du(self, dt: date, dias: int) -> date:
        d = max(0, int(dias))
        if d == 0:
            return dt
        key = (dt.isoformat(), d)
        res = self._cache_add.get(key)
        if res is None:
            out = np.busday_offset(key[0], d, roll="forward", holidays=self._holidays)
            res = date.fromisoformat(str(out))
            self._cache_add[key] = res
        return res

    def contar_du(self, dt_ini: date, dt_fim: date) -> int:
        if dt_ini == dt_fim:
            return 0
        key = (dt_ini.isoformat(), dt_fim.isoformat())
        res = self._cache_cnt.get(key)
        if res is None:
            if dt_ini <= dt_fim:
                res = int(np.busday_count(key[0], key[1], holidays=self._holidays))
            else:
                res = -int(np.busday_count(key[1], key[0], holidays=self._holidays))
            self._cache_cnt[key] = res
        return res


@dataclass
class _OrdemNorm:
    ordem: str
    item: str
    descricao: str
    fabrica: str
    fabrica_grupo: str
    pedido_op: str
    cliente: str
    representante: str
    saldo: float
    data_abertura: Optional[date]
    data_entrega: Optional[date]
    entrega_pedido: Optional[date]
    eh_2030: bool


@dataclass
class _FatiaPropagavel:
    qtd: float
    data_alvo_pronto: date
    origem_ancora: str
    origem_2030: bool
    cadeia_pendente: bool
    trilha: Tuple[Dict[str, Any], ...] = ()
    raiz_pedido: str = ""
    raiz_entrega_pedido: Optional[date] = None
    op_consumidora: str = ""
    item_consumidor: str = ""
    fabrica_consumidora: str = ""
    lt_consumidor_du: int = 0
    regra_prazo_consumidor: str = ""
    prazo_pendente_consumidor: bool = False
    prazo_expedicao: int = 0
    data_abertura_alvo: Optional[date] = None
    raiz_atrasada: bool = False
    modo_programacao_elo: str = "sequencial"
    adotou_abertura_pai: bool = False
    offset_du_aplicado: int = 0


def _aplicar_offset_du(cal: _CalendarioFabril, dt: date, offset_du: int) -> date:
    if offset_du > 0:
        return cal.subtrair_du(dt, offset_du)
    if offset_du < 0:
        return cal.somar_du(dt, -offset_du)
    return dt


def _clonar_fatia_qtd(nec: _FatiaPropagavel, qtd: float) -> _FatiaPropagavel:
    return _FatiaPropagavel(
        qtd=qtd,
        data_alvo_pronto=nec.data_alvo_pronto,
        origem_ancora=nec.origem_ancora,
        origem_2030=nec.origem_2030,
        cadeia_pendente=nec.cadeia_pendente,
        trilha=nec.trilha,
        raiz_pedido=nec.raiz_pedido,
        raiz_entrega_pedido=nec.raiz_entrega_pedido,
        op_consumidora=nec.op_consumidora,
        item_consumidor=nec.item_consumidor,
        fabrica_consumidora=nec.fabrica_consumidora,
        lt_consumidor_du=nec.lt_consumidor_du,
        regra_prazo_consumidor=nec.regra_prazo_consumidor,
        prazo_pendente_consumidor=nec.prazo_pendente_consumidor,
        prazo_expedicao=nec.prazo_expedicao,
        data_abertura_alvo=nec.data_abertura_alvo,
        raiz_atrasada=nec.raiz_atrasada,
        modo_programacao_elo=nec.modo_programacao_elo,
        adotou_abertura_pai=nec.adotou_abertura_pai,
        offset_du_aplicado=nec.offset_du_aplicado,
    )


def _construir_mapa_fabricas(divisao_fabricas: Optional[Dict[str, Any]]) -> Dict[str, str]:
    if not divisao_fabricas:
        return {}
    mapa: Dict[str, str] = {}
    for row in divisao_fabricas.get("dados") or []:
        loc = prazos_producao.normalizar_local_producao(row.get("Local"))
        fab = str(row.get("Fabrica") or "").strip().upper()
        if loc and fab:
            mapa[loc] = fab
    return mapa


def _normalizar_ordens(raw_ordens: Any, loc_to_fab: Dict[str, str]) -> List[_OrdemNorm]:
    if raw_ordens is None:
        return []
    df = raw_ordens.to_pandas() if isinstance(raw_ordens, pl.DataFrame) else raw_ordens.copy()
    if df.empty or "Ordem" not in df.columns or "Item" not in df.columns:
        return []

    df["_saldo"] = calculo.parse_numero_br_series(df.get("Saldo", pd.Series(dtype=float)))
    df = df[df["_saldo"] > _EPS].copy()
    if df.empty:
        return []

    ordens_list: List[_OrdemNorm] = []
    vistas: Set[str] = set()
    for rec in df.to_dict("records"):
        op = _normalizar_ordem(rec.get("Ordem"))
        it = scraper.normalizar_cod_item(rec.get("Item"))
        if not op or not it or op in vistas:
            continue
        vistas.add(op)

        fab = prazos_producao.normalizar_local_producao(rec.get("Fábrica"))
        fab_grupo = loc_to_fab.get(fab, "OUTROS")
        ped = _normalizar_pedido(rec.get("Pedido"))
        cli = str(rec.get("Cliente") or "").strip().rstrip(" .")
        if cli in ("", ".", "0", "None", "nan"):
            cli = ""
        rep = str(rec.get("Representante") or "").strip().rstrip(".")
        if rep in ("", ".", "None", "nan"):
            rep = ""
        desc = str(rec.get("Descrição do Item") or "").strip().rstrip(" .")
        if desc in ("", ".", "None", "nan"):
            desc = ""

        dt_ab = _parse_data_date(rec.get("Data Abertura"))
        dt_en = _parse_data_date(rec.get("Data Entrega"))
        dt_ep = _parse_data_date(rec.get("Entrega Pedido"))
        eh_2030 = bool((dt_en and dt_en.year == 2030) or (dt_ab and dt_ab.year == 2030))

        ordens_list.append(
            _OrdemNorm(
                ordem=op,
                item=it,
                descricao=desc,
                fabrica=fab,
                fabrica_grupo=fab_grupo,
                pedido_op=ped,
                cliente=cli,
                representante=rep,
                saldo=round(float(rec["_saldo"]), 2),
                data_abertura=dt_ab,
                data_entrega=dt_en,
                entrega_pedido=dt_ep,
                eh_2030=eh_2030,
            )
        )
    return ordens_list


def _normalizar_consumo_p(raw_cons: Any) -> Dict[str, List[Tuple[str, float]]]:
    """Retorna {item_filho: [(op_consumidora, consumo_total), ...]} apenas para Tipo == 'P'."""
    if raw_cons is None:
        return {}
    df = raw_cons.to_pandas() if isinstance(raw_cons, pl.DataFrame) else raw_cons.copy()
    if df.empty or "Item" not in df.columns or "OP" not in df.columns:
        return {}

    if "Tipo" in df.columns:
        df = df[df["Tipo"].astype(str).str.strip().str.upper() == "P"].copy()
    if df.empty:
        return {}

    df["_item"] = df["Item"].apply(scraper.normalizar_cod_item)
    df["_op"] = df["OP"].apply(_normalizar_ordem)
    df["_cons"] = calculo.parse_numero_br_series(df.get("Consumo", pd.Series(dtype=float)))
    df = df[(df["_item"] != "") & (df["_op"] != "") & (df["_cons"] > _EPS)]
    if df.empty:
        return {}

    agrup = df.groupby(["_item", "_op"], as_index=False)["_cons"].sum()
    cons_por_item: Dict[str, List[Tuple[str, float]]] = defaultdict(list)
    for it, op, qtd in zip(agrup["_item"], agrup["_op"], agrup["_cons"]):
        cons_por_item[it].append((op, round(float(qtd), 4)))
    return cons_por_item


def _normalizar_estoque_valido(raw_estoque: Any) -> Dict[str, float]:
    """Soma saldo de estoque físico válido (Situação L, excluindo TERCEIROS) por item."""
    est_val = calculo.filtrar_estoque_valido(raw_estoque)
    if est_val is None or est_val.empty or "Item" not in est_val.columns or "Qtde." not in est_val.columns:
        return {}
    itens = est_val["Item"].apply(scraper.normalizar_cod_item)
    qtds = calculo.parse_numero_br_series(est_val["Qtde."])
    soma = qtds.groupby(itens).sum().round(2)
    return {str(k): round(float(v), 2) for k, v in soma.to_dict().items() if k and float(v) > _EPS}


def _ordenacao_topologica_itens(
    itens_todos: Set[str],
    ordens_por_num: Dict[str, _OrdemNorm],
    cons_por_item: Dict[str, List[Tuple[str, float]]],
) -> Tuple[List[str], Dict[str, int]]:
    """Ordenação topológica (Kahn) sobre o grafo dirigido `item_pai -> item_filho`."""
    adj: Dict[str, Set[str]] = defaultdict(set)
    in_deg: Dict[str, int] = {it: 0 for it in itens_todos}

    for item_filho, lista_cons in cons_por_item.items():
        for op_pai, _ in lista_cons:
            ord_pai = ordens_por_num.get(op_pai)
            if ord_pai is None:
                continue
            item_pai = ord_pai.item
            if item_pai == item_filho:
                continue
            if item_filho not in adj[item_pai]:
                adj[item_pai].add(item_filho)
                in_deg[item_filho] = in_deg.get(item_filho, 0) + 1
                in_deg.setdefault(item_pai, 0)

    q: deque = deque([it for it, deg in in_deg.items() if deg == 0])
    nivel: Dict[str, int] = {it: 0 for it in q}
    ordem_topo: List[str] = []

    while q:
        u = q.popleft()
        ordem_topo.append(u)
        nu = nivel.get(u, 0)
        for v in adj.get(u, ()):
            if nivel.get(v, 0) < nu + 1:
                nivel[v] = nu + 1
            in_deg[v] -= 1
            if in_deg[v] == 0:
                q.append(v)

    # Proteção contra eventuais ciclos cadastrais na estrutura
    if len(ordem_topo) < len(in_deg):
        max_niv = max(nivel.values(), default=0) + 1
        restantes = sorted(it for it in in_deg if it not in nivel)
        for it in restantes:
            nivel[it] = max_niv
            ordem_topo.append(it)

    return ordem_topo, nivel


def avaliar_manutencao_ordens(
    raw_ordens: Any,
    raw_cons: Any,
    raw_estoque: Any,
    divisao_fabricas: Optional[Dict[str, Any]] = None,
    data_referencia: Optional[date] = None,
    config_fabricas: Optional[Dict[str, comportamento_fabricas.ConfigComportamentoFabrica]] = None,
) -> Dict[str, Any]:
    """Executa a avaliação completa multinível de manutenção de ordens."""
    data_ref = data_referencia or date.today()
    cal = _CalendarioFabril(prazos_producao.carregar_feriados())
    loc_to_fab = _construir_mapa_fabricas(divisao_fabricas)
    cfg_map = (
        dict(config_fabricas)
        if config_fabricas is not None
        else comportamento_fabricas.carregar_configuracao_fabricas()
    )

    def _get_cfg(fab: str) -> comportamento_fabricas.ConfigComportamentoFabrica:
        fab_n = prazos_producao.normalizar_local_producao(fab)
        return cfg_map.get(fab_n) or comportamento_fabricas.ConfigComportamentoFabrica(fabrica=fab_n)

    ordens_norm = _normalizar_ordens(raw_ordens, loc_to_fab)
    ordens_por_num: Dict[str, _OrdemNorm] = {o.ordem: o for o in ordens_norm}
    ops_por_item: Dict[str, List[_OrdemNorm]] = defaultdict(list)
    for o in ordens_norm:
        ops_por_item[o.item].append(o)

    cons_por_item = _normalizar_consumo_p(raw_cons)
    estoque_fisico = _normalizar_estoque_valido(raw_estoque)
    itens_consumidos: Set[str] = set(cons_por_item.keys())

    itens_todos: Set[str] = set(ops_por_item.keys()) | itens_consumidos
    ordem_topo, nivel_item = _ordenacao_topologica_itens(itens_todos, ordens_por_num, cons_por_item)

    prazo_cache: Dict[Tuple[str, str, str, Optional[date]], prazos_producao.ResultadoPrazo] = {}

    def _get_prazo(
        fabrica: str,
        item: str,
        descricao: str = "",
        data_abertura: Optional[date] = None,
    ) -> prazos_producao.ResultadoPrazo:
        k = (fabrica, item, descricao, data_abertura)
        res = prazo_cache.get(k)
        if res is None:
            res = prazos_producao.consultar_prazo_producao(
                fabrica,
                item,
                descricao_item=descricao,
                data_abertura=data_abertura,
            )
            prazo_cache[k] = res
        return res

    # Estado propagável por OP (fatias ativas em data teórica)
    fatias_propagaveis_op: Dict[str, List[_FatiaPropagavel]] = {}

    # 1. Inicializar âncoras raiz (itens não consumidos por nenhuma OP, ou nós de topo com in_degree == 0)
    # e registrar OPs de componentes sem consumidor aberto como SEM_DEMANDA quando aplicável.
    ordens_avaliadas: Dict[str, Dict[str, Any]] = {}
    fatias_detalhe_op: Dict[str, List[Dict[str, Any]]] = {}
    trilhas_criticas_op: Dict[str, Tuple[Dict[str, Any], ...]] = {}

    def _eh_op_componente_sem_consumo_avaliavel(o: _OrdemNorm) -> bool:
        return (
            o.item not in itens_consumidos
            and o.fabrica_grupo in _FABRICAS_COMPONENTES_PADRAO
            and o.entrega_pedido is None
            and not o.pedido_op
        )

    for it in ordem_topo:
        if it in itens_consumidos:
            continue
        for o in ops_por_item.get(it, ()):
            prazo_o = _get_prazo(o.fabrica, o.item, o.descricao, o.data_abertura)
            cfg_o = _get_cfg(o.fabrica)
            if _eh_op_componente_sem_consumo_avaliavel(o):
                # Ordem de reposição/lote em fábrica de componente sem consumidor aberto
                fatias_propagaveis_op[o.ordem] = []
                est_it = round(float(estoque_fisico.get(o.item, 0.0)), 2)
                ordens_avaliadas[o.ordem] = {
                    "ordem": o.ordem,
                    "item": o.item,
                    "descricao": o.descricao,
                    "fabrica": o.fabrica,
                    "fabrica_grupo": o.fabrica_grupo,
                    "pedido_op": o.pedido_op,
                    "saldo": o.saldo,
                    "estoque_item": est_it,
                    "nivel_estrutura": nivel_item.get(o.item, 0),
                    "data_abertura": _fmt_br(o.data_abertura),
                    "data_abertura_iso": _fmt_iso(o.data_abertura),
                    "data_entrega_atual": _fmt_br(o.data_entrega),
                    "data_entrega_atual_iso": _fmt_iso(o.data_entrega),
                    "entrega_pedido": _fmt_br(o.entrega_pedido),
                    "entrega_pedido_iso": _fmt_iso(o.entrega_pedido),
                    "data_limite_teorica": "",
                    "data_limite_teorica_iso": "",
                    "data_sugerida": "",
                    "data_sugerida_iso": "",
                    "data_abertura_sugerida": "",
                    "data_abertura_sugerida_iso": "",
                    "variacao_dias_uteis": None,
                    "variacao_dias_corridos": None,
                    "status": "SEM_DEMANDA",
                    "em_atraso": bool((not o.eh_2030) and o.data_entrega and (o.data_entrega < data_ref)),
                    "eh_2030": o.eh_2030,
                    "origem_ancora": "sem_consumidor",
                    "origem_2030_cadeia": False,
                    "modo_programacao": cfg_o.modo_programacao,
                    "comportamento_2030_fabrica": cfg_o.comportamento_2030,
                    "adotou_abertura_pai": False,
                    "adotou_abertura_2030": False,
                    "pode_desdobrar": False,
                    "qtd_critica": 0.0,
                    "qtd_postergavel": o.saldo,
                    "qtd_sem_demanda": o.saldo,
                    "proxima_data_fatia": "",
                    "qtd_fatias_ativas": 0,
                    "prazo_proprio_du": prazo_o.prazo_du,
                    "regra_prazo_propria": prazo_o.regra_aplicada,
                    "prazo_proprio_pendente": prazo_o.pendente,
                    "motivo_pendencia_proprio": prazo_o.motivo_pendencia,
                    "cadeia_tem_prazo_pendente": prazo_o.pendente,
                    "gargalo": None,
                }
                fatias_detalhe_op[o.ordem] = [
                    {
                        "tipo": "sobra_sem_demanda",
                        "qtd": o.saldo,
                        "data_limite_teorica": "",
                        "data_sugerida": "",
                        "op_consumidora": "",
                        "item_consumidor": "",
                        "fabrica_consumidora": "",
                        "lt_consumidor_du": 0,
                        "regra_prazo_consumidor": "",
                        "prazo_pendente_consumidor": False,
                        "raiz_op": "",
                        "raiz_item": "",
                        "raiz_pedido": "",
                        "raiz_cliente": "",
                        "raiz_entrega_pedido": "",
                        "prazo_expedicao": 0,
                        "origem_ancora": "sem_consumidor",
                        "origem_2030": False,
                        "modo_programacao": cfg_o.modo_programacao,
                        "adotou_abertura_pai": False,
                    }
                ]
                trilhas_criticas_op[o.ordem] = ()
                continue

            # Âncora Raiz (Nível 0)
            if o.eh_2030:
                data_pronto = data_ref
                data_ab_alvo = data_ref
                raiz_atrasada = True
                origem_ancora = "urgente_2030"
                origem_2030 = True
                prazo_exp = 0
                margem_exp = 0
            elif o.entrega_pedido is not None and o.entrega_pedido.year != 2030:
                prazo_exp = settings.prazo_por_representante(o.representante)
                margem_exp = _MARGEM_EXPEDICAO_DIAS
                data_pronto = cal.subtrair_du(o.entrega_pedido, prazo_exp + margem_exp)
                data_ab_alvo = cal.subtrair_du(data_pronto, prazo_o.prazo_du)
                raiz_atrasada = bool(
                    (o.data_entrega is not None and o.data_entrega < data_ref)
                    or (data_pronto < data_ref)
                )
                origem_ancora = "entrega_pedido"
                origem_2030 = False
            else:
                data_pronto = o.data_entrega if o.data_entrega is not None else data_ref
                data_ab_alvo = cal.subtrair_du(data_pronto, prazo_o.prazo_du)
                raiz_atrasada = bool(
                    (o.data_entrega is not None and o.data_entrega < data_ref)
                    or (data_pronto < data_ref)
                )
                origem_ancora = "lote_estoque"
                origem_2030 = False
                prazo_exp = 0
                margem_exp = 0

            elo_raiz = {
                "nivel": 0,
                "papel": "raiz",
                "ordem": o.ordem,
                "item": o.item,
                "descricao": o.descricao,
                "fabrica": o.fabrica,
                "pedido": o.pedido_op,
                "cliente": o.cliente,
                "entrega_pedido": _fmt_br(o.entrega_pedido),
                "prazo_expedicao": prazo_exp,
                "margem_expedicao": margem_exp,
                "prazo_producao_du": prazo_o.prazo_du,
                "regra_prazo": prazo_o.regra_aplicada,
                "prazo_pendente": prazo_o.pendente,
                "motivo_pendencia": prazo_o.motivo_pendencia,
                "data_alvo_pronto": _fmt_br(data_pronto),
                "data_abertura_teorica": _fmt_br(data_ab_alvo),
                "data_nec_componentes": _fmt_br(data_ab_alvo),
                "origem_ancora": origem_ancora,
                "eh_2030": o.eh_2030,
                "modo_programacao": "raiz",
                "comportamento_2030_aplicado": "prioridade_urgente" if o.eh_2030 else "",
                "raiz_atrasada": raiz_atrasada,
            }
            fatias_propagaveis_op[o.ordem] = [
                _FatiaPropagavel(
                    qtd=o.saldo,
                    data_alvo_pronto=data_pronto,
                    origem_ancora=origem_ancora,
                    origem_2030=origem_2030,
                    cadeia_pendente=prazo_o.pendente,
                    trilha=(elo_raiz,),
                    raiz_pedido=o.pedido_op,
                    raiz_entrega_pedido=o.entrega_pedido,
                    prazo_expedicao=prazo_exp,
                    data_abertura_alvo=data_ab_alvo,
                    raiz_atrasada=raiz_atrasada,
                    modo_programacao_elo="raiz",
                )
            ]

    # 2. Propagação Top-Down nível a nível para todos os itens consumidos
    for it_c in ordem_topo:
        if it_c not in itens_consumidos:
            continue

        ops_prod = list(ops_por_item.get(it_c, ()))
        if not ops_prod:
            continue

        o_ref = ops_prod[0]
        fab_filho = o_ref.fabrica
        cfg_filho = _get_cfg(fab_filho)
        lt_filho = _get_prazo(o_ref.fabrica, o_ref.item, o_ref.descricao, o_ref.data_abertura).prazo_du

        # 2a. Expandir necessidades a partir das OPs consumidoras
        necessidades: List[_FatiaPropagavel] = []
        for op_pai_num, consumo_tot in cons_por_item.get(it_c, ()):
            ord_pai = ordens_por_num.get(op_pai_num)
            if ord_pai is None:
                continue

            fatias_pai = fatias_propagaveis_op.get(op_pai_num)
            prazo_pai = _get_prazo(ord_pai.fabrica, ord_pai.item, ord_pai.descricao, ord_pai.data_abertura)
            cfg_pai = _get_cfg(ord_pai.fabrica)
            if fatias_pai is None:
                # Fallback defensivo caso ciclo tenha impedido visita prévia do pai
                dt_fb = data_ref if ord_pai.eh_2030 else (ord_pai.data_entrega or data_ref)
                ab_fb = dt_fb if ord_pai.eh_2030 else cal.subtrair_du(dt_fb, prazo_pai.prazo_du)
                raiz_atr_fb = bool(
                    ord_pai.eh_2030
                    or (ord_pai.data_entrega is not None and ord_pai.data_entrega < data_ref)
                    or (dt_fb < data_ref)
                )
                fatias_pai = [
                    _FatiaPropagavel(
                        qtd=ord_pai.saldo,
                        data_alvo_pronto=dt_fb,
                        origem_ancora="urgente_2030" if ord_pai.eh_2030 else "lote_estoque",
                        origem_2030=ord_pai.eh_2030,
                        cadeia_pendente=prazo_pai.pendente,
                        trilha=(),
                        data_abertura_alvo=ab_fb,
                        raiz_atrasada=raiz_atr_fb,
                        modo_programacao_elo=cfg_pai.modo_programacao,
                    )
                ]

            if not fatias_pai:
                # Consumidor está 100% SEM_DEMANDA -> não gera necessidade ativa
                continue

            denom = ord_pai.saldo if ord_pai.saldo > _EPS else sum(f.qtd for f in fatias_pai)
            if denom <= _EPS:
                continue

            for f_pai in fatias_pai:
                peso = min(1.0, f_pai.qtd / denom)
                qtd_nec = round(consumo_tot * peso, 4)
                if qtd_nec <= _EPS:
                    continue

                ab_teor_pai = (
                    f_pai.data_abertura_alvo
                    if f_pai.data_abertura_alvo is not None
                    else cal.subtrair_du(f_pai.data_alvo_pronto, prazo_pai.prazo_du)
                )

                if f_pai.origem_2030:
                    pai_2030_urgente = True
                    ab_efetiva_pai = data_ref
                    pai_adotou_2030 = False
                elif ord_pai.eh_2030:
                    if cfg_pai.comportamento_2030 == "adotar_abertura_pai" and not f_pai.raiz_atrasada:
                        pai_2030_urgente = False
                        ab_efetiva_pai = ab_teor_pai
                        pai_adotou_2030 = True
                    else:
                        pai_2030_urgente = True
                        ab_efetiva_pai = min(data_ref, ab_teor_pai)
                        pai_adotou_2030 = False
                else:
                    pai_2030_urgente = False
                    ab_efetiva_pai = ab_teor_pai
                    pai_adotou_2030 = False

                eh_paralela = cfg_filho.eh_paralela_para(ord_pai.fabrica)
                offset_du = int(cfg_filho.offset_dias_uteis)
                if pai_2030_urgente:
                    dt_alvo_filho = ab_efetiva_pai
                    dt_ab_filho = cal.subtrair_du(dt_alvo_filho, lt_filho)
                    modo_elo = "paralela" if eh_paralela else "sequencial"
                    adotou_ab_pai = False
                elif eh_paralela:
                    limite_fim_pai = _aplicar_offset_du(cal, f_pai.data_alvo_pronto, offset_du)
                    ab_max_caber = cal.subtrair_du(limite_fim_pai, lt_filho)
                    dt_ab_filho = min(ab_efetiva_pai, ab_max_caber)
                    dt_alvo_filho = min(limite_fim_pai, cal.somar_du(dt_ab_filho, lt_filho))
                    modo_elo = "paralela"
                    adotou_ab_pai = True
                else:
                    dt_alvo_filho = _aplicar_offset_du(cal, ab_efetiva_pai, offset_du)
                    dt_ab_filho = cal.subtrair_du(dt_alvo_filho, lt_filho)
                    modo_elo = "sequencial"
                    adotou_ab_pai = False

                eh_2030_nec = pai_2030_urgente

                # Garante elo na trilha se pai ainda não for o último elemento da trilha
                if f_pai.trilha and f_pai.trilha[-1]["ordem"] == ord_pai.ordem:
                    nova_trilha = f_pai.trilha
                else:
                    elo_inter = {
                        "nivel": nivel_item.get(ord_pai.item, 1),
                        "papel": "intermediaria",
                        "ordem": ord_pai.ordem,
                        "item": ord_pai.item,
                        "descricao": ord_pai.descricao,
                        "fabrica": ord_pai.fabrica,
                        "pedido": ord_pai.pedido_op,
                        "cliente": ord_pai.cliente,
                        "entrega_pedido": _fmt_br(ord_pai.entrega_pedido),
                        "prazo_expedicao": 0,
                        "margem_expedicao": 0,
                        "prazo_producao_du": prazo_pai.prazo_du,
                        "regra_prazo": prazo_pai.regra_aplicada,
                        "prazo_pendente": prazo_pai.pendente,
                        "motivo_pendencia": prazo_pai.motivo_pendencia,
                        "data_alvo_pronto": _fmt_br(f_pai.data_alvo_pronto),
                        "data_abertura_teorica": _fmt_br(ab_teor_pai),
                        "data_nec_componentes": _fmt_br(ab_efetiva_pai),
                        "origem_ancora": f_pai.origem_ancora,
                        "eh_2030": ord_pai.eh_2030,
                        "modo_programacao": f_pai.modo_programacao_elo,
                        "comportamento_2030_aplicado": (
                            "adotar_abertura_pai"
                            if pai_adotou_2030
                            else ("prioridade_urgente" if ord_pai.eh_2030 else "")
                        ),
                        "raiz_atrasada": f_pai.raiz_atrasada,
                    }
                    nova_trilha = f_pai.trilha + (elo_inter,)

                necessidades.append(
                    _FatiaPropagavel(
                        qtd=qtd_nec,
                        data_alvo_pronto=dt_alvo_filho,
                        origem_ancora="urgente_2030" if eh_2030_nec else f_pai.origem_ancora,
                        origem_2030=eh_2030_nec,
                        cadeia_pendente=bool(f_pai.cadeia_pendente or prazo_pai.pendente),
                        trilha=nova_trilha,
                        raiz_pedido=f_pai.raiz_pedido or ord_pai.pedido_op,
                        raiz_entrega_pedido=f_pai.raiz_entrega_pedido,
                        op_consumidora=ord_pai.ordem,
                        item_consumidor=ord_pai.item,
                        fabrica_consumidora=ord_pai.fabrica,
                        lt_consumidor_du=prazo_pai.prazo_du,
                        regra_prazo_consumidor=prazo_pai.regra_aplicada,
                        prazo_pendente_consumidor=prazo_pai.pendente,
                        prazo_expedicao=f_pai.prazo_expedicao,
                        data_abertura_alvo=dt_ab_filho,
                        raiz_atrasada=f_pai.raiz_atrasada,
                        modo_programacao_elo=modo_elo,
                        adotou_abertura_pai=adotou_ab_pai,
                        offset_du_aplicado=offset_du,
                    )
                )

        # 2b. Ordenar necessidades em FIFO (2030 urgente primeiro -> menor data necessária)
        necessidades.sort(
            key=lambda n: (
                0 if n.origem_2030 else 1,
                n.data_alvo_pronto,
                n.raiz_entrega_pedido or date(9999, 12, 31),
                int(n.op_consumidora) if n.op_consumidora.isdigit() else 999999999,
            )
        )

        # 2c. Abater estoque físico válido (Situação L sem TERCEIROS) em FIFO
        est_disp = float(estoque_fisico.get(it_c, 0.0))
        est_rest = est_disp
        necessidades_descobertas: List[_FatiaPropagavel] = []
        for nec in necessidades:
            if est_rest > _EPS:
                abatido = min(est_rest, nec.qtd)
                est_rest = round(est_rest - abatido, 4)
                restante_nec = round(nec.qtd - abatido, 4)
            else:
                restante_nec = nec.qtd

            if restante_nec > _EPS:
                necessidades_descobertas.append(_clonar_fatia_qtd(nec, restante_nec))

        # 2d. Alocar necessidades descobertas às OPs produtoras de it_c
        priorizar_reais = cfg_filho.comportamento_2030 == "adotar_abertura_pai"
        ops_prod.sort(
            key=lambda o: (
                (1 if o.eh_2030 else 0) if priorizar_reais else (0 if o.eh_2030 else 1),
                o.data_entrega or date(9999, 12, 31),
                o.data_abertura or date(9999, 12, 31),
                int(o.ordem) if o.ordem.isdigit() else 999999999,
            )
        )

        saldo_livre: Dict[str, float] = {o.ordem: o.saldo for o in ops_prod}
        alocadas_op: Dict[str, List[_FatiaPropagavel]] = {o.ordem: [] for o in ops_prod}

        ops_por_pedido: Dict[str, List[_OrdemNorm]] = defaultdict(list)
        for o in ops_prod:
            if o.pedido_op:
                ops_por_pedido[o.pedido_op].append(o)

        sobra_pos_pass1: List[_FatiaPropagavel] = []
        # Pass 1: Match exato por Pedido > 0
        for nec in necessidades_descobertas:
            ped_cons = ""
            op_cons_obj = ordens_por_num.get(nec.op_consumidora)
            if op_cons_obj and op_cons_obj.pedido_op:
                ped_cons = op_cons_obj.pedido_op
            elif nec.raiz_pedido:
                ped_cons = nec.raiz_pedido

            falta = nec.qtd
            if ped_cons and ped_cons in ops_por_pedido:
                for o in ops_por_pedido[ped_cons]:
                    disp_op = saldo_livre[o.ordem]
                    if disp_op <= _EPS:
                        continue
                    aloc = min(disp_op, falta)
                    saldo_livre[o.ordem] = round(disp_op - aloc, 4)
                    falta = round(falta - aloc, 4)
                    alocadas_op[o.ordem].append(_clonar_fatia_qtd(nec, round(aloc, 4)))
                    if falta <= _EPS:
                        break
            if falta > _EPS:
                sobra_pos_pass1.append(_clonar_fatia_qtd(nec, falta))

        # Pass 2: Alocação FIFO geral do restante nas OPs produtoras
        idx_op = 0
        for nec in sobra_pos_pass1:
            falta = nec.qtd
            while falta > _EPS and idx_op < len(ops_prod):
                o = ops_prod[idx_op]
                disp_op = saldo_livre[o.ordem]
                if disp_op <= _EPS:
                    idx_op += 1
                    continue
                aloc = min(disp_op, falta)
                saldo_livre[o.ordem] = round(disp_op - aloc, 4)
                falta = round(falta - aloc, 4)
                alocadas_op[o.ordem].append(_clonar_fatia_qtd(nec, round(aloc, 4)))
                if saldo_livre[o.ordem] <= _EPS:
                    idx_op += 1

        # 2e. Consolidar resultado de cada OP produtora e preparar propagação aos netos
        for o in ops_prod:
            fatias_op = alocadas_op[o.ordem]
            fatias_propagaveis_op[o.ordem] = fatias_op
            prazo_o = _get_prazo(o.fabrica, o.item, o.descricao, o.data_abertura)
            cfg_o = _get_cfg(o.fabrica)
            sobra_op = round(max(0.0, saldo_livre[o.ordem]), 2)
            em_atraso = bool((not o.eh_2030) and o.data_entrega and (o.data_entrega < data_ref))

            if not fatias_op:
                ordens_avaliadas[o.ordem] = {
                    "ordem": o.ordem,
                    "item": o.item,
                    "descricao": o.descricao,
                    "fabrica": o.fabrica,
                    "fabrica_grupo": o.fabrica_grupo,
                    "pedido_op": o.pedido_op,
                    "saldo": o.saldo,
                    "estoque_item": round(est_disp, 2),
                    "nivel_estrutura": nivel_item.get(o.item, 1),
                    "data_abertura": _fmt_br(o.data_abertura),
                    "data_abertura_iso": _fmt_iso(o.data_abertura),
                    "data_entrega_atual": _fmt_br(o.data_entrega),
                    "data_entrega_atual_iso": _fmt_iso(o.data_entrega),
                    "entrega_pedido": _fmt_br(o.entrega_pedido),
                    "entrega_pedido_iso": _fmt_iso(o.entrega_pedido),
                    "data_limite_teorica": "",
                    "data_limite_teorica_iso": "",
                    "data_sugerida": "",
                    "data_sugerida_iso": "",
                    "data_abertura_sugerida": "",
                    "data_abertura_sugerida_iso": "",
                    "variacao_dias_uteis": None,
                    "variacao_dias_corridos": None,
                    "status": "SEM_DEMANDA",
                    "em_atraso": em_atraso,
                    "eh_2030": o.eh_2030,
                    "origem_ancora": "sem_demanda",
                    "origem_2030_cadeia": False,
                    "modo_programacao": cfg_o.modo_programacao,
                    "comportamento_2030_fabrica": cfg_o.comportamento_2030,
                    "adotou_abertura_pai": False,
                    "adotou_abertura_2030": False,
                    "pode_desdobrar": False,
                    "qtd_critica": 0.0,
                    "qtd_postergavel": o.saldo,
                    "qtd_sem_demanda": o.saldo,
                    "proxima_data_fatia": "",
                    "qtd_fatias_ativas": 0,
                    "prazo_proprio_du": prazo_o.prazo_du,
                    "regra_prazo_propria": prazo_o.regra_aplicada,
                    "prazo_proprio_pendente": prazo_o.pendente,
                    "motivo_pendencia_proprio": prazo_o.motivo_pendencia,
                    "cadeia_tem_prazo_pendente": prazo_o.pendente,
                    "gargalo": None,
                }
                fatias_detalhe_op[o.ordem] = [
                    {
                        "tipo": "sobra_sem_demanda",
                        "qtd": o.saldo,
                        "data_limite_teorica": "",
                        "data_sugerida": "",
                        "op_consumidora": "",
                        "item_consumidor": "",
                        "fabrica_consumidora": "",
                        "lt_consumidor_du": 0,
                        "regra_prazo_consumidor": "",
                        "prazo_pendente_consumidor": False,
                        "raiz_op": "",
                        "raiz_item": "",
                        "raiz_pedido": "",
                        "raiz_cliente": "",
                        "raiz_entrega_pedido": "",
                        "prazo_expedicao": 0,
                        "origem_ancora": "coberta_estoque_ou_sem_consumo",
                        "origem_2030": False,
                        "modo_programacao": cfg_o.modo_programacao,
                        "adotou_abertura_pai": False,
                    }
                ]
                trilhas_criticas_op[o.ordem] = ()
                continue

            fatia_crit = min(fatias_op, key=lambda f: (0 if f.origem_2030 else 1, f.data_alvo_pronto))
            dt_lim_teorica = fatia_crit.data_alvo_pronto
            dt_sugerida = data_ref if dt_lim_teorica < data_ref else dt_lim_teorica
            dt_ab_sugerida = (
                fatia_crit.data_abertura_alvo
                if fatia_crit.data_abertura_alvo is not None
                else cal.subtrair_du(dt_lim_teorica, prazo_o.prazo_du)
            )
            dt_ab_sugerida_piso = data_ref if dt_ab_sugerida < data_ref else dt_ab_sugerida

            adota_2030_como_normal = bool(
                o.eh_2030
                and cfg_o.comportamento_2030 == "adotar_abertura_pai"
                and (not fatia_crit.raiz_atrasada)
                and (not fatia_crit.origem_2030)
            )

            if o.eh_2030 and not adota_2030_como_normal:
                status_op = "PRIORIDADE_2030"
                var_du: Optional[int] = None
                var_dc: Optional[int] = None
            elif adota_2030_como_normal:
                dt_ent_efetiva = cal.somar_du(dt_ab_sugerida_piso, prazo_o.prazo_du)
                dt_base_atual = data_ref if dt_ent_efetiva < data_ref else dt_ent_efetiva
                var_du = cal.contar_du(dt_base_atual, dt_lim_teorica)
                var_dc = int((dt_lim_teorica - dt_base_atual).days)

                if dt_lim_teorica > dt_base_atual:
                    status_op = "PODE_POSTERGAR"
                elif dt_lim_teorica < dt_base_atual:
                    status_op = "CRITICA"
                else:
                    status_op = "MANTER"
            elif o.data_entrega is None:
                status_op = "CRITICA" if fatia_crit.origem_2030 else "MANTER"
                var_du = None
                var_dc = None
            else:
                dt_base_atual = data_ref if o.data_entrega < data_ref else o.data_entrega
                var_du = cal.contar_du(dt_base_atual, dt_lim_teorica)
                var_dc = int((dt_lim_teorica - dt_base_atual).days)

                if fatia_crit.origem_2030:
                    status_op = "CRITICA"
                    if var_du > 0:
                        var_du = 0
                        var_dc = 0
                elif dt_lim_teorica > dt_base_atual:
                    status_op = "PODE_POSTERGAR"
                elif dt_lim_teorica < dt_base_atual or em_atraso:
                    status_op = "CRITICA"
                else:
                    status_op = "MANTER"

            qtd_critica = round(
                sum(
                    f.qtd
                    for f in fatias_op
                    if (data_ref if f.data_alvo_pronto < data_ref else f.data_alvo_pronto) == dt_sugerida
                ),
                2,
            )
            qtd_critica = min(o.saldo, qtd_critica)
            qtd_postergavel = round(max(0.0, o.saldo - qtd_critica), 2)
            datas_futuras = sorted(
                {
                    (data_ref if f.data_alvo_pronto < data_ref else f.data_alvo_pronto)
                    for f in fatias_op
                    if (data_ref if f.data_alvo_pronto < data_ref else f.data_alvo_pronto) > dt_sugerida
                }
            )
            proxima_dt = datas_futuras[0] if datas_futuras else None
            pode_desdobrar = bool(qtd_postergavel >= 0.01)

            raiz_elo = fatia_crit.trilha[0] if fatia_crit.trilha else {}
            gargalo = {
                "op_consumidora": fatia_crit.op_consumidora,
                "item_consumidor": fatia_crit.item_consumidor,
                "fabrica_consumidora": fatia_crit.fabrica_consumidora,
                "raiz_op": raiz_elo.get("ordem", ""),
                "raiz_item": raiz_elo.get("item", ""),
                "raiz_pedido": raiz_elo.get("pedido", ""),
                "raiz_cliente": raiz_elo.get("cliente", ""),
                "raiz_entrega_pedido": raiz_elo.get("entrega_pedido", ""),
            }

            det_fatias: List[Dict[str, Any]] = []
            for f in fatias_op:
                r_f = f.trilha[0] if f.trilha else {}
                dt_sug_f = data_ref if f.data_alvo_pronto < data_ref else f.data_alvo_pronto
                det_fatias.append(
                    {
                        "tipo": "ativa",
                        "qtd": round(f.qtd, 2),
                        "data_limite_teorica": _fmt_br(f.data_alvo_pronto),
                        "data_sugerida": _fmt_br(dt_sug_f),
                        "op_consumidora": f.op_consumidora,
                        "item_consumidor": f.item_consumidor,
                        "fabrica_consumidora": f.fabrica_consumidora,
                        "lt_consumidor_du": f.lt_consumidor_du,
                        "regra_prazo_consumidor": f.regra_prazo_consumidor,
                        "prazo_pendente_consumidor": f.prazo_pendente_consumidor,
                        "raiz_op": r_f.get("ordem", ""),
                        "raiz_item": r_f.get("item", ""),
                        "raiz_pedido": r_f.get("pedido", ""),
                        "raiz_cliente": r_f.get("cliente", ""),
                        "raiz_entrega_pedido": r_f.get("entrega_pedido", ""),
                        "prazo_expedicao": f.prazo_expedicao,
                        "origem_ancora": f.origem_ancora,
                        "origem_2030": f.origem_2030,
                        "modo_programacao": f.modo_programacao_elo,
                        "adotou_abertura_pai": f.adotou_abertura_pai,
                    }
                )
            if sobra_op >= 0.01:
                det_fatias.append(
                    {
                        "tipo": "sobra_sem_demanda",
                        "qtd": sobra_op,
                        "data_limite_teorica": "",
                        "data_sugerida": "",
                        "op_consumidora": "",
                        "item_consumidor": "",
                        "fabrica_consumidora": "",
                        "lt_consumidor_du": 0,
                        "regra_prazo_consumidor": "",
                        "prazo_pendente_consumidor": False,
                        "raiz_op": "",
                        "raiz_item": "",
                        "raiz_pedido": "",
                        "raiz_cliente": "",
                        "raiz_entrega_pedido": "",
                        "prazo_expedicao": 0,
                        "origem_ancora": "sobra_sem_demanda",
                        "origem_2030": False,
                        "modo_programacao": cfg_o.modo_programacao,
                        "adotou_abertura_pai": False,
                    }
                )

            cadeia_pendente = bool(prazo_o.pendente or any(f.cadeia_pendente for f in fatias_op))
            origem_2030_cad = any(f.origem_2030 for f in fatias_op)

            ordens_avaliadas[o.ordem] = {
                "ordem": o.ordem,
                "item": o.item,
                "descricao": o.descricao,
                "fabrica": o.fabrica,
                "fabrica_grupo": o.fabrica_grupo,
                "pedido_op": o.pedido_op,
                "saldo": o.saldo,
                "estoque_item": round(est_disp, 2),
                "nivel_estrutura": nivel_item.get(o.item, 1),
                "data_abertura": _fmt_br(o.data_abertura),
                "data_abertura_iso": _fmt_iso(o.data_abertura),
                "data_entrega_atual": _fmt_br(o.data_entrega),
                "data_entrega_atual_iso": _fmt_iso(o.data_entrega),
                "entrega_pedido": _fmt_br(o.entrega_pedido),
                "entrega_pedido_iso": _fmt_iso(o.entrega_pedido),
                "data_limite_teorica": _fmt_br(dt_lim_teorica),
                "data_limite_teorica_iso": _fmt_iso(dt_lim_teorica),
                "data_sugerida": _fmt_br(dt_sugerida),
                "data_sugerida_iso": _fmt_iso(dt_sugerida),
                "data_abertura_sugerida": _fmt_br(dt_ab_sugerida_piso),
                "data_abertura_sugerida_iso": _fmt_iso(dt_ab_sugerida_piso),
                "variacao_dias_uteis": var_du,
                "variacao_dias_corridos": var_dc,
                "status": status_op,
                "em_atraso": em_atraso,
                "eh_2030": o.eh_2030,
                "origem_ancora": fatia_crit.origem_ancora,
                "origem_2030_cadeia": origem_2030_cad,
                "modo_programacao": fatia_crit.modo_programacao_elo,
                "comportamento_2030_fabrica": cfg_o.comportamento_2030,
                "adotou_abertura_pai": fatia_crit.adotou_abertura_pai,
                "adotou_abertura_2030": adota_2030_como_normal,
                "pode_desdobrar": pode_desdobrar,
                "qtd_critica": qtd_critica,
                "qtd_postergavel": qtd_postergavel,
                "qtd_sem_demanda": sobra_op,
                "proxima_data_fatia": _fmt_br(proxima_dt),
                "qtd_fatias_ativas": len(fatias_op),
                "prazo_proprio_du": prazo_o.prazo_du,
                "regra_prazo_propria": prazo_o.regra_aplicada,
                "prazo_proprio_pendente": prazo_o.pendente,
                "motivo_pendencia_proprio": prazo_o.motivo_pendencia,
                "cadeia_tem_prazo_pendente": cadeia_pendente,
                "gargalo": gargalo,
            }
            fatias_detalhe_op[o.ordem] = det_fatias
            trilhas_criticas_op[o.ordem] = fatia_crit.trilha

    ordens_lista = list(ordens_avaliadas.values())
    locais_disponiveis = sorted({r["fabrica"] for r in ordens_lista if r["fabrica"]})
    locais_padrao_componentes = sorted(
        {
            r["fabrica"]
            for r in ordens_lista
            if r["fabrica"] and r["fabrica_grupo"] in _FABRICAS_COMPONENTES_PADRAO
        }
    )

    config_fabricas_resumo = {
        "total_paralelas": sum(1 for c in cfg_map.values() if c.modo_programacao == "paralela"),
        "total_adotar_2030": sum(
            1 for c in cfg_map.values() if c.comportamento_2030 == "adotar_abertura_pai"
        ),
        "total_customizadas": sum(1 for c in cfg_map.values() if not c.eh_padrao()),
    }

    return {
        "ordens_lista": ordens_lista,
        "ordens_por_numero": ordens_avaliadas,
        "fatias_por_ordem": fatias_detalhe_op,
        "trilhas_por_ordem": trilhas_criticas_op,
        "ops_por_item": {k: [x.ordem for x in v] for k, v in ops_por_item.items()},
        "locais_disponiveis": locais_disponiveis,
        "locais_padrao_componentes": locais_padrao_componentes,
        "config_fabricas_resumo": config_fabricas_resumo,
        "data_referencia": _fmt_br(data_ref),
        "data_referencia_iso": _fmt_iso(data_ref),
    }


def _aplicar_filtros_manutencao(
    avaliacao: Dict[str, Any],
    filtros: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    f = filtros or {}
    lista = avaliacao.get("ordens_lista") or []

    # Locais: None -> padrão componentes; ["__TODOS__"] -> todos; lista vazia -> padrão componentes se não explícito
    raw_loc = f.get("local_producao")
    if raw_loc is None:
        locais_set = set(avaliacao.get("locais_padrao_componentes") or [])
    elif isinstance(raw_loc, str):
        s_loc = raw_loc.strip()
        if not s_loc or s_loc.upper() == "TODOS":
            locais_set = set(avaliacao.get("locais_padrao_componentes") or []) if s_loc == "" else set()
        else:
            locais_set = {prazos_producao.normalizar_local_producao(s_loc)}
    elif isinstance(raw_loc, (list, tuple, set)):
        norm_locs = [prazos_producao.normalizar_local_producao(x) for x in raw_loc if str(x).strip()]
        if "__TODOS__" in norm_locs:
            locais_set = set()
        elif not norm_locs:
            # Lista vazia [] enviada pela UI quando limpa filtro -> se limpar_locais=True mostra todos, senão padrão
            locais_set = set() if f.get("todos_locais") else set(avaliacao.get("locais_padrao_componentes") or [])
        else:
            locais_set = set(norm_locs)
    else:
        locais_set = set()

    status_filtro = str(f.get("status") or "todos").strip().upper()
    apenas_atrasadas = bool(f.get("apenas_atrasadas", False))
    apenas_desdobr = bool(f.get("apenas_desdobramento", False))
    apenas_pend = bool(f.get("apenas_prazo_pendente", False))
    filtro_2030_raw = str(f.get("filtro_2030") or "todos").strip().lower()
    if filtro_2030_raw in ("incluir_fora_periodo", "sempre_incluir", "incluir_2030"):
        filtro_2030 = "incluir_fora_periodo"
    elif filtro_2030_raw in ("excluir_2030", "ocultar_2030"):
        filtro_2030 = "excluir_2030"
    elif filtro_2030_raw == "apenas_2030":
        filtro_2030 = "apenas_2030"
    else:
        filtro_2030 = "todos"
    origem_ancora = str(f.get("origem_ancora") or "todos").strip().lower()
    busca = str(f.get("busca") or "").strip().upper()

    tipo_data_raw = str(f.get("tipo_data") or "entrega_op").strip().lower()
    if tipo_data_raw in ("abertura_op", "abertura"):
        tipo_data = "abertura_op"
    elif tipo_data_raw in ("entrega_pedido", "entrega_pedido_raiz", "entrega"):
        tipo_data = "entrega_pedido"
    elif tipo_data_raw == "data_sugerida":
        tipo_data = "data_sugerida"
    else:
        tipo_data = "entrega_op"
    dt_ini = _parse_data_date(f.get("data_inicio"))
    dt_fim = _parse_data_date(f.get("data_fim"))

    filtradas: List[Dict[str, Any]] = []
    for r in lista:
        if locais_set and r["fabrica"] not in locais_set:
            continue
        if status_filtro not in ("", "TODOS") and r["status"] != status_filtro:
            continue
        if apenas_atrasadas and not r["em_atraso"]:
            continue
        if apenas_desdobr and not r["pode_desdobrar"]:
            continue
        if apenas_pend and not r["cadeia_tem_prazo_pendente"]:
            continue
        if filtro_2030 == "excluir_2030" and r["eh_2030"]:
            continue
        if filtro_2030 == "apenas_2030" and not r["eh_2030"]:
            continue
        if origem_ancora not in ("", "todos") and r["origem_ancora"] != origem_ancora:
            continue

        if dt_ini or dt_fim:
            if tipo_data == "abertura_op":
                dt_alvo = _parse_data_date(r.get("data_abertura_iso"))
            elif tipo_data == "data_sugerida":
                dt_alvo = _parse_data_date(r.get("data_sugerida_iso"))
            elif tipo_data == "entrega_pedido":
                garg = r.get("gargalo") or {}
                dt_alvo = _parse_data_date(
                    garg.get("raiz_entrega_pedido") or r.get("entrega_pedido_iso")
                )
            else:
                dt_alvo = _parse_data_date(r.get("data_entrega_atual_iso"))
            dentro_periodo = (
                dt_alvo is not None
                and (not dt_ini or dt_alvo >= dt_ini)
                and (not dt_fim or dt_alvo <= dt_fim)
            )
            if filtro_2030 == "incluir_fora_periodo":
                if not (dentro_periodo or r["eh_2030"]):
                    continue
            elif not dentro_periodo:
                continue

        if busca:
            garg = r.get("gargalo") or {}
            alvo_txt = " ".join(
                [
                    r["ordem"],
                    r["item"],
                    r["descricao"],
                    r["fabrica"],
                    r["pedido_op"],
                    garg.get("raiz_pedido", ""),
                    garg.get("raiz_item", ""),
                    garg.get("op_consumidora", ""),
                ]
            ).upper()
            if busca not in alvo_txt:
                continue

        filtradas.append(r)

    ordenar_por = str(f.get("ordenar_por") or "impacto").strip().lower()
    _prio_status = {
        "CRITICA": 0,
        "PRIORIDADE_2030": 1,
        "PODE_POSTERGAR": 2,
        "MANTER": 3,
        "SEM_DEMANDA": 4,
    }

    if ordenar_por == "entrega_atual":
        filtradas.sort(key=lambda r: (r["data_entrega_atual_iso"] or "9999-12-31", r["ordem"]))
    elif ordenar_por == "data_sugerida":
        filtradas.sort(key=lambda r: (r["data_sugerida_iso"] or "9999-12-31", r["ordem"]))
    elif ordenar_por == "variacao_dias":
        filtradas.sort(
            key=lambda r: (
                -(r["variacao_dias_uteis"] if r["variacao_dias_uteis"] is not None else -999999),
                r["ordem"],
            )
        )
    elif ordenar_por == "ordem":
        filtradas.sort(key=lambda r: (int(r["ordem"]) if r["ordem"].isdigit() else 999999999))
    else:
        # "impacto": Críticas primeiro, depois Atrasadas que podem postergar, Prioridade 2030, demais
        filtradas.sort(
            key=lambda r: (
                0 if (r["em_atraso"] and r["status"] == "PODE_POSTERGAR") else 1,
                _prio_status.get(r["status"], 9),
                -(r["variacao_dias_uteis"] if r["variacao_dias_uteis"] is not None else -999999),
                r["data_sugerida_iso"] or "9999-12-31",
                r["ordem"],
            )
        )

    return filtradas


def filtrar_e_paginar_manutencao(
    avaliacao: Dict[str, Any],
    filtros: Optional[Dict[str, Any]] = None,
    page: int = 0,
    page_size: int = 50,
) -> Dict[str, Any]:
    """Aplica filtros, calcula KPIs (quantidades e saldos) sobre o recorte e pagina os registros."""
    filtradas = _aplicar_filtros_manutencao(avaliacao, filtros)

    total_em_atraso = 0
    total_pode_postergar = 0
    total_atrasadas_postergaveis = 0
    total_criticas = 0
    total_manter = 0
    total_sem_demanda = 0
    total_prioridade_2030 = 0
    total_desdobramento = 0
    total_prazo_pendente = 0

    saldo_avaliadas = 0.0
    saldo_em_atraso = 0.0
    saldo_pode_postergar = 0.0
    saldo_atrasadas_postergaveis = 0.0
    saldo_criticas = 0.0
    saldo_manter = 0.0
    saldo_sem_demanda = 0.0
    saldo_prioridade_2030 = 0.0
    saldo_desdobramento = 0.0
    saldo_prazo_pendente = 0.0

    for r in filtradas:
        saldo_r = float(r.get("saldo") or 0.0)
        status_r = r["status"]
        em_atraso_r = bool(r["em_atraso"])

        saldo_avaliadas += saldo_r

        if em_atraso_r:
            total_em_atraso += 1
            saldo_em_atraso += saldo_r

        if status_r == "PODE_POSTERGAR":
            total_pode_postergar += 1
            saldo_pode_postergar += saldo_r
            if em_atraso_r:
                total_atrasadas_postergaveis += 1
                saldo_atrasadas_postergaveis += saldo_r
        elif status_r == "CRITICA":
            total_criticas += 1
            saldo_criticas += saldo_r
        elif status_r == "MANTER":
            total_manter += 1
            saldo_manter += saldo_r
        elif status_r == "SEM_DEMANDA":
            total_sem_demanda += 1
            saldo_sem_demanda += saldo_r
        elif status_r == "PRIORIDADE_2030":
            total_prioridade_2030 += 1
            saldo_prioridade_2030 += saldo_r

        if r["pode_desdobrar"]:
            total_desdobramento += 1
            saldo_desdobramento += saldo_r

        if r["cadeia_tem_prazo_pendente"]:
            total_prazo_pendente += 1
            saldo_prazo_pendente += saldo_r

    metricas = {
        "total_avaliadas": len(filtradas),
        "total_em_atraso": total_em_atraso,
        "total_pode_postergar": total_pode_postergar,
        "total_atrasadas_postergaveis": total_atrasadas_postergaveis,
        "total_criticas": total_criticas,
        "total_manter": total_manter,
        "total_sem_demanda": total_sem_demanda,
        "total_prioridade_2030": total_prioridade_2030,
        "total_desdobramento": total_desdobramento,
        "total_prazo_pendente": total_prazo_pendente,
        "saldo_avaliadas": round(saldo_avaliadas, 2),
        "saldo_em_atraso": round(saldo_em_atraso, 2),
        "saldo_pode_postergar": round(saldo_pode_postergar, 2),
        "saldo_atrasadas_postergaveis": round(saldo_atrasadas_postergaveis, 2),
        "saldo_criticas": round(saldo_criticas, 2),
        "saldo_manter": round(saldo_manter, 2),
        "saldo_sem_demanda": round(saldo_sem_demanda, 2),
        "saldo_prioridade_2030": round(saldo_prioridade_2030, 2),
        "saldo_desdobramento": round(saldo_desdobramento, 2),
        "saldo_prazo_pendente": round(saldo_prazo_pendente, 2),
    }

    p = max(0, int(page or 0))
    ps = max(1, min(500, int(page_size or 50)))
    ini = p * ps
    fim = ini + ps

    return {
        "itens": filtradas[ini:fim],
        "total_registros": len(filtradas),
        "page": p,
        "page_size": ps,
        "metricas": metricas,
        "data_referencia": avaliacao.get("data_referencia", ""),
        "locais_disponiveis": avaliacao.get("locais_disponiveis", []),
        "locais_padrao_componentes": avaliacao.get("locais_padrao_componentes", []),
        "config_fabricas_resumo": avaliacao.get("config_fabricas_resumo", {}),
    }


def montar_detalhe_ordem(avaliacao: Dict[str, Any], ordem: str) -> Dict[str, Any]:
    """Retorna o drill-down completo (fatias, cadeia nível a nível e fila FIFO do item)."""
    op_norm = _normalizar_ordem(ordem)
    resumo = (avaliacao.get("ordens_por_numero") or {}).get(op_norm)
    if resumo is None:
        return {"erro": f"Ordem '{op_norm or ordem}' não encontrada na avaliação."}

    fatias = list((avaliacao.get("fatias_por_ordem") or {}).get(op_norm, ()))
    trilha_base = list((avaliacao.get("trilhas_por_ordem") or {}).get(op_norm, ()))

    elo_alvo = {
        "nivel": len(trilha_base),
        "papel": "alvo",
        "ordem": resumo["ordem"],
        "item": resumo["item"],
        "descricao": resumo["descricao"],
        "fabrica": resumo["fabrica"],
        "pedido": resumo["pedido_op"],
        "cliente": "",
        "entrega_pedido": "",
        "prazo_expedicao": 0,
        "margem_expedicao": 0,
        "prazo_producao_du": resumo["prazo_proprio_du"],
        "regra_prazo": resumo["regra_prazo_propria"],
        "prazo_pendente": resumo["prazo_proprio_pendente"],
        "motivo_pendencia": resumo["motivo_pendencia_proprio"],
        "data_alvo_pronto": resumo["data_sugerida"] or resumo["data_entrega_atual"],
        "data_abertura_teorica": resumo.get("data_abertura_sugerida", ""),
        "data_nec_componentes": resumo["data_limite_teorica"],
        "origem_ancora": resumo["origem_ancora"],
        "eh_2030": resumo["eh_2030"],
        "modo_programacao": resumo.get("modo_programacao", "sequencial"),
        "comportamento_2030_aplicado": (
            "adotar_abertura_pai"
            if resumo.get("adotou_abertura_2030")
            else ("prioridade_urgente" if resumo["eh_2030"] else "")
        ),
        "adotou_abertura_pai": bool(resumo.get("adotou_abertura_pai", False)),
    }
    arvore_impacto = trilha_base + ([elo_alvo] if trilha_base or resumo["status"] != "SEM_DEMANDA" else [elo_alvo])

    ordens_por_num = avaliacao.get("ordens_por_numero") or {}
    ops_mesmo_item = (avaliacao.get("ops_por_item") or {}).get(resumo["item"], ())
    outras_ops: List[Dict[str, Any]] = []
    for op_irmao in ops_mesmo_item:
        info = ordens_por_num.get(op_irmao)
        if info is None:
            continue
        outras_ops.append(
            {
                "ordem": info["ordem"],
                "fabrica": info["fabrica"],
                "pedido_op": info["pedido_op"],
                "saldo": info["saldo"],
                "data_abertura": info["data_abertura"],
                "data_entrega_atual": info["data_entrega_atual"],
                "data_sugerida": info["data_sugerida"],
                "status": info["status"],
                "eh_2030": info["eh_2030"],
                "atual": info["ordem"] == op_norm,
            }
        )

    return {
        "resumo": resumo,
        "fatias": fatias,
        "arvore_impacto": arvore_impacto,
        "outras_ops_item": outras_ops,
        "data_referencia": avaliacao.get("data_referencia", ""),
    }


def gerar_linhas_excel_manutencao(
    avaliacao: Dict[str, Any],
    filtros: Optional[Dict[str, Any]] = None,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Gera as linhas das duas abas para exportação Excel (`Manutencao_Ordens` e `Detalhamento_Fatias`)."""
    filtradas = _aplicar_filtros_manutencao(avaliacao, filtros)
    fatias_map = avaliacao.get("fatias_por_ordem") or {}

    linhas_ordens: List[Dict[str, Any]] = []
    linhas_fatias: List[Dict[str, Any]] = []

    for r in filtradas:
        garg = r.get("gargalo") or {}
        linhas_ordens.append(
            {
                "Ordem": r["ordem"],
                "Fábrica": r["fabrica"],
                "Grupo Fábrica": r["fabrica_grupo"],
                "Item": r["item"],
                "Descrição": r["descricao"],
                "Nível": r["nivel_estrutura"],
                "Pedido OP": r["pedido_op"],
                "Saldo OP": r["saldo"],
                "Estoque Sit. L": r["estoque_item"],
                "Abertura OP": r["data_abertura"],
                "Abertura Sugerida": r.get("data_abertura_sugerida", ""),
                "Entrega Atual": r["data_entrega_atual"],
                "Limite Teórico": r["data_limite_teorica"],
                "Data Sugerida": r["data_sugerida"],
                "Modo Programação": r.get("modo_programacao", "sequencial"),
                "Variação (d.u.)": r["variacao_dias_uteis"] if r["variacao_dias_uteis"] is not None else "",
                "Variação (d.c.)": r["variacao_dias_corridos"] if r["variacao_dias_corridos"] is not None else "",
                "Status": r["status"],
                "Em Atraso": "Sim" if r["em_atraso"] else "Não",
                "OP 2030": "Sim" if r["eh_2030"] else "Não",
                "Origem Âncora": r["origem_ancora"],
                "Pode Desdobrar": "Sim" if r["pode_desdobrar"] else "Não",
                "Qtd Crítica": r["qtd_critica"],
                "Qtd Postergável": r["qtd_postergavel"],
                "Qtd Sem Demanda": r["qtd_sem_demanda"],
                "Próxima Data Fatia": r["proxima_data_fatia"],
                "Prazo Próprio (d.u.)": r["prazo_proprio_du"],
                "Prazo Provisório": "Sim" if r["cadeia_tem_prazo_pendente"] else "Não",
                "OP Consumidora Gargalo": garg.get("op_consumidora", ""),
                "Item Consumidor Gargalo": garg.get("item_consumidor", ""),
                "Pedido Raiz Gargalo": garg.get("raiz_pedido", ""),
                "Entrega Pedido Raiz": garg.get("raiz_entrega_pedido", ""),
            }
        )

        for f in fatias_map.get(r["ordem"], ()):
            linhas_fatias.append(
                {
                    "Ordem": r["ordem"],
                    "Fábrica": r["fabrica"],
                    "Item": r["item"],
                    "Saldo OP": r["saldo"],
                    "Tipo Fatia": f["tipo"],
                    "Qtd Fatia": f["qtd"],
                    "Limite Teórico Fatia": f["data_limite_teorica"],
                    "Data Sugerida Fatia": f["data_sugerida"],
                    "OP Consumidora": f["op_consumidora"],
                    "Item Consumidor": f["item_consumidor"],
                    "Fábrica Consumidora": f["fabrica_consumidora"],
                    "Prazo Consumidor (d.u.)": f["lt_consumidor_du"],
                    "OP Raiz": f["raiz_op"],
                    "Item Raiz": f["raiz_item"],
                    "Pedido Raiz": f["raiz_pedido"],
                    "Entrega Pedido Raiz": f["raiz_entrega_pedido"],
                    "Prazo Expedição": f["prazo_expedicao"],
                    "Origem Âncora": f["origem_ancora"],
                    "Cadeia 2030": "Sim" if f["origem_2030"] else "Não",
                }
            )

    return linhas_ordens, linhas_fatias
