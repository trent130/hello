import Image from 'next/image';
import Link from 'next/link';
import { MapPin } from 'lucide-react';
import type { PropertyRecord } from '@/app/type/api';
import { Badge } from '../ui';

type PropertyCardProps = {
  property: PropertyRecord;
};

const statusVariants: Record<PropertyRecord['status'], 'success' | 'warning' | 'neutral'> = {
  available: 'success',
  pending: 'warning',
  sold: 'neutral',
};

const statusLabels: Record<PropertyRecord['status'], string> = {
  available: 'Available',
  pending: 'Pending',
  sold: 'Sold',
};

/**
 * A listing drawn as a mini sheet: the photograph, then a title block of the
 * facts a buyer reads first — where it is, what it has, how big it is, and
 * what it costs.
 */
export default function PropertyCard({ property }: PropertyCardProps) {
  const imageSrc = property.images?.[0]?.image;
  const imageAlt = property.images?.[0]?.image_alt ?? property.title;
  const locality = [property.neighborhood, property.city].filter(Boolean).join(', ');
  const area = property.area_sqm ? `${Number(property.area_sqm)} m²` : '—';

  const facts: Array<[string, string]> = [
    ['Beds', String(property.bedrooms ?? '—')],
    ['Baths', String(property.bathrooms ?? '—')],
    ['Size', area],
    ['Purpose', property.listing_type === 'rent' ? 'Rent' : 'Sale'],
  ];

  return (
    <Link
      href={`/properties/${encodeURIComponent(property.slug)}`}
      className="group flex h-full flex-col overflow-hidden rounded-sheet border border-border bg-surface text-left shadow-card transition-[border-color,box-shadow] duration-150 hover:border-border-strong hover:shadow-pop focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background"
    >
      <div className="relative h-48 w-full border-b border-border bg-surface-muted">
        {imageSrc ? (
          <Image
            src={imageSrc}
            alt={imageAlt}
            fill
            className="object-cover"
            sizes="(max-width: 768px) 100vw, (max-width: 1200px) 50vw, 33vw"
            unoptimized
          />
        ) : (
          <div className="flex h-full w-full items-center justify-center font-mono text-2xs uppercase tracking-stamp text-subtle">
            No image on file
          </div>
        )}
        <Badge
          variant={statusVariants[property.status]}
          className="absolute right-2 top-2"
        >
          {statusLabels[property.status]}
        </Badge>
      </div>

      <div className="flex flex-1 flex-col p-4">
        <div className="flex items-baseline justify-between gap-3">
          <h3 className="min-w-0 break-words font-display text-lg font-semibold leading-snug text-foreground group-hover:text-brand">
            {property.title}
          </h3>
          <span className="shrink-0 whitespace-nowrap font-mono text-sm font-semibold text-brand">
            {Intl.NumberFormat('en-KE', {
              style: 'currency',
              currency: 'KES',
              maximumFractionDigits: 0,
            }).format(Number(property.price))}
          </span>
        </div>

        <div className="mt-1.5 flex items-center gap-1.5 text-sm text-muted-foreground">
          <MapPin aria-hidden="true" className="h-4 w-4 shrink-0" />
          <span className="truncate">{locality || property.address}</span>
        </div>

        <dl className="mt-4 grid grid-cols-4 gap-px overflow-hidden rounded-control border border-border bg-border">
          {facts.map(([label, value]) => (
            <div key={label} className="bg-surface px-2 py-2 text-center">
              <dt className="font-mono text-2xs uppercase tracking-stamp text-subtle">
                {label}
              </dt>
              <dd className="mt-0.5 truncate text-xs font-semibold capitalize text-foreground">
                {value}
              </dd>
            </div>
          ))}
        </dl>
      </div>
    </Link>
  );
}
