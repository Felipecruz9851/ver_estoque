"""Configuração de comportamento por fábrica para a rotina de Manutenção de Ordens.

Define e persiste regras por local de produção (`fabrica`), controlando:
- `modo_programacao`: `"sequencial"` (produção antes da abertura do pai) ou `"paralela"`
  (produção em paralelo com o item pai/final).
- `fabricas_consumidoras_paralelo`: lista opcional de fábricas consumidoras para as quais
  o paralelismo se aplica (`()` significa todas as fábricas consumidoras).
- `comportamento_2030`: `"prioridade_urgente"` (comportamento padrão de urgência máxima) ou
  `"adotar_abertura_pai"` (quando em 2030 e o item final não está atrasado, adota a abertura
  teórica do pai sem propagar urgência 2030 para subcomponentes).
- `offset_dias_uteis`: ajuste fino em dias úteis (`[-30, +30]`) sobre a data alvo.
- `observacao`: nota operacional (máx. 300 caracteres).
"""

from dataclasses import dataclass
from datetime import datetime
import json
import os
from pathlib import Path
import tempfile
import threading
from typing import Any, Dict, List, Optional, Sequence, Tuple

if __package__:
    from . import prazos_producao, settings
else:
    import prazos_producao
    import settings

MODOS_PROGRAMACAO: Tuple[str, ...] = ("sequencial", "paralela")
COMPORTAMENTOS_2030: Tuple[str, ...] = ("prioridade_urgente", "adotar_abertura_pai")
OFFSET_MIN_DU: int = -30
OFFSET_MAX_DU: int = 30
OBS_MAX_LEN: int = 300

_CONFIG_LOCK = threading.RLock()


@dataclass(frozen=True)
class ConfigComportamentoFabrica:
    """Regra configurável de programação e tratamento 2030 para uma fábrica."""

    fabrica: str
    modo_programacao: str = "sequencial"
    fabricas_consumidoras_paralelo: Tuple[str, ...] = ()
    comportamento_2030: str = "prioridade_urgente"
    offset_dias_uteis: int = 0
    observacao: str = ""

    def eh_paralela_para(self, fabrica_consumidora: str) -> bool:
        """Indica se esta fábrica opera em paralelo quando consumida por `fabrica_consumidora`."""
        if self.modo_programacao != "paralela":
            return False
        if not self.fabricas_consumidoras_paralelo:
            return True
        cons_norm = prazos_producao.normalizar_local_producao(fabrica_consumidora)
        return cons_norm in self.fabricas_consumidoras_paralelo

    def eh_padrao(self) -> bool:
        """Retorna True se todos os parâmetros correspondem ao padrão sequencial/urgente."""
        return (
            self.modo_programacao == "sequencial"
            and not self.fabricas_consumidoras_paralelo
            and self.comportamento_2030 == "prioridade_urgente"
            and self.offset_dias_uteis == 0
            and not self.observacao.strip()
        )

    def to_dict(self) -> Dict[str, Any]:
        """Serializa a regra para dicionário compatível com JSON e API."""
        return {
            "fabrica": self.fabrica,
            "modo_programacao": self.modo_programacao,
            "fabricas_consumidoras_paralelo": list(self.fabricas_consumidoras_paralelo),
            "comportamento_2030": self.comportamento_2030,
            "offset_dias_uteis": int(self.offset_dias_uteis),
            "observacao": self.observacao,
        }


CONFIG_PADRAO_FABRICAS: Dict[str, ConfigComportamentoFabrica] = {
    "PES ACABA": ConfigComportamentoFabrica(
        fabrica="PES ACABA",
        modo_programacao="paralela",
        fabricas_consumidoras_paralelo=(),
        comportamento_2030="adotar_abertura_pai",
        offset_dias_uteis=0,
        observacao=(
            "Programada em paralelo com o item final (ex.: LE FABRI02). "
            "Quando em 2030 e o item final não está atrasado, adota a abertura teórica "
            "do pai sem propagar urgência 2030 para subcomponentes como PEZINHO."
        ),
    ),
}


def _resolver_caminho(caminho: Optional[Path] = None) -> Path:
    if caminho is not None:
        return Path(caminho)
    return Path(
        getattr(
            settings,
            "COMPORTAMENTO_FABRICAS_FILE",
            settings.DATA_DIR / "COMPORTAMENTO_FABRICAS.json",
        )
    )


