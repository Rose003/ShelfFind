import { useCallback, useEffect, useState } from 'react'
import { api } from './api.js'
import { useRoute } from './lib/router.js'
import { load, save } from './lib/storage.js'
import Navbar from './components/Navbar.jsx'
import { Toasts } from './components/ui.jsx'
import Discover from './pages/Discover.jsx'
import FindLibraries from './pages/FindLibraries.jsx'
import MyRequests from './pages/MyRequests.jsx'
import RequestDetail from './pages/RequestDetail.jsx'
import Notifications from './pages/Notifications.jsx'
import Contribute from './pages/Contribute.jsx'
import Review from './pages/Review.jsx'
import RoleGate from './pages/RoleGate.jsx'
import Auth from './pages/Auth.jsx'
import { navigate } from './lib/router.js'

export default function App() {
  const route = useRoute()
  const [user, setUser] = useState(null)
  const [ready, setReady] = useState(false)
  const [outageAvailable, setOutageAvailable] = useState(false)
  const [outage, setOutageState] = useState(() => load('outage', false))
  const [book, setBookState] = useState(() => load('selectedBook'))
  const [reviewerSignupEnabled, setReviewerSignupEnabled] = useState(false)

  const setOutage = (v) => { setOutageState(v); save('outage', v || null) }
  const setBook = (b) => { setBookState(b); save('selectedBook', b) }
  // Remember where the person was, send them to sign in, and bring them back afterwards.
  const requestSignIn = () => {
    save('returnTo', window.location.hash.replace(/^#/, '') || '/')
    navigate('/signin')
  }

  const refreshUser = useCallback(() => api.me().then((d) => {
    setUser(d.user)
    setOutageAvailable(d.outage_simulation_available)
    setReviewerSignupEnabled(d.reviewer_signup_enabled)
  }).catch(() => {}).finally(() => setReady(true)), [])

  useEffect(() => { refreshUser() }, [refreshUser])
  // Keep the unread count fresh (notifications are created when a reviewer approves).
  useEffect(() => {
    if (!user) return
    const id = setInterval(refreshUser, 15000)
    return () => clearInterval(id)
  }, [user?.username, refreshUser]) // eslint-disable-line react-hooks/exhaustive-deps

  const shared = { user, outage: outage && outageAvailable, refreshUser, requestSignIn }
  const [section, param] = route.parts

  let page
  const authPage = (m) => <Auth mode={m} user={user} onUserChange={(u) => { setUser(u); refreshUser() }} reviewerSignupEnabled={reviewerSignupEnabled} />
  if (section === 'signin' || section === 'signup') page = authPage(section)
  else if (!section) page = <Discover {...shared} book={book} setBook={setBook} />
  else if (section === 'libraries') page = <FindLibraries {...shared} book={book} />
  else if (section === 'requests' && param) page = <RoleGate user={user} ready={ready} roles={['requester', 'contributor', 'reviewer']} requestSignIn={requestSignIn}><RequestDetail key={param} {...shared} reference={param} /></RoleGate>
  else if (section === 'requests') page = <RoleGate user={user} ready={ready} roles={['requester', 'contributor', 'reviewer']} requestSignIn={requestSignIn}><MyRequests {...shared} /></RoleGate>
  else if (section === 'notifications') page = <RoleGate user={user} ready={ready} roles={['requester', 'contributor', 'reviewer']} requestSignIn={requestSignIn}><Notifications {...shared} /></RoleGate>
  else if (section === 'contribute') page = <RoleGate user={user} ready={ready} roles={['contributor']} requestSignIn={requestSignIn}><Contribute {...shared} /></RoleGate>
  else if (section === 'review') page = <RoleGate user={user} ready={ready} roles={['reviewer']} requestSignIn={requestSignIn}><Review {...shared} /></RoleGate>
  else page = <Discover {...shared} book={book} setBook={setBook} />

  return (
    <>
      <div className="topstrip">
        <span className="ts-long">Free to use · Snap a book cover or type a title, then find it at a library near you.</span>
        <span className="ts-short">Snap a cover or type a title · find it nearby</span>
        <a href="#/" className="topstrip-link">Start searching →</a>
      </div>
      <Navbar route={route} user={user} onUserChange={(u) => { setUser(u); refreshUser() }} outage={outage}
        setOutage={setOutage} outageAvailable={outageAvailable} />
      {outage && outageAvailable && (
        <div className="sim-banner" role="status">Demo: data-source outage simulation is on. Turn it off at the bottom of the page.</div>
      )}
      <main>{page}</main>
      <footer className="site-footer">
        <div className="footer-inner">
          <div className="footer-brand">
            <a href="#/" className="logo">
              <span className="logo-mark" aria-hidden="true">
                <svg viewBox="0 0 24 24"><path d="M4 5.5C4 4.7 4.7 4 5.5 4H11v16H5.5A1.5 1.5 0 0 1 4 18.5zM20 5.5c0-.8-.7-1.5-1.5-1.5H13v16h5.5c.8 0 1.5-.7 1.5-1.5z" /></svg>
              </span>
              <span>Shelf<em>Finder</em></span>
            </a>
            <p>Find the book you want, see which libraries near you might have it, and ask the community to check when nobody is sure.</p>
          </div>
          <nav className="footer-col" aria-label="Explore">
            <h4>Explore</h4>
            <a href="#/">Discover books</a>
            <a href="#/libraries">Find libraries</a>
            {user && <a href="#/requests">My requests</a>}
            {user && <a href="#/notifications">Notifications</a>}
          </nav>
          <div className="footer-col">
            <h4>How it works</h4>
            <span>Search or snap a cover</span>
            <span>Pick a library within 5 miles</span>
            <span>Request a check if availability is unknown</span>
            <span>Get notified once a report is verified</span>
          </div>
        </div>
        <div className="footer-bottom">
          <span>© {new Date().getFullYear()} ShelfFinder</span>
          {outageAvailable && (
            <label className="demo-switch" title="For demonstrations: makes book and library lookups fail so the error handling can be seen">
              <input type="checkbox" checked={outage} onChange={(e) => setOutage(e.target.checked)} />
              Demo: simulate a data-source outage
            </label>
          )}
          <span className="credits">
            Book data: <a href="https://openlibrary.org" target="_blank" rel="noreferrer">Open Library</a> ·
            Map data: <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">© OpenStreetMap contributors</a> ·
            Map tiles: <a href="https://www.esri.com" target="_blank" rel="noreferrer">Esri</a>
          </span>
        </div>
      </footer>
      <Toasts />
    </>
  )
}
