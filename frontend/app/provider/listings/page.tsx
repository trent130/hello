"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";

import { ApiError, apiClient, fetchAllPages } from "../../libs/api";
import { useAuth } from "../../Pages/API/AuthProvider";
import type { InquiryRecord, PropertyOfferRecord, PropertyRecord } from "../../type/api";
import { Alert, Badge, Button, EmptyState, Field, Input, SectionHeading, Select, Skeleton, Textarea } from "../../Components/ui";

type ProviderApplication = {
  id: number;
  requested_type: "agent" | "landlord";
  organization_name: string;
  phone_number: string | null;
  message: string;
  status: "pending" | "approved" | "rejected";
  review_notes: string;
};

const blankListing = {
  title: "",
  description: "",
  city: "Nairobi",
  county: "Nairobi",
  neighborhood: "",
  address: "",
  price: "",
  listing_type: "rent",
  property_type: "apartment",
  bedrooms: "1",
  bathrooms: "1",
};

const inquiryStatuses = ["new", "contacted", "scheduled", "completed", "declined", "closed"];

type BadgeVariant = "neutral" | "brand" | "success" | "warning" | "destructive";

function applicationStatusVariant(status: ProviderApplication["status"]): BadgeVariant {
  if (status === "approved") return "success";
  if (status === "rejected") return "destructive";
  return "warning";
}

function moderationStatusVariant(status: PropertyRecord["moderation_status"]): BadgeVariant {
  if (status === "published") return "success";
  if (status === "rejected") return "destructive";
  if (status === "pending_review") return "warning";
  return "neutral";
}

function offerStatusVariant(status: PropertyOfferRecord["status"]): BadgeVariant {
  if (status === "accepted") return "success";
  if (status === "rejected") return "destructive";
  if (status === "submitted") return "warning";
  return "neutral";
}

