"use client";

import React, { useCallback, useEffect, useState } from "react";
import { FileText, RefreshCw, Trash2 } from "lucide-react";

import { AppShell } from "@/components/layout/AppShell";
import { DocumentUploader } from "@/components/documents/DocumentUploader";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/primitives";
import { api } from "@/lib/api";
import type { DocumentItem } from "@/types";

export default function DocumentsPage() {
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [loading, setLoading] = useState(true);

  const loadDocuments = useCallback(async () => {
    try {
      const data = await api.listDocuments();
      setDocuments(data);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadDocuments();
  }, [loadDocuments]);

  // Poll while any document is pending or processing
  useEffect(() => {
    const inFlight = documents.some(
      (d) => d.processing_status === "pending" || d.processing_status === "processing"
    );
    if (!inFlight) return;
    const timer = setInterval(loadDocuments, 2500);
    return () => clearInterval(timer);
  }, [documents, loadDocuments]);

  const handleDelete = async (id: string) => {
    await api.deleteDocument(id);
    setDocuments((prev) => prev.filter((d) => d.id !== id));
  };

  return (
    <AppShell>
      <div className="mx-auto max-w-4xl px-6 py-8 space-y-6">
        <div className="flex items-center justify-between border-b border-[#e5e5e5] pb-4">
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-[#171717]">
              Documents
            </h1>
            <p className="mt-1 text-xs text-[#737373]">
              Upload PDFs, Markdown notes, text files, or web articles. Deduplicated automatically by checksum.
            </p>
          </div>
          <Button variant="secondary" size="sm" onClick={loadDocuments}>
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </Button>
        </div>

        <DocumentUploader onUploaded={() => loadDocuments()} />

        <div className="space-y-3">
          <h2 className="text-xs font-semibold uppercase tracking-widest text-[#737373]">
            Indexed Library ({documents.length})
          </h2>

          {loading ? (
            <p className="text-xs text-[#737373]">Loading documents...</p>
          ) : documents.length === 0 ? (
            <div className="rounded-lg border border-[#e5e5e5] bg-[#fafafa] p-8 text-center text-xs text-[#737373]">
              No documents uploaded yet. Add your first book chapter, research paper, or article above.
            </div>
          ) : (
            <div className="divide-y divide-[#e5e5e5] rounded-lg border border-[#e5e5e5] bg-white">
              {documents.map((doc) => (
                <div
                  key={doc.id}
                  className="flex flex-col gap-2 p-4 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="min-w-0 space-y-1">
                    <div className="flex items-center gap-2">
                      <FileText className="h-4 w-4 shrink-0 text-[#737373]" />
                      <span className="truncate text-sm font-medium text-[#171717]">
                        {doc.title}
                      </span>
                      <Badge>{doc.source_type.toUpperCase()}</Badge>
                      <Badge
                        variant={
                          doc.processing_status === "completed"
                            ? "default"
                            : doc.processing_status === "failed"
                              ? "outline"
                              : "accent"
                        }
                      >
                        {doc.processing_status}
                      </Badge>
                    </div>
                    <div className="text-xs text-[#737373]">
                      {doc.author ? `${doc.author} · ` : ""}
                      {doc.chunk_count} chunks · Uploaded{" "}
                      {new Date(doc.created_at).toLocaleDateString()}
                    </div>
                    {doc.topics.length > 0 && (
                      <div className="flex flex-wrap gap-1 pt-1">
                        {doc.topics.slice(0, 6).map((t) => (
                          <Badge key={t} variant="muted">
                            {t}
                          </Badge>
                        ))}
                      </div>
                    )}
                    {doc.error_message && (
                      <p className="text-xs text-red-600">{doc.error_message}</p>
                    )}
                  </div>

                  <Button
                    variant="danger"
                    size="sm"
                    onClick={() => handleDelete(doc.id)}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    Delete
                  </Button>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </AppShell>
  );
}
