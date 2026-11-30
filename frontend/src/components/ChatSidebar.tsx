"use client";

import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { ApiError } from "@/lib/api";
import { useToday } from "@/lib/validate";
import type { ChatListStatus, ChatSummary } from "@/lib/types";

const DAY = 86_400_000;

/** The chats grouped by when they were last active (today being YYYY-MM-DD, local), newest first. */
function byDay(chats: ChatSummary[], today: string) {
  const midnight = new Date(`${today}T00:00`).getTime();
  const groups = [
    { label: "Today", from: midnight, chats: [] as ChatSummary[] },
    { label: "Yesterday", from: midnight - DAY, chats: [] as ChatSummary[] },
    { label: "Last 7 days", from: midnight - 6 * DAY, chats: [] as ChatSummary[] },
    { label: "Older", from: -Infinity, chats: [] as ChatSummary[] },
  ];
  for (const chat of chats) {
    const time = new Date(chat.updated_at).getTime();
    (groups.find((g) => time >= g.from) ?? groups[groups.length - 1]).chats.push(chat);
  }
  return groups.filter((g) => g.chats.length > 0);
}

type Props = {
  list: ChatListStatus;
  current: string; // the open chat's id
  canStartNew: boolean; // false while the open chat is new and empty
  onOpen: (id: string) => void;
  onNew: () => void;
  onDelete: (id: string) => Promise<void>; // throws if the chat couldn't be deleted
};

/** A chat being deleted: asked to confirm, deleting, or it failed (with why). */
type Removing = { id: string; deleting: boolean; error?: string };

/**
 * The saved chats, with New chat on top, each with a delete button (asks first). A column on the left on wide screens; on phones and
 * tablets, a drawer opened from the menu button (`open`, closed with `onClose`).
 */
export default function ChatSidebar({ open, onClose, ...props }: Props & { open: boolean; onClose: () => void }) {
  // Escape closes the drawer.
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  return (
    <>
      <aside className="sticky top-0 hidden h-dvh w-72 shrink-0 border-r border-line bg-surface lg:block print:hidden">
        <ChatNav {...props} />
      </aside>

      <AnimatePresence>
        {open && (
          <>
            <motion.div
              key="backdrop"
              aria-hidden
              onClick={onClose}
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="fixed inset-0 z-60 bg-black/40 lg:hidden"
            />
            <motion.aside
              key="drawer"
              role="dialog"
              aria-modal
              aria-label="Chats"
              initial={{ x: "-100%" }}
              animate={{ x: 0 }}
              exit={{ x: "-100%" }}
              transition={{ type: "spring", stiffness: 380, damping: 36 }}
              className="fixed inset-y-0 left-0 z-70 w-72 max-w-[85vw] bg-surface shadow-2xl lg:hidden"
            >
              <ChatNav {...props} onClose={onClose} />
            </motion.aside>
          </>
        )}
      </AnimatePresence>
    </>
  );
}

