"use client";

import Link from "next/link";
import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";

import PropertyCard from "../Components/property/PropertyCard";
import { Alert, Button, EmptyState, Field, Input, Select, Skeleton } from "../Components/ui";
import type { PaginatedResponse, PropertyRecord } from "../type/api";
import { ApiError, apiClient } from "../libs/api";

type SearchState = {
  search: string;
  listing_type: string;
  property_type: string;
  city: string;
  min_price: string;
  max_price: string;
  min_bedrooms: string;
  ordering: string;
};

const emptySearch: SearchState = {
  search: "",
  listing_type: "",
  property_type: "",
  city: "",
  min_price: "",
  max_price: "",
  min_bedrooms: "",
  ordering: "-listed_at",
};

function PropertiesContent() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const queryString = searchParams.toString();
  const [filters, setFilters] = useState<SearchState>(emptySearch);
  const [data, setData] = useState<PaginatedResponse<PropertyRecord> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const resultsRef = useRef<HTMLDivElement | null>(null);

  const currentPage = useMemo(() => searchParams.get("page") ?? "1", [searchParams]);

  useEffect(() => {
    setFilters({
      search: searchParams.get("search") ?? "",
      listing_type: searchParams.get("listing_type") ?? "",
      property_type: searchParams.get("property_type") ?? "",
      city: searchParams.get("city") ?? "",
      min_price: searchParams.get("min_price") ?? "",
      max_price: searchParams.get("max_price") ?? "",
      min_bedrooms: searchParams.get("min_bedrooms") ?? "",
      ordering: searchParams.get("ordering") ?? "-listed_at",
    });

    const controller = new AbortController();
    setLoading(true);
    setError(null);
    apiClient
      .get<PaginatedResponse<PropertyRecord>>("/api/v1/listings/", {
        authenticated: false,
        query: {
          search: searchParams.get("search"),
          listing_type: searchParams.get("listing_type"),
          property_type: searchParams.get("property_type"),
          city: searchParams.get("city"),
          min_price: searchParams.get("min_price"),
          max_price: searchParams.get("max_price"),
          min_bedrooms: searchParams.get("min_bedrooms"),
          ordering: searchParams.get("ordering") ?? "-listed_at",
          page: searchParams.get("page") ?? "1",
        },
        signal: controller.signal,
      })
      .then((result) => {
        if (!controller.signal.aborted) setData(result);
      })
      .catch((requestError: unknown) => {
        if (requestError instanceof DOMException && requestError.name === "AbortError") return;
        if (!controller.signal.aborted) {
          setError(requestError instanceof ApiError ? requestError.message : "Properties could not be loaded.");
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => controller.abort();
  }, [queryString, searchParams]);

  function applyFilters(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const next = new URLSearchParams();
    Object.entries(filters).forEach(([key, value]) => {
      if (value && !(key === "ordering" && value === "-listed_at")) next.set(key, value);
    });
    router.push(`${pathname}${next.toString() ? `?${next.toString()}` : ""}`);
  }

  function resetFilters() {
    setFilters(emptySearch);
    router.push(pathname);
  }

  function movePage(url: string | null) {
    if (!url) return;
    const nextUrl = new URL(url);
    router.push(`${pathname}${nextUrl.search}`);
    resultsRef.current?.scrollIntoView({ block: "start" });
  }

  return (
    <main className="min-h-screen bg-surface-muted px-4 pb-16 pt-28 sm:px-6 lg:px-8">
      <div className="mx-auto max-w-7xl">
        <div className="mb-8 flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
          <div>
            <p className="mb-2 text-sm font-semibold uppercase tracking-[0.2em] text-brand">Kenya property market</p>
            <h1 className="text-4xl font-bold tracking-tight text-foreground">Find a place that fits your life.</h1>
            <p className="mt-3 max-w-2xl text-muted-foreground">Explore trusted homes, land, and commercial spaces for sale or long-term rent.</p>
          </div>
          <Link href="/saved" className="rounded text-sm font-semibold text-brand hover:text-brand-strong focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2">View saved properties →</Link>
        </div>

        <form onSubmit={applyFilters} className="mb-8 rounded-card border border-border bg-surface p-4 shadow-card sm:p-6">
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
            <Field id="property-search" label="Search" className="lg:col-span-2">
              {(props) => (
                <Input
                  {...props}
                  value={filters.search}
                  onChange={(event) => setFilters({ ...filters, search: event.target.value })}
                  placeholder="Kilimani, apartment, garden…"
                />
              )}
            </Field>
            <Field id="property-listing-type" label="Purpose">
              {(props) => (
                <Select {...props} value={filters.listing_type} onChange={(event) => setFilters({ ...filters, listing_type: event.target.value })}>
                  <option value="">Sale or rent</option>
                  <option value="sale">For sale</option>
                  <option value="rent">For rent</option>
                </Select>
              )}
            </Field>
            <Field id="property-type" label="Property type">
              {(props) => (
                <Select {...props} value={filters.property_type} onChange={(event) => setFilters({ ...filters, property_type: event.target.value })}>
                  <option value="">Any type</option>
                  <option value="house">House</option>
                  <option value="apartment">Apartment</option>
                  <option value="townhouse">Townhouse</option>
                  <option value="land">Land</option>
                  <option value="commercial">Commercial</option>
                </Select>
              )}
            </Field>
            <Field id="property-city" label="City or town">
              {(props) => (
                <Input
                  {...props}
                  value={filters.city}
                  onChange={(event) => setFilters({ ...filters, city: event.target.value })}
                  placeholder="Nairobi"
                />
              )}
            </Field>
            <Field id="property-min-price" label="Minimum price">
              {(props) => (
                <Input
                  {...props}
                  type="number"
                  min="0"
                  value={filters.min_price}
                  onChange={(event) => setFilters({ ...filters, min_price: event.target.value })}
                  placeholder="0"
                />
              )}
            </Field>
            <Field id="property-max-price" label="Maximum price">
              {(props) => (
                <Input
                  {...props}
                  type="number"
                  min="0"
                  value={filters.max_price}
                  onChange={(event) => setFilters({ ...filters, max_price: event.target.value })}
                  placeholder="Any"
                />
              )}
            </Field>
            <Field id="property-bedrooms" label="Bedrooms">
              {(props) => (
                <Select {...props} value={filters.min_bedrooms} onChange={(event) => setFilters({ ...filters, min_bedrooms: event.target.value })}>
                  <option value="">Any</option>
                  <option value="1">1+</option>
                  <option value="2">2+</option>
                  <option value="3">3+</option>
                  <option value="4">4+</option>
                </Select>
              )}
            </Field>
            <Field id="property-ordering" label="Sort">
              {(props) => (
                <Select {...props} value={filters.ordering} onChange={(event) => setFilters({ ...filters, ordering: event.target.value })}>
                  <option value="-listed_at">Newest</option>
                  <option value="listed_at">Oldest</option>
                  <option value="price">Price: low to high</option>
                  <option value="-price">Price: high to low</option>
                </Select>
              )}
            </Field>
          </div>
          <div className="mt-5 flex flex-wrap gap-3">
            <Button type="submit" disabled={loading}>Search properties</Button>
            <Button type="button" variant="outline" onClick={resetFilters}>Reset</Button>
          </div>
        </form>

        {loading ? (
          <div aria-busy="true" className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            <span className="sr-only" role="status">Loading properties…</span>
            <Skeleton className="h-80 rounded-card" />
            <Skeleton className="h-80 rounded-card" />
            <Skeleton className="h-80 rounded-card" />
          </div>
        ) : error ? (
          <Alert variant="destructive">{error}. Try adjusting your search.</Alert>
        ) : data?.results.length ? (
          <>
            <div ref={resultsRef} className="mb-4 flex items-center justify-between text-sm text-muted-foreground"><span aria-live="polite">{data.count} properties found</span><span>Page {currentPage}</span></div>
            <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
              {data.results.map((property) => <PropertyCard key={property.slug} property={property} />)}
            </div>
            <div className="mt-8 flex justify-center gap-3">
              <Button variant="outline" disabled={!data.previous} onClick={() => movePage(data.previous)}>Previous</Button>
              <Button variant="outline" disabled={!data.next} onClick={() => movePage(data.next)}>Next</Button>
            </div>
          </>
        ) : (
          <EmptyState
            title="No matching properties"
            description="Try a wider location or price range."
            action={<Button onClick={resetFilters}>Clear filters</Button>}
          />
        )}
      </div>
    </main>
  );
}

export default function PropertiesPage() {
  return <Suspense fallback={<main className="min-h-screen bg-surface-muted px-6 pb-16 pt-32"><div className="mx-auto max-w-7xl"><Skeleton className="h-12 w-1/2" /></div></main>}><PropertiesContent /></Suspense>;
}
