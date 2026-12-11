export default function Loading() {
  return (
    <main aria-busy="true" className="flex min-h-screen items-center justify-center bg-slate-50">
      <span role="status" className="sr-only">Loading…</span>
      <div aria-hidden="true" className="h-10 w-10 animate-spin rounded-full border-4 border-slate-200 border-t-emerald-700 motion-reduce:animate-none" />
    </main>
  );
}
