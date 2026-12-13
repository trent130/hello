"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { ArrowLeft } from "lucide-react";

import PropertyDetails from "../../Components/property/PropertyDetails";
import { Alert, Button, Field, Input, Select, Skeleton, Textarea } from "../../Components/ui";
import type { FavoriteRecord, PropertyRecord } from "../../type/api";
import { ApiError, apiClient } from "../../libs/api";
import { useAuth } from "../../Pages/API/AuthProvider";

function InquiryForm({ property }: { property: PropertyRecord }) {
  const { user } = useAuth();
  const [type, setType] = useState("inquiry");
  const [message, setMessage] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [state, setState] = useState<"idle" | "sending" | "sent">("idle");
  const [error, setError] = useState<string | null>(null);

  if (!user) return <div className="rounded-sheet border border-border bg-surface p-6 shadow-card"><h2 className="font-display text-xl font-semibold text-foreground">Interested in this property?</h2><p className="mt-2 text-muted-foreground">Sign in to contact the provider or request a viewing.</p><Button href="/login" className="mt-5">Sign in to enquire</Button></div>;

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setState("sending");
    setError(null);
    try {
      await apiClient.post(`/api/v1/listings/${encodeURIComponent(property.slug)}/inquiries/`, {
        body: {
          inquiry_type: type,
          message,
          ...(type === "viewing" && start ? { preferred_start: new Date(start).toISOString() } : {}),
          ...(type === "viewing" && end ? { preferred_end: new Date(end).toISOString() } : {}),
        },
      });
      setState("sent");
      setMessage("");
    } catch (requestError) {
      setState("idle");
      setError(requestError instanceof ApiError ? requestError.message : "Your request could not be sent.");
    }
  }

  return (
    <form onSubmit={submit} className="rounded-sheet border border-border bg-surface p-6 shadow-card">
      <h2 className="font-display text-xl font-semibold text-foreground">Contact the provider</h2>
      <p className="mt-2 text-sm text-muted-foreground">Ask a question or suggest a time for a viewing.</p>
      <div className="mt-5 space-y-4">
        <Field id="inquiry-type" label="Request type">
          {(props) => (
            <Select {...props} value={type} onChange={(event) => setType(event.target.value)}>
              <option value="inquiry">Ask a question</option>
              <option value="viewing">Request a viewing</option>
            </Select>
          )}
        </Field>
        {type === "viewing" && (
          <div className="grid gap-4 sm:grid-cols-2">
            <Field id="inquiry-start" label="Preferred start">
              {(props) => <Input {...props} required type="datetime-local" value={start} onChange={(event) => setStart(event.target.value)} />}
            </Field>
            <Field id="inquiry-end" label="Preferred end">
              {(props) => <Input {...props} type="datetime-local" value={end} onChange={(event) => setEnd(event.target.value)} />}
            </Field>
          </div>
        )}
        <Field id="inquiry-message" label="Message">
          {(props) => (
            <Textarea
              {...props}
              required
              minLength={10}
              maxLength={2000}
              rows={5}
              value={message}
              onChange={(event) => setMessage(event.target.value)}
              placeholder="Tell the provider what you would like to know…"
            />
          )}
        </Field>
        {error && <Alert variant="destructive">{error}</Alert>}
        {state === "sent" && <Alert variant="success">Request sent. The provider will get back to you.</Alert>}
        <Button type="submit" size="lg" className="w-full" disabled={state === "sending"}>
          {state === "sending" ? "Sending…" : "Send request"}
        </Button>
      </div>
    </form>
  );
}

function OfferForm({ property }: { property: PropertyRecord }) {
  const { user } = useAuth();
  const [type, setType] = useState("offer");
  const [amount, setAmount] = useState("");
  const [message, setMessage] = useState("");
  const [expiresAt, setExpiresAt] = useState("");
  const [state, setState] = useState<"idle" | "sending" | "sent">("idle");
  const [error, setError] = useState<string | null>(null);

  if (!user) return <div className="rounded-sheet border border-border bg-surface p-6 shadow-card"><h2 className="font-display text-xl font-semibold text-foreground">Ready to take the next step?</h2><p className="mt-2 text-sm text-muted-foreground">Sign in to submit an offer or reservation request.</p><Button href="/login" className="mt-5">Sign in to make an offer</Button></div>;

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setState("sending");
    setError(null);
    try {
      await apiClient.post(`/api/v1/listings/${encodeURIComponent(property.slug)}/offers/`, {
        body: {
          offer_type: type,
          amount: Number(amount),
          message,
          ...(expiresAt ? { expires_at: new Date(expiresAt).toISOString() } : {}),
        },
      });
      setState("sent");
      setAmount("");
      setMessage("");
    } catch (requestError) {
      setState("idle");
      setError(requestError instanceof ApiError ? requestError.message : "Your offer could not be submitted.");
    }
  }

  return (
    <form onSubmit={submit} className="rounded-sheet border border-border bg-surface p-6 shadow-card">
      <h2 className="font-display text-xl font-semibold text-foreground">Make an offer</h2>
      <p className="mt-2 text-sm text-muted-foreground">This starts a conversation. Payment is only handled after both parties agree.</p>
      <div className="mt-5 space-y-4">
        <Field id="offer-type" label="Request type">
          {(props) => (
            <Select {...props} value={type} onChange={(event) => setType(event.target.value)}>
              <option value="offer">Make an offer</option>
              <option value="reservation">Request a reservation</option>
            </Select>
          )}
        </Field>
        <Field id="offer-amount" label={`Amount (${property.currency})`}>
          {(props) => (
            <Input
              {...props}
              required
              min="0.01"
              step="0.01"
              type="number"
              value={amount}
              onChange={(event) => setAmount(event.target.value)}
            />
          )}
        </Field>
        <Field id="offer-expiry" label="Offer expiry (optional)">
          {(props) => <Input {...props} type="datetime-local" value={expiresAt} onChange={(event) => setExpiresAt(event.target.value)} />}
        </Field>
        <Field id="offer-message" label="Message">
          {(props) => (
            <Textarea
              {...props}
              maxLength={2000}
              rows={4}
              value={message}
              onChange={(event) => setMessage(event.target.value)}
              placeholder="Add terms or context for the provider"
            />
          )}
        </Field>
        {error && <Alert variant="destructive">{error}</Alert>}
        {state === "sent" && <Alert variant="success">Submitted. You can track the provider&apos;s response from your account.</Alert>}
        <Button type="submit" size="lg" className="w-full" disabled={state === "sending"}>
          {state === "sending" ? "Submitting…" : "Submit request"}
        </Button>
      </div>
    </form>
  );
}

