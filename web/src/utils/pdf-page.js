const DEFAULT_PDF_PAGE_OFFSET = 2;

function normalizedPdfUrl(value) {
  return String(value || '').trim().split(/[?#]/, 1)[0];
}

function printedPage(article) {
  const match = String(article.pages || '').match(/^\s*(\d+)/);
  return match ? Number(match[1]) : null;
}

function explicitOffset(article) {
  if (article.pdf_page_offset === null || article.pdf_page_offset === undefined || article.pdf_page_offset === '') {
    return null;
  }
  const offset = Number(article.pdf_page_offset);
  return Number.isFinite(offset) ? offset : null;
}

export function getPdfPageNumber(article, issueOffsets = {}) {
  const start = printedPage(article);
  const journalId = article.journal_id || 'spravodaj_sss';

  if (journalId === 'spravodaj_sss') {
    const physicalStart = Number(article.pdf_page_start);
    const articleOffset = explicitOffset(article);
    // pdf_page_offset is relative to the printed page; pdf_page_start is
    // already the physical PDF page, so the offset must not be added to it.
    // A stored offset of 0 is a placeholder in most records: when a physical
    // start page is stored, it is more reliable than printed + 0.
    if (start === null) {
      return Number.isFinite(physicalStart) && physicalStart > 0 ? physicalStart : 1;
    }
    if (articleOffset === 0 && Number.isFinite(physicalStart) && physicalStart > 0) {
      return physicalStart;
    }
    const mapping = issueOffsets[normalizedPdfUrl(article.pdf_url)] ?? DEFAULT_PDF_PAGE_OFFSET;
    if (articleOffset !== null) return start + articleOffset;
    if (typeof mapping === 'number') return start + mapping;
    let offset = mapping.article_offsets?.[String(article.id)] ?? mapping.offset;
    for (const range of mapping.ranges ?? []) {
      if (start >= range.from) offset = range.offset;
    }
    return Math.floor(start / (mapping.divisor ?? 1)) + offset;
  }

  const articleOffset = explicitOffset(article);
  const pageStart = Number(article.pdf_page_start || start || 1);
  if (articleOffset === 0) return Math.max(1, pageStart);
  if (articleOffset !== null && start !== null) return Math.max(1, start + articleOffset);
  return pageStart + DEFAULT_PDF_PAGE_OFFSET;
}

export function getPdfPageLink(article, issueOffsets = {}) {
  if (!article?.pdf_url) return null;
  const page = getPdfPageNumber(article, issueOffsets);
  return { page, url: `${article.pdf_url}#page=${page}` };
}

export function withReviewPdfLinks(incident, article, issueOffsets = {}) {
  if (!article) return incident;
  const link = getPdfPageLink(article, issueOffsets);
  return { ...incident, pdf_links: link ? [link] : [] };
}