def validar_e_normalizar_regra(fabrica: str, dados: Optional[Dict[str, Any]]) -> ConfigComportamentoFabrica:
    """Valida e normaliza uma entrada de configuração de fábrica."""
    fab_norm = prazos_producao.normalizar_local_producao(fabrica)
    if not fab_norm:
        raise ValueError("Nome da fábrica é obrigatório.")

    raw = dados or {}
    if not isinstance(raw, dict):
        raise ValueError(f"Configuração inválida para '{fab_norm}': esperado objeto JSON.")

    modo = str(raw.get("modo_programacao") or "sequencial").strip().lower()
    if modo not in MODOS_PROGRAMACAO:
        raise ValueError(
            f"Modo de programação inválido '{modo}' para '{fab_norm}'. "
            f"Permitidos: {', '.join(MODOS_PROGRAMACAO)}."
        )

    comp_2030 = str(raw.get("comportamento_2030") or "prioridade_urgente").strip().lower()
    if comp_2030 not in COMPORTAMENTOS_2030:
        raise ValueError(
            f"Comportamento 2030 inválido '{comp_2030}' para '{fab_norm}'. "
            f"Permitidos: {', '.join(COMPORTAMENTOS_2030)}."
        )

    raw_offset = raw.get("offset_dias_uteis", 0)
    if isinstance(raw_offset, bool):
        raise ValueError(f"Offset de dias úteis inválido para '{fab_norm}'.")
    try:
        offset_du = int(raw_offset if raw_offset not in ("", None) else 0)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"Offset de dias úteis inválido '{raw_offset}' para '{fab_norm}'.") from exc

    if offset_du < OFFSET_MIN_DU or offset_du > OFFSET_MAX_DU:
        raise ValueError(
            f"Offset de dias úteis para '{fab_norm}' deve estar entre "
            f"{OFFSET_MIN_DU} e {OFFSET_MAX_DU} (recebido: {offset_du})."
        )

    raw_cons = raw.get("fabricas_consumidoras_paralelo") or []
    if isinstance(raw_cons, str):
        raw_cons = [p for p in raw_cons.split(",") if p.strip()]
    elif not isinstance(raw_cons, (list, tuple, set)):
        raise ValueError(f"Lista de fábricas consumidoras inválida para '{fab_norm}'.")

    if modo == "paralela":
        cons_set = {
            prazos_producao.normalizar_local_producao(item)
            for item in raw_cons
            if str(item or "").strip()
        }
        cons_set.discard("")
        cons_set.discard(fab_norm)
        cons_tupla: Tuple[str, ...] = tuple(sorted(cons_set))
    else:
        cons_tupla = ()

    obs = str(raw.get("observacao") or "").strip()
    if len(obs) > OBS_MAX_LEN:
        obs = obs[:OBS_MAX_LEN]

    return ConfigComportamentoFabrica(
        fabrica=fab_norm,
        modo_programacao=modo,
        fabricas_consumidoras_paralelo=cons_tupla,
        comportamento_2030=comp_2030,
        offset_dias_uteis=offset_du,
        observacao=obs,
    )


