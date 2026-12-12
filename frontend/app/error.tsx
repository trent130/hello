"use client";

import { Button, Card } from "./Components/ui";

export default function ErrorPage({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <main className="flex min-h-screen items-center justify-center bg-background px-4">
      <Card className="w-full max-w-md p-8 text-center">
        <p className="font-mono text-2xs uppercase tracking-stamp text-brand">
          Drawing error
        </p>
        <h1 className="mt-2 font-display text-2xl font-bold text-foreground">
          Something went wrong
        </h1>
        <p className="mt-2 text-muted-foreground">
          The page could not be rendered. Try again, or head back home.
        </p>
        <div className="mt-6 flex justify-center gap-3">
          <Button type="button" onClick={reset}>
            Try again
          </Button>
          <Button asChild variant="outline">
            {/* An error boundary should reload the document: the router state
                that threw may be broken, so this stays a plain anchor. */}
            {/* eslint-disable-next-line @next/next/no-html-link-for-pages */}
            <a href="/">Go home</a>
          </Button>
        </div>
      </Card>
    </main>
  );
}
