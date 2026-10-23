import BackendStatus from "@/components/BackendStatus";
import FadeIn from "@/components/FadeIn";
import Planner from "@/components/Planner";

export default function Home() {
  return (
    <main className="mx-auto flex w-full max-w-4xl flex-1 flex-col gap-10 px-4 py-12 sm:px-6 sm:py-16">
      <FadeIn className="flex flex-col gap-4">
        <h1 className="font-wide text-4xl leading-[1.05] font-bold tracking-tight text-balance sm:text-5xl">
          Plan a trip that fits your budget
        </h1>
        <p className="max-w-xl text-lg text-muted text-pretty">
          Enter where you&apos;re going, when, and what you can spend. You&apos;ll get a day-by-day
          plan with every cost estimated against your budget.
        </p>
      </FadeIn>

      <FadeIn delay={0.15}>
        <Planner />
      </FadeIn>

      <footer className="mt-auto">
        <BackendStatus />
      </footer>
    </main>
  );
}
