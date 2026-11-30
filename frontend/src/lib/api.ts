// All calls to the FastAPI backend go through here.
import type { ChatEvent, ChatRequest, ChatSummary, ChatThread, Health } from "@/lib/types";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8010";

/** An error with a message that's safe to show the user. */
export class ApiError extends Error {}

export async function getHealth(): Promise<Health> {
  const res = await fetch(`${API_URL}/api/health`, { cache: "no-store" });
  if (!res.ok) throw new Error(`Backend responded ${res.status}`);
  return res.json();
}

/** The saved chats, most recently active first. */
export async function listChats(): Promise<ChatSummary[]> {
  const res = await fetch(`${API_URL}/api/chats`, { cache: "no-store" });
  if (!res.ok) throw new Error(`Backend responded ${res.status}`);
  return res.json();
}

/** Deletes a chat for good. Throws ApiError if it couldn't. */
export async function deleteChat(threadId: string): Promise<void> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}/api/chat/${encodeURIComponent(threadId)}`, { method: "DELETE" });
  } catch {
    throw new ApiError("Couldn't reach the planner. Check that the backend is running.");
  }
  if (!res.ok) throw new ApiError(`Couldn't delete the chat (${res.status}). Try again.`);
}

/** A saved conversation (empty if the thread is new). */
export async function loadChat(threadId: string): Promise<ChatThread> {
  const res = await fetch(`${API_URL}/api/chat/${encodeURIComponent(threadId)}`, { cache: "no-store" });
  if (!res.ok) throw new Error(`Backend responded ${res.status}`);
  return res.json();
}

/**
 * Sends one chat turn and calls `onEvent` for each event the server streams back (server-sent
 * events: "event: <type>" and "data: <json>" lines, with a blank line after each event).
 * Throws ApiError if the turn couldn't start; problems during the turn arrive as "error" events.
 * Aborting `signal` (Stop) disconnects, which stops the turn on the server too.
 */
export async function streamChat(
  request: ChatRequest,
  onEvent: (event: ChatEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}/api/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(request),
      signal,
    });
  } catch {
    throw new ApiError("Couldn't reach the planner. Check that the backend is running, then try again.");
  }
  if (!res.ok || !res.body) {
    throw new ApiError(`The planner hit an error (${res.status}). Try again in a moment.`);
  }

  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;
    let end: number;
    while ((end = buffer.indexOf("\n\n")) !== -1) {
      const block = buffer.slice(0, end);
      buffer = buffer.slice(end + 2);
      const type = /^event: (.+)$/m.exec(block)?.[1];
      const data = JSON.parse(/^data: (.+)$/m.exec(block)?.[1] ?? "{}");
      if (type === "message") onEvent({ type, message: data });
      else if (type) onEvent({ type, ...data } as ChatEvent);
    }
  }
}
