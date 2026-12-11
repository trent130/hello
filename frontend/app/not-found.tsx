import Link from "next/link";

export default function NotFound() {
  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-50 px-4">
      <div className="w-full max-w-md rounded-2xl bg-white p-8 text-center shadow-sm">
        <p className="text-sm font-semibold uppercase tracking-[0.2em] text-emerald-700">404</p>
        <h1 className="mt-2 text-2xl font-bold text-slate-950">This page does not exist</h1>
        <p className="mt-2 text-slate-600">The link may be outdated, or the page may have moved.</p>
        <Link href="/properties" className="mt-6 inline-block rounded-lg bg-emerald-700 px-5 py-2.5 font-semibold text-white">
          Browse properties
        </Link>
      </div>
    </main>
  );
}
