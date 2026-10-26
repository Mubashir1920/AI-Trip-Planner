"use client";

import { useLayoutEffect, useSyncExternalStore } from "react";
import { motion } from "motion/react";
import type { Theme } from "@/lib/types";

// Same key as the inline script in app/layout.tsx, which applies the saved theme before first paint.
const STORAGE_KEY = "theme";

const darkQuery = () => window.matchMedia("(prefers-color-scheme: dark)");

/** The theme on screen: the saved choice (data-theme on <html>), or else the OS setting. */
function currentTheme(): Theme {
  const saved = document.documentElement.dataset.theme;
  if (saved === "light" || saved === "dark") return saved;
  return darkQuery().matches ? "dark" : "light";
}

/** Re-render when data-theme changes or the OS switches between light and dark. */
function subscribe(onChange: () => void) {
  const observer = new MutationObserver(onChange);
  observer.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  const query = darkQuery();
  query.addEventListener("change", onChange);
  return () => {
    observer.disconnect();
    query.removeEventListener("change", onChange);
  };
}

function setTheme(theme: Theme) {
  document.documentElement.dataset.theme = theme;
  try {
    localStorage.setItem(STORAGE_KEY, theme);
  } catch {} // storage blocked (e.g. private mode): the theme still applies for this visit
}

/** Round button in the top bar: switches between light and dark and remembers the choice. */
export default function ThemeToggle() {
  // null on the server and during hydration (the server can't know the theme), then the real value.
  const theme = useSyncExternalStore(subscribe, currentTheme, () => null);

  // In development, React's Strict Mode remount clears the data-theme the inline script set; put it back.
  // A no-op in production.
  useLayoutEffect(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved === "light" || saved === "dark") document.documentElement.dataset.theme = saved;
    } catch {}
  }, []);

  function toggle(event: React.MouseEvent<HTMLButtonElement>) {
    const next: Theme = currentTheme() === "dark" ? "light" : "dark";
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!("startViewTransition" in document) || reduceMotion) return setTheme(next);

    // Reveal the new theme in a circle that grows from the button to the farthest corner.
    const { left, top, width, height } = event.currentTarget.getBoundingClientRect();
    const x = left + width / 2;
    const y = top + height / 2;
    const radius = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y));

    document
      .startViewTransition(() => setTheme(next))
      .ready.then(() => {
        document.documentElement.animate(
          { clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${radius}px at ${x}px ${y}px)`] },
          { duration: 550, easing: "cubic-bezier(0.22, 1, 0.36, 1)", pseudoElement: "::view-transition-new(root)" },
        );
      })
      .catch(() => {}); // skipped when clicked again mid-reveal; the theme is set either way
  }

  return (
    <motion.button
      type="button"
      onClick={toggle}
      whileHover={{ scale: 1.06 }}
      whileTap={{ scale: 0.9 }}
      aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
      className="grid size-11 cursor-pointer place-items-center rounded-full border border-line bg-surface text-ink shadow-[0_1px_2px_rgb(20_33_61/0.06),0_8px_24px_-8px_rgb(20_33_61/0.18)] transition-colors hover:text-accent focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-accent/30"
    >
      {theme && <SunMoon dark={theme === "dark"} />}
    </motion.button>
  );
}

const RAYS = Array.from({ length: 8 }, (_, i) => (i * Math.PI) / 4);
const spring = { type: "spring", stiffness: 260, damping: 22 } as const;

/**
 * One icon that morphs: the sun's core grows, its rays fold away, and a masked circle slides in
 * to bite out a crescent while the whole icon turns a quarter.
 */
function SunMoon({ dark }: { dark: boolean }) {
  return (
    <motion.svg
      viewBox="0 0 24 24"
      aria-hidden
      className="size-5"
      initial={{ opacity: 0, rotate: dark ? -90 : 0 }}
      animate={{ opacity: 1, rotate: dark ? -90 : 0 }}
      transition={spring}
    >
      <mask id="theme-toggle-moon">
        <rect width="24" height="24" fill="white" />
        {/* The bite. Parked off the icon in light mode. */}
        <motion.circle
          r="7"
          fill="black"
          initial={false}
          animate={dark ? { cx: 16.5, cy: 16.5 } : { cx: 30, cy: 30 }}
          transition={spring}
        />
      </mask>
      <motion.circle
        cx="12"
        cy="12"
        fill="currentColor"
        mask="url(#theme-toggle-moon)"
        initial={false}
        animate={{ r: dark ? 8 : 4.5 }}
        transition={spring}
      />
      <motion.g
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        initial={false}
        animate={{ opacity: dark ? 0 : 1, scale: dark ? 0.5 : 1, rotate: dark ? 45 : 0 }}
        transition={spring}
      >
        {RAYS.map((angle) => (
          <line
            key={angle}
            x1={12 + 7 * Math.cos(angle)}
            y1={12 + 7 * Math.sin(angle)}
            x2={12 + 9.5 * Math.cos(angle)}
            y2={12 + 9.5 * Math.sin(angle)}
          />
        ))}
      </motion.g>
    </motion.svg>
  );
}
