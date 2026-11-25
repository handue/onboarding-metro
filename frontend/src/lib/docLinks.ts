/** Link to a source PDF opened at a page (the browser's PDF viewer reads `#page=N`). */
export function originalHref(doc: string, page: number): string {
  return `/api/documents/${encodeURIComponent(doc)}/file#page=${page}`
}
