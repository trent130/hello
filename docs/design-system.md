# Design system

The UI is built from semantic tokens and a small set of primitives. Import
primitives from `frontend/app/Components/ui`. Light is the default palette; a
deliberate dark palette follows the OS preference.

## Principles

- **Tokens, not raw colors.** No hex values or `slate-*`/`emerald-*` palette
  classes in pages. Use the semantic classes below so a theme change is one file.
- **One control size.** Inputs, selects and buttons are 44px tall (`h-11`) by
  default - a comfortable touch target. Dense variants only where space is tight.
- **Errors are part of the control.** Every field error is rendered by `Field`,
  which wires `aria-invalid` and `aria-describedby` for you.
- **Motion is transform/opacity only**, short (150ms), eased out, and disabled
  under `prefers-reduced-motion`. Hover styles are hover-capable devices only.
- **Both schemes are designed.** `:root` holds the light palette and
  `@media (prefers-color-scheme: dark)` overrides the same tokens (plus
  `color-scheme`). Never hardcode `white`/`black` or a raw palette color in a
  component - it will break one of the two schemes.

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

## File naming

Enforced by `npm run check:filenames` (`make frontend-names`, part of
`frontend-check`):

- **Component modules** (`*.tsx`): PascalCase matching the component, e.g.
  `Button.tsx`, `PropertyCard.tsx`. Next's reserved route files (`page.tsx`,
  `layout.tsx`, `error.tsx`, `loading.tsx`, `not-found.tsx`, `global-error.tsx`,
  `template.tsx`, `route.tsx`, `default.tsx`) are exempt.
- **Non-component modules** under `app/libs/` and `app/type/`: camelCase, e.g.
  `api.ts`, `utils.ts` (`*.test.ts` allowed).
- **Route folders**: lowercase (Next maps them to URL segments). The legacy
  `app/Pages/` tree is exempt and slated for retirement.
- **Exports**: named exports for primitives, default exports only for Next
  route files and legacy pages.

## Rules

1. Pages compose primitives; they do not restyle form controls.
2. Loading uses `Skeleton`/`Spinner`; empty uses `EmptyState`; errors use `Alert`.
3. Never render an error and an empty state at the same time.
4. Every interactive element has a visible focus ring and an accessible name.
5. No `outline-none` without a replacement ring.
