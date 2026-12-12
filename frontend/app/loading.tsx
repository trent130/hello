import { Spinner } from "./Components/ui";

export default function Loading() {
  return (
    <main aria-busy="true" className="flex min-h-screen items-center justify-center bg-surface-muted">
      <Spinner
        label="Loading…"
        className="h-10 w-10 border-4 border-border border-t-brand"
      />
    </main>
  );
}
