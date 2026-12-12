import Link from 'next/link';

import { Flag } from '@/components/Flag';
import LayoutFrame from '@/components/layout/LayoutFrame';
import Badge from 'react-bootstrap/Badge';
import Section from '@/components/layout/Section';
import Table from 'react-bootstrap/Table';
import { getDatasetsByScope } from '@/lib/opensanctions/data';

import type { Metadata } from 'next';

export const dynamic = 'force-static';

export const metadata: Metadata = {
  title: 'Sources – EveryPolitician',
  description:
    'Browse the official sources used by EveryPolitician to compile information about political office-holders.',
  alternates: { canonical: '/sources/' },
};

export default async function Page() {
  const datasets = await getDatasetsByScope('peps');
  const sources = datasets.filter((ds) => !ds.hidden && ds.type === 'source');

  return (
    <LayoutFrame>
      <Section>
        <h1>Sources</h1>
        <p>
          These are the sources used by EveryPolitician to compile information
          about political office-holders around the world.
        </p>
        <Table>
          <thead>
            <tr>
              <th>Name</th>
              <th>Country</th>
              <th></th>
              <th className="text-end">Entities</th>
            </tr>
          </thead>
          <tbody>
            {sources.map((dataset) => (
              <tr key={dataset.name}>
                <td>
                  <Link href={dataset.link} prefetch={false}>
                    {dataset.title}
                  </Link>
                </td>
                <td>
                  {dataset.publisher?.territory && (
                    <Link
                      href={`/territories/${dataset.publisher.territory.code}/national/`}
                      prefetch={false}
                    >
                      <Flag
                        code={dataset.publisher.territory.code}
                        className="flag-inline me-2"
                      />
                      {dataset.publisher.territory.name}
                    </Link>
                  )}
                </td>
                <td>
                  {dataset.publisher?.official && <Badge>Official</Badge>}
                </td>
                <td className="text-end">{dataset.thing_count || '-'}</td>
              </tr>
            ))}
          </tbody>
        </Table>
      </Section>
    </LayoutFrame>
  );
}
