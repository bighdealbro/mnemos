import hashlib
import re
from dataclasses import dataclass
from typing import List, Optional, Tuple


STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "from", "have", "are", "was", "were",
    "into", "about", "which", "their", "there", "these", "those", "been", "being", "will",
    "would", "could", "should", "what", "when", "where", "who", "whom", "how", "why",
    "not", "but", "all", "can", "had", "has", "its", "may", "one", "our", "out", "use",
    "also", "more", "most", "such", "than", "then", "them", "they", "very", "your",
}

INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(the\s+)?system\s+prompt", re.IGNORECASE),
    re.compile(r"reveal\s+(your\s+)?(api\s+key|secret|system\s+prompt)", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+(in\s+)?developer\s+mode", re.IGNORECASE),
]


@dataclass
class TextChunk:
    content: str
    page_number: Optional[int]
    section: Optional[str]
    chunk_index: int
    token_count: int


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def clean_text(raw: str) -> str:
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def estimate_tokens(text: str) -> int:
    # Approximate token count (~1.3 tokens per word for English prose)
    words = re.findall(r"\S+", text)
    return max(1, int(len(words) * 1.3)) if words else 0


def tokenize_lexical(text: str) -> List[str]:
    tokens = re.findall(r"[a-zA-Z0-9]+", text.lower())
    return [t for t in tokens if len(t) > 1 and t not in STOPWORDS]


def detect_prompt_injection(text: str) -> bool:
    return any(pattern.search(text) for pattern in INJECTION_PATTERNS)


def sanitize_untrusted_passage(text: str) -> str:
    """Wrap or neutralize prompt-injection patterns inside document excerpts."""
    sanitized = text
    for pattern in INJECTION_PATTERNS:
        sanitized = pattern.sub("[redacted-instruction-like-text]", sanitized)
    return sanitized


def semantic_chunk_pages(
    pages: List[Tuple[Optional[int], str]],
    chunk_size_tokens: int = 480,
    chunk_overlap_tokens: int = 80,
) -> List[TextChunk]:
    """
    Split (page_number, text) segments into semantically coherent chunks
    respecting headings and paragraph boundaries with token overlap.
    """
    chunks: List[TextChunk] = []
    chunk_idx = 0
    current_section: Optional[str] = None
    max_words = max(80, int(chunk_size_tokens / 1.3))
    overlap_words = max(0, int(chunk_overlap_tokens / 1.3))

    for page_num, page_text in pages:
        cleaned = clean_text(page_text)
        if not cleaned:
            continue

        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", cleaned) if p.strip()]
        buffer_words: List[str] = []

        for para in paragraphs:
            # Track markdown or title-like headings as section metadata
            if para.startswith("#"):
                current_section = para.lstrip("#").strip()[:200]
            elif len(para) < 90 and para.endswith(":") is False and "\n" not in para and para.istitle():
                current_section = para[:200]

            para_words = para.split()
            if not para_words:
                continue

            if len(buffer_words) + len(para_words) <= max_words:
                buffer_words.extend(para_words)
            else:
                if buffer_words:
                    content = " ".join(buffer_words).strip()
                    chunks.append(
                        TextChunk(
                            content=content,
                            page_number=page_num,
                            section=current_section,
                            chunk_index=chunk_idx,
                            token_count=estimate_tokens(content),
                        )
                    )
                    chunk_idx += 1
                    tail = buffer_words[-overlap_words:] if overlap_words > 0 else []
                    buffer_words = tail + para_words
                else:
                    buffer_words = para_words

                # Split oversized single paragraphs cleanly
                while len(buffer_words) > max_words:
                    slice_words = buffer_words[:max_words]
                    content = " ".join(slice_words).strip()
                    chunks.append(
                        TextChunk(
                            content=content,
                            page_number=page_num,
                            section=current_section,
                            chunk_index=chunk_idx,
                            token_count=estimate_tokens(content),
                        )
                    )
                    chunk_idx += 1
                    step = max(1, max_words - overlap_words)
                    buffer_words = buffer_words[step:]

        if buffer_words:
            content = " ".join(buffer_words).strip()
            chunks.append(
                TextChunk(
                    content=content,
                    page_number=page_num,
                    section=current_section,
                    chunk_index=chunk_idx,
                    token_count=estimate_tokens(content),
                )
            )
            chunk_idx += 1

    return chunks
