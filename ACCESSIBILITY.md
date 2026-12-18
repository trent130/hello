# Accessibility

Nyumba is a place to find a home: people search listings, save favorites, ask
providers questions, make offers and pay for a place to live. That work matters
to people's lives, so it should be usable by people with disabilities - as
seekers, providers, staff and contributors. Accessibility is part of building
the product well, not a separate project.

This document describes what the repository does today, what contributors are
expected to do, how to report a barrier, and what has and has not been tested.
It is a statement of practice and intent, **not** a certification of
conformance. It covers the Next.js UI in `frontend/`, the public documentation,
and the contribution process; the Django REST API has no user interface of its
own, and the Django admin is a framework-provided tool.

## Priorities

Our priorities, roughly in order:

1. **Keyboard access.** Every interactive element must be reachable and
   operable by keyboard, in a sensible order, with a visible focus indicator.
2. **Structure and announcements.** Pages use real landmarks and heading
   levels, forms have labels, and asynchronous changes (loading, errors,
   results) are announced instead of silently appearing.
3. **Forms and errors.** Inputs have associated labels, errors are described in
   text near the field, and an error is never conveyed by color alone.
4. **Readability.** Text and controls should have comfortable size, spacing,
   contrast and zoom/reflow behavior on small screens.
5. **Motion.** Animation respects the user's reduced-motion preference.

