import { useNavigate } from 'react-router-dom';
import { useEffect, useRef, useState } from 'react';
import { Navbar } from '../components/layout/Navbar';
import { useAuthStore } from '../store/authStore';
import { authService } from '../services/authService';

export default function HomePage() {
  const { user, setUser } = useAuthStore();
  const navigate = useNavigate();
  const [preparing, setPreparing] = useState(false);
  const navigateTimer = useRef<number | null>(null);

  useEffect(() => {
    if (!user) {
      authService.me().then(setUser).catch(() => {});
    }
  }, [user, setUser]);

  useEffect(() => {
    return () => {
      if (navigateTimer.current) window.clearTimeout(navigateTimer.current);
    };
  }, []);

  const startScenario = () => {
    setPreparing(true);
    navigateTimer.current = window.setTimeout(() => {
      navigate('/scenarios');
    }, 500);
  };

  return (
    <div className="home-page">
      <Navbar />
      {preparing && <LessonPreparingOverlay />}

      <main className="home-main">
        <span className="home-petal home-petal--one" aria-hidden="true" />
        <span className="home-petal home-petal--two" aria-hidden="true" />
        <span className="home-petal home-petal--three" aria-hidden="true" />

        <section className="home-hero" aria-labelledby="home-title">
          <div className="home-hero-badge">
            <span>Luyện nói</span>
            <strong>JLPT N5–N4</strong>
          </div>
          <h1 id="home-title">
            Xin chào, {user?.displayName ?? user?.email ?? 'bạn'}!
          </h1>
          <p>
            Chọn một kịch bản hội thoại, nói chuyện với AI theo vai trò thực tế.
            Mỗi lượt nói được đánh giá giao tiếp và ngữ điệu trong ngữ cảnh.
          </p>
        </section>

        <section className="home-feature-grid" aria-label="Luyện giao tiếp">
          <button
            onClick={startScenario}
            className="home-feature-card home-feature-card--green home-feature-card--primary"
          >
            <span className="home-feature-kana">会話</span>
            <div className="home-feature-icon">
              <span className="home-custom-icon home-custom-icon--scenario" aria-hidden="true">
                <span />
                <span />
                <span />
              </span>
            </div>
            <h2>Luyện giao tiếp</h2>
            <p>
              Hỏi đường, chỉ đường, nhận order, gọi món — AI đóng vai đối thoại,
              chấm điểm theo từng lượt và tổng kết phiên.
            </p>
            <span className="home-feature-action">Chọn kịch bản →</span>
          </button>

          <button
            onClick={() => navigate('/history')}
            className="home-feature-card home-feature-card--blue"
          >
            <span className="home-feature-kana">履歴</span>
            <h2>Lịch sử luyện tập</h2>
            <p>Xem các phiên và bản ghi âm gần đây.</p>
            <span className="home-feature-action">Xem lịch sử →</span>
          </button>

          <button
            onClick={() => navigate('/profile')}
            className="home-feature-card home-feature-card--pink"
          >
            <span className="home-feature-kana">プロフィール</span>
            <h2>Hồ sơ</h2>
            <p>Cập nhật trình độ JLPT và thông tin tài khoản.</p>
            <span className="home-feature-action">Mở hồ sơ →</span>
          </button>
        </section>
      </main>
    </div>
  );
}

function LessonPreparingOverlay() {
  return (
    <div className="lesson-preparing" role="status" aria-live="polite">
      <div className="lesson-preparing-card">
        <div className="lesson-preparing-mark">AI</div>
        <div className="lesson-wave" aria-hidden="true">
          <span />
          <span />
          <span />
          <span />
          <span />
        </div>
        <p className="lesson-preparing-kana">Đang chuẩn bị</p>
        <h2>AI đang chuẩn bị phiên hội thoại</h2>
        <p>Đang mở danh sách kịch bản...</p>
      </div>
    </div>
  );
}
