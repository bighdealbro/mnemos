"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Plus, Trash2 } from "lucide-react";

import { AppShell } from "@/components/layout/AppShell";
import { Button } from "@/components/ui/button";
import { Badge, Input, Textarea } from "@/components/ui/primitives";
import { useAuth } from "@/hooks/useAuth";
import { api } from "@/lib/api";
import type { MemoryItem } from "@/types";

export default function SettingsPage() {
  const { user, refreshProfile } = useAuth();
  const [displayName, setDisplayName] = useState(user?.display_name || "");
  const [explanationStyle, setExplanationStyle] = useState(
    String(user?.preferences?.explanation_style || "balanced")
  );
  const [savedNotice, setSavedNotice] = useState(false);

  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [memoryType, setMemoryType] = useState<MemoryItem["memory_type"]>("preference");
  const [memoryContent, setMemoryContent] = useState("");

  const loadMemories = useCallback(async () => {
    const data = await api.listMemories();
    setMemories(data);
  }, []);

  useEffect(() => {
    if (user) {
      setDisplayName(user.display_name);
      setExplanationStyle(String(user.preferences?.explanation_style || "balanced"));
    }
    loadMemories().catch(() => {});
  }, [user, loadMemories]);

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.updateProfile({
      display_name: displayName,
      preferences: { explanation_style: explanationStyle, cite_pages: true },
    });
    await refreshProfile();
    setSavedNotice(true);
    setTimeout(() => setSavedNotice(false), 2000);
  };

  const handleAddMemory = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!memoryContent.trim()) return;
    await api.createMemory({
      memory_type: memoryType,
      content: memoryContent.trim(),
    });
    setMemoryContent("");
    await loadMemories();
  };

  return (
    <AppShell>
      <div className="mx-auto max-w-3xl px-6 py-8 space-y-8">
        <div className="border-b border-[#e5e5e5] pb-4">
          <h1 className="text-xl font-semibold tracking-tight text-[#171717]">
            Settings &amp; Memory
          </h1>
          <p className="mt-1 text-xs text-[#737373]">
            Configure your workspace preferences and inspect or delete durable memories used during retrieval.
          </p>
        </div>

        {/* Account & Explanation Preferences */}
        <form
          onSubmit={handleSaveProfile}
          className="rounded-lg border border-[#e5e5e5] bg-white p-5 space-y-4"
        >
          <h2 className="text-sm font-medium text-[#171717]">Account preferences</h2>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div className="space-y-1">
              <label className="text-xs font-medium text-[#525252]">Display name</label>
              <Input
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
              />
            </div>
            <div className="space-y-1">
              <label className="text-xs font-medium text-[#525252]">
                Preferred explanation style
              </label>
              <select
                value={explanationStyle}
                onChange={(e) => setExplanationStyle(e.target.value)}
                className="h-9 w-full rounded-md border border-[#e5e5e5] bg-white px-3 text-sm"
              >
                <option value="balanced">Balanced scholarly synthesis</option>
                <option value="comparative">Comparative across thinkers</option>
                <option value="concise">Concise bullet points</option>
                <option value="socratic">Socratic &amp; exploratory</option>
              </select>
            </div>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-xs text-[#2563eb]">
              {savedNotice ? "Preferences saved." : ""}
            </span>
            <Button type="submit" size="sm">
              Save preferences
            </Button>
          </div>
        </form>

        {/* Inspectable & Deletable Long-Term Memories */}
        <div className="rounded-lg border border-[#e5e5e5] bg-white p-5 space-y-4">
          <div>
            <h2 className="text-sm font-medium text-[#171717]">
              Long-term memories ({memories.length})
            </h2>
            <p className="text-xs text-[#737373] mt-0.5">
              Mnemos selectively retains recurring interests, preferred explanation styles, and explicitly saved insights.
              Deleted memories immediately stop entering retrieval.
            </p>
          </div>

          <form onSubmit={handleAddMemory} className="space-y-2 rounded-md border border-[#e5e5e5] bg-[#fafafa] p-3">
            <div className="flex gap-2">
              <select
                value={memoryType}
                onChange={(e) => setMemoryType(e.target.value as MemoryItem["memory_type"])}
                className="h-8 rounded-md border border-[#e5e5e5] bg-white px-2 text-xs"
              >
                <option value="preference">Preference</option>
                <option value="interest">Recurring interest</option>
                <option value="insight">Saved insight</option>
                <option value="question">Open question</option>
              </select>
              <Button type="submit" size="sm" variant="secondary">
                <Plus className="h-3.5 w-3.5" />
                Add memory
              </Button>
            </div>
            <Textarea
              rows={2}
              placeholder="Example: Prefer comparative explanations contrasting philosophical traditions."
              value={memoryContent}
              onChange={(e) => setMemoryContent(e.target.value)}
            />
          </form>

          {memories.length === 0 ? (
            <p className="text-xs text-[#737373] py-4">No memories stored yet.</p>
          ) : (
            <div className="divide-y divide-[#e5e5e5]">
              {memories.map((mem) => (
                <div
                  key={mem.id}
                  className="flex items-start justify-between gap-3 py-3"
                >
                  <div className="space-y-1">
                    <Badge variant="muted">{mem.memory_type}</Badge>
                    <p className="text-xs leading-relaxed text-[#171717]">{mem.content}</p>
                  </div>
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={async () => {
                      await api.deleteMemory(mem.id);
                      await loadMemories();
                    }}
                    title="Delete memory"
                  >
                    <Trash2 className="h-3.5 w-3.5 text-[#737373]" />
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
