import io
import re
from pathlib import Path
from typing import List, Optional, Tuple
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup
from fastapi import HTTPException, status
from pypdf import PdfReader
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.models.entities import Document, DocumentChunk
from app.repositories.conversation_repository import ConversationRepository
from app.repositories.document_repository import DocumentRepository
from app.services.embedding_service import EmbeddingService
from app.services.llm_service import LLMService
from app.utils.text import clean_text, semantic_chunk_pages, sha256_bytes

ALLOWED_EXTENSIONS = {".pdf": "pdf", ".txt": "txt", ".md": "md", ".markdown": "md"}


class DocumentService:
    def __init__(
        self,
        db: Session,
        settings: Settings | None = None,
        embedding_service: EmbeddingService | None = None,
        llm_service: LLMService | None = None,
    ):
        self.db = db
        self.settings = settings or get_settings()
        self.repo = DocumentRepository(db)
        self.conv_repo = ConversationRepository(db)
        self.embedding_service = embedding_service or EmbeddingService(self.settings)
        self.llm_service = llm_service or LLMService(self.settings)

    def create_from_upload(
        self,
        user_id: str,
        filename: str,
        raw_bytes: bytes,
        title: Optional[str] = None,
        author: Optional[str] = None,
        conversation_id: Optional[str] = None,
    ) -> Tuple[Document, bool]:
        """
        Validate, deduplicate by SHA-256 checksum, store original bytes, and create
        a pending Document record. Returns (document, is_duplicate).
        """
        max_bytes = self.settings.max_upload_size_mb * 1024 * 1024
        if len(raw_bytes) == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file is empty.",
            )
        if len(raw_bytes) > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File exceeds maximum size of {self.settings.max_upload_size_mb} MB.",
            )

        ext = Path(filename).suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unsupported file type. Supported formats: PDF, TXT, MD.",
            )

        checksum = sha256_bytes(raw_bytes)
        existing = self.repo.get_by_checksum(user_id=user_id, checksum=checksum)
        if existing is not None:
            if conversation_id:
                self._attach_if_owned(conversation_id, user_id, existing.id)
            return existing, True

        source_type = ALLOWED_EXTENSIONS[ext]
        resolved_title = (title or Path(filename).stem.replace("_", " ").replace("-", " ")).strip()
        storage_path = self._store_file(user_id, checksum, ext, raw_bytes)

        doc = self.repo.create(
            user_id=user_id,
            title=resolved_title or "Untitled document",
            author=author,
            source_type=source_type,
            filename=filename,
            storage_path=storage_path,
            processing_status="pending",
            checksum=checksum,
        )
        if conversation_id:
            self._attach_if_owned(conversation_id, user_id, doc.id)
        return doc, False

    def create_from_url(
        self,
        user_id: str,
        url: str,
        title: Optional[str] = None,
        author: Optional[str] = None,
        conversation_id: Optional[str] = None,
    ) -> Tuple[Document, bool]:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Provide a valid http:// or https:// article URL.",
            )

        checksum = sha256_bytes(url.strip().encode("utf-8"))
        existing = self.repo.get_by_checksum(user_id=user_id, checksum=checksum)
        if existing is not None:
            if conversation_id:
                self._attach_if_owned(conversation_id, user_id, existing.id)
            return existing, True

        fallback_title = title or parsed.path.strip("/").split("/")[-1] or parsed.netloc
        doc = self.repo.create(
            user_id=user_id,
            title=fallback_title.replace("-", " ").replace("_", " ").strip()[:240],
            author=author,
            source_type="url",
            source_url=url.strip(),
            processing_status="pending",
            checksum=checksum,
        )
        if conversation_id:
            self._attach_if_owned(conversation_id, user_id, doc.id)
        return doc, False

    def process_document(self, document_id: str, user_id: str) -> Document:
        """
        Full ingestion pipeline:
        Extract text -> clean/normalize -> semantic chunking -> contextual metadata
        -> generate embeddings -> persist chunks -> extract initial knowledge graph concepts.
        """
        doc = self.repo.get_for_user(document_id, user_id)
        if doc is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

        doc.processing_status = "processing"
        doc.error_message = None
        self.db.commit()

        try:
            pages, detected_title = self._extract_pages(doc)
            if detected_title and (not doc.title or doc.title == urlparse(doc.source_url or "").netloc):
                doc.title = detected_title[:450]

            text_chunks = semantic_chunk_pages(
                pages,
                chunk_size_tokens=self.settings.chunk_size_tokens,
                chunk_overlap_tokens=self.settings.chunk_overlap_tokens,
            )
            if not text_chunks:
                raise ValueError("No readable text could be extracted from the document.")

            contextual_texts = [
                self.llm_service.generate_chunk_context(
                    title=doc.title,
                    author=doc.author,
                    section=tc.section,
                    chunk_text=tc.content,
                )
                for tc in text_chunks
            ]
            embeddings = self.embedding_service.embed_texts(contextual_texts)

            orm_chunks: List[DocumentChunk] = []
            for tc, ctx_text, emb in zip(text_chunks, contextual_texts, embeddings):
                orm_chunks.append(
                    DocumentChunk(
                        document_id=doc.id,
                        user_id=user_id,
                        content=tc.content,
                        contextual_content=ctx_text,
                        page_number=tc.page_number,
                        section=tc.section,
                        chunk_index=tc.chunk_index,
                        token_count=tc.token_count,
                        embedding=emb,
                    )
                )

            self.repo.replace_chunks(doc, orm_chunks)

            # Extract initial concepts into the Knowledge Graph (Trigger 1)
            from app.services.graph_service import GraphService

            graph_service = GraphService(
                db=self.db,
                settings=self.settings,
                embedding_service=self.embedding_service,
                llm_service=self.llm_service,
            )
            extracted_topics = graph_service.ingest_document_concepts(doc=doc, chunks=orm_chunks)
            doc.topics = extracted_topics[:10]
            doc.processing_status = "completed"
            self.db.commit()
            self.db.refresh(doc)
            return doc
        except Exception as exc:
            doc.processing_status = "failed"
            doc.error_message = str(exc)[:1000]
            self.db.commit()
            self.db.refresh(doc)
            return doc

    def delete_document(self, document_id: str, user_id: str) -> None:
        doc = self.repo.get_for_user(document_id, user_id)
        if doc is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
        if doc.storage_path and Path(doc.storage_path).exists():
            try:
                Path(doc.storage_path).unlink()
            except OSError:
                pass
        self.repo.delete(doc)

    def _attach_if_owned(self, conversation_id: str, user_id: str, document_id: str) -> None:
        conv = self.conv_repo.get_for_user(conversation_id, user_id)
        if conv is not None:
            self.conv_repo.attach_document(conv.id, document_id)

    def _store_file(self, user_id: str, checksum: str, ext: str, raw_bytes: bytes) -> str:
        # Store privately under user-scoped directory (or upload to Supabase Storage if configured)
        user_dir = self.settings.storage_path / user_id
        user_dir.mkdir(parents=True, exist_ok=True)
        dest = user_dir / f"{checksum}{ext}"
        dest.write_bytes(raw_bytes)

        if self.settings.supabase_url and self.settings.supabase_secret_key:
            try:
                storage_url = (
                    f"{self.settings.supabase_url.rstrip('/')}/storage/v1/object/"
                    f"{self.settings.supabase_storage_bucket}/{user_id}/{checksum}{ext}"
                )
                httpx.post(
                    storage_url,
                    content=raw_bytes,
                    headers={
                        "Authorization": f"Bearer {self.settings.supabase_secret_key}",
                        "apikey": self.settings.supabase_secret_key,
                        "x-upsert": "true",
                    },
                    timeout=15.0,
                )
            except Exception:
                pass

        return str(dest)

    def _extract_pages(self, doc: Document) -> Tuple[List[Tuple[Optional[int], str]], Optional[str]]:
        if doc.source_type == "url" and doc.source_url:
            resp = httpx.get(doc.source_url, follow_redirects=True, timeout=20.0)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")
            for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
                tag.decompose()
            page_title = soup.title.string.strip() if soup.title and soup.title.string else None
            article = soup.find("article") or soup.find("main") or soup.body or soup
            text = clean_text(article.get_text(separator="\n\n"))
            return [(1, text)], page_title

        if not doc.storage_path or not Path(doc.storage_path).exists():
            raise FileNotFoundError("Stored document file could not be found.")

        raw = Path(doc.storage_path).read_bytes()
        if doc.source_type == "pdf":
            reader = PdfReader(io.BytesIO(raw))
            pages: List[Tuple[Optional[int], str]] = []
            for idx, page in enumerate(reader.pages, start=1):
                extracted = page.extract_text() or ""
                if extracted.strip():
                    pages.append((idx, extracted))
            meta_title = None
            if reader.metadata and reader.metadata.title:
                meta_title = str(reader.metadata.title).strip()
            return pages, meta_title

        # TXT / Markdown
        decoded = raw.decode("utf-8", errors="replace")
        # Detect top H1 heading as title if present
        h1 = re.search(r"^#\s+(.+)$", decoded, flags=re.MULTILINE)
        detected = h1.group(1).strip() if h1 else None
        return [(1, decoded)], detected
