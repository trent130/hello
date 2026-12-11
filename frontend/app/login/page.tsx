"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useRef, useState } from "react";

import { ApiError, apiClient } from "../libs/api";
import { safeRedirectPath } from "../libs/utils";
import { useAuth } from "../Pages/API/authCheck";

function LoginForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { refreshAuth } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const errorRef = useRef<HTMLParagraphElement | null>(null);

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

  const errorId = error ? "login-error" : undefined;

  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-50 px-4 py-20">
      <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
        <p className="text-sm font-semibold uppercase tracking-[0.2em] text-emerald-700">Welcome back</p>
        <h1 className="mt-2 text-3xl font-bold text-slate-950">Sign in to Nyumba</h1>
        <p className="mt-2 text-slate-600">Continue your search and manage your enquiries.</p>
        <form onSubmit={submit} className="mt-8 space-y-5">
          <label className="block">
            <span className="mb-1 block text-sm font-medium text-slate-700">Email</span>
            <input
              required
              type="email"
              autoComplete="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              aria-invalid={error ? true : undefined}
              aria-describedby={errorId}
              className="w-full rounded-lg border border-slate-300 px-3 py-2.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600 focus-visible:ring-offset-2"
            />
          </label>
          <label className="block">
            <span className="mb-1 block text-sm font-medium text-slate-700">Password</span>
            <input
              required
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              aria-invalid={error ? true : undefined}
              aria-describedby={errorId}
              className="w-full rounded-lg border border-slate-300 px-3 py-2.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600 focus-visible:ring-offset-2"
            />
          </label>
          {error && (
            <p ref={errorRef} tabIndex={-1} id="login-error" role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-800 outline-none">
              {error}
            </p>
          )}
          <button
            disabled={submitting}
            className="w-full rounded-lg bg-emerald-700 px-4 py-3 font-semibold text-white transition-transform duration-150 active:scale-[0.98] motion-reduce:active:scale-100 disabled:opacity-60"
          >
            {submitting ? "Signing in…" : "Sign in"}
          </button>
        </form>
        <p className="mt-6 text-center text-sm text-slate-600">
          New to Nyumba?{" "}
          <Link href="/register" className="font-semibold text-emerald-700">Create an account</Link>
        </p>
      </div>
    </main>
  );
}

export default function LoginPage() {
  return (
    <Suspense fallback={<main className="min-h-screen bg-slate-50" />}>
      <LoginForm />
    </Suspense>
  );
}
