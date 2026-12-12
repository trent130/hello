import Image from 'next/image';
import { MapPin, Phone, Mail, Home } from 'lucide-react';
import type { PropertyRecord } from '@/app/type/api';
import { Badge, Card } from '../ui';
import { SitePlan } from './SitePlan';

type PropertyDetailsProps = {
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

export default function PropertyDetails({ property }: PropertyDetailsProps) {
  const primaryImage = property.images?.[0]?.image;
  const primaryImageAlt = property.images?.[0]?.image_alt ?? property.title;

  const formattedPrice = Intl.NumberFormat('en-KE', {
    style: 'currency',
    currency: 'KES',
    maximumFractionDigits: 0,
  }).format(Number(property.price));

  const locality = [property.address, property.city].filter(Boolean).join(', ');

  return (
    <Card className="overflow-hidden">
      <div className="relative h-96">
        {primaryImage ? (
          <Image
            src={primaryImage}
            alt={primaryImageAlt}
            fill
            className="object-cover"
            sizes="100vw"
            unoptimized
          />
        ) : (
          <div className="flex h-full w-full items-center justify-center bg-surface-muted font-mono text-2xs uppercase tracking-stamp text-subtle">
            No image on file
          </div>
        )}
      </div>

      <div className="grid gap-8 p-6 lg:grid-cols-[1.35fr_1fr]">
        <div className="space-y-8">
          <div className="flex flex-col gap-4 border-b border-border pb-6 md:flex-row md:items-start md:justify-between">
            <div>
              <h1 className="font-display text-3xl font-bold leading-tight text-foreground">
                {property.title}
              </h1>
              <div className="mt-2 flex items-center text-muted-foreground">
                <MapPin aria-hidden="true" className="mr-2 h-5 w-5" />
                <span>{locality}</span>
              </div>
              <Badge variant={statusVariants[property.status]} className="mt-3">
                {statusLabels[property.status]}
              </Badge>
            </div>
            <div className="md:text-right">
              <div className="font-mono text-3xl font-semibold text-brand">
                {formattedPrice}
              </div>
              <div className="mt-1 text-sm text-muted-foreground">
                {property.listing_type === 'rent' ? 'per month' : 'asking price'}
              </div>
            </div>
          </div>

          <section>
            <h2 className="mb-3 font-display text-xl font-semibold text-foreground">
              Description
            </h2>
            <p className="max-w-measure leading-relaxed text-muted-foreground">
              {property.description || 'No description available for this property.'}
            </p>
          </section>

          {property.features && property.features.length > 0 && (
            <section>
              <h2 className="mb-3 font-display text-xl font-semibold text-foreground">
                Key features
              </h2>
              <div className="flex flex-wrap gap-2">
                {property.features.map((feature) => (
                  <Badge key={feature.feature_name} variant="neutral">
                    {feature.feature_name}: {feature.feature_value}
                  </Badge>
                ))}
              </div>
            </section>
          )}

          {property.owners && property.owners.length > 0 && (
            <section className="border-t border-border pt-6">
              <h2 className="mb-4 font-display text-xl font-semibold text-foreground">
                Providers
              </h2>
              <div className="space-y-4">
                {property.owners.map((owner) => (
                  <div
                    key={owner.id}
                    className="flex items-start justify-between gap-4 rounded-sheet border border-border p-4"
                  >
                    <div>
                      <div className="flex items-center gap-2 text-foreground">
                        <Home aria-hidden="true" className="h-4 w-4" />
                        <span className="font-medium">{owner.user}</span>
                      </div>
                      {owner.property_details && (
                        <p className="mt-1 text-sm text-muted-foreground">
                          {owner.property_details}
                        </p>
                      )}
                    </div>
                    <div className="space-y-2 text-sm text-muted-foreground">
                      {owner.phone_number && (
                        <div className="flex items-center gap-2">
                          <Phone aria-hidden="true" className="h-4 w-4" />
                          <span>{owner.phone_number}</span>
                        </div>
                      )}
                      {property.city && (
                        <div className="flex items-center gap-2">
                          <MapPin aria-hidden="true" className="h-4 w-4" />
                          <span>{property.city}</span>
                        </div>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}

          <section className="border-t border-border pt-6">
            <h2 className="mb-4 font-display text-xl font-semibold text-foreground">
              Contact
            </h2>
            <div className="space-y-3 text-sm text-muted-foreground">
              <div className="flex items-center gap-2">
                <Phone aria-hidden="true" className="h-4 w-4" />
                <span>Reach out to our team to schedule a viewing.</span>
              </div>
              <div className="flex items-center gap-2">
                <Mail aria-hidden="true" className="h-4 w-4" />
                <span>info@nyumba.co.ke</span>
              </div>
            </div>
          </section>
        </div>

        <aside className="space-y-6">
          <div className="sheet-grid rounded-sheet border border-border bg-surface p-4">
            <SitePlan property={property} />
          </div>

          <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-sheet border border-border bg-border">
            {[
              ['Locality', property.neighborhood || property.city || '—'],
              ['County', property.county || '—'],
              ['Type', property.property_type],
              ['Purpose', property.listing_type === 'rent' ? 'For rent' : 'For sale'],
              ['Bedrooms', String(property.bedrooms ?? '—')],
              ['Bathrooms', String(property.bathrooms ?? '—')],
              ['Floor area', property.area_sqm ? `${property.area_sqm} m²` : '—'],
              ['Listed', new Date(property.listed_at).toLocaleDateString('en-KE')],
            ].map(([label, value]) => (
              <div key={label} className="bg-surface px-4 py-3">
                <dt className="font-mono text-2xs uppercase tracking-stamp text-subtle">
                  {label}
                </dt>
                <dd className="mt-1 text-sm font-medium capitalize text-foreground">
                  {value}
                </dd>
              </div>
            ))}
          </dl>
        </aside>
      </div>
    </Card>
  );
}
