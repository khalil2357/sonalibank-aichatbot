"""Cross-encoder reranking (FR-RAG-05) with graceful fallback (AI-05)."""
from __future__ import annotations

import asyncio
import logging
import math
import threading

from ..core.config import get_settings

log = logging.getLogger("reranker")


class Reranker:
    def __init__(self, model_name: str | None = None, enabled: bool | None = None):
        s = get_settings()
        self.model_name = model_name or s.reranker_model
        self.enabled = s.reranker_enabled if enabled is None else enabled
        self._model = None
        self._failed = False
        self._lock = threading.Lock()

    def _load(self):
        if self._model is not None or self._failed or not self.enabled:
            return self._model
        with self._lock:
            if self._model is None and not self._failed:
                try:
                    import torch
                    from sentence_transformers import CrossEncoder
                    device = "mps" if torch.backends.mps.is_available() else ("cuda" if torch.cuda.is_available() else "cpu")
                    kwargs = {"model_kwargs": {"torch_dtype": torch.float16}} if device != "cpu" else {}
                    self._model = CrossEncoder(self.model_name, max_length=384, device=device, **kwargs)
                    log.info("reranker loaded: %s", self.model_name)
                except Exception as e:
                    self._failed = True
                    log.warning("reranker unavailable (%s); falling back to fused retrieval order", type(e).__name__)
        return self._model

    @property
    def available(self) -> bool:
        return self._load() is not None

    def _score(self, query: str, texts: list[str]) -> list[float]:
        model = self._load()
        raw = model.predict([(query, t) for t in texts], batch_size=8, show_progress_bar=False)
        return [1 / (1 + math.exp(-float(x))) if not 0 <= float(x) <= 1 else float(x) for x in raw]

    async def score(self, query: str, texts: list[str]) -> list[float] | None:
        """Return relevance scores in [0, 1], or None when the reranker is unavailable."""
        if not texts or self._load() is None:
            return None
        return await asyncio.to_thread(self._score, query, texts)

    def warm_up(self):
        if self._load() is not None:
            self._score("warm up", ["warm up"])
