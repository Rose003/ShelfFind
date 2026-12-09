import { EmptyState, Spinner } from '../components/ui.jsx'

const NEEDS = { contributor: 'contributor accounts', reviewer: 'reviewer accounts' }
const ROLE_NAME = { requester: 'Reader', contributor: 'Contributor', reviewer: 'Reviewer' }

/** Friendly gate in the UI. The API enforces the same rules on the server. */
export default function RoleGate({ user, ready, roles, requestSignIn, children }) {
  if (!ready) return <Spinner />
  if (!user) {
    return (
      <EmptyState art="lock" title="Sign in to continue"
        action={<button type="button" onClick={requestSignIn}>Sign in</button>}>
        This page shows information for your account. New here? <a href="#/signup">Create an account</a>.
      </EmptyState>
    )
  }
  if (!roles.includes(user.role)) {
    const need = NEEDS[roles[0]] || 'a different account'
    return (
      <EmptyState art="lock" title="This area isn't available for your account">
        It's for {need}. Your account is a {ROLE_NAME[user.role] || user.role} account.
      </EmptyState>
    )
  }
  return children
}
