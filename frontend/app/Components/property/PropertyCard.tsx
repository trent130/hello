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

export default function PropertyCard({ property }: PropertyCardProps) {
  const imageSrc = property.images?.[0]?.image;
  const imageAlt = property.images?.[0]?.image_alt ?? property.title;

  return (
    <Link
      href={`/properties/${encodeURIComponent(property.slug)}`}
      className="block overflow-hidden rounded-card border border-border bg-surface text-left shadow-card transition-[box-shadow,transform] duration-150 hover:shadow-pop active:scale-[0.99] motion-reduce:active:scale-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
    >
      <div className="relative h-48 w-full">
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
          <div className="flex h-full w-full items-center justify-center bg-surface-muted text-muted-foreground">
            No image
          </div>
        )}
        <Badge
          variant={statusVariants[property.status]}
          className="absolute right-2 top-2 capitalize shadow-sm"
        >
          {property.status}
        </Badge>
      </div>
      <div className="p-4">
        <div className="flex items-start justify-between gap-2">
          <h3 className="line-clamp-2 text-lg font-semibold text-foreground">
            {property.title}
          </h3>
          <span className="whitespace-nowrap text-lg font-bold text-brand">
            {Intl.NumberFormat('en-KE', {
              style: 'currency',
              currency: 'KES',
              maximumFractionDigits: 0,
            }).format(Number(property.price))}
          </span>
        </div>
        <div className="mt-2 flex items-center text-muted-foreground">
          <MapPin aria-hidden="true" className="mr-1 h-4 w-4" />
          <span className="text-sm">
            {[property.address, property.city].filter(Boolean).join(', ')}
          </span>
        </div>
        {property.features && property.features.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-2">
            {property.features.slice(0, 3).map((feature) => (
              <Badge key={feature.feature_name} variant="neutral">
                {feature.feature_name}: {feature.feature_value}
              </Badge>
            ))}
          </div>
        )}
      </div>
    </Link>
  );
}
