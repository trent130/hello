"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useRef, useState } from "react";

import { ApiError, apiClient } from "../libs/api";
import { safeRedirectPath } from "../libs/utils";
import { useAuth } from "../Pages/API/AuthProvider";
import { Alert, Button, Field, Input } from "../Components/ui";

function LoginForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { refreshAuth } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const errorRef = useRef<HTMLDivElement | null>(null);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      await apiClient.post("/user/api/v1/auth/login/", { body: { email, password } });
      const signedIn = await refreshAuth();
      if (!signedIn) {
        setError("You are signed in, but your account could not be loaded. Please reload the page.");
        return;
      }
      router.push(safeRedirectPath(searchParams.get("next")));
    } catch (requestError) {
      setError(requestError instanceof ApiError ? requestError.message : "We could not sign you in.");
      requestAnimationFrame(() => errorRef.current?.focus());
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-background px-4 py-16">
      <div className="w-full max-w-md rounded-sheet border border-border bg-surface p-8 shadow-card">
        <p className="font-mono text-2xs uppercase tracking-stamp text-brand">
          Welcome back
        </p>
        <h1 className="mt-2 font-display text-3xl font-bold text-foreground">
          Sign in to Nyumba
        </h1>
        <p className="mt-2 text-muted-foreground">
          Continue your search and manage your enquiries.
        </p>
        <form onSubmit={submit} className="mt-8 space-y-5">
          <Field id="email" label="Email">
            {(props) => (
              <Input
                {...props}
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(event) => setEmail(event.target.value)}
              />
            )}
          </Field>
          <Field id="password" label="Password">
            {(props) => (
              <Input
                {...props}
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(event) => setPassword(event.target.value)}
              />
            )}
          </Field>
          {error && (
            <div ref={errorRef} tabIndex={-1} className="outline-none">
              <Alert variant="destructive">{error}</Alert>
            </div>
          )}
          <Button type="submit" size="lg" className="w-full" disabled={submitting}>
            {submitting ? "Signing in…" : "Sign in"}
          </Button>
        </form>
        <p className="mt-6 text-center text-sm text-muted-foreground">
          New to Nyumba?{" "}
          <Link href="/register" className="font-semibold text-brand underline underline-offset-4 hover:text-brand-strong">
            Create an account
          </Link>
        </p>
      </div>
    </main>
  );
}

export default function LoginPage() {
  return (
    <Suspense fallback={<main className="min-h-screen bg-background" />}>
      <LoginForm />
    </Suspense>
  );
}
