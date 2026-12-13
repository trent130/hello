"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { ApiError, apiClient, fetchAllPages } from "../libs/api";
import { useAuth } from "../Pages/API/AuthProvider";
import type { PaginatedResponse, PaymentIntentRecord, PropertyOfferRecord } from "../type/api";
import { Alert, Badge, Button, EmptyState, Field, Input, SectionHeading, Skeleton } from "../Components/ui";

function newIdempotencyKey(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return crypto.randomUUID();
  }
  return `payment-${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

const offerStatusVariants: Record<PropertyOfferRecord["status"], "neutral" | "success" | "warning" | "destructive"> = {
  submitted: "warning",
  accepted: "success",
  rejected: "destructive",
  withdrawn: "neutral",
  expired: "neutral",
};

const paymentStatusVariants: Record<PaymentIntentRecord["status"], "neutral" | "success" | "warning" | "destructive"> = {
  pending: "warning",
  processing: "warning",
  succeeded: "success",
  failed: "destructive",
  cancelled: "neutral",
};

export default function OffersPage() {
  const { user, loading: authLoading } = useAuth();
  const [offers, setOffers] = useState<PropertyOfferRecord[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [paymentPhones, setPaymentPhones] = useState<Record<number, string>>({});
  const [paymentIntents, setPaymentIntents] = useState<Record<number, PaymentIntentRecord>>({});
  const [payingOfferId, setPayingOfferId] = useState<number | null>(null);
  const [withdrawingOfferId, setWithdrawingOfferId] = useState<number | null>(null);
  const idempotencyKeys = useRef(new Map<number, string>());

  function idempotencyKeyFor(offerId: number): string {
    const existing = idempotencyKeys.current.get(offerId);
    if (existing) return existing;
    const key = newIdempotencyKey();
    idempotencyKeys.current.set(offerId, key);
    return key;
  }

  async function withdrawOffer(offer: PropertyOfferRecord) {
    setWithdrawingOfferId(offer.id);
    setError(null);
    try {
      const updated = await apiClient.patch<PropertyOfferRecord>(`/api/v1/account/offers/${offer.id}/withdraw/`, { body: {} });
      setOffers((current) => current.map((item) => (item.id === updated.id ? updated : item)));
    } catch (requestError) {
      setError(requestError instanceof ApiError ? requestError.message : "The offer could not be withdrawn.");
    } finally {
      setWithdrawingOfferId(null);
    }
  }

  async function startPayment(offer: PropertyOfferRecord) {
    const phoneNumber = paymentPhones[offer.id]?.trim();
    if (!phoneNumber) {
      setError("Enter the M-Pesa phone number to continue.");
      return;
    }

    try {
      setPayingOfferId(offer.id);
      setError(null);
      const intent = await apiClient.post<PaymentIntentRecord>("/payment/intents/", {
        body: { offer: offer.id, phone_number: phoneNumber },
        headers: { "Idempotency-Key": idempotencyKeyFor(offer.id) },
      });
      setPaymentIntents((current) => ({ ...current, [offer.id]: intent }));
    } catch (requestError) {
      setError(requestError instanceof ApiError ? requestError.message : "The payment could not be started.");
    } finally {
      setPayingOfferId(null);
    }
  }

  useEffect(() => {
    if (!user) return;

    const controller = new AbortController();
    setLoading(true);
    setError(null);
    fetchAllPages<PropertyOfferRecord>("/api/v1/account/offers/", { signal: controller.signal })
      .then((records) => {
        if (!controller.signal.aborted) setOffers(records);
      })
      .catch((requestError: unknown) => {
        if (requestError instanceof DOMException && requestError.name === "AbortError") return;
        if (!controller.signal.aborted) {
          setError(requestError instanceof ApiError ? requestError.message : "Offers could not be loaded.");
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => controller.abort();
  }, [user]);

  // There is no payment-intent detail route, so poll the list and match by id
  // while an intent is still open.
  useEffect(() => {
    const openIntents = Object.entries(paymentIntents).filter(([, intent]) => ["pending", "processing"].includes(intent.status));
    if (!openIntents.length) return;

    const timer = window.setInterval(() => {
      apiClient
        .get<PaginatedResponse<PaymentIntentRecord>>("/payment/intents/")
        .then((response) => {
          setPaymentIntents((current) => {
            const next = { ...current };
            Object.entries(next).forEach(([offerId, intent]) => {
              const updated = response.results.find((item) => item.id === intent.id);
              if (updated) next[Number(offerId)] = updated;
            });
            return next;
          });
        })
        .catch(() => {
          // Keep the last known status; the next tick retries.
        });
    }, 5000);

    return () => window.clearInterval(timer);
  }, [paymentIntents]);

  if (authLoading) return <main className="min-h-screen bg-background px-6 pb-16 pt-12" />;
  if (!user) {
    return (
      <main className="min-h-screen bg-background px-6 pb-16 pt-12">
        <div className="mx-auto max-w-xl rounded-sheet border border-border bg-surface p-8 text-center shadow-card">
          <h1 className="font-display text-2xl font-bold text-foreground">Your offers</h1>
          <p className="mt-2 text-muted-foreground">Sign in to track offers and reservation requests.</p>
          <Button href="/login" className="mt-5">Sign in</Button>
        </div>
      </main>
    );
  }

  return (
    <main className="min-h-screen bg-background px-4 pb-16 pt-10 sm:px-6">
      <div className="mx-auto max-w-4xl">
        <SectionHeading
          as="h1"
          reference={`Sheet ${offers.length}`}
          description="Keep track of the conversations that could become your next move."
          className="mb-8"
        >
          Offers and reservation requests
        </SectionHeading>

        {error && <Alert variant="destructive" className="mb-6">{error}</Alert>}

        {loading ? (
          <div aria-busy="true" className="space-y-4">
            <span className="sr-only" role="status">Loading offers…</span>
            <Skeleton className="h-40 rounded-sheet" />
            <Skeleton className="h-40 rounded-sheet" />
          </div>
        ) : offers.length ? (
          <div className="space-y-4">
            {offers.map((offer) => {
              const intent = paymentIntents[offer.id];
              return (
                <article key={offer.id} className="min-w-0 rounded-sheet border border-border bg-surface p-6 shadow-card">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0">
                      <Link href={`/properties/${encodeURIComponent(offer.property_slug)}`} className="break-words rounded-control font-display text-lg font-semibold text-foreground hover:text-brand">{offer.property_slug}</Link>
                      <p className="mt-1 text-sm capitalize text-muted-foreground">{offer.offer_type} &mdash; {offer.currency} {Number(offer.amount).toLocaleString()}</p>
                    </div>
                    <Badge variant={offerStatusVariants[offer.status]} className="shrink-0 capitalize">{offer.status}</Badge>
                  </div>
                  {offer.message && <p className="mt-4 whitespace-pre-wrap break-words text-foreground">{offer.message}</p>}
                  {offer.provider_response && (
                    <div className="mt-4 min-w-0 rounded-control border-l-2 border-brand bg-brand-soft p-4 text-sm text-foreground">
                      <p className="font-semibold">Provider response</p>
                      <p className="mt-1 whitespace-pre-wrap break-words">{offer.provider_response}</p>
                    </div>
                  )}
                  {offer.expires_at && <p className="mt-4 font-mono text-2xs uppercase tracking-stamp text-subtle">Expires {new Date(offer.expires_at).toLocaleString()}</p>}

                  {offer.status === "submitted" && (
                    <Button
                      type="button"
                      variant="outline"
                      onClick={() => void withdrawOffer(offer)}
                      disabled={withdrawingOfferId === offer.id}
                      className="mt-4"
                    >
                      {withdrawingOfferId === offer.id ? "Withdrawing…" : "Withdraw request"}
                    </Button>
                  )}

                  {offer.status === "accepted" && (
                    <form
                      onSubmit={(event) => {
                        event.preventDefault();
                        void startPayment(offer);
                      }}
                      className="mt-5 rounded-sheet border border-border bg-brand-soft p-4"
                    >
                      <p className="font-semibold text-foreground">Secure the agreement</p>
                      <p className="mt-1 text-sm text-muted-foreground">Start an M-Pesa payment for the accepted offer. The payment is only marked successful after the provider callback.</p>
                      <Field id={`payment-phone-${offer.id}`} label="M-Pesa phone number" className="mt-4">
                        {(props) => (
                          <Input
                            {...props}
                            required
                            inputMode="tel"
                            autoComplete="tel"
                            value={paymentPhones[offer.id] ?? ""}
                            onChange={(event) => setPaymentPhones((current) => ({ ...current, [offer.id]: event.target.value }))}
                            placeholder="0712 345 678"
                          />
                        )}
                      </Field>
                      <Button type="submit" disabled={payingOfferId === offer.id} className="mt-3">
                        {payingOfferId === offer.id ? "Starting payment…" : `Pay ${offer.currency} ${Number(offer.amount).toLocaleString()} via M-Pesa`}
                      </Button>
                      {intent && (
                        <p role="status" aria-live="polite" className="mt-3 flex flex-wrap items-center gap-2 text-sm font-medium text-foreground">
                          <span>Payment status:</span>
                          <Badge variant={paymentStatusVariants[intent.status]} className="capitalize">{intent.status}</Badge>
                          {["pending", "processing"].includes(intent.status) ? <span className="text-muted-foreground">(refreshing automatically…)</span> : null}
                        </p>
                      )}
                    </form>
                  )}
                </article>
              );
            })}
          </div>
        ) : (
          <EmptyState
            className="mt-8"
            title="No offers yet"
            description="When you are ready, open a property and submit an offer or reservation request."
            action={<Button href="/properties">Explore properties</Button>}
          />
        )}
      </div>
    </main>
  );
}
