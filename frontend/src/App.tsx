import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { Suspense, lazy, useEffect } from 'react';
import { ProtectedRoute } from './components/layout/ProtectedRoute';
import { AdminRoute } from './components/layout/AdminRoute';
import { ToastContainer } from './components/ui/Toast';
import { useAuthStore } from './store/authStore';

const LoginPage          = lazy(() => import('./pages/auth/LoginPage'));
const RegisterPage       = lazy(() => import('./pages/auth/RegisterPage'));
const ChangePasswordPage = lazy(() => import('./pages/auth/ChangePasswordPage'));
const HomePage           = lazy(() => import('./pages/HomePage'));
const ScenarioSelectPage = lazy(() => import('./pages/scenario/ScenarioSelectPage'));
const ScenarioPlayPage   = lazy(() => import('./pages/scenario/ScenarioPlayPage'));
const ScenarioResultPage = lazy(() => import('./pages/scenario/ScenarioResultPage'));
const HistoryPage        = lazy(() => import('./pages/HistoryPage'));
const ProfilePage        = lazy(() => import('./pages/ProfilePage'));
const AdminDashboardPage   = lazy(() => import('./pages/admin/AdminDashboardPage'));
const MLVisualizationPage  = lazy(() => import('./pages/admin/MLVisualizationPage'));

function PageLoader() {
  return (
    <div className="lesson-preparing lesson-preparing--page" role="status" aria-live="polite">
      <div className="lesson-preparing-card">
        <div className="lesson-preparing-mark">AI</div>
        <div className="lesson-wave" aria-hidden="true">
          <span />
          <span />
          <span />
          <span />
          <span />
        </div>
        <p className="lesson-preparing-kana">Đang tải</p>
        <h2>AI đang chuẩn bị bài luyện</h2>
        <p>Đang tải nội dung luyện nói tiếng Nhật...</p>
      </div>
    </div>
  );
}

export default function App() {
  const { initFromStorage, isInitialized } = useAuthStore();

  useEffect(() => {
    initFromStorage();
  }, [initFromStorage]);

  if (!isInitialized) return <PageLoader />;

  return (
    <BrowserRouter>
      <Suspense fallback={<PageLoader />}>
        <Routes>
          {/* Public */}
          <Route path="/login"    element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />

          {/* Protected */}
          <Route path="/" element={<ProtectedRoute><HomePage /></ProtectedRoute>} />
          <Route path="/scenarios" element={<ProtectedRoute><ScenarioSelectPage /></ProtectedRoute>} />
          <Route path="/scenarios/:id/play" element={<ProtectedRoute><ScenarioPlayPage /></ProtectedRoute>} />
          <Route path="/scenarios/:id/result" element={<ProtectedRoute><ScenarioResultPage /></ProtectedRoute>} />
          <Route path="/history" element={<ProtectedRoute><HistoryPage /></ProtectedRoute>} />
          <Route path="/practice/word" element={<Navigate to="/scenarios" replace />} />
          <Route path="/practice/sentence" element={<Navigate to="/scenarios" replace />} />
          <Route path="/profile" element={<ProtectedRoute><ProfilePage /></ProtectedRoute>} />
          <Route path="/profile/change-password" element={<ProtectedRoute><ChangePasswordPage /></ProtectedRoute>} />
          <Route path="/admin" element={<AdminRoute><AdminDashboardPage /></AdminRoute>} />
          <Route path="/admin/ml" element={<AdminRoute><MLVisualizationPage /></AdminRoute>} />

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
      <ToastContainer />
    </BrowserRouter>
  );
}
