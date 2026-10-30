"use client";

import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import AgentActivity from "@/components/AgentActivity";
import ChatInput from "@/components/ChatInput";
import Message from "@/components/Message";
import OutlineCard from "@/components/OutlineCard";
import QuestionCard from "@/components/QuestionCard";
import TripDetailsPanel from "@/components/TripDetailsPanel";
import { ApiError, loadChat, streamChat } from "@/lib/api";
import { useCurrency } from "@/lib/currency";
import type { Answers, ChatMessage, ChatStatus, ChatTurn, TripDetailsValues } from "@/lib/types";
import { fromTripDetails, toTripDetails, useToday, validateDetails } from "@/lib/validate";

const THREAD_KEY = "thread_id";
const NO_DETAILS: TripDetailsValues = { destination: "", start_date: "", end_date: "", travelers: "", budget: "" };

const reveal = {
  initial: { opacity: 0, y: 12 },
  animate: { opacity: 1, y: 0 },
  exit: { opacity: 0 },
  transition: { duration: 0.25, ease: "easeOut" },
} as const;

/** Starts a new conversation id and remembers it in this browser. */
function newThreadId(): string {
  const id = crypto.randomUUID();
  try {
    localStorage.setItem(THREAD_KEY, id);
  } catch {} // storage blocked: the conversation just won't survive a reload
  return id;
}

function savedThreadId(): string {
  try {
    const saved = localStorage.getItem(THREAD_KEY);
    if (saved) return saved;
  } catch {}
  return newThreadId();
}

/** A message the browser shows straight away, before the server has it. */
function localMessage(fields: Pick<ChatMessage, "text"> & Partial<ChatMessage>): ChatMessage {
  return { id: crypto.randomUUID(), role: "user", questions: [], answers: null, outline: null, plan: null, ...fields };
}

/** The conversation with the agent: messages, questions, live progress, and the input. */
export default function Chat() {
  const currency = useCurrency();
  const today = useToday();
  // Read in the browser only; the server prerenders an empty chat. Never rendered directly.
  const [threadId, setThreadId] = useState(() => (typeof window === "undefined" ? "" : savedThreadId()));
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [waiting, setWaiting] = useState(false); // the agent asked questions and waits for answers
  const [details, setDetails] = useState<TripDetailsValues>(NO_DETAILS);
  const [status, setStatus] = useState<ChatStatus>({ kind: "idle" });
  const [restoring, setRestoring] = useState(true);
  const firstThreadId = useRef(threadId);
  const list = useRef<HTMLDivElement>(null);

  // After a reload, continue the saved conversation from Supabase.
  useEffect(() => {
    loadChat(firstThreadId.current)
      .then((thread) => {
        setMessages(thread.messages);
        setWaiting(thread.waiting);
        if (thread.details) setDetails(fromTripDetails(thread.details));
      })
      .catch(() => {}) // backend offline: start empty; BackendStatus explains
      .finally(() => setRestoring(false));
  }, []);

  // Bring the newest message (or the activity panel) into view.
  useEffect(() => {
    list.current?.lastElementChild?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [messages.length, status.kind]);

  async function run(turn: ChatTurn, shown?: ChatMessage) {
    if (shown) setMessages((m) => [...m, shown]);
    setWaiting(false);
    setStatus({ kind: "working", steps: [] });

    let failed: ChatStatus | null = null;
    try {
      await streamChat(
        {
          thread_id: threadId,
          currency,
          today: today || undefined,
          details: toTripDetails(details, validateDetails(details, today)),
          ...turn,
        },
        (event) => {
          if (event.type === "step") {
            const step = { id: event.id, label: event.label };
            setStatus((s) => (s.kind === "working" ? { kind: "working", steps: [...s.steps, step] } : s));
          } else if (event.type === "message") setMessages((m) => [...m, event.message]);
          else if (event.type === "waiting") setWaiting(true);
          // "Try again" re-runs only the step that failed, or the whole turn if the backend couldn't save it.
          else if (event.type === "error") failed = { kind: "failed", message: event.message, retry: { ...turn, retry: true } };
        },
      );
    } catch (err) {
      // The turn never started, so "Try again" sends the same turn again.
      const message = err instanceof ApiError ? err.message : "Something unexpected went wrong.";
      failed = { kind: "failed", message, retry: turn };
    }
    setStatus(failed ?? { kind: "idle" });
  }

  const send = (message: string) => run({ message }, localMessage({ text: message }));

  const answer = (answers: Answers) =>
    run({ answers }, localMessage({ text: Object.values(answers).join("\n"), answers }));

  // outline "" plans the days from the outline; any text asks for that change to it. hotel and
  // flight are the picked offers.
  const reviewOutline = (answers: Answers) =>
    run({ answers }, localMessage({ text: answers.outline || "Plan the days.", answers }));

  function newTrip() {
    setThreadId(newThreadId());
    setMessages([]);
    setWaiting(false);
    setDetails(NO_DETAILS);
    setStatus({ kind: "idle" });
  }

  const busy = restoring || status.kind === "working";
  const placeholder = restoring
    ? "Loading your conversation…"
    : waiting
      ? messages.at(-1)?.outline
        ? "Check the outline above first"
        : "Answer the questions above first"
      : messages.length === 0
        ? "I want to go to…"
        : "Reply, or ask for changes";

  return (
    <div className="flex flex-col gap-6">
      {messages.length > 0 && (
        <div ref={list} className="flex flex-col gap-6">
          {messages.map((m, i) => {
            if (m.answers) return null; // shown inside the question or outline card before it
            const pending = waiting && i === messages.length - 1 && status.kind !== "working";
            if (m.outline) {
              return (
                <OutlineCard
                  key={m.id}
                  outline={m.outline}
                  decision={messages[i + 1]?.answers ?? null}
                  onSubmit={pending ? reviewOutline : undefined}
                />
              );
            }
            if (m.questions.length > 0) {
              return (
                <QuestionCard
                  key={m.id}
                  questions={m.questions}
                  answers={messages[i + 1]?.answers ?? null}
                  onSubmit={pending ? answer : undefined}
                />
              );
            }
            return <Message key={m.id} message={m} />;
          })}

          <AnimatePresence mode="wait">
            {status.kind === "working" && (
              <motion.div key="working" {...reveal}>
                <AgentActivity steps={status.steps} />
              </motion.div>
            )}
            {status.kind === "failed" && (
              <motion.div
                key="failed"
                {...reveal}
                role="alert"
                className="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-danger-soft px-5 py-4 text-danger"
              >
                <span>{status.message}</span>
                <button
                  onClick={() => run(status.retry)}
                  className="cursor-pointer rounded-lg border border-current px-3 py-1.5 text-sm font-medium transition-opacity hover:opacity-80"
                >
                  Try again
                </button>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      )}

      <div className="flex flex-col gap-3">
        <ChatInput disabled={busy || waiting} placeholder={placeholder} onSend={send} />
        <div className="flex flex-wrap items-start justify-between gap-3">
          <TripDetailsPanel values={details} today={today} onChange={setDetails} />
          {messages.length > 0 && (
            <button
              type="button"
              onClick={newTrip}
              disabled={status.kind === "working"}
              className="cursor-pointer rounded-full border border-line bg-surface px-4 py-2 text-sm font-medium transition-colors hover:border-accent focus-visible:ring-4 focus-visible:ring-accent/30 focus-visible:outline-none disabled:cursor-default disabled:opacity-50"
            >
              New trip
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
