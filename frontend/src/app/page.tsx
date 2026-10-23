import BackendStatus from "@/components/BackendStatus";
import FadeIn from "@/components/FadeIn";
import Planner from "@/components/Planner";

export default function Home() {
  return (
    <main className="mx-auto flex w-full max-w-2xl flex-1 flex-col items-center gap-10 px-4 py-16 sm:py-24">
      <FadeIn className="flex flex-col items-center gap-4 text-center">
        <h1 className="text-4xl font-semibold tracking-tight text-zinc-900 sm:text-5xl">
          Plan a trip that fits your budget
        </h1>
        <p className="text-lg text-zinc-500">
          Tell us where, when, and how much. We&apos;ll draft a day-by-day itinerary.
        </p>
      </FadeIn>

      <FadeIn delay={0.1} className="w-full">
        <Planner />
      </FadeIn>

      <BackendStatus />
    </main>
  );
}
