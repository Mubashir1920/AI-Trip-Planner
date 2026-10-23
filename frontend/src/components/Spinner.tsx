"use client";

import { motion } from "motion/react";

export default function Spinner({ className = "size-4" }: { className?: string }) {
  return (
    <motion.span
      aria-hidden
      className={`inline-block shrink-0 rounded-full border-2 border-current border-t-transparent ${className}`}
      animate={{ rotate: 360 }}
      transition={{ repeat: Infinity, duration: 0.8, ease: "linear" }}
    />
  );
}
