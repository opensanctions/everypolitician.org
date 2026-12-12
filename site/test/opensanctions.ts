/**
 * Test fixtures - realistic API responses for behavior tests.
 * These mock data at the system boundary (fetch) rather than internal modules.
 */

// Territory data (from data.opensanctions.org/meta/territories.json)
export const territories = [
  {
    code: 'us',
    name: 'United States',
    full_name: 'United States of America',
    in_sentence: 'the United States',
    region: 'Americas',
    subregion: 'North America',
    is_ftm: true,
    is_country: true,
  },
  {
    code: 'gb',
    name: 'United Kingdom',
    full_name: 'United Kingdom of Great Britain and Northern Ireland',
    in_sentence: 'the United Kingdom',
    region: 'Europe',
    subregion: 'Northern Europe',
    is_ftm: true,
    is_country: true,
  },
];

// Dataset index (from data.opensanctions.org)
export const defaultDataset = {
  name: 'default',
  title: 'Default Dataset',
  type: 'collection',
  hidden: false,
  summary: 'Default dataset',
  datasets: ['peps', 'sanctions'],
  publisher: null,
};

// Entity API response
export const personEntity = {
  id: 'Q123',
  caption: 'John Smith',
  schema: 'Person',
  datasets: ['peps'],
  referents: [],
  properties: {
    name: ['John Smith'],
    country: ['us'],
    topics: ['role.pep'],
  },
};

// FTM model (from data.opensanctions.org)
export const ftmModel = {
  schemata: {
    Person: {
      name: 'Person',
      label: 'Person',
      plural: 'People',
      extends: ['Thing', 'LegalEntity'],
      properties: {
        name: { name: 'name', label: 'Name', type: 'name' },
        country: { name: 'country', label: 'Country', type: 'country' },
        topics: { name: 'topics', label: 'Topics', type: 'topic' },
      },
    },
    Position: {
      name: 'Position',
      label: 'Position',
      plural: 'Positions',
      extends: ['Thing'],
      properties: {
        name: { name: 'name', label: 'Name', type: 'name' },
        country: { name: 'country', label: 'Country', type: 'country' },
      },
    },
    Occupancy: {
      name: 'Occupancy',
      label: 'Occupancy',
      plural: 'Occupancies',
      extends: ['Thing'],
      properties: {},
    },
  },
  types: {},
};

/**
 * Helper to create a JSON Response
 */
export function jsonResponse(data: unknown, status = 200): Promise<Response> {
  return Promise.resolve(
    new Response(JSON.stringify(data), {
      status,
      headers: { 'Content-Type': 'application/json' },
    }),
  );
}
