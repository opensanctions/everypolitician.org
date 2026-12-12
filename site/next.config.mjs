import createMDX from '@next/mdx';

/* 'unsafe-inline' is required for Next.js hydration scripts.
   To remove it, adopt nonce-based CSP via Next.js Proxy for dynamic pages,
   and Subresource Integrity (SRI) for pages. We tried this in
   https://github.com/opensanctions/knowledgebase/pull/102
   but parts didn't work and parts were documented as experimental.

   The GTM init inline script (Analytics.tsx) could use a pre-calculated hash
   for subresource-integrity but not bothering while we allow unsafe-inline.

   'unsafe-eval' is added in dev only for Turbopack HMR.
*/
const isDev = process.env.NODE_ENV === 'development';
const contentSecurityPolicyHeaderValue = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${isDev ? " 'unsafe-eval'" : ''} https://www.googletagmanager.com https://www.google-analytics.com`,
  // Path-scoped: GA4 pings /g/collect on www.google.com for cross-domain
  // measurement. If a future GA update redirects this path, the redirect
  // target will need its own allowlist entry (CSP paths don't follow 30x).
  "connect-src 'self' https://www.google-analytics.com https://region1.google-analytics.com https://www.google.com/g/collect",
  "img-src 'self' data: https://assets.opensanctions.org https://www.opensanctions.org https://www.google-analytics.com https://www.googletagmanager.com",
  "style-src 'self' 'unsafe-inline'",
  "font-src 'self' data: https://assets.opensanctions.org",
  // EP embeds no iframes. Without this, frame-src falls back to default-src 'self',
  // which would still permit same-origin frames. If we ever add an embed (YouTube,
  // a map, etc.), allowlist its origin here. Or change to 'self' to allow same-origin.
  "frame-src 'none'",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
].join('; ');

/** @type {import('next').NextConfig} */
const nextConfig = {
  output: 'standalone',
  pageExtensions: ['js', 'jsx', 'md', 'mdx', 'ts', 'tsx'],
  reactStrictMode: true,
  staticPageGenerationTimeout: 360,
  productionBrowserSourceMaps: true,
  trailingSlash: true,
  experimental: {
    // The public site and /admin have separate root layouts, so no single layout
    // can render a 404 for a URL that matches neither.
    globalNotFound: true,
  },
  sassOptions: {
    /* Suppress the UTF-8 BOM Sass prepends to output containing non-ASCII
       characters. postcss >= 8.5.24 preserves the BOM instead of dropping it,
       and Turbopack's CSS parser then fails on the compiled stylesheet with
       "Unexpected token AtKeyword". */
    charset: false,
    quietDeps: true,
    silenceDeprecations: [
      /* Until bootstrap migrates _variables.scss to @use.
         https://github.com/twbs/bootstrap/issues/40962 */
      'import',
      /* Until next.js adds support for the new Sass API.
         https://github.com/vercel/next.js/issues/71638 */
      'legacy-js-api',
    ],
  },
  images: {
    unoptimized: true,
    remotePatterns: [
      {
        protocol: 'https',
        hostname: 'assets.opensanctions.org',
      },
      // TODO: remove directus for images? alternatively, add to CSP
      {
        protocol: 'https',
        hostname: 'opensanctions.directus.app',
      },
    ],
  },
  async headers() {
    return [
      {
        source: '/:path*',
        headers: [
          {
            key: 'Content-Security-Policy',
            value: contentSecurityPolicyHeaderValue,
          },
        ],
      },
    ];
  },
};

const withMDX = createMDX({});

export default withMDX(nextConfig);
