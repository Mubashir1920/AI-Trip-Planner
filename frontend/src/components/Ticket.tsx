// Boarding-pass shell: a main section and a tear-off stub separated by a perforation.
// The stub sits on the right from md up, and below the main section on small screens.
export default function Ticket({
  main,
  stub,
}: {
  main: React.ReactNode;
  stub: React.ReactNode;
}) {
  return (
    <div
      className="grid w-full rounded-[28px] bg-surface shadow-[0_1px_2px_rgb(20_33_61/0.06),0_12px_32px_-8px_rgb(20_33_61/0.14)] md:grid-cols-[minmax(0,1fr)_16rem]"
    >
      <div className="min-w-0 p-6 sm:p-8">{main}</div>

      <div className="relative flex min-w-0 flex-col border-t-2 border-dashed border-line p-6 sm:p-8 md:border-t-0 md:border-l-2">
        {/* Notches punched out where the perforation meets the edge. */}
        <span
          aria-hidden
          className="absolute -top-3.5 -left-3.5 size-7 rounded-full bg-paper md:-top-3.5 md:-left-3.5"
        />
        <span
          aria-hidden
          className="absolute -top-3.5 -right-3.5 size-7 rounded-full bg-paper md:top-auto md:right-auto md:-bottom-3.5 md:-left-3.5"
        />
        {stub}
      </div>
    </div>
  );
}
