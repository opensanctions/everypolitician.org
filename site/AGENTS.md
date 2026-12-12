The EveryPolitician (EP) website presents a global atlas of political offices associated with a wide range of territories (countries, subnational jurisdictions, and break-away states). For each position, office-holders are listed to indicate the periods in which they held tenure of a position.

- The website is meant to be a community-driven resource. For any copy, use the tone of projects like Wikipedia, WhatDoTheyKnow, Code For America.

### Technology

- Using Next.js, TypeScript, and running on Google Cloud Run.
  - Assume a development server is already running
  - Components are used for any re-usable elements and located in `components/`
  - Data interfaces and access functions are in `lib/`
- Searches and other API requests can be sent against the OpenSanctions API at api.opensanctions.org.
  - This contains Person, Position and Occupancy entities relevant to EP
  - see: https://api.opensanctions.org/openapi.json
- Main entity schemata:
  - https://followthemoney.tech/explorer/schemata/Person/
  - https://followthemoney.tech/explorer/schemata/Position/
  - https://followthemoney.tech/explorer/schemata/Occupancy/

### Styling

The public site (`app/(public)/`) and the admin (`app/(admin)/admin/`) are separate
root layouts with separate stylesheets, so neither one's CSS reaches the other. Both
follow the same rules:

- Every colour, length and font weight is a named token. Colours come only from the
  ramps in `styles/_palette.scss`, fonts from `styles/_fonts.scss`, and each side names
  the rest in its own `variables.scss`.
- Rules use tokens by what they are for (`$cta-fill`, `$fg-muted`, `$border`), never a
  ramp step or a literal. A missing value becomes a new token, not a literal.
- Lengths are named in px and converted with `px-to-rem` (`styles/_units.scss`), so the
  UI scales with the reader's font size.
- Bootstrap is compiled from Sass: assign a Bootstrap variable before Bootstrap's
  variables import, or what Bootstrap derives from it misses the change.
- No literal values in `style` props either; move styling into a class.
- Run `npm run check-styles`. A line ending in `// literal: <reason>` is an accepted
  exception (centring maths, data-driven colours), and the reason is required.

Public site (`styles/public/`):

- Use react-bootstrap components where possible (e.g., `<Container>`, `<Row>`, `<Button>`)
- **Import all react-bootstrap components explicitly**, including subcomponents (e.g., `CardBody`, `CardTitle`)
- For elements without react-bootstrap components, use Bootstrap utility classes
- Minimize custom CSS—prefer Bootstrap utilities over custom styles
- Only add custom styles when Bootstrap doesn't provide what's needed, in
  `styles/public/globals.scss`

Admin (`styles/admin/`), a dense working tool; the reasoning behind each rule is in the
comments of `styles/admin/variables.scss`:

- One CSS module per component under `components/admin/`, using only the tokens and
  mixins from `styles/admin/variables.scss`.
- Density comes from fixed heights (28px controls and rows, 40px bars, 36px panel
  headers); padding is derived from them with `fill-height`, never set by hand.
- Spacing follows the 4px grid and its roles: 4px inside controls, 8px between
  controls, 12px panel padding, 16px page gutter, 24px between sections, 32px only in
  empty states.
- Status is a word first; colour marks only the exception, never a healthy state.
- Nothing casts a shadow at rest, and nothing is larger than the view's one title.

### Testing

**Strategy: Behavior-focused, minimal tests**

- Test what users experience, not implementation details
- Avoid mocking internal modules—mock only at system boundaries (external APIs, network)
- Tests should pass when refactoring internals, fail only when behavior changes
- Write only tests that provide real value: critical user journeys, edge cases, regression prevention
- Stack: Vitest + React Testing Library + jsdom
- Run tests: `npm test` (watch) or `npm run test:run` (single run)

<!-- BEGIN:nextjs-agent-rules -->

## This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` (resolved from this file's directory; in monorepos the `next` package may not be visible from the repo root) before writing any code. Heed deprecation notices.

This block is written and re-added by `next dev` — verify at `node_modules/next/dist/server/lib/generate-agent-files.js`. Removing it from a diff only re-creates the uncommitted change; committing it with your work keeps the tree clean.

<!-- END:nextjs-agent-rules -->

<!-- BEGIN:nextjs-agent-upgrade -->

## Next.js upgrade reminders

Upgrade reminders emitted by this project's installed Next.js CLI during `next dev` or `next build` are part of the `experimental.agentUpgrade` workflow. Follow these reminders' instructions while respecting user instructions declining upgrades.

<!-- END:nextjs-agent-upgrade -->
