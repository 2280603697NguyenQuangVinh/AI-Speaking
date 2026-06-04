import { Navigate } from 'react-router-dom';
import { useAuthStore } from '../../store/authStore';
import type { ReactNode } from 'react';

export function AdminRoute({ children }: { children: ReactNode }) {
  const { isAuthenticated, user } = useAuthStore();

  if (!isAuthenticated) return <Navigate to="/login" replace />;
  if (!user?.isAdmin) {
    return (
      <div className="min-h-screen bg-gray-50 flex items-center justify-center">
        <div className="text-center">
          <div className="text-5xl mb-4">🚫</div>
          <h1 className="text-xl font-bold text-gray-700 mb-2">Không có quyền truy cập</h1>
          <p className="text-gray-500 text-sm mb-6">Trang này chỉ dành cho Admin.</p>
          <a href="/" className="text-blue-600 hover:underline text-sm">← Về trang chính</a>
        </div>
      </div>
    );
  }

  return <>{children}</>;
}
