# site

The everypolitician.org website: a Next.js app with the public pages and the admin
pages under `/admin`. For the project itself, see the [repository README](../README.md).

## Development

Node.js and npm, then:

```bash
cp .env.example .env
npm install
npm run dev
```

Settings come from the environment:

- `NEXT_PUBLIC_API_URL`: the data API the pages read from.
- `API_TOKEN`: the API key sent with every request to it.

## Checks

```bash
npm run lint
npm run test:run
```

`npm test` runs the tests in watch mode. `npm install` also installs a pre-commit hook
that runs lint-staged and `tsc --noEmit`.

## Building

`make docker-build` builds the production image, passing `API_TOKEN` from the
environment as a build secret, since pages are pre-rendered at build time. CI builds and
pushes the image from `.github/workflows/build-site.yml`.

`npm run build-world-map` regenerates the world map in `public/data/` from Natural
Earth.
