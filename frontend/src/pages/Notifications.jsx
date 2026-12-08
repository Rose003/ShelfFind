import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { navigate } from '../lib/router.js'
import { EmptyState, ErrorState, Spinner, formatDate, toast } from '../components/ui.jsx'

export default function Notifications({ refreshUser }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const load = () => { setError(null); api.notifications().then(setData).catch(setError) }
  useEffect(load, [])

  const setRead = async (n, isRead) => {
    try {
      await api.setRead(n.id, isRead)
      load()
      refreshUser()
    } catch (e) { toast(e.message, 'err') }
  }
  const open = async (n) => {
    if (!n.is_read) await api.setRead(n.id, true).catch(() => {})
    refreshUser()
    navigate(`/requests/${n.request_reference}`)
  }
  const readAll = async () => { await api.readAll().catch(() => {}); load(); refreshUser() }

  return (
    <section className="section">
      <div className="section-head">
        <div>
          <p className="eyebrow">Updates</p>
          <h2>Notifications</h2>
        </div>
        {data?.unread > 0 && <button type="button" className="secondary" onClick={readAll}>Mark all as read</button>}
      </div>
      {error && <ErrorState error={error} onRetry={load} />}
      {!data && !error && <Spinner />}
      {data?.items.length === 0 && (
        <EmptyState art="inbox" title="You're all caught up">
          You'll be notified here when one of your availability requests is reviewed.
        </EmptyState>
      )}
      <div className="notif-list">
        {data?.items.map((n) => (
          <article key={n.id} className={`notif-card ${n.is_read ? 'read' : 'unread'}`}>
            {!n.is_read && <span className="unread-dot" aria-label="Unread" />}
            <div className="notif-body">
              <p>{n.message}</p>
              <p className="muted small">{formatDate(n.created_at)} · <code>{n.request_reference}</code></p>
            </div>
            <div className="notif-actions">
              <button type="button" onClick={() => open(n)}>View request</button>
              <button type="button" className="link" onClick={() => setRead(n, !n.is_read)}>{n.is_read ? 'Mark as unread' : 'Mark as read'}</button>
            </div>
          </article>
        ))}
      </div>
    </section>
  )
}
