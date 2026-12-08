import { useEffect, useState } from 'react'

// Minimal hash router (#/libraries, #/requests/AVR-ABC123). Works on any static host without server rewrites.
function parse() {
  const hash = window.location.hash.replace(/^#/, '') || '/'
  const [path] = hash.split('?')
  const parts = path.split('/').filter(Boolean)
  return { path: '/' + parts.join('/'), parts }
}

export function navigate(to) {
  if (window.location.hash !== '#' + to) window.location.hash = to
  window.scrollTo({ top: 0, behavior: 'smooth' })
}

export function useRoute() {
  const [route, setRoute] = useState(parse)
  useEffect(() => {
    const on = () => setRoute(parse())
    window.addEventListener('hashchange', on)
    return () => window.removeEventListener('hashchange', on)
  }, [])
  return route
}
