"use client";

import React, { useState } from "react";
import { Globe, Upload } from "lucide-react";

import { api } from "@/lib/api";
import type { DocumentItem } from "@/types";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/primitives";

interface Props {
  conversationId?: string;
  onUploaded: (doc: DocumentItem) => void;
}

export function DocumentUploader({ conversationId, onUploaded }: Props) {
  const [mode, setMode] = useState<"file" | "url">("file");
  const [file, setFile] = useState<File | null>(null);
  const [url, setUrl] = useState("");
  const [title, setTitle] = useState("");
  const [author, setAuthor] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      let doc: DocumentItem;
      if (mode === "file") {
        if (!file) throw new Error("Choose a PDF, TXT, or Markdown file first.");
        const form = new FormData();
        form.append("file", file);
        if (title.trim()) form.append("title", title.trim());
        if (author.trim()) form.append("author", author.trim());
        if (conversationId) form.append("conversation_id", conversationId);
        doc = await api.uploadDocument(form);
      } else {
        if (!url.trim()) throw new Error("Enter a valid article URL.");
        doc = await api.ingestUrl({
          url: url.trim(),
          title: title.trim() || undefined,
          author: author.trim() || undefined,
          conversation_id: conversationId,
        });
      }
      setFile(null);
      setUrl("");
      setTitle("");
      setAuthor("");
      onUploaded(doc);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <form
      onSubmit={handleSubmit}
      className="rounded-lg border border-[#e5e5e5] bg-white p-4 space-y-3"
    >
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-medium text-[#171717]">Add source material</h3>
        <div className="inline-flex rounded-md border border-[#e5e5e5] p-0.5 bg-[#f5f5f5]">
          <button
            type="button"
            onClick={() => setMode("file")}
            className={`px-2.5 py-1 text-xs rounded ${
              mode === "file" ? "bg-white text-[#171717] font-medium" : "text-[#737373]"
            }`}
          >
            <Upload className="inline h-3 w-3 mr-1" />
            File
          </button>
          <button
            type="button"
            onClick={() => setMode("url")}
            className={`px-2.5 py-1 text-xs rounded ${
              mode === "url" ? "bg-white text-[#171717] font-medium" : "text-[#737373]"
            }`}
          >
            <Globe className="inline h-3 w-3 mr-1" />
            Web URL
          </button>
        </div>
      </div>

      {mode === "file" ? (
        <label className="flex cursor-pointer flex-col items-center justify-center rounded-md border border-dashed border-[#d4d4d4] bg-[#fafafa] px-4 py-6 text-center hover:bg-[#f5f5f5]">
          <Upload className="h-5 w-5 text-[#737373] mb-1.5" />
          <span className="text-xs font-medium text-[#171717]">
            {file ? file.name : "Select PDF, Markdown (.md), or Text (.txt)"}
          </span>
          <span className="text-[11px] text-[#737373] mt-0.5">
            Automatic semantic chunking, contextual indexing, and concept extraction
          </span>
          <input
            type="file"
            accept=".pdf,.txt,.md,.markdown"
            className="hidden"
            onChange={(e) => setFile(e.target.files?.[0] || null)}
          />
        </label>
      ) : (
        <Input
          type="url"
          placeholder="https://plato.stanford.edu/entries/stoicism/"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
        />
      )}

      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        <Input
          placeholder="Title (optional)"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
        />
        <Input
          placeholder="Author (optional)"
          value={author}
          onChange={(e) => setAuthor(e.target.value)}
        />
      </div>

      {error && <p className="text-xs text-red-600">{error}</p>}

      <div className="flex justify-end">
        <Button type="submit" disabled={submitting} size="sm">
          {submitting ? "Ingesting..." : mode === "file" ? "Upload & Index" : "Fetch & Index"}
        </Button>
      </div>
    </form>
  );
}
