export interface PropertyImage {
  id: number;
  image: string;
  image_alt: string;
}

export interface PropertyFeature {
  feature_name: string;
  feature_value: number;
}

export interface PropertyOwner {
  id: number;
  user: string;
  property_details: string | null;
  phone_number: string | null;
  properties?: number;
}

export interface PropertyRecord {
  slug: string;
  title: string;
  description: string;
  price: number | string;
  currency: string;
  listing_type: "sale" | "rent";
  property_type: "house" | "apartment" | "townhouse" | "land" | "commercial" | "other";
  city: string;
  county: string;
  neighborhood: string;
  address: string;
  status: "sold" | "pending" | "available";
  moderation_status: "draft" | "pending_review" | "published" | "rejected" | "archived";
  bedrooms: number;
  bathrooms: number | string;
  area_sqm: number | string | null;
  is_featured: boolean;
  created_by_name: string | null;
  listed_at: string;
  updated_at: string;
  images?: PropertyImage[];
  features?: PropertyFeature[];
  owners?: PropertyOwner[];
}

export interface FavoriteRecord {
  id: number;
  property: number;
  property_slug: string;
  property_details: PropertyRecord;
  created_at: string;
}

export interface PaginatedResponse<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface OrderItemRecord {
  slug: string;
  property: number;
  property_name: string;
  price_each: number;
  quantity: number;
  line_total: number;
}

export interface OrderRecord {
  slug: string;
  status: string;
  created_at: string;
  updated_at: string;
  items: OrderItemRecord[];
  total: number;
}

export interface PaymentSummary {
  id: number;
  price: string;
  payment_mode: string;
  description: string;
  added_at: string;
  updated_at: string;
}

export interface PaymentIntentRecord {
  id: string;
  offer_id: number;
  property_slug: string;
  amount: number | string;
  currency: string;
  payment_mode: string;
  phone_number: string;
  status: 'pending' | 'processing' | 'succeeded' | 'failed' | 'cancelled';
  merchant_request_id: string;
  checkout_request_id: string;
  provider_reference: string;
  failure_reason: string;
  created_at: string;
  updated_at: string;
}

export interface InquiryRecord {
  id: number;
  property: number;
  property_slug: string;
  inquiry_type: "inquiry" | "viewing";
  message: string;
  preferred_start: string | null;
  preferred_end: string | null;
  status: string;
  provider_response: string;
  seeker_name: string;
  seeker_email: string;
  created_at: string;
  updated_at: string;
}

export interface PropertyOfferRecord {
  id: number;
  property: number;
  property_slug: string;
  offer_type: "offer" | "reservation";
  amount: number | string;
  currency: string;
  message: string;
  expires_at: string | null;
  status: "submitted" | "accepted" | "rejected" | "withdrawn" | "expired";
  provider_response: string;
  seeker_name: string;
  seeker_email: string;
  created_at: string;
  updated_at: string;
}

export interface CustomUserRecord {
  id: string;
  username: string;
  first_name: string;
  email: string;
}

export interface TenantProfileRecord {
  user: CustomUserRecord;
  email: string;
  phone_number: string;
  lease_agreement: string;
  rent_status: number | null;
  rent_status_summary: PaymentSummary | null;
  has_paid: boolean;
}
