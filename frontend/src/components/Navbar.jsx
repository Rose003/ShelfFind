import { useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import { navigate } from '../lib/router.js'
import { toast } from './ui.jsx'

const ROLE_LABEL = { requester: 'Reader', contributor: 'Contributor', reviewer: 'Reviewer' }

function AccountMenu({ user, onUserChange, outage, setOutage, outageAvailable, openSignal }) {
  const [open, setOpen] = useState(false)
  const [accounts, setAccounts] = useState([])
  const ref = useRef(null)

  useEffect(() => { if (openSignal) setOpen(true) }, [openSignal])
  useEffect(() => {
    if (open && !accounts.length) api.demoAccounts().then(setAccounts).catch(() => {})
    const close = (e) => ref.current && !ref.current.contains(e.target) && setOpen(false)
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [open, accounts.length])

  const switchTo = async (username) => {
    try {
      const { user: u } = await api.login(username)
      onUserChange(u)
      setOpen(false)
      toast(`Signed in as ${u.name} (${ROLE_LABEL[u.role]})`)
    } catch (e) { toast(e.message, 'err') }
  }
  const signOut = async () => {
    await api.logout().catch(() => {})
    onUserChange(null)
    setOpen(false)
    navigate('/')
  }

  return (
    <div className="account" ref={ref}>
      <button type="button" className="account-btn" aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen((o) => !o)}>
        <span className="avatar" aria-hidden="true">{user ? user.name[0] : '?'}</span>
        <span className="account-text">
          <span>{user ? user.name : 'Sign in'}</span>
          <small>{user ? ROLE_LABEL[user.role] : 'Demo accounts'}</small>
        </span>
      </button>
      {open && (
        <div className="account-menu" role="menu">
          <p className="menu-label">Demonstration accounts</p>
          <p className="muted small menu-note">No password needed. Each account has a different role.</p>
          {accounts.map((a) => (
            <button type="button" role="menuitemradio" aria-checked={user?.username === a.username} key={a.username}
              className={`menu-item ${user?.username === a.username ? 'current' : ''}`} onClick={() => switchTo(a.username)}>
              <span>{a.name}</span><small>{a.role_label}</small>
            </button>
          ))}
          {user && <button type="button" className="menu-item" onClick={signOut}><span>Sign out</span></button>}
          {outageAvailable && (
            <>
              <p className="menu-label">Demo controls</p>
              <label className="menu-toggle">
                <input type="checkbox" checked={outage} onChange={(e) => setOutage(e.target.checked)} />
                Simulate a data-source outage
              </label>
            </>
          )}
        </div>
      )}
    </div>
  )
}

export default function Navbar({ route, user, onUserChange, outage, setOutage, outageAvailable, signInSignal }) {
  const [menuOpen, setMenuOpen] = useState(false)
  const role = user?.role
  const links = [
    ['/', 'Discover'],
    ['/libraries', 'Find Libraries'],
    ...(user ? [['/requests', 'My Requests']] : []),
    ...(role === 'contributor' ? [['/contribute', 'Contribute']] : []),
    ...(role === 'reviewer' ? [['/review', 'Review']] : []),
  ]
  const active = (p) => (p === '/' ? route.path === '/' : route.path.startsWith(p))

  return (
    <nav className="navbar" aria-label="Main">
      <a href="#/" className="logo">
        <span className="logo-mark" aria-hidden="true">
          <svg viewBox="0 0 24 24"><path d="M4 5.5C4 4.7 4.7 4 5.5 4H11v16H5.5A1.5 1.5 0 0 1 4 18.5zM20 5.5c0-.8-.7-1.5-1.5-1.5H13v16h5.5c.8 0 1.5-.7 1.5-1.5z" /></svg>
        </span>
        <span>Shelf<em>Finder</em></span>
      </a>
      <button type="button" className="nav-toggle" aria-label="Menu" aria-expanded={menuOpen} onClick={() => setMenuOpen((o) => !o)}>☰</button>
      <div className={`nav-links ${menuOpen ? 'open' : ''}`} onClick={() => setMenuOpen(false)}>
        {links.map(([p, label]) => (
          <a key={p} href={`#${p}`} className={active(p) ? 'active' : ''} aria-current={active(p) ? 'page' : undefined}>{label}</a>
        ))}
      </div>
      <div className="nav-user">
        {user && (
          <a href="#/notifications" className={`bell ${active('/notifications') ? 'active' : ''}`} aria-label={`Notifications, ${user.unread_notifications} unread`}>
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 16V11a6 6 0 1 1 12 0v5l2 2H4z" /><path d="M10 20a2 2 0 0 0 4 0" /></svg>
            {user.unread_notifications > 0 && <span className="count">{user.unread_notifications}</span>}
          </a>
        )}
        <AccountMenu user={user} onUserChange={onUserChange} outage={outage} setOutage={setOutage}
          outageAvailable={outageAvailable} openSignal={signInSignal} />
      </div>
    </nav>
  )
}
