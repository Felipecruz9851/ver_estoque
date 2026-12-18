"""API FastAPI autônoma do projeto Ver Estoque + servidor (python backend/main.py)."""

from contextlib import asynccontextmanager
from pathlib import Path
import sys
import threading
from typing import Any, Dict, Optional

from fastapi import APIRouter, FastAPI, HTTPException, Request, Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

if __package__:
    from . import service, settings
    from .snapshots import listar_snapshots
else:
    _backend_dir = str(Path(__file__).resolve().parent)
    if _backend_dir not in sys.path:
        sys.path.insert(0, _backend_dir)
    import service
    import settings
    from snapshots import listar_snapshots

router = APIRouter()


class CallPayload(BaseModel):
    payload: Optional[Dict[str, Any]] = None


def _resolver_session_id(request: Request, response: Optional[Response] = None) -> str:
    """
    Identifica a sessão a partir dos cookies do navegador (organização por cookies),
    com suporte a header x-session-id ou geração automática de nova sessão.
    Garante que o cookie Set-Cookie seja emitido para persistência.
    """
    sid = getattr(request.state, "session_id", None)
    if not sid or not service.is_valid_session_id(sid):
        sid = request.cookies.get(settings.SESSION_COOKIE_NAME)

    if not sid or not service.is_valid_session_id(sid):
        header_sid = request.headers.get("x-session-id")
        if header_sid and service.is_valid_session_id(header_sid):
            sid = header_sid

    deve_setar = False
    if not sid or not service.is_valid_session_id(sid):
        sid = service.gerar_session_id()
        deve_setar = True
    elif settings.SESSION_COOKIE_NAME not in request.cookies:
        deve_setar = True

    request.state.session_id = sid

    if deve_setar and response is not None:
        is_https = request.url.scheme == "https"
        response.set_cookie(
            key=settings.SESSION_COOKIE_NAME,
            value=sid,
            max_age=settings.SESSION_COOKIE_MAX_AGE,
            path="/",
            httponly=True,
            samesite="lax",
            secure=is_https,
        )

    return sid


