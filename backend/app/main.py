"""FloodWatch India API.
Run:  uvicorn backend.app.main:app --reload
Docs: http://127.0.0.1:8000/docs"""
import asyncio, os
from fastapi import FastAPI, HTTPException, Response, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from typing import Optional
from pydantic import BaseModel
from . import chat, notify, pipeline, report, store
from .regions import REGIONS

os.makedirs(pipeline.PROCESSED, exist_ok=True)
app = FastAPI(title="FloodWatch India API")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.mount("/files", StaticFiles(directory=pipeline.PROCESSED), name="files")
_locks = {k: asyncio.Lock() for k in REGIONS}  # one analysis per region at a time


@app.get("/api/health")
def health():
    return {"status": "ok", "model_available": pipeline.model_available(),
            "gee_configured": bool(os.environ.get("GEE_PROJECT"))}


@app.get("/api/regions")
def regions():
    return [{"id": k, **v, "has_result": pipeline.load_result(k) is not None} for k, v in REGIONS.items()]


@app.get("/api/regions/{region_id}/result")
def result(region_id: str, mode: str = "auto"):
    if region_id not in REGIONS:
        raise HTTPException(404, "Unknown region")
    r = pipeline.load_result(region_id, None if mode == "auto" else mode)
    if r is None:
        raise HTTPException(404, "No result yet - run an analysis first")
    return r


@app.get("/api/regions/{region_id}/report.pdf")
def report_pdf(region_id: str, mode: str = "auto"):
    if region_id not in REGIONS:
        raise HTTPException(404, "Unknown region")
    r = pipeline.load_result(region_id, None if mode == "auto" else mode)
    if r is None:
        raise HTTPException(404, "No result yet - run an analysis first")
    pdf = report.build_pdf(r)
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="floodwatch_{region_id}_{r["mode"]}.pdf"'})


@app.post("/api/analyze/{region_id}")
async def analyze_once(region_id: str, mode: str = "auto"):
    """Blocking version (no live progress). Use the WebSocket for the live UI."""
    if region_id not in REGIONS:
        raise HTTPException(404, "Unknown region")
    async with _locks[region_id]:
        try:
            res = await run_in_threadpool(pipeline.run_analysis, region_id, mode)
        except Exception as e:
            raise HTTPException(500, str(e))
    await run_in_threadpool(notify.maybe_send, res)
    return res


class NotifyIn(BaseModel):
    enabled: Optional[bool] = None
    ntfy_topic: Optional[str] = None
    ntfy_server: Optional[str] = None
    telegram_token: Optional[str] = None
    telegram_chat: Optional[str] = None
    min_severity: Optional[str] = None


@app.get("/api/notify")
def notify_get():
    return notify.public()


@app.put("/api/notify")
def notify_put(body: NotifyIn):
    try:
        return notify.public(notify.save(body.model_dump()))
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/notify/test")
async def notify_test():
    return await run_in_threadpool(notify.send_test)


class ChatCfgIn(BaseModel):
    provider: Optional[str] = None
    base_url: Optional[str] = None
    model: Optional[str] = None


class ChatMsg(BaseModel):
    role: str
    content: str


class ChatIn(BaseModel):
    region: Optional[str] = None
    mode: Optional[str] = "auto"
    messages: list[ChatMsg]


@app.get("/api/chat/config")
def chat_cfg_get():
    return chat.load()


@app.put("/api/chat/config")
def chat_cfg_put(body: ChatCfgIn):
    try:
        return chat.save(body.model_dump())
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/chat/models")
def chat_models(provider: Optional[str] = None, base_url: Optional[str] = None):
    cfg = chat.load()
    try:
        return {"models": chat.list_models(provider or cfg["provider"], (base_url or cfg["base_url"]).rstrip("/"))}
    except chat.ChatError as e:
        raise HTTPException(502, str(e))


@app.get("/api/chat/detect")
def chat_detect():
    return chat.detect()


@app.post("/api/chat")
def chat_post(body: ChatIn):
    try:
        gen = chat.stream(chat.load(), body.region, body.mode, [m.model_dump() for m in body.messages])
    except chat.ChatError as e:
        raise HTTPException(502, str(e))
    return StreamingResponse(gen, media_type="text/plain; charset=utf-8", headers={"Cache-Control": "no-cache"})


@app.get("/api/history")
def history(limit: int = 50):
    return store.list_runs(limit)


@app.websocket("/ws/analyze/{region_id}")
async def analyze_ws(ws: WebSocket, region_id: str, mode: str = "auto"):
    """Streams {progress, message} events, then {done: true, result} (or {error})."""
    await ws.accept()
    if region_id not in REGIONS:
        await ws.send_json({"error": "Unknown region"}); await ws.close(); return
    loop, q = asyncio.get_running_loop(), asyncio.Queue()
    push = lambda p, m: loop.call_soon_threadsafe(q.put_nowait, {"progress": p, "message": m})

    async def work():
        async with _locks[region_id]:
            try:
                res = await run_in_threadpool(pipeline.run_analysis, region_id, mode, push)
                sent = await run_in_threadpool(notify.maybe_send, res)
                await q.put({"progress": 100, "message": "Done", "done": True, "result": res, "notified": sent})
            except Exception as e:
                await q.put({"error": str(e)})

    task = asyncio.create_task(work())
    try:
        while True:
            ev = await q.get()
            await ws.send_json(ev)
            if ev.get("done") or ev.get("error"):
                break
    except WebSocketDisconnect:
        pass
    finally:
        await task
        try:
            await ws.close()
        except Exception:
            pass


# Serve the web UI at http://127.0.0.1:8000/  (mounted last so API routes win)
if os.path.isdir("frontend"):
    app.mount("/", StaticFiles(directory="frontend", html=True), name="ui")
