import { EmptyState, Spinner } from '../components/ui.jsx'

const NEEDS = { contributor: 'a contributor account', reviewer: 'a reviewer account' }

/** Friendly gate in the UI. The API enforces the same rules on the server. */
export default function RoleGate({ user, ready, roles, requestSignIn, children }) {
  if (!ready) return <Spinner />
  if (!user) {
    return (
      <EmptyState art="lock" title="Sign in to continue"
        action={<button type="button" onClick={requestSignIn}>Choose a demo account</button>}>
        This page shows information for your account.
      </EmptyState>
    )
  }
  if (!roles.includes(user.role)) {
    const need = NEEDS[roles[0]] || 'a different account'
    return (
      <EmptyState art="lock" title="This area isn't available for your account"
        action={<button type="button" onClick={requestSignIn}>Switch account</button>}>
        It's for {need}.
      </EmptyState>
    )
  }
  return children
}
