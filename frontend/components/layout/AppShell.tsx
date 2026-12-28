"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  BookOpen,
  FileText,
  Lightbulb,
  LogOut,
  Menu,
  MessageSquare,
  Network,
  Plus,
  Search,
  Settings,
  Trash2,
  X,
} from "lucide-react";

import { useAuth } from "@/hooks/useAuth";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import type { Conversation } from "@/types";
import { Button } from "@/components/ui/button";

export function AppShell({ children }: { children: React.ReactNode }) {
  const { user, loading, signOut } = useAuth();
  const router = useRouter();
  const pathname = usePathname();
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [search, setSearch] = useState("");
  const [mobileOpen, setMobileOpen] = useState(false);
  const [creating, setCreating] = useState(false);

  const loadConversations = useCallback(async (query?: string) => {
    try {
      const data = await api.listConversations(query);
      setConversations(data);
    } catch {
      // ignore transient errors
    }
  }, []);

  useEffect(() => {
    if (!loading && !user) {
      router.replace("/login");
    }
  }, [loading, user, router]);

  useEffect(() => {
    if (user) {
      const handle = setTimeout(() => {
        loadConversations(search || undefined);
      }, 150);
      return () => clearTimeout(handle);
    }
  }, [user, search, pathname, loadConversations]);

  const handleNewConversation = async () => {
    setCreating(true);
    try {
      const conv = await api.createConversation("Untitled conversation");
      setConversations((prev) => [conv, ...prev]);
      setMobileOpen(false);
      router.push(`/chat/${conv.id}`);
    } finally {
      setCreating(false);
    }
  };

  const handleDeleteConversation = async (e: React.MouseEvent, id: string) => {
    e.preventDefault();
    e.stopPropagation();
    await api.deleteConversation(id);
    setConversations((prev) => prev.filter((c) => c.id !== id));
    if (pathname === `/chat/${id}`) {
      router.push("/workspace");
    }
  };

  if (loading || !user) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-white text-sm text-[#737373]">
        Authenticating workspace...
      </div>
    );
  }

  const workspaceNav = [
    { href: "/workspace", label: "Overview", icon: BookOpen },
    { href: "/documents", label: "Documents", icon: FileText },
    { href: "/graph", label: "Knowledge graph", icon: Network },
    { href: "/insights", label: "Saved insights", icon: Lightbulb },
    { href: "/settings", label: "Settings", icon: Settings },
  ];

  const sidebarContent = (
    <div className="flex h-full flex-col bg-[#fafafa] border-r border-[#e5e5e5]">
      <div className="flex items-center justify-between px-4 py-4 border-b border-[#e5e5e5]">
        <Link href="/workspace" className="flex items-center gap-2">
          <span className="h-2.5 w-2.5 rounded-full bg-[#171717]" />
          <span className="text-base font-semibold tracking-tight text-[#171717]">
            mnemos
          </span>
        </Link>
        <button
          className="md:hidden text-[#737373] hover:text-[#171717]"
          onClick={() => setMobileOpen(false)}
          aria-label="Close menu"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="p-3 space-y-2.5">
        <Button
          onClick={handleNewConversation}
          disabled={creating}
          className="w-full justify-start"
          size="md"
        >
          <Plus className="h-4 w-4" />
          New conversation
        </Button>

        <div className="relative">
          <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-[#737373]" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search library..."
            className="h-8 w-full rounded-md border border-[#e5e5e5] bg-white pl-8 pr-2.5 text-xs text-[#171717] placeholder:text-[#737373] focus:border-[#171717] focus:outline-none"
          />
        </div>
      </div>

      <div className="flex-1 overflow-y-auto px-3 py-1 space-y-5">
        <div>
          <div className="px-2 pb-1.5 text-[10px] font-semibold uppercase tracking-widest text-[#737373]">
            Library
          </div>
          <div className="space-y-0.5">
            {conversations.length === 0 ? (
              <p className="px-2 py-2 text-xs text-[#737373]">No conversations yet.</p>
            ) : (
              conversations.map((conv) => {
                const active = pathname === `/chat/${conv.id}`;
                return (
                  <Link
                    key={conv.id}
                    href={`/chat/${conv.id}`}
                    onClick={() => setMobileOpen(false)}
                    className={cn(
                      "group flex items-center justify-between rounded-md px-2 py-1.5 text-xs transition-colors",
                      active
                        ? "bg-white text-[#171717] font-medium border border-[#e5e5e5]"
                        : "text-[#525252] hover:bg-[#f0f0f0] hover:text-[#171717]"
                    )}
                  >
                    <span className="flex items-center gap-2 truncate">
                      <MessageSquare className="h-3.5 w-3.5 shrink-0 text-[#737373]" />
                      <span className="truncate">{conv.title}</span>
                    </span>
                    <button
                      onClick={(e) => handleDeleteConversation(e, conv.id)}
                      className="opacity-0 group-hover:opacity-100 text-[#737373] hover:text-red-600 p-0.5"
                      title="Delete conversation"
                    >
                      <Trash2 className="h-3 w-3" />
                    </button>
                  </Link>
                );
              })
            )}
          </div>
        </div>

        <div>
          <div className="px-2 pb-1.5 text-[10px] font-semibold uppercase tracking-widest text-[#737373]">
            Workspace
          </div>
          <nav className="space-y-0.5">
            {workspaceNav.map((item) => {
              const Icon = item.icon;
              const active = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={() => setMobileOpen(false)}
                  className={cn(
                    "flex items-center gap-2 rounded-md px-2 py-1.5 text-xs transition-colors",
                    active
                      ? "bg-white text-[#171717] font-medium border border-[#e5e5e5]"
                      : "text-[#525252] hover:bg-[#f0f0f0] hover:text-[#171717]"
                  )}
                >
                  <Icon className="h-3.5 w-3.5 text-[#737373]" />
                  {item.label}
                </Link>
              );
            })}
          </nav>
        </div>
      </div>

      <div className="border-t border-[#e5e5e5] p-3 flex items-center justify-between gap-2">
        <div className="min-w-0">
          <div className="truncate text-xs font-medium text-[#171717]">
            {user.display_name || "Scholar"}
          </div>
          <div className="truncate text-[11px] text-[#737373]">{user.email}</div>
        </div>
        <button
          onClick={signOut}
          className="rounded-md p-1.5 text-[#737373] hover:bg-[#f0f0f0] hover:text-[#171717]"
          title="Sign out"
        >
          <LogOut className="h-4 w-4" />
        </button>
      </div>
    </div>
  );

  return (
    <div className="flex h-screen w-full overflow-hidden bg-white">
      <aside className="hidden w-64 shrink-0 md:block">{sidebarContent}</aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex md:hidden">
          <div className="w-64">{sidebarContent}</div>
          <div
            className="flex-1 bg-black/25"
            onClick={() => setMobileOpen(false)}
          />
        </div>
      )}

      <div className="flex flex-1 flex-col min-w-0 overflow-hidden">
        <header className="flex h-12 items-center justify-between border-b border-[#e5e5e5] px-4 md:hidden">
          <button
            onClick={() => setMobileOpen(true)}
            className="text-[#171717]"
            aria-label="Open navigation"
          >
            <Menu className="h-5 w-5" />
          </button>
          <span className="text-sm font-semibold tracking-tight">mnemos</span>
          <div className="w-5" />
        </header>

        <main className="flex-1 overflow-y-auto">{children}</main>
      </div>
    </div>
  );
}
