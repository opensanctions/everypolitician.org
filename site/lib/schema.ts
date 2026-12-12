//
// https://developers.google.com/search/docs/advanced/structured-data/
// https://schema.org/WebPage

import { LICENSE_URL, EMAIL } from './constants';
import { EntityData, getFirst } from '@/lib/opensanctions/types';

function getEveryPoliticianOrganization() {
  return {
    '@context': 'https://schema.org/',
    '@type': 'Organization',
    name: 'EveryPolitician',
    url: 'https://everypolitician.org',
    email: EMAIL,
    description:
      'A global atlas of political offices and the people who hold them.',
  };
}

// Escapes `<`, `>`, `&` so attacker-controlled strings (e.g. entity.caption) cannot break out of a JSON-LD <script> block and execute as HTML.
// Escaping `<` is what's actually required — every transition out of the HTML "script data" state goes through `<` (e.g. `</script>`), and character references aren't decoded inside <script>. Escaping `>` and `&` is defense-in-depth.
// See the Next.js JSON-LD guide, which recommends this approach: https://nextjs.org/docs/app/guides/json-ld
export function safeJsonLd(data: unknown): string {
  return JSON.stringify(data, null, 2).replace(
    /[<>&]/g,
    (c) => ({ '<': '\\u003c', '>': '\\u003e', '&': '\\u0026' })[c]!,
  );
}

export function getSchemaEntityPage(entity: EntityData) {
  return {
    '@context': 'https://schema.org/',
    '@type': 'WebPage',
    name: entity.caption,
    maintainer: getEveryPoliticianOrganization(),
    license: LICENSE_URL,
    dateCreated: entity.first_seen,
    dateModified: getFirst(entity, 'modifiedAt') || entity.last_seen,
  };
}
