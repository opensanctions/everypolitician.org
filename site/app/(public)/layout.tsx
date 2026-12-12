import { Metadata, Viewport } from 'next';

import FontPreload from '@/components/FontPreload';
import { BASE_URL, THEME_COLOR } from '@/lib/constants';

import '@/styles/public/globals.scss';

export const metadata: Metadata = {
  metadataBase: new URL(BASE_URL),
  title: {
    template: '%s – EveryPolitician',
    default: 'EveryPolitician',
  },
  applicationName: 'EveryPolitician.org',
  icons: {
    icon: 'https://assets.opensanctions.org/images/ep/favicon-32.png',
    apple: 'https://assets.opensanctions.org/images/ep/logo-icon-color.png',
  },
  openGraph: {
    siteName: 'EveryPolitician.org',
  },
  twitter: {
    card: 'summary',
  },
};

export const viewport: Viewport = {
  themeColor: THEME_COLOR,
  initialScale: 1,
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <head>
        <FontPreload />
        <link
          rel="search"
          type="application/opensearchdescription+xml"
          title="OpenSanctions Search"
          href="/opensearch.xml"
        />
      </head>
      <body>
        <>{children}</>
      </body>
    </html>
  );
}
