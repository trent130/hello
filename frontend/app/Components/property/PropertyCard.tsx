import Image from 'next/image';
import Link from 'next/link';
import { MapPin } from 'lucide-react';
import type { PropertyRecord } from '@/app/type/api';

type PropertyCardProps = {
  property: PropertyRecord;
};

export default function PropertyCard({ property }: PropertyCardProps) {
  const imageSrc = property.images?.[0]?.image;
  const imageAlt = property.images?.[0]?.image_alt ?? property.title;

  return (
    <Link
      href={`/properties/${encodeURIComponent(property.slug)}`}
      className="block overflow-hidden rounded-lg bg-white text-left shadow-md transition-[box-shadow,transform] duration-150 hover:shadow-lg active:scale-[0.99] motion-reduce:active:scale-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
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
          <div className="flex h-full w-full items-center justify-center bg-muted text-muted-foreground">
            No image
          </div>
        )}
        <span className="absolute right-2 top-2 rounded-full bg-primary/90 px-2 py-1 text-xs font-semibold capitalize text-white">
          {property.status}
        </span>
      </div>
      <div className="p-4">
        <div className="flex items-start justify-between gap-2">
          <h3 className="line-clamp-2 text-lg font-semibold text-gray-900">
            {property.title}
          </h3>
          <span className="whitespace-nowrap text-lg font-bold text-primary">
            {Intl.NumberFormat('en-KE', {
              style: 'currency',
              currency: 'KES',
              maximumFractionDigits: 0,
            }).format(Number(property.price))}
          </span>
        </div>
        <div className="mt-2 flex items-center text-gray-600">
          <MapPin aria-hidden="true" className="mr-1 h-4 w-4" />
          <span className="text-sm">
            {[property.address, property.city].filter(Boolean).join(', ')}
          </span>
        </div>
        {property.features && property.features.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-2">
            {property.features.slice(0, 3).map((feature) => (
              <span
                key={feature.feature_name}
                className="rounded-full bg-gray-100 px-2 py-1 text-xs text-gray-700"
              >
                {feature.feature_name}: {feature.feature_value}
              </span>
            ))}
          </div>
        )}
      </div>
    </Link>
  );
}
