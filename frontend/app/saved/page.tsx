"use client";

import { useEffect, useState } from "react";

import PropertyCard from "../Components/property/PropertyCard";
import type { FavoriteRecord } from "../type/api";
import { ApiError, fetchAllPages } from "../libs/api";
import { useAuth } from "../Pages/API/AuthProvider";
import { Alert, Button, EmptyState, SectionHeading, Skeleton } from "../Components/ui";

export default function SavedPropertiesPage() {
  const { user, loading: authLoading } = useAuth();
  const [favorites, setFavorites] = useState<FavoriteRecord[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!user) return;

    const controller = new AbortController();
    setLoading(true);
    setError(null);
    fetchAllPages<FavoriteRecord>("/api/v1/favorites/", { signal: controller.signal })
      .then((records) => {
        if (!controller.signal.aborted) setFavorites(records);
      })
      .catch((requestError: unknown) => {
        if (requestError instanceof DOMException && requestError.name === "AbortError") return;
        if (!controller.signal.aborted) {
          setError(requestError instanceof ApiError ? requestError.message : "Saved properties could not be loaded.");
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => controller.abort();
  }, [user]);

  if (authLoading) {
    return (
      <main className="min-h-screen bg-background px-6 pb-16 pt-12">
        <div className="mx-auto max-w-content">
          <Skeleton className="h-10 w-64" />
        </div>
      </main>
    );
  }

  if (!user) {
    return (
      <main className="min-h-screen bg-background px-6 pb-16 pt-12">
        <div className="mx-auto max-w-xl rounded-sheet border border-border bg-surface p-8 text-center shadow-card">
          <h1 className="font-display text-2xl font-bold text-foreground">
            Your saved properties
          </h1>
          <p className="mt-2 text-muted-foreground">
            Sign in to keep a shortlist while you search.
          </p>
          <Button href="/login" className="mt-5">
            Sign in
          </Button>
        </div>
      </main>
    );
  }

  return (
    <main className="min-h-screen bg-background px-4 pb-16 pt-10 sm:px-6">
      <div className="mx-auto max-w-content">
        <SectionHeading
          as="h1"
          reference={`Sheet ${favorites.length}`}
          description="Keep the places you want to revisit close."
          className="mb-8"
        >
          Saved properties
        </SectionHeading>

        {error ? (
          <Alert variant="destructive">{error}</Alert>
        ) : loading ? (
          <div aria-busy="true" className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            <span className="sr-only" role="status">Loading saved properties…</span>
            <Skeleton className="h-80 rounded-sheet" />
            <Skeleton className="h-80 rounded-sheet" />
          </div>
        ) : favorites.length ? (
          <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {favorites.map((favorite) => (
              <PropertyCard key={favorite.id} property={favorite.property_details} />
            ))}
          </div>
        ) : (
          <EmptyState
            title="Nothing saved yet"
            description="Explore the market and save the properties that feel right."
            action={<Button href="/properties">Explore properties</Button>}
          />
        )}
      </div>
    </main>
  );
}