def _escrever_json_atomico(arquivo: Path, payload: Dict[str, Any]) -> None:
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path_str = tempfile.mkstemp(
        prefix=f".{arquivo.stem}_",
        suffix=".tmp",
        dir=str(arquivo.parent),
    )
    tmp_path = Path(tmp_path_str)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
        os.replace(tmp_path, arquivo)
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _ler_payload_arquivo(arquivo: Path) -> Optional[Dict[str, Any]]:
    if not arquivo.exists():
        return None
    with open(arquivo, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        return {}
    return data


def carregar_configuracao_fabricas(
    caminho: Optional[Path] = None,
) -> Dict[str, ConfigComportamentoFabrica]:
    """Carrega configurações de comportamento das fábricas do arquivo JSON ou retorna padrão."""
    arquivo = _resolver_caminho(caminho)
    with _CONFIG_LOCK:
        payload = _ler_payload_arquivo(arquivo)
        if payload is None:
            return dict(CONFIG_PADRAO_FABRICAS)

        raw_fabricas = payload.get("fabricas")
        if raw_fabricas is None and all(k not in payload for k in ("versao", "atualizado_em")):
            raw_fabricas = payload
        if not isinstance(raw_fabricas, dict):
            return {}

        resultado: Dict[str, ConfigComportamentoFabrica] = {}
        for fab, dados in raw_fabricas.items():
            cfg = validar_e_normalizar_regra(fab, dados)
            if not cfg.eh_padrao():
                resultado[cfg.fabrica] = cfg
        return resultado


def _serializar_e_salvar(
    configs: Dict[str, ConfigComportamentoFabrica],
    arquivo: Path,
) -> Dict[str, ConfigComportamentoFabrica]:
    filtradas: Dict[str, ConfigComportamentoFabrica] = {}
    serializado: Dict[str, Dict[str, Any]] = {}
    for fab in sorted(configs):
        cfg = configs[fab]
        if cfg.eh_padrao():
            continue
        filtradas[cfg.fabrica] = cfg
        d = cfg.to_dict()
        d.pop("fabrica", None)
        serializado[cfg.fabrica] = d

    agora_iso = datetime.now().isoformat(timespec="seconds")
    payload = {
        "versao": 1,
        "atualizado_em": agora_iso,
        "fabricas": serializado,
    }
    _escrever_json_atomico(arquivo, payload)
    return filtradas


def salvar_configuracao_fabricas(
    regras: Dict[str, Dict[str, Any]],
    caminho: Optional[Path] = None,
) -> Dict[str, ConfigComportamentoFabrica]:
    """Valida e persiste atomicamente as regras de comportamento das fábricas."""
    if not isinstance(regras, dict):
        raise ValueError("O parâmetro 'regras' deve ser um objeto {fabrica: configuracao}.")

    arquivo = _resolver_caminho(caminho)
    with _CONFIG_LOCK:
        normalizadas: Dict[str, ConfigComportamentoFabrica] = {}
        for fab, dados in regras.items():
            cfg = validar_e_normalizar_regra(fab, dados)
            normalizadas[cfg.fabrica] = cfg
        return _serializar_e_salvar(normalizadas, arquivo)


def restaurar_padrao_fabricas(
    caminho: Optional[Path] = None,
) -> Dict[str, ConfigComportamentoFabrica]:
    """Restaura `CONFIG_PADRAO_FABRICAS` no arquivo JSON e retorna as configurações ativas."""
    arquivo = _resolver_caminho(caminho)
    with _CONFIG_LOCK:
        return _serializar_e_salvar(dict(CONFIG_PADRAO_FABRICAS), arquivo)


def listar_fabricas_com_configuracao(
    divisao_fabricas: Optional[Dict[str, Any]],
    locais_snapshot: Sequence[str] = (),
    caminho: Optional[Path] = None,
) -> Dict[str, Any]:
    """Lista todas as fábricas conhecidas mescladas com suas regras atuais e metadados."""
    arquivo = _resolver_caminho(caminho)
    with _CONFIG_LOCK:
        payload = _ler_payload_arquivo(arquivo)
        atualizado_em = str((payload or {}).get("atualizado_em") or "")
        configs = carregar_configuracao_fabricas(caminho=arquivo)

    metadados = (divisao_fabricas or {}).get("metadados_fabricas") or {}
    loc_to_grupo: Dict[str, str] = {}
    for row in (divisao_fabricas or {}).get("dados") or []:
        loc = prazos_producao.normalizar_local_producao(row.get("Local"))
        grp = str(row.get("Fabrica") or "").strip().upper()
        if loc and grp:
            loc_to_grupo[loc] = grp

    todos_locais = set(loc_to_grupo.keys())
    todos_locais.update(prazos_producao.REGRAS_PRAZOS_FABRICA.keys())
    todos_locais.update(configs.keys())
    for loc in locais_snapshot or ():
        loc_norm = prazos_producao.normalizar_local_producao(loc)
        if loc_norm:
            todos_locais.add(loc_norm)

    itens: List[Dict[str, Any]] = []
    grupos_encontrados: Dict[str, Dict[str, Any]] = {}

    for loc in todos_locais:
        grupo = loc_to_grupo.get(loc, "OUTROS")
        meta_grp = metadados.get(grupo) or {}
        grupo_nome = str(meta_grp.get("nome") or grupo.title())
        ordem_grp = int(meta_grp.get("ordem") or 99)

        if grupo not in grupos_encontrados:
            grupos_encontrados[grupo] = {
                "codigo": grupo,
                "nome": grupo_nome,
                "ordem": ordem_grp,
            }

        regra_prazo = prazos_producao.REGRAS_PRAZOS_FABRICA.get(loc)
        prazo_padrao_du = int(regra_prazo.prazo_padrao_du) if regra_prazo is not None else None
        cfg = configs.get(loc) or ConfigComportamentoFabrica(fabrica=loc)

        itens.append(
            {
                "fabrica": loc,
                "fabrica_grupo": grupo,
                "grupo_nome": grupo_nome,
                "ordem_grupo": ordem_grp,
                "prazo_padrao_du": prazo_padrao_du,
                "modo_programacao": cfg.modo_programacao,
                "fabricas_consumidoras_paralelo": list(cfg.fabricas_consumidoras_paralelo),
                "comportamento_2030": cfg.comportamento_2030,
                "offset_dias_uteis": int(cfg.offset_dias_uteis),
                "observacao": cfg.observacao,
                "customizada": not cfg.eh_padrao(),
            }
        )

    itens.sort(key=lambda item: (item["ordem_grupo"], item["fabrica"]))
    for item in itens:
        item.pop("ordem_grupo", None)

    grupos_disponiveis = sorted(
        grupos_encontrados.values(),
        key=lambda g: (g["ordem"], g["codigo"]),
    )

    resumo = {
        "total_fabricas": len(itens),
        "total_paralelas": sum(1 for item in itens if item["modo_programacao"] == "paralela"),
        "total_adotar_2030": sum(
            1 for item in itens if item["comportamento_2030"] == "adotar_abertura_pai"
        ),
        "total_customizadas": sum(1 for item in itens if item["customizada"]),
    }

    return {
        "itens": itens,
        "fabricas_disponiveis": [item["fabrica"] for item in itens],
        "grupos_disponiveis": grupos_disponiveis,
        "atualizado_em": atualizado_em,
        "resumo": resumo,
    }
