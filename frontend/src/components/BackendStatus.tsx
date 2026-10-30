"use client";

import { useEffect, useState } from "react";
import { getHealth } from "@/lib/api";
import type { HealthStatus } from "@/lib/types";

const label = (name: string) => name.charAt(0).toUpperCase() + name.slice(1);

/** Small footer line showing whether the API, its LLM providers and web research are ready. */
export default function BackendStatus() {
  const [state, setState] = useState<HealthStatus>({ kind: "loading" });

  useEffect(() => {
    getHealth()
      .then((health) => setState({ kind: "ok", health }))
      .catch(() => setState({ kind: "error" }));
  }, []);

  let dot = "bg-muted";
  let text = "Checking the planner…";
  if (state.kind === "error") {
    dot = "bg-danger";
    text = "Planner offline. Start the backend to plan trips.";
  } else if (state.kind === "ok") {
    const providers = Object.entries(state.health.llm_providers);
    const missing = providers.filter(([, ok]) => !ok).map(([name]) => label(name));
    const ready = providers.filter(([, ok]) => ok).map(([name]) => label(name));
    dot = missing.length ? "bg-danger" : "bg-ok";
    text = missing.length
      ? `Planner online, but missing an API key for ${missing.join(" and ")}.`
      : `Planner online with ${ready.join(" and ")}.`;
    text += state.health.web_research ? " Web research is on." : " Web research is off: prices are AI estimates.";
    text += state.health.live_prices ? " Live hotel and flight prices are on." : " Live hotel and flight prices are off.";
  }

  return (
    <p role="status" className="flex items-center gap-2 text-sm text-muted">
      <span className={`size-2 shrink-0 rounded-full ${dot}`} />
      {text}
    </p>
  );
}
