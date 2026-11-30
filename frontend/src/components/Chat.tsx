"use client";

import { Fragment, useEffect, useRef, useState } from "react";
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

const NO_DETAILS: TripDetailsValues = { destination: "", start_date: "", end_date: "", travelers: "", budget: "" };

const reveal = {
  initial: { opacity: 0, y: 12 },
  animate: { opacity: 1, y: 0 },
  exit: { opacity: 0 },
  transition: { duration: 0.25, ease: "easeOut" },
} as const;

/** A message the browser shows straight away, before the server has it. */
function localMessage(fields: Pick<ChatMessage, "text"> & Partial<ChatMessage>): ChatMessage {
  return {
    id: crypto.randomUUID(),
    role: "user",
    questions: [],
    answers: null,
    outline: null,
    plan: null,
    new_trip: false,
    ...fields,
  };
}

/** In older chats, where "New trip" started afresh in the conversation: the agent reads only what comes after it. */
function NewTripLine() {
  return (
    <div className="flex items-center gap-3 text-sm font-medium text-muted">
      <span className="h-px flex-1 bg-line" />
      New trip
      <span className="h-px flex-1 bg-line" />
    </div>
  );
}

/**
 * One conversation with the agent: messages, questions, live progress, and the input. Shown with
 * key={threadId}, so opening another chat starts this afresh. `isNew`: nothing saved to load yet.
 * `onTurnStart` (with the message sent, if any) and `onTurnEnd` keep the sidebar's list up to date.
 */
export default function Chat({
  threadId,
  isNew,
  onTurnStart,
  onTurnEnd,
}: {
  threadId: string;
  isNew: boolean;
  onTurnStart: (message: string) => void;
  onTurnEnd: () => void;
}) {
  const currency = useCurrency();
  const today = useToday();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [waiting, setWaiting] = useState(false); // the agent asked questions and waits for answers
  const [details, setDetails] = useState<TripDetailsValues>(NO_DETAILS);
  const [status, setStatus] = useState<ChatStatus>({ kind: "idle" });
  const [restoring, setRestoring] = useState(!isNew);
  const stopper = useRef<AbortController | null>(null); // ends the running turn (Stop, or leaving the chat)
  const list = useRef<HTMLDivElement>(null);

  // Continue the saved conversation from Supabase (after a reload, or opened from the sidebar).
  useEffect(() => {
    if (isNew) return;
    loadChat(threadId)
      .then((thread) => {
        setMessages(thread.messages);
        setWaiting(thread.waiting);
        if (thread.details) setDetails(fromTripDetails(thread.details));
      })
      .catch(() => {}) // backend offline: start empty; BackendStatus explains
      .finally(() => setRestoring(false));
  }, [threadId, isNew]);

  // Leaving the chat (another one opened) stops its running turn, like Stop: the server stops after
  // the step it's on, and the chat carries on from there when it's opened again.
  useEffect(() => () => stopper.current?.abort(), []);

  // Bring the newest message (or the activity panel) into view.
  useEffect(() => {
    list.current?.lastElementChild?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [messages.length, status.kind]);

  async function run(turn: ChatTurn, shown?: ChatMessage) {
    if (shown) setMessages((m) => [...m, shown]);
    setWaiting(false);
    setStatus({ kind: "working", steps: [] });
    onTurnStart(turn.message ?? "");
    const controller = new AbortController();
    stopper.current = controller;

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
        controller.signal,
      );
    } catch (err) {
      if (controller.signal.aborted) return; // Stop (stop() has set the status), or the chat was left
      // The turn never started, so "Try again" sends the same turn again.
      const message = err instanceof ApiError ? err.message : "Something unexpected went wrong.";
      failed = { kind: "failed", message, retry: turn };
    }
    setStatus(failed ?? { kind: "idle" });
    onTurnEnd();
  }

  function send(message: string) {
    run({ message }, localMessage({ text: message }));
  }

  // An answer about a place the agent couldn't find decides the destination: the backend drops the one in
  // Trip details, so the panel does too, and later messages don't bring the misspelt name back.
  function answer(answers: Answers) {
    if (answers.place?.trim()) setDetails((d) => ({ ...d, destination: "" }));
    run({ answers }, localMessage({ text: Object.values(answers).join("\n"), answers }));
  }

  // outline "" plans the days from the outline; any text asks for that change to it. hotel and
  // flight are the picked offers.
  const reviewOutline = (answers: Answers) =>
    run({ answers }, localMessage({ text: answers.outline || "Plan the days.", answers }));

  // Stop: ends the running turn (the server stops after the step it's on), or leaves the questions or
  // outline unanswered. The next message carries on with what the agent knows.
  function stop() {
    stopper.current?.abort();
    setWaiting(false);
    setStatus({ kind: "stopped" });
  }

  const busy = restoring || status.kind === "working";
  const placeholder = restoring
    ? "Loading your conversation…"
    : waiting
      ? messages.at(-1)?.outline
        ? "Check the outline above, or press Stop"
        : "Answer the questions above, or press Stop"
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
            if (m.new_trip) {
              return (
                <Fragment key={m.id}>
                  <NewTripLine />
                  <Message message={m} />
                </Fragment>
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
            {status.kind === "stopped" && (
              <motion.p key="stopped" {...reveal} className="text-sm text-muted">
                Stopped. Send a message to carry on, or start a new chat.
              </motion.p>
            )}
          </AnimatePresence>
        </div>
      )}

      <div className="flex flex-col gap-3">
        <ChatInput
          disabled={busy || waiting}
          placeholder={placeholder}
          onSend={send}
          onStop={status.kind === "working" || waiting ? stop : undefined}
        />
        <TripDetailsPanel values={details} today={today} onChange={setDetails} />
      </div>
    </div>
  );
}
