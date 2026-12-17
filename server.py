import re
import time
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from core.brain import ask_jarvis
from memory.history import (
    build_context_prompt,
    clear_history,
    get_recent_history,
    init_db,
    save_interaction,
)

try:
    from core import router as core_router
except Exception:
    core_router = None

try:
    import psutil
except Exception:
    psutil = None

init_db()

app = FastAPI(title="J.A.R.V.I.S. Local Bridge")

BASE_DIR = Path(__file__).resolve().parent
UI_FILE = BASE_DIR / "ui" / "index.html"
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")

_last_net = psutil.net_io_counters() if psutil else None
_last_net_time = time.time()


class CommandRequest(BaseModel):
    command: str
    active_app: Optional[str] = None


def run_router(question: str):
    if core_router is None:
        return None
    for fn_name in ("route_command", "handle_command", "route", "process_command"):
        fn = getattr(core_router, fn_name, None)
        if callable(fn):
            return fn(question)
    return None


@app.get("/")
async def serve_homepage():
    return FileResponse(UI_FILE)


@app.get("/api/telemetry")
async def get_telemetry():
    global _last_net, _last_net_time
    if psutil is None:
        return {"cpu": 0, "memory": 0, "network": 0}

    cpu = round(psutil.cpu_percent(interval=None))
    mem = round(psutil.virtual_memory().percent)

    now = time.time()
    current_net = psutil.net_io_counters()
    elapsed = max(0.1, now - _last_net_time)
    bytes_per_sec = (
        (current_net.bytes_sent - _last_net.bytes_sent)
        + (current_net.bytes_recv - _last_net.bytes_recv)
    ) / elapsed
    _last_net = current_net
    _last_net_time = now

    net_pct = min(100, max(8, round((bytes_per_sec / (1024 * 512)) * 100)))
    return {"cpu": cpu, "memory": mem, "network": net_pct}


@app.get("/api/history")
async def read_history(limit: int = 25):
    return {"history": get_recent_history(limit=limit)}


@app.post("/api/history/clear")
async def reset_history():
    clear_history()
    return {"status": "cleared"}


@app.post("/api/upload")
async def upload_file(file: UploadFile = File(...)):
    dest = UPLOAD_DIR / file.filename
    content = await file.read()
    dest.write_bytes(content)
    return {"reply": f"Saved {file.filename} to your Jarvis uploads folder on PC, sir."}


@app.post("/api/command")
async def handle_command(payload: CommandRequest):
    question = payload.command.strip()
    if not question:
        return {"reply": "Awaiting your command, sir.", "module": "brain"}

    try:
        answer = run_router(question)
        module = "router"

        if answer is None:
            contextual_prompt = build_context_prompt(question)
            answer = ask_jarvis(contextual_prompt)
            module = "brain"

        reply_str = str(answer)

        image_url = None
        match = re.search(r"IMAGE_URL:(/uploads/[^\s|]+)", reply_str)
        if match:
            image_url = match.group(1)
            reply_str = re.sub(r"IMAGE_URL:/uploads/[^\s|]+\s*\|\s*", "", reply_str).strip()

        save_interaction(question, reply_str, module)
        return {"reply": reply_str, "module": module, "image_url": image_url}
    except Exception as e:
        return {"reply": f"Backend error: {e}", "module": "brain"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("server:app", host="0.0.0.0", port=5000, reload=True)


