import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { navigate } from '../lib/router.js'
import { load, save } from '../lib/storage.js'
import { toast } from '../components/ui.jsx'

const ROLES = [
  ['requester', 'Reader', 'Find books and ask for availability to be checked.'],
  ['contributor', 'Contributor', 'Check libraries and report what you find.'],
  ['reviewer', 'Reviewer', 'Approve or reject reports. Needs an access code.'],
]

function Field({ id, label, error, ...props }) {
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input id={id} aria-invalid={!!error} aria-describedby={error ? `${id}-err` : undefined} {...props} />
      {error && <p className="field-error" id={`${id}-err`}>{error}</p>}
    </div>
  )
}

export default function Auth({ mode, user, onUserChange, reviewerSignupEnabled }) {
  const isSignup = mode === 'signup'
  const [form, setForm] = useState({ name: '', email: '', password: '', confirm: '', role: 'requester', access_code: '' })
  const [errors, setErrors] = useState({})
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  useEffect(() => { if (user) navigate(load('returnTo', '/') || '/') }, [user])

  const finish = (u, msg) => {
    onUserChange(u)
    toast(msg)
    const to = load('returnTo', '/') || '/'
    save('returnTo', null)
    navigate(to)
  }

  const submit = async (e) => {
    e.preventDefault()
    const errs = {}
    if (isSignup && form.name.trim().length < 2) errs.name = 'Enter your name.'
    if (!/^\S+@\S+\.\S+$/.test(form.email.trim())) errs.email = 'Enter a valid email address.'
    if (form.password.length < (isSignup ? 8 : 1)) errs.password = isSignup ? 'Use at least 8 characters.' : 'Enter your password.'
    if (isSignup && form.password !== form.confirm) errs.confirm = "The passwords don't match."
    if (isSignup && form.role === 'reviewer' && !form.access_code.trim()) errs.access_code = 'Enter the reviewer access code.'
    setErrors(errs)
    if (Object.keys(errs).length) return
    setBusy(true)
    try {
      if (isSignup) {
        const { user: u } = await api.signup({ name: form.name.trim(), email: form.email.trim(), password: form.password, role: form.role, access_code: form.access_code.trim() })
        finish(u, `Welcome, ${u.name.split(' ')[0]}! Your account is ready.`)
      } else {
        const { user: u } = await api.signin(form.email.trim(), form.password)
        finish(u, `Signed in as ${u.name}`)
      }
    } catch (err) {
      const f = err.data?.fields
      if (f && typeof f === 'object') {
        const mapped = {}
        Object.entries(f).forEach(([k, v]) => { mapped[k === 'non_field_errors' ? 'form' : k] = [].concat(v).join(' ') })
        setErrors(mapped)
      } else {
        setErrors({ form: err.status === 429 ? 'Too many attempts. Please wait a minute and try again.' : err.message })
      }
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="section auth-wrap">
      <form className="auth-card" onSubmit={submit} noValidate>
        <p className="eyebrow">{isSignup ? 'Join ShelfFinder' : 'Welcome back'}</p>
        <h2>{isSignup ? 'Create your account' : 'Sign in'}</h2>
        {errors.form && <p className="error" role="alert">{errors.form}</p>}

        {isSignup && <Field id="name" label="Full name" autoComplete="name" value={form.name} onChange={set('name')} error={errors.name} />}
        <Field id="email" label="Email" type="email" autoComplete="email" inputMode="email" value={form.email} onChange={set('email')} error={errors.email} />
        <Field id="password" label="Password" type="password" autoComplete={isSignup ? 'new-password' : 'current-password'}
          value={form.password} onChange={set('password')} error={errors.password} />
        {isSignup && <Field id="confirm" label="Confirm password" type="password" autoComplete="new-password" value={form.confirm} onChange={set('confirm')} error={errors.confirm} />}

        {isSignup && (
          <fieldset className="roles">
            <legend>I want to join as</legend>
            {ROLES.filter(([r]) => r !== 'reviewer' || reviewerSignupEnabled).map(([value, label, hint]) => (
              <label key={value} className={`role-option ${form.role === value ? 'on' : ''}`}>
                <input type="radio" name="role" value={value} checked={form.role === value} onChange={set('role')} />
                <span><strong>{label}</strong><small>{hint}</small></span>
              </label>
            ))}
            {errors.role && <p className="field-error">{errors.role}</p>}
          </fieldset>
        )}
        {isSignup && form.role === 'reviewer' && (
          <Field id="access_code" label="Reviewer access code" autoComplete="off" value={form.access_code} onChange={set('access_code')} error={errors.access_code} />
        )}

        <button type="submit" className="full" disabled={busy}>{busy ? 'Please wait…' : isSignup ? 'Create account' : 'Sign in'}</button>
        <p className="muted small center-text">
          {isSignup ? <>Already have an account? <a href="#/signin">Sign in</a></> : <>New to ShelfFinder? <a href="#/signup">Create an account</a></>}
        </p>
      </form>
    </section>
  )
}
