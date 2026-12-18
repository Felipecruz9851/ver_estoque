"""
Extrator autônomo de dados do ERP / Intranet PCP (http://192.168.0.6) para o projeto Ver Estoque.

Coleta em paralelo (via httpx.AsyncClient + asyncio + Polars/lxml) apenas as 4 tabelas
utilizadas pelo Ver Estoque:
  - `ordens` (`atrasadas.php` por local de produção)
  - `cons` (`consumo_alt.php` por local de produção)
  - `estoque` (`estoque_lote.php` situações `L` e `I`)
  - `apoio_compras` (`apoio_compras_pcp_lgx.php` por família)
"""

import argparse
import asyncio
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import sys
from time import perf_counter
from typing import Any, Dict, List, Optional, Sequence, Tuple

from bs4 import BeautifulSoup
import httpx
import lxml.html
import pandas as pd
import polars as pl

if __package__:
    from . import settings
else:
    _backend_dir = str(Path(__file__).resolve().parent)
    if _backend_dir not in sys.path:
        sys.path.insert(0, _backend_dir)
    import settings

GRUPOS_OBRIGATORIOS: Tuple[str, ...] = ("ordens", "cons", "estoque", "apoio_compras")
GRUPOS_NAO_VAZIOS: Tuple[str, ...] = ("ordens", "cons", "estoque", "apoio_compras")

_MARCADORES_VAZIO = (
    "nenhum registro",
    "nenhum movimento",
    "não foram encontrados",
    "nao foram encontrados",
    "não há dados",
    "nao ha dados",
    "sem registros",
    "sem dados",
    "0 registro",
    "não há registro",
    "nao ha registro",
)


class SessaoExpiradaError(RuntimeError):
    """Indica que a resposta HTML do ERP caiu na tela de login."""


class TabelaAusenteError(ValueError):
    """Indica que o HTML retornado não contém <table border='1'>."""


def _is_login_html(html: str, url: str = "") -> bool:
    text_lower = (html or "").lower()
    return (
        "login" in (url or "").lower()
        or 'name="logar"' in text_lower
        or "senha incorreta" in text_lower
    )


def _is_empty_erp_result(html: str) -> bool:
    text_lower = (html or "").lower()
    return any(m in text_lower for m in _MARCADORES_VAZIO)


def _deduplicate_headers(header: Sequence[str]) -> List[str]:
    """Garante nomes únicos para colunas extraídas de tabelas HTML."""
    seen: Dict[str, int] = {}
    new_header: List[str] = []
    for col in header:
        col_str = str(col).strip() or "col"
        if col_str in seen:
            seen[col_str] += 1
            new_header.append(f"{col_str}_{seen[col_str]}")
        else:
            seen[col_str] = 0
            new_header.append(col_str)
    return new_header


def _decodificar_html(resp: httpx.Response) -> str:
    """Decodifica bytes HTML tratando UTF-8 e ISO-8859-1/Windows-1252 da intranet."""
    raw = resp.content
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def _extract_table(html: str) -> pl.DataFrame:
    """Extrai tabela do HTML para Polars DataFrame de alta performance via lxml com fallback para bs4."""
    if _is_empty_erp_result(html):
        return pl.DataFrame()
    try:
        doc = lxml.html.fromstring(html)
        tabelas = doc.xpath("//table[@border='1']")
        if not tabelas:
            raise TabelaAusenteError("Tabela de dados não encontrada")
        trs = tabelas[0].xpath("./tr|./tbody/tr|./thead/tr")
        if not trs:
            return pl.DataFrame()
        raw_header = [c.text_content().strip() for c in trs[0].xpath("./td|./th")]
        header = _deduplicate_headers(raw_header)
        n = len(header)
        data = [
            [c.text_content().strip() for c in tr.xpath("./td")]
            for tr in trs[1:]
            if len(tr.xpath("./td")) == n
        ]
        schema = {col: pl.String for col in header}
        if not data:
            return pl.DataFrame(schema=schema)
        return pl.DataFrame(data, schema=schema, orient="row")
    except TabelaAusenteError:
        raise
    except Exception:
        soup = BeautifulSoup(html or "", "html.parser")
        table = soup.find("table", attrs={"border": "1"})
        if table is None:
            raise TabelaAusenteError("Tabela de dados não encontrada")
        rows = table.find_all("tr")
        if not rows:
            return pl.DataFrame()
        raw_header = [
            cell.get_text(strip=True) for cell in rows[0].find_all(["td", "th"])
        ]
        header = _deduplicate_headers(raw_header)
        n = len(header)
        data = [
            [c.get_text(strip=True) for c in row.find_all("td")]
            for row in rows[1:]
            if len(row.find_all("td")) == n
        ]
        schema = {col: pl.String for col in header}
        if not data:
            return pl.DataFrame(schema=schema)
        return pl.DataFrame(data, schema=schema, orient="row")


