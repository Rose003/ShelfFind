import { useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import { navigate } from '../lib/router.js'
import { toast } from './ui.jsx'

const ROLE_LABEL = { requester: 'Reader', contributor: 'Contributor', reviewer: 'Reviewer' }

function AccountMenu({ user, onUserChange, outage, setOutage, outageAvailable }) {
  const [open, setOpen] = useState(false)
  const ref = useRef(null)

  useEffect(() => {
    const close = (e) => ref.current && !ref.current.contains(e.target) && setOpen(false)
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [])

  const signOut = async () => {
    await api.signout().catch(() => {})
    onUserChange(null)
    setOpen(false)
    toast('Signed out')
    navigate('/')
  }

  if (!user) {
    return (
      <div className="account">
        <a href="#/signin" className="account-btn signin-link">Sign in</a>
        <a href="#/signup" className="button-like small-btn signup-link">Sign up</a>
      </div>
    )
  }

  return (
    <div className="account" ref={ref}>
      <button type="button" className="account-btn" aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen((o) => !o)}>
        <span className="avatar" aria-hidden="true">{user.name[0]}</span>
        <span className="account-text">
          <span>{user.name}</span>
          <small>{ROLE_LABEL[user.role]}</small>
        </span>
      </button>
      {open && (
        <div className="account-menu" role="menu">
          <div className="menu-who">
            <strong>{user.name}</strong>
            <span className="muted small">{user.username}</span>
            <span className="badge unknown">{ROLE_LABEL[user.role]}</span>
          </div>
          <button type="button" className="menu-item" role="menuitem" onClick={signOut}><span>Sign out</span></button>
        </div>
      )}
    </div>
  )
}

export default function Navbar({ route, user, onUserChange, outage, setOutage, outageAvailable }) {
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
        <AccountMenu user={user} onUserChange={onUserChange} outage={outage} setOutage={setOutage} outageAvailable={outageAvailable} />
      </div>
    </nav>
  )
}
