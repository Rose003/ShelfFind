import { Component, StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App.jsx'
import './index.css'

// Show a readable message instead of a blank page if something unexpected breaks.
class ErrorBoundary extends Component {
  state = { error: null }
  static getDerivedStateFromError(error) { return { error } }
  componentDidCatch(error, info) { console.error('App crashed:', error, info) }
  render() {
    if (!this.state.error) return this.props.children
    return (
      <main style={{ maxWidth: 640, margin: '80px auto', padding: 20, fontFamily: 'system-ui, sans-serif' }}>
        <h1 style={{ fontFamily: 'Georgia, serif' }}>Something went wrong</h1>
        <p>The page hit an unexpected error. Reloading usually fixes it.</p>
        <pre style={{ whiteSpace: 'pre-wrap', background: '#f3f0ea', padding: 12, borderRadius: 8 }}>{String(this.state.error?.message || this.state.error)}</pre>
        <button type="button" onClick={() => { try { sessionStorage.clear() } catch { /* ignore */ } window.location.reload() }}>Reload</button>
      </main>
    )
  }
}

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <ErrorBoundary>
      <App />
    </ErrorBoundary>
  </StrictMode>,
)
