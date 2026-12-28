import hashlib
import math
import re
from typing import List

from app.config import Settings, get_settings
from app.utils.text import tokenize_lexical
from app.utils.vectors import normalize_vector


class EmbeddingService:
    """
    Wraps Gemini Embeddings API with a deterministic lexical+character n-gram
    hashed projection fallback for offline development and reproducible tests.
    """

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.dim = self.settings.embedding_dimension
        self._client = None

    def _get_client(self):
        if self._client is None and self.settings.gemini_api_key:
            try:
                from google import genai

                self._client = genai.Client(api_key=self.settings.gemini_api_key)
            except Exception:
                self._client = None
        return self._client

    def embed_text(self, text: str) -> List[float]:
        return self.embed_texts([text])[0]

    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []

        client = self._get_client()
        if client is not None:
            try:
                response = client.models.embed_content(
                    model=self.settings.gemini_embedding_model,
                    contents=texts,
                    config={"output_dimensionality": self.dim},
                )
                embeddings = getattr(response, "embeddings", None)
                if embeddings:
                    return [normalize_vector(list(e.values)) for e in embeddings]
            except Exception:
                pass

        return [self._local_semantic_embedding(t) for t in texts]

    def _local_semantic_embedding(self, text: str) -> List[float]:
        """
        Deterministic bag-of-stems + character trigram feature hashing vector.
        Preserves strong similarity for paraphrased stems (e.g. refram-ing / re-fram-ed)
        so semantic search and graph node deduplication work offline.
        """
        vec = [0.0] * self.dim
        tokens = tokenize_lexical(text)
        if not tokens:
            tokens = re.findall(r"[a-zA-Z0-9]+", text.lower()) or ["empty"]

        features: List[tuple[str, float]] = []
        for tok in tokens:
            stem = tok[:6] if len(tok) > 6 else tok
            features.append((f"w:{tok}", 2.0))
            features.append((f"s:{stem}", 1.5))
            padded = f"<{tok}>"
            for i in range(max(0, len(padded) - 2)):
                features.append((f"g:{padded[i:i+3]}", 0.5))

        for i in range(len(tokens) - 1):
            features.append((f"b:{tokens[i]}_{tokens[i+1]}", 1.2))

        for feat, weight in features:
            digest = hashlib.md5(feat.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:4], "big") % self.dim
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[idx] += sign * weight

        norm = math.sqrt(sum(v * v for v in vec))
        if norm == 0.0:
            return vec
        return [round(v / norm, 6) for v in vec]