def _executar(method: str, payload: Dict[str, Any], session_id: Optional[str] = None) -> Dict[str, Any]:
    if method == "obter_estoque_itens_finais":
        recarregar = payload.get("recarregar", False)
        forcar_oc = payload.get("forcar_oc", recarregar)
        return service.analisar_itens_finais(
            filtros=payload.get("filtros"),
            page=payload.get("page", 0),
            page_size=payload.get("page_size", 50),
            recarregar=recarregar,
            forcar_oc=forcar_oc,
            session_id=session_id,
        )
    if method == "obter_detalhes_item_final":
        return service.obter_detalhes_item_final(
            raiz_item_final=payload.get("item_final", ""),
            raiz_pedido=payload.get("pedido"),
            raiz_fabrica=payload.get("fabrica"),
            baixa=payload.get("baixa"),
            tipo=payload.get("tipo"),
            familias=payload.get("familias"),
            locais_componente=payload.get("locais_componente"),
            ordem_op=payload.get("ordem_op"),
            todas_ops=bool(payload.get("todas_ops", False)),
            session_id=session_id,
            escopo_abatimento=payload.get("escopo_abatimento", "global"),
            filtros_escopo=payload.get("filtros_escopo"),
        )
    if method == "obter_resumo_pedido":
        return service.obter_resumo_pedido(
            pedido=payload.get("pedido"),
            item_final=payload.get("item_final"),
            fabrica=payload.get("fabrica"),
            baixa=payload.get("baixa"),
            tipo=payload.get("tipo"),
            familias=payload.get("familias"),
            locais_componente=payload.get("locais_componente"),
            session_id=session_id,
            escopo_abatimento=payload.get("escopo_abatimento", "global"),
            filtros_escopo=payload.get("filtros_escopo"),
        )
    if method == "obter_opcoes_filtros_faltantes":
        return service.obter_opcoes_filtros_faltantes(session_id=session_id)
    if method == "obter_divisao_fabricas":
        return service.carregar_divisao_fabricas()
    if method == "obter_familias_componentes_3":
        return {"familias": service.obter_familias_componentes_3(session_id=session_id)}
    if method == "obter_locais_componentes_p":
        return {"locais": service.obter_locais_componentes_p(session_id=session_id)}
    if method == "obter_matriz_faltantes_producao":
        return service.obter_matriz_faltantes_producao(
            filtros=payload.get("filtros"),
            session_id=session_id,
            slim=True,
        )
    if method == "obter_resumo_faltantes":
        return service.obter_resumo_faltantes(
            filtros=payload.get("filtros"),
            session_id=session_id,
            recarregar=bool(payload.get("recarregar", False)),
            forcar_oc=bool(payload.get("forcar_oc", False)),
        )
    if method == "exportar_resumo_faltantes_excel":
        return service.exportar_resumo_faltantes_excel(
            filtros=payload.get("filtros"),
            session_id=session_id,
        )
    if method == "exportar_matriz_faltantes_excel":
        return service.exportar_matriz_faltantes_excel(
            filtros=payload.get("filtros"),
            session_id=session_id,
        )
    if method == "obter_manutencao_ordens":
        return service.obter_manutencao_ordens(
            filtros=payload.get("filtros"),
            page=payload.get("page", 0),
            page_size=payload.get("page_size", 50),
            recarregar=bool(payload.get("recarregar", False)),
            session_id=session_id,
        )
    if method == "obter_detalhe_manutencao_ordem":
        return service.obter_detalhe_manutencao_ordem(
            ordem=str(payload.get("ordem") or ""),
            session_id=session_id,
        )
    if method == "exportar_manutencao_ordens_excel":
        return service.exportar_manutencao_ordens_excel(
            filtros=payload.get("filtros"),
            session_id=session_id,
        )
    if method == "obter_regras_prazos_producao":
        return service.obter_regras_prazos_producao(session_id=session_id)
    if method == "obter_configuracao_fabricas":
        return service.obter_configuracao_fabricas(session_id=session_id)
    if method == "salvar_configuracao_fabricas":
        return service.salvar_configuracao_fabricas(
            regras=payload.get("regras") or {},
            session_id=session_id,
        )
    if method == "restaurar_configuracao_fabricas_padrao":
        return service.restaurar_configuracao_fabricas_padrao(session_id=session_id)
    if method == "recarregar_dados_estoque":
        if bool(payload.get("extrair_erp", False)):
            res = service.disparar_atualizacao_completa(
                origem="rpc_recarregar",
                background=bool(payload.get("background", False)),
            )
            res["session_id"] = session_id
            return res
        forcar_oc = payload.get("atualizar_oc", True)
        sincronizar_snapshot = payload.get("sincronizar_snapshot", True)
        service.obter_cons_com_cache(
            recarregar=True, forcar_oc=forcar_oc, sincronizar_snapshot=sincronizar_snapshot
        )
        return {
            "status": "ok",
            "mensagem": "Snapshots, dados de estoque e OCs recarregados com sucesso.",
            "session_id": session_id,
        }
    if method == "sincronizar_snapshots":
        forcar = bool(payload.get("forcar", False))
        background = bool(payload.get("background", False))
        resultado = service.sincronizar_base_snapshots(forcar=forcar, background=background)
        resultado["session_id"] = session_id
        return resultado
    if method == "obter_status_atualizacao":
        resultado = service.obter_status_atualizacao()
        resultado["session_id"] = session_id
        return resultado
    if method == "executar_atualizacao_completa":
        background = bool(payload.get("background", True))
        resultado = service.disparar_atualizacao_completa(origem="rpc", background=background)
        resultado["session_id"] = session_id
        return resultado
    if method == "exportar_analise_estoque":
        return service.exportar_analise_excel(filtros=payload.get("filtros"), session_id=session_id)
    if method == "simular_pedidos":
        return service.simular_pedidos(
            usuario=str(payload.get("usuario") or ""),
            senha=str(payload.get("senha") or ""),
            pedidos_input=payload.get("pedidos") or [],
            session_id=session_id,
        )
    if method == "remover_pedido_simulado":
        return service.remover_pedido_simulado(
            pedido=str(payload.get("pedido") or ""), session_id=session_id
        )
    if method == "limpar_simulacao":
        return service.limpar_simulacao(session_id=session_id)
    if method == "obter_info_sessao":
        return service.obter_info_sessao(session_id=session_id)
    return {"erro": "Método não permitido ou inexistente"}


