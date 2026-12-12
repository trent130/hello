import { Button, Card } from "./Components/ui";

export default function NotFound() {
  return (
    <main className="flex min-h-screen items-center justify-center bg-surface-muted px-4">
      <Card className="w-full max-w-md p-8 text-center">
        <p className="text-sm font-semibold uppercase tracking-[0.2em] text-brand">404</p>
        <h1 className="mt-2 text-2xl font-bold text-foreground">This page does not exist</h1>
        <p className="mt-2 text-muted-foreground">The link may be outdated, or the page may have moved.</p>
        <Button href="/properties" className="mt-6">
          Browse properties
        </Button>
      </Card>
    </main>
  );
}
