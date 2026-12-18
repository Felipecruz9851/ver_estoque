"""
Agendador automático em background para extração do ERP PCP e recarga completa
dos dados do Ver Estoque em intervalo configurável (padrão: 30 minutos).
"""

from datetime import datetime
from pathlib import Path
import sys
import threading
import time
from typing import Any, Callable, Dict, Optional

if __package__:
    from . import settings, snapshots
else:
    _backend_dir = str(Path(__file__).resolve().parent)
    if _backend_dir not in sys.path:
        sys.path.insert(0, _backend_dir)
    import settings
    import snapshots


def _formatar_ts(ts: Optional[float]) -> Optional[str]:
    if ts is None:
        return None
    try:
        return datetime.fromtimestamp(float(ts)).strftime("%d/%m/%Y %H:%M:%S")
    except Exception:
        return None


class AtualizadorAutomatico:
    """
    Orquestra a execução periódica (single-flight) da extração local do ERP
    e recarregamento completo de caches, OCs e Tecidos Customizados.
    """

    def __init__(
        self,
        executar_ciclo_fn: Callable[..., Dict[str, Any]],
        intervalo_segundos: Optional[int] = None,
        startup_delay_segundos: Optional[float] = None,
        run_on_startup: Optional[bool] = None,
        obter_info_carregamento_fn: Optional[Callable[[], Dict[str, Any]]] = None,
    ):
        self.executar_ciclo_fn = executar_ciclo_fn
        self.intervalo_segundos = max(
            1,
            int(
                settings.AUTO_REFRESH_INTERVAL_SECONDS
                if intervalo_segundos is None
                else intervalo_segundos
            ),
        )
        self.startup_delay_segundos = max(
            0.0,
            float(
                settings.AUTO_REFRESH_STARTUP_DELAY_SECONDS
                if startup_delay_segundos is None
                else startup_delay_segundos
            ),
        )
        self.run_on_startup = (
            bool(settings.AUTO_REFRESH_RUN_ON_STARTUP)
            if run_on_startup is None
            else bool(run_on_startup)
        )
        self.obter_info_carregamento_fn = obter_info_carregamento_fn

        self._execucao_lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

        self._em_execucao: bool = False
        self._ultima_execucao_inicio_ts: Optional[float] = None
        self._ultima_execucao_fim_ts: Optional[float] = None
        self._ultima_duracao_seg: Optional[float] = None
        self._ultimo_sucesso: Optional[bool] = None
        self._ultimo_erro: Optional[str] = None
        self._ultima_origem: Optional[str] = None
        self._proxima_execucao_ts: Optional[float] = None
        self._total_execucoes: int = 0
        self._total_sucessos: int = 0
        self._total_falhas: int = 0
        self._ultimo_resultado: Optional[Dict[str, Any]] = None

    def _calcular_espera_inicial(self) -> float:
        if self.run_on_startup:
            return self.startup_delay_segundos

        try:
            snaps = snapshots.listar_snapshots()
            if not snaps:
                return self.startup_delay_segundos
            meta = snapshots.obter_metadados_snapshot(snaps[0])
            ts_snap = float(meta.get("timestamp_snapshot") or 0.0)
            if ts_snap <= 0:
                return self.startup_delay_segundos
            idade = max(0.0, time.time() - ts_snap)
            if idade >= self.intervalo_segundos:
                return self.startup_delay_segundos
            return max(self.startup_delay_segundos, self.intervalo_segundos - idade)
        except Exception:
            return self.startup_delay_segundos

    def iniciar(self) -> bool:
        """Inicia o agendador automático em thread daemon de forma idempotente."""
        with self._state_lock:
            if self._thread is not None and self._thread.is_alive():
                return False
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._loop,
                name="auto-refresh-30m",
                daemon=True,
            )
            self._thread.start()
            return True

    def parar(self, timeout: float = 5.0) -> None:
        """Sinaliza parada e aguarda o encerramento da thread do agendador."""
        self._stop_event.set()
        with self._state_lock:
            thread_ref = self._thread
        if thread_ref is not None and thread_ref.is_alive():
            thread_ref.join(timeout=timeout)
        with self._state_lock:
            if self._thread is thread_ref and (thread_ref is None or not thread_ref.is_alive()):
                self._thread = None
                self._proxima_execucao_ts = None

    def _executar_sincrono(
        self,
        origem: str,
        usuario: Optional[str] = None,
        senha: Optional[str] = None,
        lock_ja_adquirido: bool = False,
    ) -> Dict[str, Any]:
        if not lock_ja_adquirido and not self._execucao_lock.acquire(blocking=False):
            return {
                "sucesso": True,
                "em_andamento": True,
                "em_execucao": True,
                "mensagem": "Atualização completa já está em andamento.",
            }

        inicio_ts = time.time()
        inicio_perf = time.perf_counter()
        with self._state_lock:
            self._em_execucao = True
            self._ultima_execucao_inicio_ts = inicio_ts
            self._ultima_origem = origem
            self._total_execucoes += 1

        try:
            resultado = self.executar_ciclo_fn(
                usuario=usuario,
                senha=senha,
                origem=origem,
            )
            fim_ts = time.time()
            duracao = round(time.perf_counter() - inicio_perf, 2)
            with self._state_lock:
                self._em_execucao = False
                self._ultima_execucao_fim_ts = fim_ts
                self._ultima_duracao_seg = duracao
                self._ultimo_sucesso = True
                self._ultimo_erro = None
                self._total_sucessos += 1
                self._proxima_execucao_ts = fim_ts + self.intervalo_segundos
                self._ultimo_resultado = resultado if isinstance(resultado, dict) else {"resultado": resultado}
            return resultado if isinstance(resultado, dict) else {"sucesso": True, "resultado": resultado}
        except Exception as exc:
            fim_ts = time.time()
            duracao = round(time.perf_counter() - inicio_perf, 2)
            erro_msg = str(exc)
            print(f"[AUTO-REFRESH] Erro na atualização ({origem}): {erro_msg}")
            with self._state_lock:
                self._em_execucao = False
                self._ultima_execucao_fim_ts = fim_ts
                self._ultima_duracao_seg = duracao
                self._ultimo_sucesso = False
                self._ultimo_erro = erro_msg
                self._total_falhas += 1
                self._proxima_execucao_ts = fim_ts + self.intervalo_segundos
                self._ultimo_resultado = {
                    "sucesso": False,
                    "origem": origem,
                    "erro": erro_msg,
                }
            return {
                "sucesso": False,
                "origem": origem,
                "erro": erro_msg,
                "duracao_seg": duracao,
                "mensagem": f"Falha na atualização completa: {erro_msg}",
            }
        finally:
            self._execucao_lock.release()

    def executar_agora(
        self,
        origem: str = "manual",
        background: bool = False,
        usuario: Optional[str] = None,
        senha: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Dispara uma atualização completa imediatamente (síncrona ou em background)."""
        if not background:
            return self._executar_sincrono(origem=origem, usuario=usuario, senha=senha)

        if not self._execucao_lock.acquire(blocking=False):
            return {
                "sucesso": True,
                "iniciado": False,
                "em_execucao": True,
                "origem": origem,
                "mensagem": "Atualização completa já está em andamento.",
            }

        with self._state_lock:
            self._em_execucao = True

        def _runner() -> None:
            self._executar_sincrono(
                origem=origem,
                usuario=usuario,
                senha=senha,
                lock_ja_adquirido=True,
            )

        try:
            threading.Thread(
                target=_runner,
                name="atualizacao-manual",
                daemon=True,
            ).start()
        except Exception:
            with self._state_lock:
                self._em_execucao = False
            self._execucao_lock.release()
            raise

        return {
            "sucesso": True,
            "iniciado": True,
            "em_execucao": True,
            "origem": origem,
            "mensagem": "Atualização completa iniciada em background.",
        }

    def _loop(self) -> None:
        espera = self._calcular_espera_inicial()
        with self._state_lock:
            self._proxima_execucao_ts = time.time() + espera

        if self._stop_event.wait(espera):
            return

        while not self._stop_event.is_set():
            self._executar_sincrono(origem="agendado_30m")
            with self._state_lock:
                self._proxima_execucao_ts = time.time() + self.intervalo_segundos
            if self._stop_event.wait(self.intervalo_segundos):
                break

    def obter_status(self) -> Dict[str, Any]:
        """Retorna telemetria completa do agendador automático e da carga atual em memória."""
        with self._state_lock:
            ativo = bool(self._thread is not None and self._thread.is_alive())
            status: Dict[str, Any] = {
                "ativo": ativo,
                "habilitado_config": bool(settings.AUTO_REFRESH_ENABLED),
                "intervalo_segundos": self.intervalo_segundos,
                "intervalo_minutos": round(self.intervalo_segundos / 60.0, 2),
                "em_execucao": self._em_execucao,
                "ultima_execucao_inicio": _formatar_ts(self._ultima_execucao_inicio_ts),
                "ultima_execucao_fim": _formatar_ts(self._ultima_execucao_fim_ts),
                "ultima_duracao_seg": self._ultima_duracao_seg,
                "ultimo_sucesso": self._ultimo_sucesso,
                "ultimo_erro": self._ultimo_erro,
                "ultima_origem": self._ultima_origem,
                "proxima_execucao": _formatar_ts(self._proxima_execucao_ts) if ativo else None,
                "total_execucoes": self._total_execucoes,
                "total_sucessos": self._total_sucessos,
                "total_falhas": self._total_falhas,
                "ultimo_resultado": self._ultimo_resultado,
            }

        if callable(self.obter_info_carregamento_fn):
            try:
                info = self.obter_info_carregamento_fn()
                if isinstance(info, dict):
                    status.update(info)
            except Exception:
                pass

        return status
