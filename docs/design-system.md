# Design system

The UI is built from semantic tokens and a small set of primitives. Import
primitives from `frontend/app/Components/ui`. Light is the default palette; a
deliberate dark palette follows the OS preference.

## The idea: the survey sheet

Nyumba's subject is land. A listing is a parcel of ground with a boundary, a
locality, an area, and a price. So the interface is drawn like the artefact a
Kenyan buyer already knows: a **cadastral survey sheet** - paper, hairline
rules, ink, and one registry-red stamp.

That is a specific choice, not a mood. Three consequences follow from it:

- **Structure is a ruled field grid.** Section headings carry a sheet
  reference, not a decorative label. The `TitleBlock` states facts; it never
  decorates.
- **Surfaces are trimmed, not pill-shaped.** Radii stay between 0.25rem and
  0.5rem so the rules read as drafting, not as cards.
- **The one drawn element is the site plan.** `SitePlan` renders the plot
  boundary, building footprint, setback, north arrow and dimensions as SVG.
  It is the only place the interface spends its boldness; everything around it
  stays paper, ink and rules.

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
- **A reference is always real.** `SectionHeading` takes a `reference`
  (a sheet number, a count, a status). If a page has no true reference, it
  should not use one.
- **Copy is plain.** Say what happened and what to do next. No exclamation
  marks, no "we're excited to".

## Tokens

Defined in `app/style/globals.css` and exposed through `tailwind.config.ts`.

| Token | Tailwind | Use |
| --- | --- | --- |
| `--background` | `bg-background` | Page background (the desk) |
| `--surface` | `bg-surface` | Sheets, cards, inputs, panels |
| `--surface-muted` | `bg-surface-muted` | Subtle sections, secondary buttons |
| `--border` | `border-border` | Default hairline rule |
| `--border-strong` | `border-input` | Form control border |
| `--foreground` | `text-foreground` | Primary text (ink) |
| `--muted-foreground` | `text-muted-foreground` | Secondary text |
| `--subtle-foreground` | `text-subtle` | Placeholders, icons, annotations |
| `--brand` | `bg-brand`, `text-brand` | The registry stamp: primary actions, links |
| `--brand-strong` | `bg-brand-strong` | Primary hover |
| `--brand-soft` | `bg-brand-soft` | Brand-tinted panels |
| `--brand-foreground` | `text-brand-foreground` | Text on brand |
| `--destructive` | `text-destructive` | Errors, destructive actions |
| `--success`, `--warning` | `text-success`, `text-warning` | Status feedback |
| `--ring` | `ring-ring` | Focus ring |

Radii: `rounded-control` (0.25rem) for controls, `rounded-card` (0.375rem) for
cards, `rounded-sheet` (0.5rem) for panels.
Shadows: `shadow-card` (a hairline lift), `shadow-pop` (menus, overlays).

## Type

Three families, all self-hosted as woff2 in `app/fonts/` (the CSP is
`font-src 'self'`, so external font loading is blocked).

| Family | Token | Use |
| --- | --- | --- |
| Zilla Slab | `font-display` | Headlines, prices, sheet references |
| IBM Plex Sans | `font-sans` | Body copy, labels, buttons |
| IBM Plex Mono | `font-mono` | Annotations, dimensions, counts, status |

`text-2xs` (11px) with `tracking-stamp` (0.14em) is the annotation size used
for field labels, section references and figure captions.

## Primitives

| Primitive | Notes |
| --- | --- |
| `Button` | `variant`: primary, secondary, outline, ghost, destructive, link; `size`: sm, md, lg, icon; `asChild`, `href` |
| `Input`, `Textarea`, `Select` | Same control styling; accept `aria-invalid` |
| `Label` | Form label (annotation style) |
| `Field` | Render-prop: label + control + hint/error with aria wiring |
| `Card`, `CardHeader`, `CardTitle`, `CardDescription`, `CardContent`, `CardFooter` | Surfaces |
| `SectionHeading` | Rule + real sheet reference + title + optional action |
| `TitleBlock` | Ruled field grid of labelled facts |
| `ServiceCard` | Marketing service tile (used by `Homeservice`) |
| `Badge` | neutral, brand, success, warning, destructive |
| `Alert` | info, success, warning, destructive |
| `EmptyState` | Empty/zero-data panels |
| `Spinner`, `Skeleton` | Loading states |

`SitePlan` (in `app/Components/property/`) draws the cadastral plan. It takes
an optional `PropertyRecord`; with one it labels real dimensions, the locality
and the room count.

## Patterns

```tsx
<Field id="email" label="Email" error={errors.email?.message}>
  {(props) => <Input type="email" autoComplete="email" {...props} {...register("email")} />}
</Field>

<SectionHeading reference="Sheet 12" description="Homes across Kenya.">
  Property register
</SectionHeading>

<TitleBlock
  columns={4}
  fields={[{ label: "Locality", value: "Kilimani" }, { label: "Area", value: "240 m²" }]}
/>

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
6. No decorative section labels. If a heading needs a kicker, it needs a real
   reference.
7. No `→` appended to link text; the destination is already known.
