"""Loopback-only provider. No proxy, redirects, tools or remote models."""

import asyncio
import json
import os
import re
from time import perf_counter
from typing import Literal, Protocol

import httpx
from pydantic import BaseModel, ConfigDict, Field

from app.db import now

Mode = Literal["hybrid", "keyword", "semantic"]
env = os.getenv
MODEL = env("OLLAMA_MODEL", "qwen2.5:1.5b")
URL = env("OLLAMA_BASE_URL", "http://127.0.0.1:11434")


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_default=True)
    model: str = MODEL
    temperature: float = Field(env("LLM_TEMPERATURE", "0.1"), ge=0, le=1)
    top_p: float = Field(0.9, gt=0, le=1)
    window: int = Field(env("LLM_CONTEXT_WINDOW", "4096"), ge=2048, le=8192)
    output: int = Field(env("LLM_MAX_OUTPUT_TOKENS", "512"), ge=64, le=1024)
    timeout: int = Field(env("LLM_TIMEOUT_SECONDS", "180"), ge=15, le=300)
    mode: Mode = env("RAG_DEFAULT_RETRIEVAL_MODE", "hybrid")
    candidates: int = Field(env("RAG_CANDIDATE_TOP_K", "10"), ge=1, le=50)
    passages: int = Field(env("RAG_MAX_CONTEXT_PASSAGES", "5"), ge=1, le=12)
    minimum: float = Field(0.20, ge=-1, le=1)
    question_limit: int = Field(
        env("CHAT_MAX_QUESTION_LENGTH", "4000"), ge=100, le=4000
    )
    turns: int = Field(env("CHAT_MAX_HISTORY_TURNS", "6"), ge=0, le=10)
    retention_days: int = Field(env("CHAT_RETENTION_DAYS", "90"), ge=1, le=365)
    streaming: bool = env("LLM_STREAMING_ENABLED", "true")
    feedback: bool = env("CHAT_FEEDBACK_ENABLED", "true")


class Provider(Protocol):
    async def info(self) -> dict: ...
    async def generate(self, messages, metrics, progress) -> str: ...


class Ollama:
    def __init__(self, c):
        self.c = c

    def client(self, timeout):
        if (
            not re.fullmatch(r"http://127\.0\.0\.1:\d{1,5}", URL)
            or self.c.model not in env("LLM_ALLOWED_MODELS", MODEL).split(",")
            or "cloud" in self.c.model.lower()
        ):
            raise ValueError("Invalid local configuration")
        return httpx.AsyncClient(base_url=URL, trust_env=False, timeout=timeout)

    async def info(self):
        t = perf_counter()
        data = dict(
            provider="Ollama",
            model=self.c.model,
            online=False,
            installed=False,
            ready=False,
        )
        try:
            async with self.client(4) as client:
                tags = (
                    (await client.get("/api/tags")).raise_for_status().json()["models"]
                )
                data.update(
                    online=True,
                    installed_models=[
                        x["name"]
                        for x in tags
                        if x["name"] in env("LLM_ALLOWED_MODELS", MODEL).split(",")
                    ],
                )
                row = next(
                    x
                    for x in tags
                    if x["name"] == self.c.model
                    and x["size"] > 0
                    and not x.get("remote_host")
                )
                show = (
                    (await client.post("/api/show", json={"model": self.c.model}))
                    .raise_for_status()
                    .json()
                )
                if show.get("remote_host") or show.get("remote_model"):
                    return data
                length = next(
                    v
                    for k, v in show["model_info"].items()
                    if k.endswith(".context_length")
                )
                caps = show.get("capabilities", [])
                data.update(
                    installed=True,
                    digest=row["digest"],
                    bytes=row["size"],
                    context=length,
                    capabilities=caps,
                    ready=length >= self.c.window and "completion" in caps,
                    latency_ms=round((perf_counter() - t) * 1000),
                    **{
                        k: row["details"].get(k)
                        for k in ("family", "parameter_size", "quantization_level")
                    },
                )
        except (ValueError, KeyError, StopIteration, httpx.HTTPError, TypeError):
            pass
        return data

    async def generate(self, messages, metrics, progress):
        c = self.c
        t = perf_counter()
        body = dict(
            model=c.model,
            messages=messages,
            stream=c.streaming,
            keep_alive="2m",
            options=dict(
                num_ctx=c.window,
                num_predict=c.output,
                temperature=c.temperature,
                top_p=c.top_p,
            ),
        )
        if len(messages) > 1:
            body["format"] = "json"
        parts = []
        async with (
            asyncio.timeout(c.timeout),
            self.client(c.timeout) as client,
            client.stream("POST", "/api/chat", json=body) as res,
        ):
            res.raise_for_status()
            async for line in res.aiter_lines():
                if not line:
                    continue
                obj = json.loads(line)
                if "error" in obj:
                    raise ValueError()
                token = obj["message"]["content"]
                if token:
                    if not parts and c.streaming:
                        metrics["first_token_ms"] = round((perf_counter() - t) * 1000)
                    parts.append(token)
                    if progress:
                        progress(len(parts))
                if obj.get("done"):
                    metrics.update(
                        generation_ms=round((perf_counter() - t) * 1000),
                        input_tokens=obj.get("prompt_eval_count"),
                        output_tokens=obj.get("eval_count"),
                        inference_at=now().isoformat(),
                    )
                    if obj.get("load_duration") is not None:
                        metrics["load_ms"] = round(obj["load_duration"] / 1e6)
                    if obj.get("eval_duration") and obj.get("eval_count"):
                        metrics["tokens_per_second"] = round(
                            obj["eval_count"] * 1e9 / obj["eval_duration"], 2
                        )
                    if not parts or obj.get("done_reason") == "length":
                        raise ValueError()
                    return "".join(parts).strip()
        raise ValueError("Incomplete response")
