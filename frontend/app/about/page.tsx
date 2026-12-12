import { Button } from "../Components/ui";

export default function AboutPage() {
  return (
    <main className="min-h-screen bg-surface-muted px-6 pb-16 pt-32">
      <div className="mx-auto max-w-3xl">
        <p className="text-sm font-semibold uppercase tracking-[0.2em] text-brand">About Nyumba</p>
        <h1 className="mt-3 text-4xl font-bold tracking-tight text-foreground">
          Property decisions deserve more clarity.
        </h1>
        <p className="mt-5 text-lg leading-8 text-muted-foreground">
          Nyumba helps people across Kenya discover trusted homes and spaces, connect with
          providers, and move forward with confidence.
        </p>
        <div className="mt-8 flex flex-wrap gap-3">
          <Button href="/properties">Explore properties</Button>
          <Button href="/provider/listings" variant="outline">
            List a property
          </Button>
        </div>
      </div>
    </main>
  );
}
