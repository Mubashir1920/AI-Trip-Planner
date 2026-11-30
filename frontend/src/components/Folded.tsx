"use client";

import { useId, useState, type ReactNode } from "react";
import { AnimatePresence, motion } from "motion/react";

/**
 * A card the user is done with (answered questions, a decided outline), folded to one line so the
 * chat stays short. Clicking the line opens the card again. `done` shows a tick: the user answered.
 */
export default function Folded({
  title,
  note,
  done,
  children,
}: {
  title: string;
  note?: string;
  done: boolean;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const id = useId();

  return (
    <section className="rounded-2xl border border-line bg-surface">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        aria-controls={open ? id : undefined}
        className="flex w-full cursor-pointer items-center gap-3 rounded-2xl px-5 py-3.5 text-left transition-colors hover:bg-accent-soft/60 focus-visible:ring-4 focus-visible:ring-accent/30 focus-visible:outline-none"
      >
        <span
          className={`grid size-6 shrink-0 place-items-center rounded-full ${done ? "bg-accent-soft text-accent" : "border border-line"}`}
        >
          {done && (
            <svg aria-hidden viewBox="0 0 12 12" className="size-3">
              <path d="m2.5 6.2 2.3 2.3 4.7-4.9" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          )}
        </span>
        <span className="min-w-0 flex-1">
          <span className="block truncate font-medium">{title}</span>
          {note && <span className="block truncate text-sm text-muted">{note}</span>}
        </span>
        <svg
          aria-hidden
          viewBox="0 0 12 12"
          className={`size-3 shrink-0 text-muted transition-transform ${open ? "rotate-180" : ""}`}
        >
          <path d="M2.5 4.5 6 8l3.5-3.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
        </svg>
      </button>

      <AnimatePresence initial={false}>
        {open && (
          <motion.div
            id={id}
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.2, ease: "easeOut" }}
            className="overflow-hidden"
          >
            <div className="px-5 pt-2 pb-6 sm:px-6">{children}</div>
          </motion.div>
        )}
      </AnimatePresence>
    </section>
  );
}
