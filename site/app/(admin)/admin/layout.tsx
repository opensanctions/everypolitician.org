import { Metadata } from 'next';

import AdminShell from '@/components/admin/AdminShell';
import FontPreload from '@/components/FontPreload';

import '@/styles/admin/globals.scss';

export const metadata: Metadata = {
  title: {
    template: '%s – EP admin',
    default: 'EP admin',
  },
  robots: { index: false, follow: false },
  icons: {
    icon: 'https://assets.opensanctions.org/images/ep/favicon-32.png',
  },
};

export default function AdminLayout({ children }: React.PropsWithChildren) {
  return (
    <html lang="en">
      <head>
        <FontPreload />
      </head>
      <body>
        <AdminShell>{children}</AdminShell>
      </body>
    </html>
  );
}
