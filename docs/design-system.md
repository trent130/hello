# Design system

The UI is a light-only product surface built from semantic tokens and a small
set of primitives. Import primitives from `frontend/app/Components/ui`.

## Principles

- **Tokens, not raw colors.** No hex values or `slate-*`/`emerald-*` palette
  classes in pages. Use the semantic classes below so a theme change is one file.
- **One control size.** Inputs, selects and buttons are 44px tall (`h-11`) by
  default - a comfortable touch target. Dense variants only where space is tight.
- **Errors are part of the control.** Every field error is rendered by `Field`,
  which wires `aria-invalid` and `aria-describedby` for you.
- **Motion is transform/opacity only**, short (150ms), eased out, and disabled
  under `prefers-reduced-motion`. Hover styles are hover-capable devices only.
- **Light only.** daisyUI is pinned to the light theme and `color-scheme: light`
  is explicit; never reintroduce OS-driven dark mode without a designed dark
  palette.

## Tokens

Defined in `app/style/globals.css` and exposed through `tailwind.config.ts`.

| Token | Tailwind | Use |
| --- | --- | --- |
| `--background` | `bg-background` | Page background |
| `--surface` | `bg-surface` | Cards, inputs, panels |
| `--surface-muted` | `bg-surface-muted` | Subtle sections, secondary buttons |
| `--border` | `border-border` | Default border |
| `--border-strong` | `border-input` | Form control border |
| `--foreground` | `text-foreground` | Primary text |
| `--muted-foreground` | `text-muted-foreground` | Secondary text |
| `--subtle-foreground` | `text-subtle` | Placeholders, icons |
| `--brand` | `bg-brand`, `text-brand` | Primary actions, links |
| `--brand-strong` | `bg-brand-strong` | Primary hover |
| `--brand-soft` | `bg-brand-soft` | Brand-tinted badges |
| `--destructive` | `text-destructive` | Errors, destructive actions |
| `--success`, `--warning` | `text-success`, `text-warning` | Status feedback |
| `--ring` | `ring-ring` | Focus ring |

Radii: `rounded-control` (0.5rem) for controls, `rounded-card` (1rem) for cards.
Shadows: `shadow-card`, `shadow-pop`.

## Primitives

| Primitive | Notes |
| --- | --- |
| `Button` | `variant`: primary, secondary, outline, ghost, destructive, link; `size`: sm, md, lg, icon; `asChild`, `href` |
| `Input`, `Textarea`, `Select` | Same control styling; accept `aria-invalid` |
| `Label` | Form label |
| `Field` | Render-prop: label + control + hint/error with aria wiring |
| `Card`, `CardHeader`, `CardTitle`, `CardDescription`, `CardContent`, `CardFooter` | Surfaces |
| `ServiceCard` | Marketing service tile (used by `Homeservice`) |
| `Badge` | neutral, brand, success, warning, destructive |
| `Alert` | info, success, warning, destructive |
| `EmptyState` | Empty/zero-data panels |
| `Spinner`, `Skeleton` | Loading states |

## Patterns

```tsx
<Field id="email" label="Email" error={errors.email?.message}>
  {(props) => <Input type="email" autoComplete="email" {...props} {...register("email")} />}
</Field>

<Alert variant="destructive" title="Could not save">
  {message}
</Alert>

<EmptyState title="No saved homes yet" description="Tap the heart on a listing." />
```

## Rules

1. Pages compose primitives; they do not restyle form controls.
2. Loading uses `Skeleton`/`Spinner`; empty uses `EmptyState`; errors use `Alert`.
3. Never render an error and an empty state at the same time.
4. Every interactive element has a visible focus ring and an accessible name.
5. No `outline-none` without a replacement ring.
