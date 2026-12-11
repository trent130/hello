"use client";

export default function ErrorPage({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-50 px-4">
      <div className="w-full max-w-md rounded-2xl bg-white p-8 text-center shadow-sm">
        <h1 className="text-2xl font-bold text-slate-950">Something went wrong</h1>
        <p className="mt-2 text-slate-600">
          The page could not be rendered. Try again, or head back home.
        </p>
        <div className="mt-6 flex justify-center gap-3">
          <button
            type="button"
            onClick={reset}
            className="rounded-lg bg-emerald-700 px-5 py-2.5 font-semibold text-white active:scale-[0.98] motion-reduce:active:scale-100"
          >
            Try again
          </button>
          <a
            href="/"
            className="rounded-lg border border-slate-300 px-5 py-2.5 font-semibold text-slate-700"
          >
            Go home
          </a>
        </div>
      </div>
    </main>
  );
}
