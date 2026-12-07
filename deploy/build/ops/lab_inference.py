"""Model-specific front door to the loopback-only Ollama process in the one-GPU lab."""

import asyncio
import os

import httpx
from fastapi import FastAPI, HTTPException, Request

from packages.runtime.gpu_slot import status

APP = os.environ["GPU_CLIENT"]
MODEL = {"athena": "qwen2.5:14b-instruct-q4_K_M", "hermes": "gemma3:4b-it-q4_K_M"}[APP]
api = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


async def call(path, body=None):
    async with httpx.AsyncClient(
        base_url="http://127.0.0.1:11434", timeout=150, trust_env=False
    ) as client:
        response = await (client.get(path) if body is None else client.post(path, json=body))
        if response.is_error:
            raise HTTPException(502, "Eroare de inferență")
        return response.json()


@api.get("/api/version")
async def version():
    return await call("/api/version")


@api.get("/api/tags")
@api.get("/api/ps")
async def models(request: Request):
    result = await call(request.url.path)
    return {"models": [m for m in result["models"] if m["name"] == MODEL]}


def require_owner():
    if status()["owner"] != APP:
        raise HTTPException(409, "GPU-ul se rezervă înainte de execuția jobului")


@api.post("/api/chat")
async def chat(body: dict):
    require_owner()
    if body.get("model") != MODEL or body.get("stream") is not False:
        raise HTTPException(422, "Cerere incompatibilă cu profilul aplicației")
    return await call(
        "/api/chat",
        {
            "model": MODEL,
            "messages": body["messages"],
            "format": body["format"],
            "stream": False,
            "options": body["options"],
            "keep_alive": "2m",
        },
    )


async def evict(keep=None):
    loaded = (await call("/api/ps"))["models"]
    for row in loaded:
        if row["name"] != keep:
            await call("/api/generate", {"model": row["name"], "keep_alive": 0, "stream": False})
    for _ in range(120):
        if all(m["name"] == keep for m in (await call("/api/ps"))["models"]):
            return {"ok": True}
        await asyncio.sleep(0.25)
    raise HTTPException(503, "Modelul anterior este încă rezident")


@api.post("/slot/enter")
async def enter():
    require_owner()
    return await evict(keep=MODEL)


@api.post("/slot/leave")
async def leave():
    require_owner()
    return await evict()
