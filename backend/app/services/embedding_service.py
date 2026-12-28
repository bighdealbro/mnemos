import hashlib
import math
import re
from typing import List

from app.config import Settings, get_settings
from app.utils.text import tokenize_lexical
from app.utils.vectors import normalize_vector


class EmbeddingService:
    """
    Wraps LangChain GoogleGenerativeAIEmbeddings / google-genai Embeddings API
    (supporting both AI Studio `AIza...` and Vertex Express `AQ....` keys)
    with a deterministic lexical + character n-gram projection fallback for
    offline development and reproducible tests.
    """

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.dim = self.settings.embedding_dimension
        self._lc_embeddings = None
        self._genai_client = None

    def _get_langchain_embeddings(self):
        if self._lc_embeddings is None and self.settings.gemini_api_key and not self.settings.is_vertex_express_key:
            try:
                from langchain_google_genai import GoogleGenerativeAIEmbeddings

                self._lc_embeddings = GoogleGenerativeAIEmbeddings(
                    model=f"models/{self.settings.gemini_embedding_model}"
                    if not self.settings.gemini_embedding_model.startswith("models/")
                    else self.settings.gemini_embedding_model,
                    google_api_key=self.settings.gemini_api_key,
                )
            except Exception:
                self._lc_embeddings = None
        return self._lc_embeddings

    def _get_genai_client(self):
        if self._genai_client is None and self.settings.gemini_api_key:
            try:
                from google import genai

                if self.settings.is_vertex_express_key:
                    self._genai_client = genai.Client(
                        vertexai=True, api_key=self.settings.gemini_api_key
                    )
                else:
                    self._genai_client = genai.Client(api_key=self.settings.gemini_api_key)
            except Exception:
                self._genai_client = None
        return self._genai_client

    def embed_text(self, text: str) -> List[float]:
        return self.embed_texts([text])[0]

    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []

        # 1. Try LangChain GoogleGenerativeAIEmbeddings (traced cleanly with LangSmith)
        lc = self._get_langchain_embeddings()
        if lc is not None:
            try:
                vecs = lc.embed_documents(texts, output_dimensionality=self.dim)
                if vecs and len(vecs) == len(texts):
                    return [normalize_vector(list(v)) for v in vecs]
            except Exception:
                pass

        # 2. Try google-genai SDK directly (handles Vertex Express & AI Studio keys)
        client = self._get_genai_client()
        if client is not None:
            model_candidates = [self.settings.gemini_embedding_model]
            if self.settings.is_vertex_express_key and "text-embedding-004" not in model_candidates:
                model_candidates.append("text-embedding-004")
            for model_name in model_candidates:
                try:
                    response = client.models.embed_content(
                        model=model_name,
                        contents=texts,
                        config={"output_dimensionality": self.dim},
                    )
                    embeddings = getattr(response, "embeddings", None)
                    if embeddings:
                        return [normalize_vector(list(e.values)) for e in embeddings]
                except Exception:
                    continue

        # 3. Deterministic offline semantic fallback
        return [self._local_semantic_embedding(t) for t in texts]

    def _local_semantic_embedding(self, text: str) -> List[float]:
        """
        Deterministic bag-of-stems + character trigram feature hashing vector.
        Preserves similarity for paraphrased stems so search and graph deduplication work offline.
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