export default function PropertyPage() {
  const params = useParams<{ slug: string }>();
  const router = useRouter();
  const { user } = useAuth();
  const [property, setProperty] = useState<PropertyRecord | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [saved, setSaved] = useState(false);
  const [savingFavorite, setSavingFavorite] = useState(false);

  useEffect(() => {
    setLoading(true);
    setError(null);
    apiClient.get<PropertyRecord>(`/api/v1/listings/${encodeURIComponent(params.slug)}/`, { authenticated: false })
      .then(setProperty)
      .catch((requestError) => setError(requestError instanceof ApiError ? requestError.message : "Property could not be loaded."))
      .finally(() => setLoading(false));
  }, [params.slug, reloadKey]);

  useEffect(() => {
    if (!user || !property) return;
    apiClient.get<{ results: FavoriteRecord[] }>("/api/v1/favorites/")
      .then((response) => setSaved(response.results.some((favorite) => favorite.property_slug === property.slug)))
      .catch(() => setSaved(false));
  }, [property, user]);

  async function toggleSaved() {
    if (!property || !user || savingFavorite) return;
    setSavingFavorite(true);
    try {
      if (saved) {
        await apiClient.delete(`/api/v1/listings/${encodeURIComponent(property.slug)}/favorite/`);
        setSaved(false);
      } else {
        await apiClient.post(`/api/v1/listings/${encodeURIComponent(property.slug)}/favorite/`);
        setSaved(true);
      }
    } catch (requestError) {
      setError(requestError instanceof ApiError ? requestError.message : "The saved property could not be updated.");
    } finally {
      setSavingFavorite(false);
    }
  }

  if (loading) return <main className="min-h-screen bg-background px-6 pb-16 pt-10"><div className="mx-auto max-w-content"><Skeleton className="h-[30rem] rounded-sheet" /></div></main>;
  if (error || !property) {
    const notFound = /not found/i.test(error ?? "");
    return (
      <main className="min-h-screen bg-background px-4 pb-16 pt-10 sm:px-6">
        <div className="mx-auto max-w-2xl">
          <div className="mb-6 border-b border-border pb-4">
            <Button variant="ghost" asChild className="-ml-3">
              <Link href="/properties">
                <ArrowLeft aria-hidden="true" className="h-4 w-4" />
                Back to properties
              </Link>
            </Button>
          </div>
          <h1 className="font-display text-2xl font-bold text-foreground sm:text-3xl">
            {notFound ? "Property not found" : "Property could not be loaded"}
          </h1>
          <Alert variant="destructive" className="mt-4">
            {notFound
              ? "This property does not exist or is no longer listed."
              : error ?? "Property could not be loaded."}
          </Alert>
          <Button variant="outline" className="mt-5" onClick={() => setReloadKey((key) => key + 1)}>
            Try again
          </Button>
        </div>
      </main>
    );
  }

  return (
    <main className="min-h-screen bg-background px-4 pb-16 pt-8 sm:px-6">
      <div className="mx-auto max-w-content">
        <div className="mb-6 flex items-center justify-between gap-4 border-b border-border pb-4">
          <Button variant="ghost" onClick={() => router.back()} className="-ml-3">
            <ArrowLeft aria-hidden="true" className="h-4 w-4" />
            Back to properties
          </Button>
          {user && (
            <Button variant="outline" onClick={toggleSaved} disabled={savingFavorite}>
              {savingFavorite ? "Saving…" : saved ? "Saved" : "Save property"}
            </Button>
          )}
        </div>
        <PropertyDetails property={property} />
        <div className="mt-8 grid gap-8 lg:grid-cols-2">
          <OfferForm property={property} />
          <InquiryForm property={property} />
        </div>
      </div>
    </main>
  );
}
