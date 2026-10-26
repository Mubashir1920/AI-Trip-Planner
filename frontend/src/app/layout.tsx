import type { Metadata } from "next";
import { Archivo } from "next/font/google";
import CurrencySelect from "@/components/CurrencySelect";
import MotionProvider from "@/components/MotionProvider";
import ThemeToggle from "@/components/ThemeToggle";
import "./globals.css";

// One family, two voices: normal width for text, wide (font-wide) for headings.
const archivo = Archivo({
  variable: "--font-archivo",
  subsets: ["latin"],
  axes: ["wdth"],
});

export const metadata: Metadata = {
  title: "AI Trip Planner",
  description: "Tell the agent about your trip; get a day-by-day plan within your budget",
};

// Runs while the HTML is parsed, before the first paint: applies the theme saved by ThemeToggle,
// so a saved dark theme never flashes light first.
const applySavedTheme = `try{var t=localStorage.getItem("theme");if(t==="light"||t==="dark")document.documentElement.dataset.theme=t}catch(e){}`;

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    // suppressHydrationWarning: the script below adds data-theme to <html> before React hydrates.
    <html lang="en" className={`${archivo.variable} h-full antialiased`} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: applySavedTheme }} />
      </head>
      {/* suppressHydrationWarning: browser extensions (e.g. ColorZilla) add attributes to <body>. */}
      <body className="flex min-h-full flex-col" suppressHydrationWarning>
        <MotionProvider>
          {/* App-wide settings, fixed top right. */}
          <div className="fixed top-4 right-4 z-50 flex items-center gap-2 sm:top-6 sm:right-6">
            <CurrencySelect />
            <ThemeToggle />
          </div>
          {children}
        </MotionProvider>
      </body>
    </html>
  );
}
