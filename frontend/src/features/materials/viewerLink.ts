/** Link to the in-app viewer of a course material (opens a PDF at ``page``). */
export function viewerLink(documentId: string, title: string, page?: number | null): string {
  const query = new URLSearchParams({ title })
  if (page) query.set('page', String(page))
  return `/documents/${documentId}?${query.toString()}`
}
