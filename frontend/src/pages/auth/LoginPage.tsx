import { useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { useAuthStore } from '../../store/authStore';
import { Input } from '../../components/ui/Input';
import { Button } from '../../components/ui/Button';
import { showToast } from '../../components/ui/Toast';
import jpImage from '../../assets/JP.jpg';

export default function LoginPage() {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const { login } = useAuthStore();
  const navigate = useNavigate();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!email || !password) return;
    setLoading(true);
    try {
      await login(email, password);
      navigate('/');
    } catch {
      showToast('Sai email hoặc mật khẩu', 'error');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-container">
      <div className="auth-background" />
      <div className="auth-centered-card">
        <div className="auth-card-content">
          <section className="auth-form-section">
            <div className="auth-form-container">
              <div className="auth-brand-header">
                <h2 className="brand-name">J-HAJIME</h2>
                <h1 className="main-title">
                  Bắt đầu
                  <br />
                  luyện nói hôm nay
                </h1>
              </div>

              <form onSubmit={handleSubmit} className="auth-form">
                <div className="form-inputs">
                  <div className="form-group">
                    <Input
                      type="email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="Email"
                      required
                    />
                  </div>
                  <div className="form-group">
                    <Input
                      type="password"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="Mật khẩu"
                      required
                    />
                  </div>
                </div>
                <Button type="submit" loading={loading} size="lg" className="auth-submit-btn">
                  Đăng nhập
                </Button>
              </form>

              <div className="auth-toggle">
                <span>Chưa có tài khoản?</span>
                <Link to="/register" className="toggle-btn">Đăng ký</Link>
              </div>
            </div>
          </section>

          <aside className="auth-image-section">
            <div className="japanese-image-container">
              <img src={jpImage} alt="Japanese street scene" className="japanese-image" />
            </div>
          </aside>
        </div>
      </div>
    </div>
  );
}
