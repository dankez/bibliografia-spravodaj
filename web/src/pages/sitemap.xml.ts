import type { APIRoute } from 'astro';
import articles from '../data/articles.json';
import caves from '../data/caves.json';

export const prerender = true;

const escapeXml = (value: string) =>
  value
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&apos;');

export const GET: APIRoute = ({ site }) => {
  const siteUrl = site ?? new URL('https://bibliografia.sss.sk/');
  const locations = [
    new URL('/', siteUrl).href,
    new URL('/jaskyne/', siteUrl).href,
    ...articles.map((article) => new URL(`/clanky/${encodeURIComponent(String(article.id))}/`, siteUrl).href),
    ...caves.map((cave) => new URL(`/jaskyne/${encodeURIComponent(cave.slug)}/`, siteUrl).href),
  ];
  const urls = locations
    .map((location) => `  <url><loc>${escapeXml(location)}</loc></url>`)
    .join('\n');

  return new Response(
    `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls}\n</urlset>`,
    { headers: { 'Content-Type': 'application/xml; charset=utf-8' } },
  );
};