def juntar_tabelas(
    resultados: List[Tuple[Any, str]],
) -> Dict[str, pl.DataFrame]:
    """
    Recebe lista de `(df, grupo)` retornada pelos workers e concatena por grupo
    via Polars `concat(..., how="diagonal_relaxed")`.
    """
    grupos: Dict[str, List[Any]] = defaultdict(list)
    for df, grupo in resultados:
        grupos[grupo].append(df)

    dfs: Dict[str, pl.DataFrame] = {}
    for grupo, lista_dfs in grupos.items():
        if not lista_dfs:
            continue

        pl_list = [
            (
                pl.from_pandas(d)
                if isinstance(d, pd.DataFrame)
                else (d if isinstance(d, pl.DataFrame) else pl.DataFrame(d))
            )
            for d in lista_dfs
        ]
        valid_dfs = [d for d in pl_list if d.width > 0]
        if len(valid_dfs) > 1:
            dfs[grupo] = pl.concat(valid_dfs, how="diagonal_relaxed")
        elif len(valid_dfs) == 1:
            dfs[grupo] = valid_dfs[0]
        else:
            dfs[grupo] = pl_list[0] if pl_list else pl.DataFrame()

    # Saneia código PHP espúrio ou espaços na coluna 'Ordem' do ERP PCP
    if "ordens" in dfs and isinstance(dfs["ordens"], pl.DataFrame):
        df_ordens = dfs["ordens"]
        if "Ordem" in df_ordens.columns:
            dfs["ordens"] = df_ordens.with_columns(
                pl.col("Ordem")
                .cast(pl.Utf8)
                .str.strip_chars()
                .str.split(" ")
                .list.first()
                .alias("Ordem")
            )

    return dfs


def validar_integridade_dfs(dfs: Dict[str, Any]) -> None:
    """Garante que todos os grupos obrigatórios existem e não estão vazios."""
    if not dfs:
        raise RuntimeError("Dicionário 'dfs' vazio retornado pela coleta do ERP.")

    ausentes = [g for g in GRUPOS_OBRIGATORIOS if dfs.get(g) is None]
    if ausentes:
        raise RuntimeError(
            f"Extração incompleta: grupo(s) ausente(s): {', '.join(ausentes)}."
        )

    vazios = [g for g in GRUPOS_NAO_VAZIOS if len(dfs[g]) == 0]
    if vazios:
        raise RuntimeError(
            f"Extração inválida: tabela(s) obrigatória(s) vazia(s): {', '.join(vazios)}."
        )


