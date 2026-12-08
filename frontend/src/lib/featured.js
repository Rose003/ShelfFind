// Real covers hosted by Open Library (cover IDs looked up via the Open Library Search API, Dec 2026).
// Decorative/suggestion use only: clicking one runs a live search, it is never shown as a search result itself.
const cover = (id, size = 'M') => `https://covers.openlibrary.org/b/id/${id}-${size}.jpg`

export const FEATURED = [
  { title: 'Purple Hibiscus', author: 'Chimamanda Ngozi Adichie', cover: cover(12063933) },
  { title: 'Weep Not, Child', author: 'Ngũgĩ wa Thiong’o', cover: cover(14341942) },
  { title: 'Half of a Yellow Sun', author: 'Chimamanda Ngozi Adichie', cover: cover(8472660) },
  { title: 'The River Between', author: 'Ngũgĩ wa Thiong’o', cover: cover(14337540) },
  { title: 'Things Fall Apart', author: 'Chinua Achebe', cover: cover(12816943) },
]
