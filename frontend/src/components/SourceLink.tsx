/** Where a price comes from: a link to its web source ("travelmath.com"), or "AI estimate". */
export default function SourceLink({ url }: { url: string }) {
  if (!url) return <span>AI estimate</span>;
  let site = url;
  try {
    site = new URL(url).hostname.replace(/^www\./, "");
  } catch {} // not a full URL: show it as it is
  return (
    <a
      href={url}
      target="_blank"
      rel="noreferrer"
      className="underline decoration-dotted underline-offset-2 transition-colors hover:text-accent"
    >
      {site}
    </a>
  );
}
