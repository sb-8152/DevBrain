"""Pluggable embedding and rerank providers with explicit degradation."""
from __future__ import annotations

import hashlib
import math
from collections import Counter
from typing import Any, Callable

import httpx

from . import config, knowledge


class EmbeddingError(RuntimeError):
    pass


class RerankError(RuntimeError):
    pass


class EmbeddingProvider:
    provider = "none"
    model = ""
    available = False
    reason = "embedding provider is not configured"
    dimension: int | None = None

    def info(self) -> dict:
        return {
            "provider": self.provider,
            "model": self.model,
            "available": self.available,
            "reason": self.reason,
            "dimension": self.dimension,
        }

    def embed(self, texts: list[str]) -> list[list[float]]:
        raise EmbeddingError(self.reason or "embedding provider is unavailable")


class UnavailableEmbeddingProvider(EmbeddingProvider):
    def __init__(
        self,
        provider: str = "none",
        model: str = "",
        reason: str = "embedding provider is not configured",
    ) -> None:
        self.provider = provider
        self.model = model
        self.available = False
        self.reason = reason


class HashingEmbeddingProvider(EmbeddingProvider):
    """Deterministic offline embedding for tests/evaluation, not semantics."""

    def __init__(self, dimension: int = 64, model: str = "") -> None:
        self.provider = "hash"
        self.dimension = max(8, int(dimension))
        self.model = model or f"hash-{self.dimension}"
        self.available = True
        self.reason = "deterministic offline hashing embedding; BM25 remains the default without a provider"

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            vector = [0.0] * self.dimension
            for token, count in Counter(knowledge.tokenize(text)).items():
                digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
                number = int.from_bytes(digest, "big")
                index = number % self.dimension
                sign = 1.0 if (number >> 8) & 1 else -1.0
                vector[index] += sign * (1.0 + math.log1p(count))
            norm = math.sqrt(sum(value * value for value in vector)) or 1.0
            vectors.append([value / norm for value in vector])
        return vectors


class OpenAICompatibleEmbeddingProvider(EmbeddingProvider):
    def __init__(
        self,
        *,
        provider: str,
        model: str,
        base_url: str,
        api_key: str,
        timeout: float,
        batch_size: int,
    ) -> None:
        self.provider = provider
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        self.batch_size = max(1, batch_size)
        self.available = bool(self.base_url and self.model and self.api_key)
        missing: list[str] = []
        if not self.base_url:
            missing.append("base URL")
        if not self.model:
            missing.append("model")
        if not self.api_key:
            missing.append("API key")
        self.reason = (
            "" if self.available else "embedding provider misconfigured: " + ", ".join(missing)
        )

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not self.available:
            raise EmbeddingError(self.reason)
        if not texts:
            return []
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        vectors: list[list[float]] = []
        try:
            with httpx.Client(timeout=self.timeout) as client:
                for start in range(0, len(texts), self.batch_size):
                    batch = texts[start : start + self.batch_size]
                    response = client.post(
                        f"{self.base_url}/embeddings",
                        headers=headers,
                        json={"model": self.model, "input": batch},
                    )
                    if response.status_code >= 400:
                        raise EmbeddingError(
                            f"embedding endpoint returned {response.status_code}: {response.text[:300]}"
                        )
                    payload = response.json()
                    data = payload.get("data")
                    if not isinstance(data, list) or len(data) != len(batch):
                        raise EmbeddingError("embedding endpoint returned an unexpected payload")
                    ordered = sorted(data, key=lambda item: item.get("index", 0))
                    for item in ordered:
                        vector = item.get("embedding")
                        if not isinstance(vector, list) or not vector:
                            raise EmbeddingError("embedding endpoint returned an empty vector")
                        vectors.append([float(value) for value in vector])
        except EmbeddingError:
            raise
        except Exception as exc:
            raise EmbeddingError(f"embedding request failed: {exc}") from exc
        if vectors and self.dimension is None:
            self.dimension = len(vectors[0])
        return vectors


class OllamaEmbeddingProvider(EmbeddingProvider):
    def __init__(self, *, model: str, base_url: str, timeout: float) -> None:
        self.provider = "ollama"
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.available = bool(self.base_url and self.model)
        self.reason = (
            "" if self.available else "Ollama embedding provider requires a model and base URL"
        )

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not self.available:
            raise EmbeddingError(self.reason)
        if not texts:
            return []
        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(
                    f"{self.base_url}/api/embed",
                    json={"model": self.model, "input": texts},
                )
                if response.status_code >= 400:
                    raise EmbeddingError(
                        f"Ollama returned {response.status_code}: {response.text[:300]}"
                    )
                payload = response.json()
                embeddings = payload.get("embeddings")
                if not isinstance(embeddings, list) or len(embeddings) != len(texts):
                    raise EmbeddingError("Ollama returned an unexpected embedding payload")
                vectors = [[float(value) for value in vector] for vector in embeddings]
        except EmbeddingError:
            raise
        except Exception as exc:
            raise EmbeddingError(f"Ollama embedding request failed: {exc}") from exc
        if vectors and self.dimension is None:
            self.dimension = len(vectors[0])
        return vectors


class Reranker:
    provider = "none"
    model = ""
    available = False
    reason = "rerank provider is not configured"

    def info(self) -> dict:
        return {
            "provider": self.provider,
            "model": self.model,
            "available": self.available,
            "reason": self.reason,
        }

    def rerank(self, query: str, documents: list[str]) -> list[float]:
        raise RerankError(self.reason or "rerank provider is unavailable")


