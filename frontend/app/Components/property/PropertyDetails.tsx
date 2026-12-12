import Image from 'next/image';
import { ArrowLeft, MapPin, Phone, Mail, Home } from 'lucide-react';
import type { PropertyRecord } from '@/app/type/api';
import { Badge, Button, Card } from '../ui';

type PropertyDetailsProps = {
  property: PropertyRecord;
  onBack: () => void;
};

const statusVariants: Record<PropertyRecord['status'], 'success' | 'warning' | 'neutral'> = {
  available: 'success',
  pending: 'warning',
  sold: 'neutral',
};

export default function PropertyDetails({ property, onBack }: PropertyDetailsProps) {
  const primaryImage = property.images?.[0]?.image;
  const primaryImageAlt = property.images?.[0]?.image_alt ?? property.title;

  const formattedPrice = Intl.NumberFormat('en-KE', {
    style: 'currency',
    currency: 'KES',
    maximumFractionDigits: 0,
  }).format(Number(property.price));

  return (
    <Card className="overflow-hidden">
      <div className="relative h-96">
        <Button
          type="button"
          onClick={onBack}
          aria-label="Back to properties"
          variant="secondary"
          size="icon"
          className="absolute left-4 top-4 z-10 rounded-full shadow-pop"
        >
          <ArrowLeft aria-hidden="true" className="h-6 w-6 text-muted-foreground" />
        </Button>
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
          <div className="flex h-full w-full items-center justify-center bg-surface-muted text-muted-foreground">
            No image available
          </div>
        )}
      </div>

      <div className="space-y-8 p-6">
        <div className="flex flex-col gap-4 md:flex-row md:items-start md:justify-between">
          <div>
            <h1 className="text-3xl font-bold text-foreground">{property.title}</h1>
            <div className="mt-2 flex items-center text-muted-foreground">
              <MapPin aria-hidden="true" className="mr-2 h-5 w-5" />
              <span>{[property.address, property.city].filter(Boolean).join(', ')}</span>
            </div>
            <Badge variant={statusVariants[property.status]} className="mt-2 capitalize">
              {property.status}
            </Badge>
          </div>
          <div className="text-left md:text-right">
            <div className="text-3xl font-bold text-brand">{formattedPrice}</div>
            <div className="text-sm text-muted-foreground">
              Listed on {new Date(property.listed_at).toLocaleDateString()}
            </div>
          </div>
        </div>

        <section>
          <h2 className="mb-3 text-xl font-semibold text-foreground">Description</h2>
          <p className="leading-relaxed text-muted-foreground">
            {property.description || 'No description available for this property.'}
          </p>
        </section>

        {property.features && property.features.length > 0 && (
          <section>
            <h2 className="mb-3 text-xl font-semibold text-foreground">Key Features</h2>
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
            <h2 className="mb-4 text-xl font-semibold text-foreground">Owners</h2>
            <div className="space-y-4">
              {property.owners.map((owner) => (
                <div key={owner.id} className="flex items-start justify-between gap-4 rounded-card border border-border p-4">
                  <div>
                    <div className="flex items-center gap-2 text-foreground">
                      <Home aria-hidden="true" className="h-4 w-4" />
                      <span>{owner.user}</span>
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
          <h2 className="mb-4 text-xl font-semibold text-foreground">Contact</h2>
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
    </Card>
  );
}
