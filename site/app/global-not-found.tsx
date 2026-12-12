import { Metadata } from 'next';

import FontPreload from '@/components/FontPreload';
import NotFound from '@/app/(public)/not-found';

import '@/styles/public/globals.scss';

export const metadata: Metadata = {
  title: 'Page not found – EveryPolitician',
};

export default function GlobalNotFound() {
  return (
    <html lang="en">
      <head>
        <FontPreload />
      </head>
      <body>
        <NotFound />
      </body>
    </html>
  );
}
