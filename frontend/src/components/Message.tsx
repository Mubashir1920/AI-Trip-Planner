import PlanView from "@/components/PlanView";
import type { ChatMessage } from "@/lib/types";

/** A user or agent message. When the agent sends a plan, it appears in full under the text. */
export default function Message({ message }: { message: ChatMessage }) {
  if (message.role === "user") {
    return (
      <p className="max-w-[85%] self-end rounded-3xl rounded-br-lg bg-accent px-5 py-3 whitespace-pre-line text-on-accent">
        {message.text}
      </p>
    );
  }
  return (
    <div className="flex flex-col gap-4">
      <p className="max-w-[85%] rounded-3xl rounded-bl-lg bg-surface px-5 py-3 whitespace-pre-line text-pretty">
        {message.text}
      </p>
      {message.plan && <PlanView plan={message.plan} />}
    </div>
  );
}
