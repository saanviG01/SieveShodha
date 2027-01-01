"""Offline inference. Heavy imports are confined to the worker and setup command."""

import os
from typing import Protocol

import numpy as np

from app.db import ROOT

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
REV = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
CACHE = ROOT / os.getenv("EMBEDDING_CACHE_DIR", "storage/models") / REV
DIM = 384


class Provider(Protocol):
    def encode(self, texts: list[str]) -> np.ndarray: ...
    def segments(self, text: str): ...
    def query(self, text: str) -> np.ndarray: ...


def validate(values, n):
    a = np.asarray(values, dtype=np.float32)
    if (
        a.shape != (n, DIM)
        or not np.isfinite(a).all()
        or not np.allclose(np.linalg.norm(a, axis=1), 1, atol=1e-4)
    ):
        raise ValueError("Invalid normalized embedding")
    return a


class MiniLM:
    def __init__(self):
        if not (CACHE / "model.safetensors").is_file():
            raise FileNotFoundError("Run download_embedding_model")
        os.environ["HF_HUB_OFFLINE"] = "1"
        import torch
        from sentence_transformers import SentenceTransformer

        torch.set_num_threads(2)
        device = os.getenv("EMBEDDING_DEVICE", "cpu")
        if device not in ("cpu", "cuda"):
            raise ValueError("Unsupported device")
        self.net = SentenceTransformer(
            str(CACHE),
            device=device,
            local_files_only=True,
            trust_remote_code=False,
            model_kwargs={"use_safetensors": True},
        )
        self.tok = self.net.tokenizer
        self.limit = self.net.max_seq_length
        self.room = self.limit - self.tok.num_special_tokens_to_add(pair=False)
        self.info = dict(
            model=MODEL,
            revision=REV,
            provider="sentence-transformers",
            tokenizer=type(self.tok).__name__,
            maximum=self.limit,
            dimensions=self.net.get_sentence_embedding_dimension(),
            normalized=True,
            pooling="mean",
            device=device,
        )
        if self.info["dimensions"] != DIM or self.room < 1:
            raise ValueError("Incompatible model")

    def segments(self, text):
        start = 0
        while start < len(text):
            part = text[start : start + self.room * 12]
            offsets = self.tok(
                part,
                add_special_tokens=False,
                truncation=False,
                return_offsets_mapping=True,
                verbose=False,
            )["offset_mapping"]
            end = len(part)
            if len(offsets) > self.room:
                end = offsets[self.room][0]
            if start + end < len(text):
                import re

                ends = [
                    m.end()
                    for m in re.finditer(r"\s+", part[:end])
                    if m.end() > end * 0.65
                ]
                if ends:
                    end = ends[-1]
            while end and len(self.tok.encode(part[:end], verbose=False)) > self.limit:
                end -= 1
            if not end:
                raise ValueError("Unsegmentable text")
            yield start, start + end, part[:end]
            start += end

    def encode(self, texts):
        if any(
            len(self.tok.encode(t, verbose=False)) > self.limit or not t.strip()
            for t in texts
        ):
            raise ValueError("Invalid segment length")
        return validate(
            self.net.encode(texts, normalize_embeddings=True, show_progress_bar=False),
            len(texts),
        )

    def query(self, text):
        return self.encode([text])[0]
