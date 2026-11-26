import { IS_DEMO, demoUrl } from './demo'

/** Link to a source PDF opened at a page (the browser's PDF viewer reads `#page=N`). */
export function originalHref(
  doc: string,
  page: number,
  demo: boolean = IS_DEMO,
  base: string = import.meta.env.BASE_URL,
): string {
  if (demo) return demoUrl('pdfs/' + encodeURIComponent(doc), base) + '#page=' + page
  return `/api/documents/${encodeURIComponent(doc)}/file#page=${page}`
}
