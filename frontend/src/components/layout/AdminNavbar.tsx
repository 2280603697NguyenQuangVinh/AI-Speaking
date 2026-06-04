import { Link, useNavigate } from 'react-router-dom';
import { useAuthStore } from '../../store/authStore';

export function AdminNavbar() {
  const { user, logout } = useAuthStore();
  const navigate = useNavigate();

  return (
    <nav className="bg-gray-900 border-b border-gray-700 px-4 py-3 flex items-center justify-between sticky top-0 z-40">
      <div className="flex items-center gap-6">
        <Link to="/admin" className="text-lg font-bold text-white flex items-center gap-2">
          ⚙️ Admin Panel
        </Link>
        <div className="flex items-center gap-4 text-sm">
          <Link to="/admin" className="text-gray-300 hover:text-white transition-colors">
            Dashboard
          </Link>
          <Link to="/" className="text-gray-400 hover:text-gray-200 transition-colors text-xs">
            ← Về trang chính
          </Link>
        </div>
      </div>

      <div className="flex items-center gap-3 text-sm">
        <button
          onClick={() => navigate('/profile')}
          className="flex items-center gap-1.5 text-gray-300 hover:text-white transition-colors"
        >
          <div className="w-7 h-7 rounded-full bg-red-700 flex items-center justify-center text-white font-bold text-xs">
            {user?.displayName?.[0]?.toUpperCase() ?? user?.email?.[0]?.toUpperCase() ?? 'A'}
          </div>
          <span className="hidden sm:block text-gray-300">{user?.displayName ?? user?.email}</span>
          <span className="ml-1 text-xs bg-red-700 text-white px-1.5 py-0.5 rounded">Admin</span>
        </button>
        <button
          onClick={logout}
          className="text-gray-500 hover:text-red-400 transition-colors px-2 py-1 text-xs"
        >
          Đăng xuất
        </button>
      </div>
    </nav>
  );
}
