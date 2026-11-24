import BackendStatus from "@/components/BackendStatus";
import Chat from "@/components/Chat";
import FadeIn from "@/components/FadeIn";

export default function Home() {
  return (
    // pt-20 on phones keeps the heading clear of the fixed top bar (currency and theme).
    <main className="mx-auto flex w-full max-w-4xl flex-1 flex-col gap-10 px-4 pt-20 pb-12 sm:px-6 sm:py-16 print:p-0">
      <FadeIn className="flex flex-col gap-4">
        <h1 className="font-wide text-4xl leading-[1.05] font-bold tracking-tight text-balance sm:text-5xl">
          Where do you want to go?
        </h1>
        <p className="max-w-xl text-lg text-muted text-pretty">
          Tell me about your trip in your own words. I&apos;ll ask for anything I still need, then
          plan each day with every cost estimated against your budget.
        </p>
      </FadeIn>

      <FadeIn delay={0.15}>
        <Chat />
      </FadeIn>

      <footer className="mt-auto">
        <BackendStatus />
      </footer>
    </main>
  );
}
