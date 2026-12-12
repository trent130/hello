import type { PropertyRecord } from "@/app/type/api";

export interface SitePlanProps {
  property?: PropertyRecord | null;
  className?: string;
}

const INK = "var(--foreground)";
const RULE = "var(--border-strong)";
const RED = "var(--brand)";

/**
 * A cadastral site plan for a listing.
 *
 * This is the one deliberately drawn element in the interface. It is the
 * artefact a Kenyan buyer actually receives from the land registry, so it
 * carries real facts: the plot boundary, the building footprint, the setback,
 * the north arrow, and the dimensions.
 *
 * Without a listing it draws the generic plot so the hero still reads as a
 * survey sheet rather than as a broken image.
 */
export function SitePlan({ property, className }: SitePlanProps) {
  const bedrooms = Number(property?.bedrooms ?? 0);
  const bathrooms = Number(property?.bathrooms ?? 0);
  const area = property?.area_sqm ? Number(property.area_sqm) : null;
  const plotRef = property?.slug ? `K-${property.slug.slice(0, 4).toUpperCase()}` : "K-0000";
  const locality = property?.neighborhood || property?.city || "Kilimani";
  const city = property?.city || "Nairobi";

  // Room cells: the ground floor splits into a hall and the bedrooms.
  const cells = bedrooms > 0 ? bedrooms : 3;

  return (
    <figure
      className={className}
      aria-labelledby="site-plan-caption"
    >
      <svg
        viewBox="0 0 440 340"
        role="img"
        aria-labelledby="site-plan-title site-plan-desc"
        className="h-full w-full"
      >
        <title id="site-plan-title">
          {`Site plan for ${property?.title ?? "the listed property"}`}
        </title>
        <desc id="site-plan-desc">
          A survey drawing showing a {area ? `${area} square metre` : "residential"} plot
          in {locality}, {city}. The boundary encloses a building of {cells} bedrooms
          and {bathrooms} bathrooms, with a setback to the street on the north edge.
        </desc>

        {/* North arrow */}
        <g transform="translate(392 34)">
          <circle cx="0" cy="0" r="19" fill="none" stroke={RULE} strokeWidth="1" />
          <path d="M0 -13 L5 6 L0 2 L-5 6 Z" fill={INK} />
          <text
            x="0"
            y="15"
            textAnchor="middle"
            fontFamily="var(--font-plex-mono), monospace"
            fontSize="8"
            fill={RULE}
          >
            N
          </text>
        </g>

        {/* Boundary: the plot itself */}
        <path
          d="M60 44 H340 L372 76 V268 L340 300 H60 L28 268 V76 Z"
          fill="none"
          stroke={INK}
          strokeWidth="2"
          strokeLinejoin="round"
        />

        {/* Setback hatching along the street edge (north) */}
        <g stroke={RULE} strokeWidth="1">
          {Array.from({ length: 13 }).map((_, index) => (
            <line
              key={index}
              x1={68 + index * 21}
              y1={44}
              x2={56 + index * 21}
              y2={62}
            />
          ))}
        </g>
        <line x1="60" y1="68" x2="340" y2="68" stroke={RULE} strokeWidth="1" strokeDasharray="3 3" />

        {/* Building footprint */}
        <rect
          x="96"
          y="118"
          width="212"
          height="132"
          fill="var(--surface)"
          stroke={INK}
          strokeWidth="1.75"
        />

        {/* Internal partitions */}
        <g stroke={INK} strokeWidth="1.25">
          <line x1="150" y1="118" x2="150" y2="250" />
          <line x1="96" y1="196" x2="308" y2="196" />
          {cells > 2 ? <line x1="229" y1="196" x2="229" y2="250" /> : null}
          {cells > 3 ? <line x1="268" y1="196" x2="268" y2="250" /> : null}
        </g>

        {/* Room labels */}
        <g
          fontFamily="var(--font-plex-mono), monospace"
          fontSize="8.5"
          fill={RULE}
          letterSpacing="0.5"
        >
          <text x="123" y="160" textAnchor="middle">HALL</text>
          <text x="229" y="160" textAnchor="middle">LOUNGE</text>
          {cells > 2 ? <text x="190" y="226" textAnchor="middle">BED 1</text> : null}
          {cells > 3 ? <text x="248" y="226" textAnchor="middle">BED 2</text> : null}
          <text x="268" y="160" textAnchor="middle">KITCHEN</text>
        </g>

        {/* Door swing */}
        <g stroke={INK} strokeWidth="1" fill="none">
          <path d="M150 118 v-22" />
          <path d="M150 96 a22 22 0 0 1 22 22" />
        </g>

        {/* Dimension line: the plot width */}
        <g stroke={RED} strokeWidth="1">
          <line x1="96" y1="272" x2="308" y2="272" />
          <line x1="96" y1="264" x2="96" y2="280" />
          <line x1="308" y1="264" x2="308" y2="280" />
        </g>
        <text
          x="202"
          y="268"
          textAnchor="middle"
          fontFamily="var(--font-plex-mono), monospace"
          fontSize="9"
          fill={RED}
        >
          {area ? `${area} m²` : "PLOT WIDTH"}
        </text>

        {/* Plot reference stamp */}
        <g>
          <rect
            x="52"
            y="316"
            width="128"
            height="19"
            fill="none"
            stroke={RED}
            strokeWidth="1"
          />
          <text
            x="62"
            y="329"
            fontFamily="var(--font-plex-mono), monospace"
            fontSize="9.5"
            fill={RED}
            letterSpacing="0.8"
          >
            PLOT {plotRef}
          </text>
        </g>
      </svg>
      <figcaption
        id="site-plan-caption"
        className="mt-3 border-t border-border pt-2 font-mono text-2xs uppercase tracking-stamp text-subtle"
      >
        Indicative site plan &mdash; not to scale. Dimensions on the registry sheet govern.
      </figcaption>
    </figure>
  );
}