function ChatNav({ list, current, canStartNew, onOpen, onNew, onDelete, onClose }: Props & { onClose?: () => void }) {
  const today = useToday();
  const [removing, setRemoving] = useState<Removing | null>(null);

  async function confirmDelete(id: string) {
    setRemoving({ id, deleting: true });
    try {
      await onDelete(id);
      setRemoving(null);
    } catch (err) {
      const error = err instanceof ApiError ? err.message : "Couldn't delete the chat. Try again.";
      setRemoving({ id, deleting: false, error });
    }
  }

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-2 p-3">
        <button
          type="button"
          onClick={onNew}
          disabled={!canStartNew}
          autoFocus={Boolean(onClose)}
          className="flex flex-1 cursor-pointer items-center justify-center gap-2 rounded-xl bg-accent px-4 py-2.5 font-semibold text-on-accent transition-colors hover:bg-accent-hover focus-visible:ring-4 focus-visible:ring-accent/30 focus-visible:outline-none disabled:cursor-default disabled:opacity-50 disabled:hover:bg-accent"
        >
          <svg aria-hidden viewBox="0 0 20 20" className="size-4">
            <path d="M10 4v12M4 10h12" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
          </svg>
          New chat
        </button>
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            aria-label="Close chats"
            className="grid size-11 shrink-0 cursor-pointer place-items-center rounded-xl text-muted transition-colors hover:bg-paper hover:text-ink focus-visible:ring-4 focus-visible:ring-accent/30 focus-visible:outline-none"
          >
            <svg aria-hidden viewBox="0 0 20 20" className="size-4">
              <path d="m5 5 10 10M15 5 5 15" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
            </svg>
          </button>
        )}
      </div>

      <nav aria-label="Saved chats" className="flex-1 overflow-y-auto px-3 pb-6">
        {list.kind === "loading" && <p className="px-3 py-2 text-sm text-muted">Loading your chats…</p>}
        {list.kind === "error" && (
          <p className="px-3 py-2 text-sm text-muted">Couldn&apos;t load your chats. Start the backend, then reload the page.</p>
        )}
        {list.kind === "ok" && list.chats.length === 0 && (
          <p className="px-3 py-2 text-sm text-muted">Your chats will be listed here once you send a message.</p>
        )}
        {list.kind === "ok" &&
          today &&
          byDay(list.chats, today).map((group) => (
            <section key={group.label} className="mt-4 first:mt-1">
              <h2 className="px-3 pb-1 text-xs font-medium text-muted">{group.label}</h2>
              <ul className="flex flex-col gap-0.5">
                {group.chats.map((chat) => {
                  if (removing?.id === chat.id) {
                    return (
                      <li key={chat.id}>
                        <ConfirmDelete
                          title={chat.title}
                          deleting={removing.deleting}
                          error={removing.error}
                          onConfirm={() => confirmDelete(chat.id)}
                          onCancel={() => setRemoving(null)}
                        />
                      </li>
                    );
                  }
                  const active = chat.id === current;
                  return (
                    <li key={chat.id} className="group relative">
                      <button
                        type="button"
                        onClick={() => onOpen(chat.id)}
                        aria-current={active ? "page" : undefined}
                        title={chat.title}
                        className={`block w-full cursor-pointer truncate rounded-lg py-2 pr-10 pl-3 text-left text-sm transition-colors focus-visible:ring-4 focus-visible:ring-accent/30 focus-visible:outline-none ${
                          active ? "bg-accent-soft font-medium text-ink" : "text-ink/80 hover:bg-paper hover:text-ink"
                        }`}
                      >
                        {chat.title}
                      </button>
                      {/* Shown on hover or keyboard focus; always on touch screens, which can't hover. */}
                      <button
                        type="button"
                        onClick={() => setRemoving({ id: chat.id, deleting: false })}
                        aria-label={`Delete ${chat.title}`}
                        title="Delete chat"
                        className="absolute top-1/2 right-1.5 grid size-7 -translate-y-1/2 cursor-pointer place-items-center rounded-md text-muted opacity-0 transition hover:bg-danger-soft hover:text-danger group-hover:opacity-100 focus-visible:opacity-100 focus-visible:ring-4 focus-visible:ring-danger/30 focus-visible:outline-none pointer-coarse:opacity-100"
                      >
                        <svg aria-hidden viewBox="0 0 20 20" className="size-4">
                          <path
                            d="M4 6h12M8.5 6V4.5h3V6M5.75 6l.75 9.5h7l.75-9.5M8.75 9v4M11.25 9v4"
                            fill="none"
                            stroke="currentColor"
                            strokeWidth="1.5"
                            strokeLinecap="round"
                            strokeLinejoin="round"
                          />
                        </svg>
                      </button>
                    </li>
                  );
                })}
              </ul>
            </section>
          ))}
      </nav>
    </div>
  );
}

/** Asks before a chat is deleted, in its place in the list. Escape cancels. */
function ConfirmDelete({
  title,
  deleting,
  error,
  onConfirm,
  onCancel,
}: {
  title: string;
  deleting: boolean;
  error?: string;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  return (
    <div
      className="rounded-lg bg-danger-soft px-3 py-2.5"
      onKeyDown={(e) => {
        if (e.key !== "Escape" || deleting) return;
        e.stopPropagation(); // cancel only; the drawer stays open
        onCancel();
      }}
    >
      <p className="truncate text-sm font-medium">{title}</p>
      <p role={error ? "alert" : undefined} className="mt-0.5 text-sm text-danger text-pretty">
        {error ?? "Delete this chat? This can't be undone."}
      </p>
      <div className="mt-2.5 flex gap-2">
        <button
          type="button"
          onClick={onConfirm}
          disabled={deleting}
          className="cursor-pointer rounded-lg bg-danger px-3 py-1.5 text-sm font-semibold text-on-accent transition-opacity hover:opacity-90 focus-visible:ring-4 focus-visible:ring-danger/30 focus-visible:outline-none disabled:cursor-default disabled:opacity-60"
        >
          {deleting ? "Deleting…" : error ? "Try again" : "Delete"}
        </button>
        <button
          type="button"
          onClick={onCancel}
          disabled={deleting}
          autoFocus
          className="cursor-pointer rounded-lg px-3 py-1.5 text-sm font-medium transition-colors hover:bg-surface focus-visible:ring-4 focus-visible:ring-accent/30 focus-visible:outline-none disabled:cursor-default disabled:opacity-60"
        >
          Cancel
        </button>
      </div>
    </div>
  );
}