class ExtratorERP:
    """Cliente paralelo assíncrono para extração direta das tabelas do ERP PCP."""

    def __init__(
        self,
        username: Optional[str] = None,
        password: Optional[str] = None,
        base_url: Optional[str] = None,
        tempos_file: Optional[Path] = None,
    ):
        user = str(username if username is not None else settings.INTRANET_DEFAULT_USER).strip()
        pwd = str(password if password is not None else settings.INTRANET_DEFAULT_PASS)
        if not user or not pwd:
            raise ValueError("Usuário e senha da Intranet são obrigatórios para extração do ERP.")

        self.username = user
        self.password = pwd
        self.BASE_URL = (base_url or settings.INTRANET_BASE_URL).strip().rstrip("/")
        self.LOGIN_PAGE = f"{self.BASE_URL}/home/"
        self.LOGIN_POST = f"{self.BASE_URL}/home/login/"
        self.APOIO = f"{self.BASE_URL}/pcp/apoio_compras_pcp_lgx.php"
        self.ORDENS = f"{self.BASE_URL}/pcp/atrasadas.php"
        self.CONS = f"{self.BASE_URL}/pcp/consumo_alt.php"
        self.ESTOQUE = f"{self.BASE_URL}/pcp/estoque_lote.php"
        self.ARQ_TEMPOS = Path(tempos_file) if tempos_file is not None else settings.TEMPOS_EXTRACAO_FILE

        self.client = httpx.Client(
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=httpx.Timeout(connect=15.0, read=600.0, write=30.0, pool=30.0),
        )
        self._logged_in = False

    def close(self) -> None:
        try:
            self.client.close()
        except Exception:
            pass

    def carregar_tempos(self) -> Dict[str, float]:
        if not self.ARQ_TEMPOS.exists():
            return {}
        try:
            with open(self.ARQ_TEMPOS, "r", encoding="utf-8") as f:
                dados = json.load(f)
            return dados if isinstance(dados, dict) else {}
        except Exception:
            return {}

    def salvar_tempos(self, tempos: Dict[str, float]) -> None:
        try:
            self.ARQ_TEMPOS.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = self.ARQ_TEMPOS.with_suffix(".json.tmp")
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(tempos, f, indent=2, ensure_ascii=False)
            os.replace(tmp_path, self.ARQ_TEMPOS)
        except Exception as exc:
            print(f"[EXTRATOR] Aviso ao salvar histórico de tempos: {exc}")

    def login(self) -> None:
        """Login síncrono para validação prévia de credenciais."""
        if self._logged_in:
            return

        if self.username.startswith("PHPSESSID=") or self.password.startswith("PHPSESSID="):
            token = (
                self.username.split("=", 1)[1]
                if self.username.startswith("PHPSESSID=")
                else self.password.split("=", 1)[1]
            )
            self.client.cookies.set("PHPSESSID", token)
            resp = self.client.get(self.LOGIN_PAGE, timeout=15.0)
            if _is_login_html(_decodificar_html(resp), str(resp.url)):
                raise RuntimeError("Login falhou: token PHPSESSID expirado ou inválido")
            self._logged_in = True
            return

        self.client.get(self.LOGIN_PAGE, timeout=10.0)
        response = self.client.post(
            self.LOGIN_POST,
            data={
                "pagina_acessada": f"{self.BASE_URL}/home/login/",
                "action": "login",
                "usuario": self.username,
                "senha": self.password,
                "logar": "Acessar",
            },
            headers={
                "Referer": self.LOGIN_PAGE,
                "Origin": self.BASE_URL,
                "User-Agent": "Mozilla/5.0",
            },
            timeout=15.0,
        )
        response.raise_for_status()

        if "PHPSESSID" not in self.client.cookies:
            raise RuntimeError("Login falhou: sessão não criada")

        if _is_login_html(_decodificar_html(response), str(response.url)):
            raise RuntimeError("Login falhou: credenciais inválidas")

        self._logged_in = True

    async def _login_async(self, client: httpx.AsyncClient) -> None:
        """Realiza login assíncrono em um cliente específico para obter PHPSESSID isolado."""
        if self.username.startswith("PHPSESSID=") or self.password.startswith("PHPSESSID="):
            token = (
                self.username.split("=", 1)[1]
                if self.username.startswith("PHPSESSID=")
                else self.password.split("=", 1)[1]
            )
            client.cookies.set("PHPSESSID", token)
            return

        await client.get(self.LOGIN_PAGE, timeout=10.0)
        response = await client.post(
            self.LOGIN_POST,
            data={
                "pagina_acessada": f"{self.BASE_URL}/home/login/",
                "action": "login",
                "usuario": self.username,
                "senha": self.password,
                "logar": "Acessar",
            },
            headers={
                "Referer": self.LOGIN_PAGE,
                "Origin": self.BASE_URL,
                "User-Agent": "Mozilla/5.0",
            },
            timeout=15.0,
        )
        response.raise_for_status()

        if "PHPSESSID" not in client.cookies:
            raise RuntimeError("Login assíncrono falhou: sessão não criada")

        if _is_login_html(_decodificar_html(response), str(response.url)):
            raise RuntimeError("Login falhou: credenciais inválidas")

    def gerar_tarefas(
        self,
        locais: Optional[Sequence[str]] = None,
        familias: Optional[Sequence[str]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Gera exclusivamente as tarefas das 4 tabelas consumidas pelo Ver Estoque:
        `apoio_compras`, `ordens`, `cons` e `estoque` (situações L e I).
        """
        familias_lista = list(familias) if familias is not None else list(settings.FAMILIAS_EXTRACAO)
        locais_ordenados = sorted(set(locais)) if locais is not None else settings.obter_locais_extracao()

        tarefas: List[Dict[str, Any]] = []

        for familia in familias_lista:
            tarefas.append(
                {
                    "nome": f"apoio_compras_{familia}",
                    "method": "POST",
                    "url": self.APOIO,
                    "data": {
                        "cod_empresa": "11",
                        "familia": familia,
                        "grupo": "",
                        "local": "",
                        "ordem": "cod_item",
                        "apenas_30": "S",
                        "exibir_baixa": "S",
                    },
                    "timeout": 1200.0,
                    "grupo": "apoio_compras",
                }
            )

        for local in locais_ordenados:
            tarefas.append(
                {
                    "nome": f"ordens_{local}",
                    "method": "POST",
                    "url": self.ORDENS,
                    "data": {
                        "cod_empresa": "11",
                        "local[]": local,
                        "inicio": "2000-01-01",
                        "fim": "2050-12-31",
                    },
                    "timeout": 1200.0,
                    "grupo": "ordens",
                }
            )

        for local in locais_ordenados:
            tarefas.append(
                {
                    "nome": f"cons{local}",
                    "method": "POST",
                    "url": self.CONS,
                    "data": {
                        "cod_empresa": "11",
                        "local[]": local,
                        "dati": "2000-01-01",
                        "datf": "2050-12-31",
                    },
                    "timeout": 1200.0,
                    "grupo": "cons",
                }
            )

        for sit in ("L", "I"):
            tarefas.append(
                {
                    "nome": f"estoque_{sit}",
                    "method": "POST",
                    "url": self.ESTOQUE,
                    "data": {
                        "cod_empresa": "11",
                        "situacao": sit,
                        "relatorio": "R",
                    },
                    "timeout": 1200.0,
                    "grupo": "estoque",
                }
            )

        for idx, t in enumerate(tarefas):
            t["ordem_idx"] = idx

        return tarefas

    async def executar_tarefa_async(
        self, client: httpx.AsyncClient, tarefa: Dict[str, Any]
    ) -> str:
        method = tarefa["method"]
        url = tarefa["url"]
        data = tarefa.get("data")
        req_timeout = httpx.Timeout(
            connect=30.0,
            read=float(tarefa.get("timeout", 1200.0)),
            write=60.0,
            pool=60.0,
        )

        if method == "POST":
            response = await client.post(url, data=data, timeout=req_timeout)
        else:
            response = await client.get(url, params=data, timeout=req_timeout)

        response.raise_for_status()
        html = _decodificar_html(response)
        if _is_login_html(html, str(response.url)):
            raise SessaoExpiradaError("Sessão expirada no ERP durante requisição")
        return html

    async def _worker_async(
        self,
        worker_id: int,
        queue: asyncio.Queue,
        resultados_ordenados: List[Tuple[int, pl.DataFrame, str]],
        falhas_criticas: List[Tuple[str, str]],
        tempos_execucao: Dict[str, float],
        progresso: Dict[str, int],
        total: int,
        lock: asyncio.Lock,
        max_tentativas: int = 4,
    ) -> None:
        limits = httpx.Limits(
            max_connections=5, max_keepalive_connections=2, keepalive_expiry=5.0
        )
        timeout = httpx.Timeout(connect=30.0, read=1200.0, write=60.0, pool=60.0)

        if worker_id > 0:
            await asyncio.sleep(min(worker_id * 0.15, 2.0))

        async with httpx.AsyncClient(
            limits=limits,
            timeout=timeout,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0"},
        ) as client:
            logado = False
            for tent_login in range(1, 4):
                try:
                    await self._login_async(client)
                    logado = True
                    break
                except Exception as exc:
                    print(
                        f"[Extrator Worker {worker_id}] Falha ao logar (tentativa {tent_login}/3): {repr(exc)}"
                    )
                    await asyncio.sleep(1.5 * tent_login)

            if not logado:
                return

            while True:
                try:
                    tarefa = queue.get_nowait()
                except asyncio.QueueEmpty:
                    break

                nome = tarefa["nome"]
                familia = (tarefa.get("data") or {}).get("familia")
                grupo = tarefa["grupo"]
                ordem_idx = tarefa.get("ordem_idx", 0)

                try:
                    sucesso = False
                    ultimo_erro: Optional[Exception] = None

                    for tentativa in range(1, max_tentativas + 1):
                        try:
                            inicio = perf_counter()
                            html = await self.executar_tarefa_async(client, tarefa)
                            duracao = perf_counter() - inicio

                            try:
                                df = await asyncio.to_thread(_extract_table, html)
                            except TabelaAusenteError as err_tab:
                                if _is_empty_erp_result(html):
                                    df = pl.DataFrame()
                                else:
                                    raise err_tab

                            if familia and df.width > 0:
                                df = df.with_columns(
                                    pl.lit(str(familia)).alias("Família")
                                )

                            async with lock:
                                if df.width > 0:
                                    resultados_ordenados.append((ordem_idx, df, grupo))

                                if nome in tempos_execucao:
                                    tempos_execucao[nome] = (
                                        tempos_execucao[nome] * 0.7 + duracao * 0.3
                                    )
                                else:
                                    tempos_execucao[nome] = duracao

                                progresso["concluidas"] += 1
                                sufixo_retry = (
                                    f" [tentativa {tentativa}/{max_tentativas}]"
                                    if tentativa > 1
                                    else ""
                                )
                                print(
                                    f"[EXTRATOR] {nome} concluída em {duracao:.2f}s "
                                    f"({progresso['concluidas']}/{total}){sufixo_retry}"
                                )

                            sucesso = True
                            break

                        except Exception as exc:
                            ultimo_erro = exc
                            print(
                                f"[EXTRATOR] Aviso em tarefa {nome} (tentativa {tentativa}/{max_tentativas}): {repr(exc)}"
                            )
                            if tentativa < max_tentativas:
                                espera = 2.0 * (2 ** (tentativa - 1))
                                await asyncio.sleep(espera)
                                try:
                                    client.cookies.clear()
                                    await self._login_async(client)
                                except Exception as elog:
                                    print(
                                        f"[Extrator Worker {worker_id}] Falha ao renovar sessão para {nome}: {repr(elog)}"
                                    )

                    if not sucesso:
                        msg_erro = repr(ultimo_erro)
                        print(f"[EXTRATOR] ERRO DEFINITIVO em tarefa {nome}: {msg_erro}")
                        if grupo in GRUPOS_OBRIGATORIOS:
                            async with lock:
                                falhas_criticas.append((nome, msg_erro))
                finally:
                    queue.task_done()

    async def executar_paralelo_async(
        self, tarefas: List[Dict[str, Any]], max_workers: Optional[int] = None
    ) -> List[Tuple[pl.DataFrame, str]]:
        workers_n = max(1, int(max_workers or settings.EXTRACAO_MAX_WORKERS))
        queue: asyncio.Queue = asyncio.Queue()
        for idx, t in enumerate(tarefas):
            if "ordem_idx" not in t:
                t["ordem_idx"] = idx
            queue.put_nowait(t)

        resultados_ordenados: List[Tuple[int, pl.DataFrame, str]] = []
        falhas_criticas: List[Tuple[str, str]] = []
        lock = asyncio.Lock()
        tempos_execucao = self.carregar_tempos()
        progresso = {"concluidas": 0}
        total = len(tarefas)

        workers = [
            asyncio.create_task(
                self._worker_async(
                    w_id,
                    queue,
                    resultados_ordenados,
                    falhas_criticas,
                    tempos_execucao,
                    progresso,
                    total,
                    lock,
                )
            )
            for w_id in range(workers_n)
        ]

        await queue.join()
        for w in workers:
            w.cancel()

        self.salvar_tempos(tempos_execucao)

        if not queue.empty() or falhas_criticas:
            resumo = ", ".join(f"{n} ({err})" for n, err in falhas_criticas[:10])
            if not resumo and not queue.empty():
                resumo = f"{queue.qsize()} tarefas não processadas por falha de login nos workers"
            raise RuntimeError(
                f"Extração incompleta no ERP PCP ({len(falhas_criticas)} falha(s) crítica(s)): {resumo}. "
                "O snapshot anterior foi preservado para evitar corrupção de dados."
            )

        resultados_ordenados.sort(key=lambda item: item[0])
        return [(df, grupo) for _, df, grupo in resultados_ordenados]

    async def executar_async(
        self,
        max_workers: Optional[int] = None,
        locais: Optional[Sequence[str]] = None,
        familias: Optional[Sequence[str]] = None,
    ) -> List[Tuple[pl.DataFrame, str]]:
        self.login()

        tarefas = self.gerar_tarefas(locais=locais, familias=familias)
        tempos = self.carregar_tempos()
        tarefas.sort(key=lambda t: tempos.get(t["nome"], 0.0), reverse=True)

        return await self.executar_paralelo_async(tarefas, max_workers=max_workers)

    def executar(
        self,
        max_workers: Optional[int] = None,
        locais: Optional[Sequence[str]] = None,
        familias: Optional[Sequence[str]] = None,
    ) -> List[Tuple[pl.DataFrame, str]]:
        """Fachada síncrona segura tanto fora quanto dentro de um event loop em execução."""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None

        if loop and loop.is_running():
            with ThreadPoolExecutor(max_workers=1) as pool:
                fut = pool.submit(
                    lambda: asyncio.run(
                        self.executar_async(
                            max_workers=max_workers,
                            locais=locais,
                            familias=familias,
                        )
                    )
                )
                return fut.result()

        return asyncio.run(
            self.executar_async(
                max_workers=max_workers,
                locais=locais,
                familias=familias,
            )
        )


def extrair_dados_erp(
    usuario: Optional[str] = None,
    senha: Optional[str] = None,
    max_workers: Optional[int] = None,
    locais: Optional[Sequence[str]] = None,
    familias: Optional[Sequence[str]] = None,
) -> Tuple[Dict[str, pl.DataFrame], float]:
    """
    Executa a extração paralela completa do ERP PCP para as 4 tabelas do Ver Estoque,
    consolida com `juntar_tabelas` e valida integridade antes de retornar `(dfs, duracao_seg)`.
    """
    inicio = perf_counter()
    extrator = ExtratorERP(username=usuario, password=senha)
    try:
        resultados = extrator.executar(
            max_workers=max_workers,
            locais=locais,
            familias=familias,
        )
    finally:
        extrator.close()

    dfs = juntar_tabelas(resultados)
    validar_integridade_dfs(dfs)
    duracao = perf_counter() - inicio
    print(f"[EXTRATOR] Extração e consolidação concluídas em {duracao:.2f}s ({list(dfs.keys())}).")
    return dfs, duracao


def _cli() -> int:
    parser = argparse.ArgumentParser(description="Extrator local de snapshots Parquet para o Ver Estoque.")
    parser.add_argument("--usuario", default=None, help="Usuário da Intranet PCP")
    parser.add_argument("--senha", default=None, help="Senha da Intranet PCP")
    parser.add_argument("--workers", type=int, default=None, help="Quantidade de workers paralelos")
    parser.add_argument("--snapshot", default=None, help="Nome do diretório de snapshot de destino")
    args = parser.parse_args()

    if __package__:
        from . import snapshots
    else:
        import snapshots

    res = snapshots.gerar_snapshot_local(
        usuario=args.usuario,
        senha=args.senha,
        nome_snapshot=args.snapshot,
        max_workers=args.workers,
    )
    print(res.get("mensagem", "Snapshot gerado."))
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli())
