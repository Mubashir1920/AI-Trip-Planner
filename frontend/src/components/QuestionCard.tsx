"use client";

import { useId, useState } from "react";
import { motion } from "motion/react";
import Folded from "@/components/Folded";
import SourceLink from "@/components/SourceLink";
import type { Answers, PlaceOption, Question } from "@/lib/types";

/**
 * The agent's questions (human in the loop): what it must know to plan, plus any of its own (how
 * they travel, who's going), in its own words; the user types each answer, or picks one of the
 * places suggested for a place they described. Leaving one blank is fine; for the budget, the
 * agent then plans for the minimum.
 * With `onSubmit` the card takes answers; without it, it folds to one line that opens to show the
 * answers given (or none).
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

  if (!onSubmit || answers) {
    const count = `${questions.length} question${questions.length === 1 ? "" : "s"}`;
    const given = questions.map((q) => answers?.[q.field]?.trim()).filter(Boolean);
    return (
      <Folded
        title={answers ? `Answered ${count}` : `${count}, not answered`}
        note={given.join(", ")}
        done={Boolean(answers)}
      >
        <ol className="flex flex-col gap-4">
          {questions.map((q) => (
            <li key={q.field} className="flex flex-col gap-1">
              <p className="font-medium text-pretty">{q.text}</p>
              <p className="text-muted">{answers?.[q.field]?.trim() || "No answer"}</p>
            </li>
          ))}
        </ol>
      </Folded>
    );
  }

  return (
    <section className="rounded-3xl border border-accent/25 bg-surface p-6 sm:p-8">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          onSubmit(values);
        }}
      >
        <p className="text-sm font-medium text-accent">A few details first</p>
        <ol className="mt-4 flex flex-col gap-5">
          {questions.map((q, i) => (
            <li key={q.field} className="flex flex-col gap-2">
              {q.options.length > 0 ? (
                <>
                  <p id={`${id}-${q.field}`} className="font-medium text-pretty">
                    {q.text}
                  </p>
                  <PlaceChoices
                    name={`${id}-${q.field}-place`}
                    labelledBy={`${id}-${q.field}`}
                    options={q.options}
                    onAnswer={(answer) => setValues((v) => ({ ...v, [q.field]: answer }))}
                  />
                </>
              ) : (
                <>
                  <label htmlFor={`${id}-${q.field}`} className="font-medium text-pretty">
                    {q.text}
                  </label>
                  <input
                    id={`${id}-${q.field}`}
                    type="text"
                    autoFocus={i === 0}
                    autoComplete="off"
                    value={values[q.field] ?? ""}
                    onChange={(e) => setValues((v) => ({ ...v, [q.field]: e.target.value }))}
                    placeholder="Type your answer"
                    className={TEXT_INPUT}
                  />
                </>
              )}
            </li>
          ))}
        </ol>
        <motion.button
          type="submit"
          whileTap={{ scale: 0.98 }}
          className="mt-6 cursor-pointer rounded-xl bg-accent px-5 py-3 font-semibold text-on-accent transition-colors hover:bg-accent-hover focus-visible:ring-4 focus-visible:ring-accent/30 focus-visible:outline-none"
        >
          Send answers
        </motion.button>
      </form>
    </section>
  );
}

const TEXT_INPUT =
  "rounded-xl border border-line bg-surface px-3.5 py-2.5 text-ink outline-none transition placeholder:text-muted/70 focus:border-accent focus:ring-4 focus:ring-accent/20";

/**
 * Places suggested for a place the user described: pick one, or "Somewhere else" to type your own.
 * Nothing is picked at first (a blank answer is fine). The answer is the picked place's name, or the
 * typed text. Looks like the offers in the outline card.
 */
function PlaceChoices({
  name,
  labelledBy,
  options,
  onAnswer,
}: {
  name: string;
  labelledBy: string;
  options: PlaceOption[];
  onAnswer: (answer: string) => void;
}) {
  const [picked, setPicked] = useState<number | null>(null);
  const [ownPlace, setOwnPlace] = useState("");
  const somewhereElse = options.length; // the last row, after the places

  function pick(i: number) {
    setPicked(i);
    onAnswer(i === somewhereElse ? ownPlace : options[i].name);
  }

  const row = (i: number) =>
    `flex cursor-pointer gap-3 rounded-xl border px-3.5 py-3 transition-colors ${
      i === picked ? "border-accent bg-accent-soft" : "border-line hover:border-accent/50"
    }`;

  return (
    <div role="radiogroup" aria-labelledby={labelledBy} className="flex flex-col gap-2">
      {options.map((option, i) => (
        <label key={option.name} className={row(i)}>
          <input
            type="radio"
            name={name}
            checked={i === picked}
            onChange={() => pick(i)}
            className="mt-1 shrink-0 accent-accent"
          />
          <div className="min-w-0 flex-1">
            <p className="font-medium">{option.name}</p>
            <p className="mt-0.5 text-sm text-pretty text-muted">
              {option.reason}
              {option.source_url && (
                <>
                  {" · "}
                  <SourceLink url={option.source_url} />
                </>
              )}
            </p>
          </div>
        </label>
      ))}
      <label className={row(somewhereElse)}>
        <input
          type="radio"
          name={name}
          checked={picked === somewhereElse}
          onChange={() => pick(somewhereElse)}
          className="mt-1 shrink-0 accent-accent"
        />
        <div className="min-w-0 flex-1">
          <p className="font-medium">Somewhere else</p>
          {picked === somewhereElse && (
            <input
              type="text"
              autoFocus
              autoComplete="off"
              aria-label="Your own place"
              value={ownPlace}
              onChange={(e) => {
                setOwnPlace(e.target.value);
                onAnswer(e.target.value);
              }}
              placeholder="Type a place, or what you'd like"
              className={`mt-2 w-full ${TEXT_INPUT}`}
            />
          )}
        </div>
      </label>
    </div>
  );
}
