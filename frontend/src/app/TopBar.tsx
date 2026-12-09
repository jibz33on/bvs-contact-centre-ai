import { Link, NavLink, useLocation, useNavigate } from 'react-router'
import { useCase } from '../store/caseContext'
import { newDocumentCount, unseenCount } from '../store/selectors'
import { Icon } from '../ui/Icon'

export function TopBar() {
  const { state, dispatch } = useCase()
  const navigate = useNavigate()
  const onStaff = useLocation().pathname.startsWith('/staff')
  const unseen = unseenCount(state) + newDocumentCount(state)

  function restart() {
    dispatch({ type: 'reset' })
    navigate('/')
  }

  return (
    <header className="topbar">
      <Link to="/" className="logo" aria-label="Contact Centre AI, customer help centre">
        <span className="logo-mark">
          <Icon name="logo" />
        </span>
        <span>Contact Centre AI</span>
      </Link>

      <nav className="view-switch" aria-label="Switch view">
        <NavLink to="/" end className={() => (onStaff ? '' : 'on')}>
          Customer
        </NavLink>
        <NavLink to="/staff" className={() => (onStaff ? 'on' : '')}>
          Staff console
          {!onStaff && unseen > 0 && <span className="badge">{unseen} new</span>}
        </NavLink>
      </nav>

      <button type="button" className="btn btn-quiet topbar-restart" onClick={restart} aria-label="Restart demo">
        <Icon name="restart" size={16} />
        <span>Restart demo</span>
      </button>
    </header>
  )
}
