import FadeIn from "@/components/FadeIn";
import Planner from "@/components/Planner";

export default function Home() {
  return (
    <Planner
      intro={
        <FadeIn className="flex flex-col gap-4">
          <h1 className="font-wide text-4xl leading-[1.05] font-bold tracking-tight text-balance sm:text-5xl">
            Where do you want to go?
          </h1>
          <p className="max-w-xl text-lg text-muted text-pretty">
            Tell me about your trip in your own words. I&apos;ll ask for anything I still need, then
            plan each day with every cost estimated against your budget.
          </p>
        </FadeIn>
      }
    />
  );
}
