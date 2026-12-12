import { Metadata, Viewport } from 'next';

import { BASE_URL, THEME_COLOR } from '@/lib/constants';

import 'bootstrap/dist/css/bootstrap.css';
import './globals.css';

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
        <link
          rel="preload"
          href="https://assets.opensanctions.org/fonts/Mona-Sans.woff2"
          as="font"
          type="font/woff2"
          crossOrigin="anonymous"
        />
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