class UnavailableReranker(Reranker):
    def __init__(self, provider: str = "none", model: str = "", reason: str = "") -> None:
        self.provider = provider
        self.model = model
        self.reason = reason or "rerank provider is not configured"


class OpenAICompatibleReranker(Reranker):
    def __init__(
        self,
        *,
        provider: str,
        model: str,
        base_url: str,
        api_key: str,
        timeout: float,
    ) -> None:
        self.provider = provider
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        self.available = bool(self.base_url and self.model and self.api_key)
        missing: list[str] = []
        if not self.base_url:
            missing.append("base URL")
        if not self.model:
            missing.append("model")
        if not self.api_key:
            missing.append("API key")
        self.reason = "" if self.available else "rerank misconfigured: " + ", ".join(missing)

    def rerank(self, query: str, documents: list[str]) -> list[float]:
        if not self.available:
            raise RerankError(self.reason)
        if not documents:
            return []
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(
                    f"{self.base_url}/rerank",
                    headers=headers,
                    json={"model": self.model, "query": query, "documents": documents},
                )
                if response.status_code >= 400:
                    raise RerankError(
                        f"rerank endpoint returned {response.status_code}: {response.text[:300]}"
                    )
                payload = response.json()
                results = payload.get("results")
                if not isinstance(results, list):
                    raise RerankError("rerank endpoint returned an unexpected payload")
                scores = [0.0] * len(documents)
                for item in results:
                    index = item.get("index")
                    if isinstance(index, int) and 0 <= index < len(scores):
                        scores[index] = float(item.get("relevance_score", 0.0))
                return scores
        except RerankError:
            raise
        except Exception as exc:
            raise RerankError(f"rerank request failed: {exc}") from exc


_EMBEDDING_FACTORIES: dict[str, Callable[[], EmbeddingProvider]] = {}
_RERANK_FACTORIES: dict[str, Callable[[], Reranker]] = {}


def register_embedding_provider(name: str, factory: Callable[[], EmbeddingProvider]) -> None:
    """Register a pluggable embedding provider factory."""

    _EMBEDDING_FACTORIES[name.strip().lower()] = factory


def register_reranker(name: str, factory: Callable[[], Reranker]) -> None:
    _RERANK_FACTORIES[name.strip().lower()] = factory


def _build_openai_embedding() -> EmbeddingProvider:
    api_key = config.EMBEDDING_API_KEY or config.OPENAI_API_KEY
    base_url = (
        config.EMBEDDING_BASE_URL
        or config.OPENAI_BASE_URL
        or "https://api.openai.com/v1"
    ).rstrip("/")
    return OpenAICompatibleEmbeddingProvider(
        provider="openai",
        model=config.EMBEDDING_MODEL,
        base_url=base_url,
        api_key=api_key,
        timeout=config.EMBEDDING_TIMEOUT,
        batch_size=config.EMBEDDING_BATCH_SIZE,
    )


def _build_ollama_embedding() -> EmbeddingProvider:
    return OllamaEmbeddingProvider(
        model=config.EMBEDDING_MODEL,
        base_url=config.EMBEDDING_BASE_URL or "http://127.0.0.1:11434",
        timeout=config.EMBEDDING_TIMEOUT,
    )


def get_embedding_provider(name: str | None = None) -> EmbeddingProvider:
    provider = (name or config.EMBEDDING_PROVIDER or "none").strip().lower()
    if provider in {"", "none", "off"}:
        return UnavailableEmbeddingProvider(
            "none", "", "embedding provider is not configured; using BM25"
        )
    factory = _EMBEDDING_FACTORIES.get(provider)
    if factory is not None:
        return factory()
    if provider == "hash":
        return HashingEmbeddingProvider(
            dimension=config.EMBEDDING_HASH_DIM, model=config.EMBEDDING_MODEL
        )
    if provider in {"openai", "openai-compatible", "openai_compatible"}:
        return _build_openai_embedding()
    if provider == "ollama":
        return _build_ollama_embedding()
    return UnavailableEmbeddingProvider(
        provider, config.EMBEDDING_MODEL, f"unknown embedding provider: {provider}"
    )


def _build_openai_reranker() -> Reranker:
    return OpenAICompatibleReranker(
        provider="openai-compatible",
        model=config.RERANK_MODEL,
        base_url=config.RERANK_BASE_URL,
        api_key=config.RERANK_API_KEY,
        timeout=config.RERANK_TIMEOUT,
    )


def get_reranker(name: str | None = None) -> Reranker:
    provider = (name or config.RERANK_PROVIDER or "none").strip().lower()
    if provider in {"", "none", "off"}:
        return UnavailableReranker("none", "", "rerank provider is not configured; using RRF")
    factory = _RERANK_FACTORIES.get(provider)
    if factory is not None:
        return factory()
    if provider in {"openai", "openai-compatible", "openai_compatible"}:
        return _build_openai_reranker()
    return UnavailableReranker(provider, config.RERANK_MODEL, f"unknown rerank provider: {provider}")


register_embedding_provider("openai", _build_openai_embedding)
register_embedding_provider("openai-compatible", _build_openai_embedding)
register_embedding_provider("openai_compatible", _build_openai_embedding)
register_embedding_provider("ollama", _build_ollama_embedding)
register_embedding_provider(
    "hash",
    lambda: HashingEmbeddingProvider(
        dimension=config.EMBEDDING_HASH_DIM, model=config.EMBEDDING_MODEL
    ),
)
register_reranker("openai", _build_openai_reranker)
register_reranker("openai-compatible", _build_openai_reranker)
register_reranker("openai_compatible", _build_openai_reranker)
