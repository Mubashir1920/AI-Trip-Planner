import type { Metadata } from "next";
import { Archivo } from "next/font/google";
import MotionProvider from "@/components/MotionProvider";
import "./globals.css";

// One family, two voices: normal width for text, wide (font-wide) for headings.
const archivo = Archivo({
  variable: "--font-archivo",
  subsets: ["latin"],
  axes: ["wdth"],
});

export const metadata: Metadata = {
  title: "AI Trip Planner",
  description: "Budget-aware, day-by-day trip itineraries",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${archivo.variable} h-full antialiased`}>
      {/* suppressHydrationWarning: browser extensions (e.g. ColorZilla) add attributes to <body>. */}
      <body className="flex min-h-full flex-col" suppressHydrationWarning>
        <MotionProvider>{children}</MotionProvider>
      </body>
    </html>
  );
}