@router.post("/call/{method}")
def call_method(method: str, req: CallPayload, request: Request, response: Response):
    session_id = _resolver_session_id(request, response)
    try:
        return _executar(method, req.payload or {}, session_id=session_id)
    except (FileNotFoundError, ValueError, ConnectionError) as e:
        return {"erro": str(e), "session_id": session_id}
    except Exception as e:
        return {"erro": f"Erro ao processar requisição ({method}): {e}", "session_id": session_id}


@router.get("/snapshots")
def snapshots():
    return [p.name for p in listar_snapshots()]


@router.post("/snapshots/sync")
def sync_snapshots(forcar: bool = False, background: bool = False):
    return service.sincronizar_base_snapshots(forcar=forcar, background=background)


@router.get("/atualizacao/status")
def status_atualizacao():
    return service.obter_status_atualizacao()


@router.post("/atualizacao/executar")
def executar_atualizacao(background: bool = True):
    return service.disparar_atualizacao_completa(origem="api_rest", background=background)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    threading.Thread(
        target=service.aquecer_cache_inicial,
        name="aquecer-cache-inicial",
        daemon=True,
    ).start()
    if settings.AUTO_REFRESH_ENABLED:
        service.iniciar_atualizacao_automatica()
    try:
        yield
    finally:
        service.parar_atualizacao_automatica()


app = FastAPI(title="Ver Estoque", lifespan=lifespan)


@app.middleware("http")
async def session_cookie_middleware(request: Request, call_next):
    raw_cookie = request.cookies.get(settings.SESSION_COOKIE_NAME)
    header_sid = request.headers.get("x-session-id")

    if raw_cookie and service.is_valid_session_id(raw_cookie):
        session_id = raw_cookie
        novo_cookie = False
    elif header_sid and service.is_valid_session_id(header_sid):
        session_id = header_sid
        novo_cookie = True
    else:
        session_id = service.gerar_session_id()
        novo_cookie = True

    request.state.session_id = session_id
    response = await call_next(request)

    if novo_cookie or settings.SESSION_COOKIE_NAME not in request.cookies:
        is_https = request.url.scheme == "https"
        response.set_cookie(
            key=settings.SESSION_COOKIE_NAME,
            value=session_id,
            max_age=settings.SESSION_COOKIE_MAX_AGE,
            path="/",
            httponly=True,
            samesite="lax",
            secure=is_https,
        )
    return response


@app.middleware("http")
async def cache_control_middleware(request: Request, call_next):
    response = await call_next(request)
    if response.status_code == 200:
        path = request.url.path
        if path.startswith("/assets/"):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        elif path in ("/", "/ver_estoque"):
            response.headers["Cache-Control"] = "no-cache"
    return response


app.add_middleware(GZipMiddleware, minimum_size=1000, compresslevel=5)


app.include_router(router, prefix="/ver_estoque/api")
app.include_router(router, prefix="/api")
app.mount("/ver_estoque/exports", StaticFiles(directory=str(settings.EXPORTS_DIR)), name="exports")

_dist = settings.FRONTEND_DIST
if (_dist / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(_dist / "assets")), name="assets")


@app.get("/favicon.ico", include_in_schema=False)
def favicon_ico():
    icon = _dist / "favicon.ico"
    if icon.exists():
        return FileResponse(icon)
    raise HTTPException(status_code=404)


@app.get("/favicon.svg", include_in_schema=False)
def favicon_svg():
    icon = _dist / "favicon.svg"
    if icon.exists():
        return FileResponse(icon)
    raise HTTPException(status_code=404)


@app.get("/")
@app.get("/ver_estoque")
def pagina():
    page = _dist / "index.html"
    if page.exists():
        return FileResponse(page)
    return {"erro": "Frontend não compilado. Execute 'npm run build' em ./frontend."}


def main():
    import uvicorn

    url_host = "localhost" if settings.HOST in ("0.0.0.0", "::") else settings.HOST
    auto_info = (
        f"{int(settings.AUTO_REFRESH_INTERVAL_SECONDS // 60)} min"
        if settings.AUTO_REFRESH_ENABLED
        else "desativado"
    )
    print(
        f"Ver Estoque em http://{url_host}:{settings.PORT}  "
        f"(snapshots: {settings.SNAPSHOTS_DIR} | auto-refresh: {auto_info})"
    )
    uvicorn.run(app, host=settings.HOST, port=settings.PORT)


if __name__ == "__main__":
    main()