export default function ProviderListingsPage() {
  const { user, loading: authLoading } = useAuth();
  const [applications, setApplications] = useState<ProviderApplication[]>([]);
  const [listings, setListings] = useState<PropertyRecord[]>([]);
  const [inquiries, setInquiries] = useState<InquiryRecord[]>([]);
  const [offers, setOffers] = useState<PropertyOfferRecord[]>([]);
  const [listing, setListing] = useState(blankListing);
  const [application, setApplication] = useState({ requested_type: "landlord", organization_name: "", phone_number: "", message: "" });
  const [responses, setResponses] = useState<Record<number, string>>({});
  const [offerResponses, setOfferResponses] = useState<Record<number, string>>({});
  const [inquiryStatusDrafts, setInquiryStatusDrafts] = useState<Record<number, string>>({});
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [loading, setLoading] = useState(false);
  const [updatingInquiryId, setUpdatingInquiryId] = useState<number | null>(null);
  const [updatingOfferId, setUpdatingOfferId] = useState<number | null>(null);

  const load = useCallback(async () => {
    if (!user) return;

    setLoading(true);
    try {
      const applicationResponse = await apiClient.get<{ results: ProviderApplication[] }>("/user/api/v1/provider/applications/");
      setApplications(applicationResponse.results);

      if (user.provider_status === "approved") {
        const [listingRecords, inquiryRecords, offerRecords] = await Promise.all([
          fetchAllPages<PropertyRecord>("/api/v1/provider/listings/"),
          fetchAllPages<InquiryRecord>("/api/v1/provider/inquiries/"),
          fetchAllPages<PropertyOfferRecord>("/api/v1/provider/offers/"),
        ]);
        setListings(listingRecords);
        setInquiries(inquiryRecords);
        setOffers(offerRecords);
      }
    } catch (requestError) {
      setError(requestError instanceof ApiError ? requestError.message : "Provider data could not be loaded.");
    } finally {
      setLoading(false);
    }
  }, [user]);

  useEffect(() => {
    void load();
  }, [load]);

  async function submitApplication(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      await apiClient.post("/user/api/v1/provider/applications/", { body: application });
      setMessage("Your provider application has been submitted for review.");
      await load();
    } catch (requestError) {
      setError(requestError instanceof ApiError ? requestError.message : "The application could not be submitted.");
    } finally {
      setSubmitting(false);
    }
  }

  async function submitListing(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      await apiClient.post("/api/v1/provider/listings/", {
        body: {
          ...listing,
          price: Number(listing.price),
          bedrooms: Number(listing.bedrooms),
          bathrooms: Number(listing.bathrooms),
        },
      });
      setMessage("Listing submitted. It will appear publicly after admin review.");
      setListing(blankListing);
      await load();
    } catch (requestError) {
      setError(requestError instanceof ApiError ? requestError.message : "The listing could not be submitted.");
    } finally {
      setSubmitting(false);
    }
  }

  async function updateInquiry(inquiry: InquiryRecord, status: string) {
    setError(null);
    setUpdatingInquiryId(inquiry.id);
    try {
      const updated = await apiClient.patch<InquiryRecord>(`/api/v1/provider/inquiries/${inquiry.id}/`, {
        body: { status, provider_response: responses[inquiry.id] ?? inquiry.provider_response },
      });
      setInquiries((current) => current.map((item) => (item.id === updated.id ? updated : item)));
      setResponses((current) => ({ ...current, [inquiry.id]: updated.provider_response }));
      setMessage("Inquiry updated and the seeker has been notified.");
    } catch (requestError) {
      setError(requestError instanceof ApiError ? requestError.message : "The inquiry could not be updated.");
    } finally {
      setUpdatingInquiryId(null);
    }
  }

  async function updateOffer(offer: PropertyOfferRecord, status: "accepted" | "rejected") {
    setError(null);
    setUpdatingOfferId(offer.id);
    try {
      const updated = await apiClient.patch<PropertyOfferRecord>(`/api/v1/provider/offers/${offer.id}/`, {
        body: { status, provider_response: offerResponses[offer.id] ?? offer.provider_response },
      });
      setOffers((current) => current.map((item) => (item.id === updated.id ? updated : item)));
      setOfferResponses((current) => ({ ...current, [offer.id]: updated.provider_response }));
      setMessage(`Offer ${status}. The seeker has been notified.`);
    } catch (requestError) {
      setError(requestError instanceof ApiError ? requestError.message : "The offer could not be updated.");
    } finally {
      setUpdatingOfferId(null);
    }
  }

  if (authLoading) return <main className="min-h-screen bg-background px-6 pb-16 pt-12" />;
  if (!user) {
    return (
      <main className="min-h-screen bg-background px-6 pb-16 pt-12">
        <div className="mx-auto max-w-xl rounded-sheet border border-border bg-surface p-8 text-center shadow-card">
          <h1 className="text-2xl font-bold text-foreground">Provider tools</h1>
          <p className="mt-2 text-muted-foreground">Sign in to apply as a landlord or agent.</p>
          <Button href="/login" className="mt-5">Sign in</Button>
        </div>
      </main>
    );
  }

  const latestApplication = applications[0];
  const isApproved = user.provider_status === "approved";

  return (
    <main className="min-h-screen bg-background px-4 pb-16 pt-10 sm:px-6">
      <div className="mx-auto max-w-content">
        <SectionHeading
          as="h1"
          reference={`Sheet ${listings.length}`}
          description="Submit trustworthy listings, keep details current, and turn interest into conversations."
          className="mb-8"
        >
          Manage your property presence
        </SectionHeading>
        {message && <Alert variant="success" className="mb-6">{message}</Alert>}
        {error && <Alert variant="destructive" className="mb-6">{error}</Alert>}
        {!isApproved ? (
          <div className="mt-8 grid gap-8 lg:grid-cols-[1fr_24rem]">
            <section className="rounded-sheet border border-border bg-surface p-6 shadow-card">
              <h2 className="font-display text-2xl font-semibold text-foreground">Become a verified provider</h2>
              <p className="mt-2 text-muted-foreground">Approved landlords and agents can submit listings for review.</p>
              {latestApplication && (
                <div className="mt-5 rounded-sheet border border-border bg-surface-muted p-4 text-sm">
                  <p className="flex flex-wrap items-center gap-2 font-semibold text-foreground">
                    Latest application:
                    <Badge variant={applicationStatusVariant(latestApplication.status)} className="capitalize">{latestApplication.status}</Badge>
                  </p>
                  {latestApplication.review_notes && <p className="mt-1 text-muted-foreground">{latestApplication.review_notes}</p>}
                </div>
              )}
            </section>
            <form onSubmit={submitApplication} className="rounded-sheet border border-border bg-surface p-6 shadow-card">
              <h2 className="font-display text-xl font-semibold text-foreground">Apply now</h2>
              <div className="mt-5 space-y-4">
                <Field id="provider-application-type" label="Provider type">
                  {(props) => (
                    <Select
                      {...props}
                      value={application.requested_type}
                      onChange={(event) => setApplication({ ...application, requested_type: event.target.value })}
                    >
                      <option value="landlord">Landlord</option>
                      <option value="agent">Agent</option>
                    </Select>
                  )}
                </Field>
                <Field id="provider-organization" label="Organization or business">
                  {(props) => (
                    <Input
                      {...props}
                      value={application.organization_name}
                      onChange={(event) => setApplication({ ...application, organization_name: event.target.value })}
                    />
                  )}
                </Field>
                <Field id="provider-phone" label="Phone">
                  {(props) => (
                    <Input
                      {...props}
                      required
                      value={application.phone_number}
                      onChange={(event) => setApplication({ ...application, phone_number: event.target.value })}
                      placeholder="+254…"
                    />
                  )}
                </Field>
                <Field id="provider-inventory" label="Tell us about your inventory">
                  {(props) => (
                    <Textarea
                      {...props}
                      required
                      minLength={10}
                      value={application.message}
                      onChange={(event) => setApplication({ ...application, message: event.target.value })}
                      rows={4}
                    />
                  )}
                </Field>
                <Button type="submit" className="w-full" disabled={submitting || latestApplication?.status === "pending"}>
                  {latestApplication?.status === "pending" ? "Application under review" : submitting ? "Submitting…" : "Submit application"}
                </Button>
              </div>
            </form>
          </div>
        ) : (
          <div className="mt-8 grid gap-8 lg:grid-cols-[24rem_1fr]">
            <form onSubmit={submitListing} className="rounded-sheet border border-border bg-surface p-6 shadow-card">
              <h2 className="font-display text-xl font-semibold text-foreground">Submit a listing</h2>
              <p className="mt-2 text-sm text-muted-foreground">New and edited listings enter moderation before publication.</p>
              <div className="mt-5 space-y-4">
                <Field id="listing-title" label="Listing title">
                  {(props) => (
                    <Input {...props} required placeholder="Listing title" value={listing.title} onChange={(event) => setListing({ ...listing, title: event.target.value })} />
                  )}
                </Field>
                <Field id="listing-description" label="Property description">
                  {(props) => (
                    <Textarea {...props} required minLength={20} placeholder="Describe the property" value={listing.description} onChange={(event) => setListing({ ...listing, description: event.target.value })} rows={5} />
                  )}
                </Field>
                <div className="grid grid-cols-2 gap-3">
                  <Field id="listing-type" label="Listing type">
                    {(props) => (
                      <Select {...props} value={listing.listing_type} onChange={(event) => setListing({ ...listing, listing_type: event.target.value })}>
                        <option value="rent">For rent</option>
                        <option value="sale">For sale</option>
                      </Select>
                    )}
                  </Field>
                  <Field id="listing-property-type" label="Property type">
                    {(props) => (
                      <Select {...props} value={listing.property_type} onChange={(event) => setListing({ ...listing, property_type: event.target.value })}>
                        <option value="apartment">Apartment</option>
                        <option value="house">House</option>
                        <option value="townhouse">Townhouse</option>
                        <option value="land">Land</option>
                        <option value="commercial">Commercial</option>
                      </Select>
                    )}
                  </Field>
                </div>
                <Field id="listing-price" label="Price in KES">
                  {(props) => (
                    <Input {...props} required type="number" min="0" placeholder="Price in KES" value={listing.price} onChange={(event) => setListing({ ...listing, price: event.target.value })} />
                  )}
                </Field>
                <div className="grid grid-cols-2 gap-3">
                  <Field id="listing-city" label="City">
                    {(props) => (
                      <Input {...props} required placeholder="City" value={listing.city} onChange={(event) => setListing({ ...listing, city: event.target.value })} />
                    )}
                  </Field>
                  <Field id="listing-county" label="County">
                    {(props) => (
                      <Input {...props} placeholder="County" value={listing.county} onChange={(event) => setListing({ ...listing, county: event.target.value })} />
                    )}
                  </Field>
                </div>
                <Field id="listing-neighborhood" label="Neighborhood">
                  {(props) => (
                    <Input {...props} placeholder="Neighborhood" value={listing.neighborhood} onChange={(event) => setListing({ ...listing, neighborhood: event.target.value })} />
                  )}
                </Field>
                <Field id="listing-address" label="Address">
                  {(props) => (
                    <Input {...props} required placeholder="Address" value={listing.address} onChange={(event) => setListing({ ...listing, address: event.target.value })} />
                  )}
                </Field>
                <div className="grid grid-cols-2 gap-3">
                  <Field id="listing-bedrooms" label="Bedrooms">
                    {(props) => (
                      <Input {...props} type="number" min="0" placeholder="Bedrooms" value={listing.bedrooms} onChange={(event) => setListing({ ...listing, bedrooms: event.target.value })} />
                    )}
                  </Field>
                  <Field id="listing-bathrooms" label="Bathrooms">
                    {(props) => (
                      <Input {...props} type="number" min="0" step="0.5" placeholder="Bathrooms" value={listing.bathrooms} onChange={(event) => setListing({ ...listing, bathrooms: event.target.value })} />
                    )}
                  </Field>
                </div>
                <Button type="submit" className="w-full" disabled={submitting}>
                  {submitting ? "Submitting…" : "Submit for review"}
                </Button>
              </div>
            </form>
            <div className="space-y-8">
              <section>
                <div className="mb-4 flex items-center justify-between">
                  <h2 className="font-display text-xl font-semibold text-foreground">Your listings</h2>
                  <span className="text-sm text-muted-foreground">{loading ? "Loading…" : `${listings.length} loaded`}</span>
                </div>
                {listings.length ? (
                  <div className="space-y-4">
                    {listings.map((item) => (
                      <article key={item.slug} className="rounded-sheet border border-border bg-surface p-5 shadow-card">
                        <div className="flex flex-wrap items-start justify-between gap-3">
                          <div>
                            <h3 className="font-display text-lg font-semibold text-foreground">{item.title}</h3>
                            <p className="mt-1 text-sm text-muted-foreground">{item.city} &mdash; {item.listing_type === "rent" ? "For rent" : "For sale"}</p>
                          </div>
                          <Badge variant={moderationStatusVariant(item.moderation_status)} className="capitalize">{item.moderation_status.replace("_", " ")}</Badge>
                        </div>
                      </article>
                    ))}
                  </div>
                ) : loading ? (
                  <Skeleton className="h-24 rounded-sheet" />
                ) : (
                  <EmptyState title="No listings yet" description="Your submitted listings will appear here." />
                )}
              </section>
              <section>
                <div className="mb-4 flex items-center justify-between">
                  <h2 className="font-display text-xl font-semibold text-foreground">Incoming inquiries</h2>
                  <span className="text-sm text-muted-foreground">{loading ? "Loading…" : `${inquiries.length} loaded`}</span>
                </div>
                {inquiries.length ? (
                  <div className="space-y-4">
                    {inquiries.map((inquiry) => (
                      <article key={inquiry.id} className="rounded-sheet border border-border bg-surface p-5 shadow-card">
                        <div className="flex flex-wrap items-start justify-between gap-3">
                          <div>
                            <h3 className="font-display text-lg font-semibold text-foreground">{inquiry.property_slug}</h3>
                            <p className="mt-1 text-sm text-muted-foreground">{inquiry.seeker_name} &mdash; {inquiry.seeker_email}</p>
                          </div>
                          <Select
                            aria-label={`Status for inquiry ${inquiry.id}`}
                            value={inquiryStatusDrafts[inquiry.id] ?? inquiry.status}
                            onChange={(event) => setInquiryStatusDrafts({ ...inquiryStatusDrafts, [inquiry.id]: event.target.value })}
                            className="w-full text-sm sm:w-56"
                          >
                            {inquiryStatuses.map((status) => <option key={status} value={status}>{status}</option>)}
                          </Select>
                        </div>
                        <p className="mt-4 whitespace-pre-wrap text-foreground">{inquiry.message}</p>
                        {(inquiry.preferred_start || inquiry.preferred_end) && <p className="mt-3 text-sm text-muted-foreground">Preferred time: {inquiry.preferred_start ?? "—"} to {inquiry.preferred_end ?? "—"}</p>}
                        <Textarea
                          aria-label={`Response for inquiry ${inquiry.id}`}
                          value={responses[inquiry.id] ?? inquiry.provider_response}
                          onChange={(event) => setResponses({ ...responses, [inquiry.id]: event.target.value })}
                          rows={3}
                          placeholder="Write a response to the seeker"
                          className="mt-4"
                        />
                        <Button type="button" onClick={() => void updateInquiry(inquiry, inquiryStatusDrafts[inquiry.id] ?? inquiry.status)} disabled={updatingInquiryId === inquiry.id} className="mt-3">
                          {updatingInquiryId === inquiry.id ? "Saving…" : "Save response"}
                        </Button>
                      </article>
                    ))}
                  </div>
                ) : loading ? (
                  <Skeleton className="h-24 rounded-sheet" />
                ) : (
                  <EmptyState title="No inquiries yet" description="New inquiries will appear here." />
                )}
              </section>
              <section>
                <div className="mb-4 flex items-center justify-between">
                  <h2 className="font-display text-xl font-semibold text-foreground">Incoming offers</h2>
                  <span className="text-sm text-muted-foreground">{loading ? "Loading…" : `${offers.length} loaded`}</span>
                </div>
                {offers.length ? (
                  <div className="space-y-4">
                    {offers.map((offer) => (
                      <article key={offer.id} className="rounded-sheet border border-border bg-surface p-5 shadow-card">
                        <div className="flex flex-wrap items-start justify-between gap-3">
                          <div>
                            <h3 className="font-display text-lg font-semibold text-foreground">{offer.property_slug}</h3>
                            <p className="mt-1 text-sm text-muted-foreground">{offer.seeker_name} &mdash; {offer.seeker_email}</p>
                            <p className="mt-2 text-lg font-semibold text-foreground">{offer.currency} {Number(offer.amount).toLocaleString()}</p>
                          </div>
                          <Badge variant={offerStatusVariant(offer.status)} className="capitalize">{offer.status}</Badge>
                        </div>
                        <p className="mt-4 whitespace-pre-wrap text-foreground">{offer.message || "No additional message."}</p>
                        {offer.status === "submitted" && (
                          <>
                            <Textarea
                              aria-label={`Response for offer ${offer.id}`}
                              value={offerResponses[offer.id] ?? offer.provider_response}
                              onChange={(event) => setOfferResponses({ ...offerResponses, [offer.id]: event.target.value })}
                              rows={3}
                              placeholder="Write a response to the seeker"
                              className="mt-4"
                            />
                            <div className="mt-3 flex flex-wrap gap-3">
                              <Button type="button" onClick={() => void updateOffer(offer, "accepted")} disabled={updatingOfferId === offer.id}>Accept offer</Button>
                              <Button type="button" variant="outline" onClick={() => void updateOffer(offer, "rejected")} disabled={updatingOfferId === offer.id}>Decline offer</Button>
                            </div>
                          </>
                        )}
                      </article>
                    ))}
                  </div>
                ) : loading ? (
                  <Skeleton className="h-24 rounded-sheet" />
                ) : (
                  <EmptyState title="No offers yet" description="New offers will appear here." />
                )}
              </section>
            </div>
          </div>
        )}
      </div>
    </main>
  );
}
