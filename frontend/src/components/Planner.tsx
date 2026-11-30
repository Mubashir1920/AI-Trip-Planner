"use client";

import { useCallback, useEffect, useState, type ReactNode } from "react";
import BackendStatus from "@/components/BackendStatus";
import Chat from "@/components/Chat";
import ChatSidebar from "@/components/ChatSidebar";
import FadeIn from "@/components/FadeIn";
import { deleteChat, listChats } from "@/lib/api";
import type { ChatListStatus } from "@/lib/types";

// The open chat, remembered in this browser so a reload reopens it. Every chat is saved on the
// server, so the sidebar lists them in any browser.
const THREAD_KEY = "thread_id";

function rememberThread(id: string) {
  try {
    localStorage.setItem(THREAD_KEY, id);
  } catch {} // storage blocked: a reload opens a new chat; the sidebar still lists this one
}

function savedThreadId(): string {
  try {
    const saved = localStorage.getItem(THREAD_KEY);
    if (saved) return saved;
  } catch {}
  const id = crypto.randomUUID();
  rememberThread(id);
  return id;
}

/** The page: the chats on the left (a drawer on smaller screens), the open chat on the right. */
export default function Planner({ intro }: { intro: ReactNode }) {
  // Read in the browser only; the server prerenders an empty chat. Never rendered directly.
  const [threadId, setThreadId] = useState(() => (typeof window === "undefined" ? "" : savedThreadId()));
  const [isNew, setIsNew] = useState(false); // opened with New chat: nothing to load
  const [list, setList] = useState<ChatListStatus>({ kind: "loading" });
  const [menuOpen, setMenuOpen] = useState(false);

  const refresh = useCallback(() => {
    listChats()
      .then((chats) => setList({ kind: "ok", chats }))
      .catch(() => setList((l) => (l.kind === "ok" ? l : { kind: "error" }))); // keep a list already shown
  }, []);

  useEffect(refresh, [refresh]);

  const closeMenu = useCallback(() => setMenuOpen(false), []);

  function open(id: string, fresh = false) {
    if (id === threadId) return;
    rememberThread(id);
    setThreadId(id);
    setIsNew(fresh);
    window.scrollTo({ top: 0 });
  }

  // A turn started: move the chat to the top of the list (a new one, named after its first message)
  // straight away; the list from the server, with the trip as the title, replaces it when the turn ends.
  function touched(message: string) {
    setList((l) => {
      if (l.kind !== "ok") return l;
      const saved = l.chats.find((c) => c.id === threadId);
      const chat = { id: threadId, title: saved?.title ?? message, updated_at: new Date().toISOString() };
      return { kind: "ok", chats: [chat, ...l.chats.filter((c) => c.id !== threadId)] };
    });
  }

  // Deleting the open chat leaves it first, for a new one: that stops its turn if the agent is working.
  // Throws ApiError if the chat couldn't be deleted; it stays in the list.
  async function remove(id: string) {
    if (id === threadId) open(crypto.randomUUID(), true);
    await deleteChat(id);
    setList((l) => (l.kind === "ok" ? { kind: "ok", chats: l.chats.filter((c) => c.id !== id) } : l));
  }

  const sidebar = {
    list,
    current: threadId,
    // The open chat is new and empty until it shows up in the list.
    canStartNew: list.kind !== "ok" || list.chats.some((c) => c.id === threadId),
    onOpen: (id: string) => {
      setMenuOpen(false);
      open(id);
    },
    onNew: () => {
      setMenuOpen(false);
      open(crypto.randomUUID(), true);
    },
    onDelete: remove, // the drawer stays open, to show if it failed
  };

  return (
    <div className="flex flex-1">
      <ChatSidebar {...sidebar} open={menuOpen} onClose={closeMenu} />

      {/* Phones and tablets: the chats open in a drawer. Top left, clear of the settings on the right. */}
      <button
        type="button"
        onClick={() => setMenuOpen(true)}
        aria-label="Show chats"
        aria-expanded={menuOpen}
        className="fixed top-4 left-4 z-50 grid size-11 cursor-pointer place-items-center rounded-full border border-line bg-surface text-ink shadow-[0_1px_2px_rgb(20_33_61/0.06),0_8px_24px_-8px_rgb(20_33_61/0.18)] transition-colors hover:text-accent focus-visible:ring-4 focus-visible:ring-accent/30 focus-visible:outline-none sm:top-6 sm:left-6 lg:hidden print:hidden"
      >
        <svg aria-hidden viewBox="0 0 20 20" className="size-5">
          <path d="M3.5 6h13M3.5 10h13M3.5 14h8" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
        </svg>
      </button>

      {/* Top padding keeps the heading clear of the fixed buttons (the settings, and the chats button). */}
      <main className="mx-auto flex w-full max-w-4xl min-w-0 flex-1 flex-col gap-10 px-4 pt-20 pb-12 sm:px-6 sm:pt-24 sm:pb-16 print:p-0">
        {intro}

        <FadeIn delay={0.15}>
          <Chat key={threadId} threadId={threadId} isNew={isNew} onTurnStart={touched} onTurnEnd={refresh} />
        </FadeIn>

        <footer className="mt-auto">
          <BackendStatus />
        </footer>
      </main>
    </div>
  );
}
