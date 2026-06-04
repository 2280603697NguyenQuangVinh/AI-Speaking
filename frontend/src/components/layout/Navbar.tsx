import { Link, NavLink, useNavigate } from 'react-router-dom';
import { useAuthStore } from '../../store/authStore';

export function Navbar() {
  const { user, logout } = useAuthStore();
  const navigate = useNavigate();
  const navClass = ({ isActive }: { isActive: boolean }) =>
    `app-nav-link ${isActive ? 'app-nav-link--active' : ''}`;

  return (
    <nav className="app-navbar">
      <Link to="/" className="app-brand">
        <span className="app-brand-mark">J</span>
        <span>J-HAJIME</span>
      </Link>

      <div className="app-nav-actions">
        <NavLink to="/scenarios" className={navClass}>
          Luyện giao tiếp
        </NavLink>
        <NavLink to="/history" className={navClass}>
          Lịch sử
        </NavLink>
        {user?.isAdmin && (
          <NavLink
            to="/admin"
            className={({ isActive }) =>
              `app-nav-link app-nav-link--admin ${isActive ? 'app-nav-link--active' : ''}`
            }
          >
            Admin
          </NavLink>
        )}

        <div className="app-user-menu">
          <button
            onClick={() => navigate('/profile')}
            className="app-profile-button"
          >
            <div className="app-avatar">
              {user?.displayName?.[0]?.toUpperCase() ??
                user?.email?.[0]?.toUpperCase() ??
                '?'}
            </div>
            <span>{user?.displayName ?? user?.email}</span>
          </button>
          <button onClick={logout} className="app-logout-button">
            Đăng xuất
          </button>
        </div>
      </div>
    </nav>
  );
}
