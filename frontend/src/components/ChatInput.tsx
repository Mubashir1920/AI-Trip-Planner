"use client";

import { useRef, useState } from "react";

const ROUND_BUTTON =
  "grid size-11 shrink-0 cursor-pointer place-items-center rounded-full bg-accent text-on-accent transition-colors hover:bg-accent-hover focus-visible:ring-4 focus-visible:ring-accent/30 focus-visible:outline-none disabled:cursor-default disabled:opacity-40";

/**
 * The message box: grows with its text; Enter sends, Shift+Enter starts a new line. With `onStop`
 * (the agent is working, or waiting for answers), the send button is a Stop button.
 */
export default function ChatInput({
  disabled,
  placeholder,
  onSend,
  onStop,
}: {
  disabled: boolean;
  placeholder: string;
  onSend: (message: string) => void;
  onStop?: () => void;
}) {
  const [text, setText] = useState("");
  const box = useRef<HTMLTextAreaElement>(null);

  function fit() {
    const el = box.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${el.scrollHeight}px`;
  }

  function send() {
    const message = text.trim();
    if (!message || disabled) return;
    onSend(message);
    setText("");
    requestAnimationFrame(fit); // shrink back once the text is cleared
  }

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        send();
      }}
      className="flex items-end gap-2 rounded-3xl border border-line bg-surface p-2 pl-5 shadow-[0_1px_2px_rgb(20_33_61/0.06),0_12px_32px_-8px_rgb(20_33_61/0.14)] transition focus-within:border-accent focus-within:ring-4 focus-within:ring-accent/20"
    >
      <textarea
        ref={box}
        rows={1}
        value={text}
        disabled={disabled}
        placeholder={placeholder}
        aria-label="Message"
        onChange={(e) => {
          setText(e.target.value);
          fit();
        }}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
            e.preventDefault();
            send();
          }
        }}
        className="max-h-48 min-h-11 flex-1 resize-none bg-transparent py-2.5 text-lg text-ink outline-none placeholder:text-muted/70 disabled:opacity-60"
      />
      {onStop ? (
        <button type="button" onClick={onStop} aria-label="Stop" title="Stop" className={ROUND_BUTTON}>
          <svg aria-hidden viewBox="0 0 20 20" className="size-4">
            <rect x="3" y="3" width="14" height="14" rx="3" fill="currentColor" />
          </svg>
        </button>
      ) : (
        <button type="submit" disabled={disabled || !text.trim()} aria-label="Send" className={ROUND_BUTTON}>
          <svg aria-hidden viewBox="0 0 20 20" className="size-5">
            <path d="M10 16V4M4.5 9.5 10 4l5.5 5.5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </button>
      )}
    </form>
  );
}