We use [WCAG 2.2 level AA](https://www.w3.org/TR/WCAG22/) as a reference when
reviewing the interface. That is an **aspirational target**: we have not
completed an independent audit and do not claim WCAG conformance. The last
formal accessibility review of the UI was part of the repository's 2026-12
frontend review (`.agent/reviews/frontend.md`), which is a code inspection, not
a user test with assistive technology.

Current implementation includes a "Skip to content" link, named navigation
landmarks, labelled form fields and inline field errors, `aria-live` status
regions for loading and results, keyboard handling for the mobile menu
(Escape closes it and returns focus), a global focus-visible ring, and a
`prefers-reduced-motion` rule.

## Contributor expectations

User-facing changes are reviewed with accessibility in mind. In practice:

- Use semantic HTML first (`button`, `a`, `label`, `nav`, `main`, headings in
  order) before reaching for ARIA.
- Every interactive element needs an accessible name and a visible focus
  state. Do not remove an outline without providing a replacement ring
  (`docs/design-system.md`, rules 4 and 5).
- Images need meaningful alternative text; decorative images use `alt=""`.
  Listing image descriptions depend on the alt text a provider supplies.
- Do not convey status or errors by color alone. Associate errors with their
  field and announce dynamic updates with `aria-live`/`role="status"` where
  appropriate.
- Animate only when it helps, and respect `prefers-reduced-motion` (the global
  rule in `frontend/app/style/globals.css` covers CSS animation and
  transitions).
- Keep touch targets usable on small screens; the mobile layout is part of the
  supported experience.

Before opening a pull request that changes the UI:

```bash
make frontend-lint    # ESLint, including the jsx-a11y rules from eslint-config-next
make frontend-types
make frontend-names
make e2e              # Playwright smoke set (Chromium); includes focus-ring and
                      # mobile-menu keyboard checks
```

If a change cannot be tested with assistive technology, say so in the PR rather
than implying it was. Useful evidence: the page or flow you checked, whether it
works with keyboard only, at a narrow viewport, and with reduced motion enabled.
Screenshots are optional.

Backend contributors should keep API errors descriptive and stable, since the UI
surfaces them to users verbatim.

## Reporting accessibility issues

Please open a public issue using the bug report template:

<https://github.com/bytecodediary/hello/issues/new?template=bug_report.yml>

Start the title with `[a11y]` (for example `[a11y] Offer dialog traps keyboard
focus`) and choose **Frontend / UI** (or **Docs / tooling** for this document).
If GitHub itself is a barrier, write to the contact address published in the
site footer and ask for the report to be filed for you.

Helpful context:

- the task you were trying to do (sign in, search, save, inquire, make an
  offer, pay, manage a listing, ...);
- the page and URL, if there is one;
- what happened and what you expected;
- browser, operating system, input method and any assistive technology you
  use, with versions if you know them;
- steps to reproduce, or a short recording/transcript if that is easier.

Screenshots or recordings are optional. You do **not** need to disclose a
disability or diagnosis - describe the barrier and the context you are
comfortable sharing. Do not include personal data, credentials or payment
details. Security problems belong in the private process described in
[SECURITY.md](SECURITY.md), not in a public issue.

### Severity

Maintainers assign or confirm severity during triage; reporters do not need to
pick one. The labels we use:

| Severity | Meaning | Examples |
| --- | --- | --- |
| Critical | A core task cannot be completed at all, and there is no workaround. | Cannot sign in; a payment cannot be started or confirmed; the whole page is unusable with a screen reader. |
| High | A core task is possible only with serious difficulty or a workaround. | Keyboard focus trapped in a dialog; a critical control with no accessible name; text unreadable at normal zoom. |
| Medium | A barrier on a secondary task, or a confusing experience with a workaround. | An error is not announced; a filter control is hard to operate; focus lands in an unexpected place. |
| Low | Polish or a minor barrier. | Slightly off focus order; a heading level skipped; a small unlabelled icon. |

### How we respond

- We triage the issue publicly, ask for anything missing, confirm severity and
  share a workaround if we know one.
- Fixes go through the normal pull-request process, with a regression test or a
  note explaining why one is not practical.
- We update the issue when the status changes, and we invite the reporter to
  verify the fix.
- Timelines depend on severity and maintainer capacity. We would rather say
  "not yet scheduled" than promise a date we cannot keep. Critical barriers
  take priority over new features.

## Ownership and maintenance

Accessibility is owned by the Nyumba maintainers. Responsibilities include
triaging reports, keeping this document accurate, and reviewing UI changes for
the expectations above. The maintainer group is whoever currently maintains the
repository (see recent history on GitHub); if repository ownership changes, the
new maintainers inherit these responsibilities and should update this section.

This statement is reviewed whenever the supported environments or major UI
conventions change, and at least once a year. Last reviewed: 2026-12-18.

## Supported environments

What we build for and what we actually test are different things:

- **Browsers:** the UI targets current evergreen browsers (Chromium-based
  browsers, Firefox and Safari) on desktop and mobile widths. Automated
  end-to-end tests run on **Chromium (Desktop Chrome) only**; Firefox and
  Safari have not been automatically tested.
- **Devices and input:** keyboard, mouse/touch and responsive layouts down to
  phone widths. The mobile navigation is exercised at an emulated 390×844
  touch viewport - a real-device check is still recommended.
- **Assistive technology:** not yet evaluated with screen readers (for example
  NVDA, JAWS, VoiceOver or TalkBack), screen magnification, speech input or
  switch access. Absence from this list means "untested", not "unsupported".
- **Zoom/reflow:** not formally evaluated at 200% zoom or 400% reflow.
- **Language:** English only (`lang="en"`); there is no localization or RTL
  support yet.
- **Django admin:** provided by Django; its accessibility is governed by the
  Django project, not by this repository's UI conventions.

## Known limitations

These are known gaps, not a complete list of every possible barrier:

- **No formal audit or conformance claim.** There has been a code-level review
  of the UI, but no WCAG evaluation and no usability testing with disabled
  users.
- **Screen-reader behavior is unverified.** Complex flows - provider listing
  management, offers, and M-Pesa payment intents - are most likely to have
  unannounced state changes or ambiguous controls.
- **Color contrast has not been systematically measured** across the design
  tokens and states. Some combinations may fall below AA thresholds.
- **Automated coverage is thin:** Playwright covers a smoke set in Chromium,
  and there is no axe/Lighthouse analysis in CI. Keyboard-only and
  screen-reader regressions can slip through.
- **Image descriptions depend on provider data.** If a listing image has no
  alt text, the UI cannot invent a meaningful one.
- **The legacy `frontend/app/Pages/` tree is being retired** and may not follow
  the same conventions as the App Router pages.
- **English-only interface**, with no captions/translation needs for media
  (the product does not host video), and no RTL support.

If you hit a barrier not listed here, that is still worth reporting - this list
records what we know about, not the limit of what exists.

## Feedback and improvements

Suggestions about this statement or how the project handles accessibility are
welcome as an issue or a pull request against `ACCESSIBILITY.md`. If the
problem is an active barrier in the product, use the reporting process above so
it can be triaged and tracked. We especially welcome corrections from people
who use assistive technology or have tested environments we list as
unverified.
