import { useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { useAuthStore } from '../../store/authStore';
import { Input } from '../../components/ui/Input';
import { Button } from '../../components/ui/Button';
import { showToast } from '../../components/ui/Toast';
import jpImage from '../../assets/JP.jpg';

export default function RegisterPage() {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [jlptLevel, setJlptLevel] = useState('N5');
  const [loading, setLoading] = useState(false);
  const { register } = useAuthStore();
  const navigate = useNavigate();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!email || !password) return;
    setLoading(true);
    try {
      await register(email, password, displayName || undefined, jlptLevel);
      navigate('/');
    } catch {
      showToast('Đăng ký thất bại. Email có thể đã tồn tại.', 'error');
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
                  Tạo tài khoản
                  <br />
                  luyện nói
                </h1>
              </div>

              <form onSubmit={handleSubmit} className="auth-form">
                <div className="form-inputs">
                  <div className="form-group">
                    <Input
                      type="text"
                      value={displayName}
                      onChange={(e) => setDisplayName(e.target.value)}
                      placeholder="Tên hiển thị"
                    />
                  </div>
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
                      minLength={6}
                    />
                  </div>
                  <div className="form-group jlpt-group">
                    <label className="field-label" htmlFor="jlptLevel">JLPT</label>
                    <select
                      id="jlptLevel"
                      value={jlptLevel}
                      onChange={(e) => setJlptLevel(e.target.value)}
                    >
                      <option value="N5">N5</option>
                      <option value="N4">N4</option>
                    </select>
                  </div>
                </div>
                <Button type="submit" loading={loading} size="lg" className="auth-submit-btn">
                  Đăng ký
                </Button>
              </form>

              <div className="auth-toggle">
                <span>Đã có tài khoản?</span>
                <Link to="/login" className="toggle-btn">Đăng nhập</Link>
              </div>
            </div>
          </section>

          <aside className="auth-image-section signup-mode">
            <div className="japanese-image-container">
              <img src={jpImage} alt="Japanese street scene" className="japanese-image" />
            </div>
          </aside>
        </div>
      </div>
    </div>
  );
}
