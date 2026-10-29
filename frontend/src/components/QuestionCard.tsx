"use client";

import { useId, useState } from "react";
import { motion } from "motion/react";
import type { Answers, Question } from "@/lib/types";

/**
 * The agent's questions (human in the loop): what it must know to plan, plus any of its own (how
 * they travel, who's going), in its own words; the user types each answer. Leaving one blank is
 * fine; for the budget, the agent then plans for the minimum.
 * With `onSubmit` the card takes answers; without it, it shows the answers given (or none).
 */
export default function QuestionCard({
  questions,
  answers,
  onSubmit,
}: {
  questions: Question[];
  answers: Answers | null;
  onSubmit?: (answers: Answers) => void;
}) {
  const id = useId();
  const [values, setValues] = useState<Answers>({});
  const active = Boolean(onSubmit) && !answers;

  return (
    <section className="rounded-3xl border border-accent/25 bg-surface p-6 sm:p-8">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          onSubmit?.(values);
        }}
      >
        <p className="text-sm font-medium text-accent">{active ? "A few details first" : "Asked"}</p>
        <ol className="mt-4 flex flex-col gap-5">
          {questions.map((q, i) => (
            <li key={q.field} className="flex flex-col gap-2">
              <label htmlFor={`${id}-${q.field}`} className="font-medium text-pretty">
                {q.text}
              </label>
              {active ? (
                <input
                  id={`${id}-${q.field}`}
                  type="text"
                  autoFocus={i === 0}
                  autoComplete="off"
                  value={values[q.field] ?? ""}
                  onChange={(e) => setValues((v) => ({ ...v, [q.field]: e.target.value }))}
                  placeholder="Type your answer"
                  className="rounded-xl border border-line bg-surface px-3.5 py-2.5 text-ink outline-none transition placeholder:text-muted/70 focus:border-accent focus:ring-4 focus:ring-accent/20"
                />
              ) : (
                <p className="text-muted">{answers?.[q.field]?.trim() || "No answer"}</p>
              )}
            </li>
          ))}
        </ol>
        {active && (
          <motion.button
            type="submit"
            whileTap={{ scale: 0.98 }}
            className="mt-6 cursor-pointer rounded-xl bg-accent px-5 py-3 font-semibold text-on-accent transition-colors hover:bg-accent-hover focus-visible:ring-4 focus-visible:ring-accent/30 focus-visible:outline-none"
          >
            Send answers
          </motion.button>
        )}
      </form>
    </section>
  );
}
