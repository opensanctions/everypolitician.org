import { notFound, redirect } from 'next/navigation';
import Script from 'next/script';

import ContributeSection from '@/components/ContributeSection';
import DataSourcesSection from '@/components/opensanctions/DataSourcesSection';
import ExternalLinks from '@/components/opensanctions/ExternalLinks';
import { Hero } from '@/components/Hero';
import LayoutFrame from '@/components/layout/LayoutFrame';
import OccupanciesTable from '@/components/opensanctions/OccupanciesTable';
import PersonProfile from '@/components/opensanctions/PersonProfile';
import Section from '@/components/layout/Section';
import { POLILOOM_URL } from '@/lib/constants';
import { getAdjacent, getEntityDatasets } from '@/lib/opensanctions/data';
import { getSchemaEntityPage, safeJsonLd } from '@/lib/schema';
import { getFirst, getEntityProperty } from '@/lib/opensanctions/types';

export const maxDuration = 25;

interface PersonPageProps {
  params: Promise<{ entityId: string }>;
}

export async function generateMetadata({ params }: PersonPageProps) {
  const entityId = (await params).entityId;
  const data = await getAdjacent(entityId);
  if (data === null) {
    return { title: 'Person not found' };
  }

  const occupancies = data.adjacent['positionOccupancies']?.results ?? [];

  // Find newest position (sort by startDate descending, nulls last)
  const newestOccupancy = occupancies
    .filter((occ) => getEntityProperty(occ, 'post')[0])
    .sort((a, b) => {
      const dateA = getFirst(a, 'startDate') ?? '';
      const dateB = getFirst(b, 'startDate') ?? '';
      return dateB.localeCompare(dateA);
    })[0];

  const newestPosition = newestOccupancy
    ? getEntityProperty(newestOccupancy, 'post')[0]
    : null;

  return {
    title: data.entity.caption,
    robots: { index: false },
    ...(newestPosition && {
      alternates: { canonical: `/positions/${newestPosition.id}/` },
    }),
  };
}

export default async function PersonPage({ params }: PersonPageProps) {
  const resolvedParams = await params;
  const data = await getAdjacent(resolvedParams.entityId);
  if (data === null) {
    notFound();
  }
  const person = data.entity;
  if (person.id !== resolvedParams.entityId) {
    redirect(`/persons/${person.id}/`);
  }
  if (person.schema !== 'Person') {
    redirect(`/positions/${person.id}/`);
  }
  const datasets = await getEntityDatasets(person);
  const structured = getSchemaEntityPage(person);
  const occupancies = data.adjacent['positionOccupancies']?.results ?? [];
  const familyMembers = [
    ...(data.adjacent['familyPerson']?.results ?? []),
    ...(data.adjacent['familyRelative']?.results ?? []),
  ]
    .map((family) => getEntityProperty(family, 'relative')[0]?.caption)
    .filter(Boolean);

  return (
    <LayoutFrame>
      {structured && (
        <Script
          type="application/ld+json"
          id="json-ld"
          dangerouslySetInnerHTML={{ __html: safeJsonLd(structured) }}
        />
      )}
      <Hero title={person.caption} size="small" />
      <Section>
        <section id="factsheet" className="mb-5">
          <h2 className="d-flex align-items-center">
            Profile
            <ExternalLinks entity={person} />
          </h2>
          <PersonProfile person={person} familyMembers={familyMembers} />
        </section>

        <section id="positions" className="mb-5">
          <h2>Positions held</h2>
          <OccupanciesTable occupancies={occupancies} />
        </section>
      </Section>

      <ContributeSection
        heading="Something incorrect or missing?"
        description={
          <>
            Our data is compiled from public sources and community contributions
            — it may sometimes be incomplete or out of date.{' '}
            <a href="/about/contribute/">Help us improve it.</a>
          </>
        }
        cards={[
          {
            title: 'PoliLoom',
            description: `Help verify and add information about ${person.caption} extracted from the web.`,
            href: `${POLILOOM_URL}/politician/${getFirst(person, 'wikidataId')}`,
            label: `Enrich ${person.caption}`,
          },
          {
            title: 'Wikidata',
            description: `Edit ${person.caption}'s entry directly on Wikidata, the open knowledge base.`,
            href: `https://www.wikidata.org/wiki/${getFirst(person, 'wikidataId')}`,
            label: `Edit on Wikidata`,
          },
        ]}
      />

      <Section>
        <DataSourcesSection datasets={datasets} />
      </Section>
    </LayoutFrame>
  );
}
