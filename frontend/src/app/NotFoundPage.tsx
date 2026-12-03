import { Link } from 'react-router'

export function NotFoundPage() {
  return (
    <div className="not-found">
      <h1>Page not found</h1>
      <p className="muted">This link does not match any page in the demo.</p>
      <p>
        <Link to="/">Customer portal</Link> · <Link to="/staff">Staff console</Link>
      </p>
    </div>
  )
}
