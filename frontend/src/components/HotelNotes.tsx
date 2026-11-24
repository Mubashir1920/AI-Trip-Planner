import SourceLink from "@/components/SourceLink";
import type { HotelOption } from "@/lib/types";

/** What travelers say about a live hotel offer (from reviews on the web, with the link) and what's near it. */
export default function HotelNotes({ hotel }: { hotel: HotelOption }) {
  if (!hotel.review_summary && hotel.nearby.length === 0) return null;
  return (
    <div className="mt-2 flex flex-col gap-1 text-sm">
      {hotel.review_summary && (
        <p className="text-pretty">
          <span className="text-muted">Travelers say: </span>
          {hotel.review_summary}{" "}
          <span className="text-muted">
            · <SourceLink url={hotel.review_url} />
          </span>
        </p>
      )}
      {hotel.nearby.length > 0 && <p className="text-pretty text-muted">Near {hotel.nearby.join(" · ")}</p>}
    </div>
  );
}
