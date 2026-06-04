import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Navbar } from '../../components/layout/Navbar';
import { scenarioService } from '../../services/scenarioService';
import { showToast } from '../../components/ui/Toast';
import type { ScenarioSummary } from '../../types/scenario';

const GROUP_LABEL: Record<string, string> = {
  A: 'Nhận thông tin',
  B: 'Cung cấp thông tin',
};

const GROUP_KANA: Record<string, string> = {
  A: 'Lắng nghe và phản hồi',
  B: 'Chủ động cung cấp thông tin',
};

const CARD_ICONS = {
  chat: '💬',
  cafe: '☕',
  restaurant: '🍽️',
};

export default function ScenarioSelectPage() {
  const [scenarios, setScenarios] = useState<ScenarioSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [preparingScenario, setPreparingScenario] = useState<ScenarioSummary | null>(null);
  const navigate = useNavigate();
  const navigateTimer = useRef<number | null>(null);

  useEffect(() => {
    scenarioService.list()
      .then(setScenarios)
      .catch(() => showToast('Không tải được danh sách kịch bản', 'error'))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    return () => {
      if (navigateTimer.current) window.clearTimeout(navigateTimer.current);
    };
  }, []);

  const handleScenarioClick = (scenario: ScenarioSummary) => {
    setPreparingScenario(scenario);
    navigateTimer.current = window.setTimeout(() => {
      navigate(`/scenarios/${scenario.id}/play`);
    }, 760);
  };

  const grouped = scenarios.reduce<Record<string, ScenarioSummary[]>>((acc, s) => {
    (acc[s.group] ??= []).push(s);
    return acc;
  }, {});

  return (
    <div className="scenario-page">
      <Navbar />
      {preparingScenario && <ScenarioPreparingOverlay scenario={preparingScenario} />}

      <main className="scenario-main">
        <span className="scenario-deco scenario-deco--one" aria-hidden="true" />
        <span className="scenario-deco scenario-deco--two" aria-hidden="true" />
        <span className="scenario-deco scenario-deco--three" aria-hidden="true" />

        <section className="scenario-hero" aria-labelledby="scenario-title">
          <div className="scenario-hero-copy">
            <span className="scenario-eyebrow">Phòng luyện hội thoại cùng AI</span>
            <h1 id="scenario-title">Luyện giao tiếp theo kịch bản</h1>
            <p>
              Bước vào các tình huống hội thoại quen thuộc tại Nhật. Chọn một cảnh,
              nói tự nhiên, và để AI cùng bạn luyện phản xạ giao tiếp.
            </p>
          </div>
          <div className="scenario-hero-visual" aria-hidden="true">
            <div className="scenario-orb scenario-orb--pink" />
            <div className="scenario-orb scenario-orb--blue" />
            <div className="scenario-studio-card">
              <span className="scenario-studio-kana">Sẵn sàng luyện nói</span>
              <div className="scenario-studio-bubble scenario-studio-bubble--ai">AI</div>
              <div className="scenario-studio-wave">
                <span />
                <span />
                <span />
                <span />
              </div>
              <p>Hội thoại đã sẵn sàng</p>
            </div>
          </div>
        </section>

        {loading ? (
          <ScenarioListLoading />
        ) : (
          Object.entries(grouped).map(([group, items]) => (
            <section key={group} className="scenario-section">
              <div className="scenario-section-heading">
                <span>{GROUP_KANA[group] ?? 'Luyện hội thoại'}</span>
                <h2>{GROUP_LABEL[group] ?? `Nhóm ${group}`}</h2>
              </div>
              <div className="scenario-grid">
                {items.map((s) => (
                  <button
                    key={s.id}
                    onClick={() => handleScenarioClick(s)}
                    className={`scenario-card ${getScenarioClass(s)}`}
                  >
                    <div className="scenario-card-scene" aria-hidden="true">
                      <ScenarioCardIcon scenario={s} />
                      <span className="scenario-card-kana">{getScenarioKana(s)}</span>
                    </div>
                    <div className="scenario-card-top">
                      <div className="scenario-card-tags">
                        <span>{s.level}</span>
                        {s.timer_seconds && (
                          <span>
                            {s.timer_seconds}s
                          </span>
                        )}
                      </div>
                    </div>
                    <div className="scenario-card-body">
                      <h3>{s.title_vi}</h3>
                      <p>
                        {s.llm_speaks_first ? 'AI nói trước' : 'Bạn nói trước'}
                      </p>
                    </div>
                    <span className="scenario-card-cta">
                      Bắt đầu hội thoại →
                    </span>
                  </button>
                ))}
              </div>
            </section>
          ))
        )}
      </main>
    </div>
  );
}

function getScenarioClass(s: ScenarioSummary) {
  if (s.visual_type === 'map') return 'scenario-card--station';
  if (s.group === 'A') return 'scenario-card--restaurant';
  return 'scenario-card--cafe';
}

function isDirectionScenario(s: ScenarioSummary) {
  return s.id === 'SC02' || s.title_vi.toLowerCase().includes('chỉ đường');
}

function getScenarioIcon(s: ScenarioSummary) {
  if (s.title_vi.toLowerCase().includes('order')) return CARD_ICONS.restaurant;
  if (s.visual_type === 'menu') return CARD_ICONS.cafe;
  return CARD_ICONS.chat;
}

function getScenarioIconType(s: ScenarioSummary) {
  if (isDirectionScenario(s)) return 'route';
  if (s.title_vi.toLowerCase().includes('order')) return 'restaurant';
  if (s.visual_type === 'menu') return 'cafe';
  return 'chat';
}

function getScenarioKana(s: ScenarioSummary) {
  if (s.visual_type === 'map') return 'Nhà ga';
  if (s.title_vi.toLowerCase().includes('order')) return 'Nhà hàng';
  return 'Quán cà phê';
}

function ScenarioListLoading() {
  return (
    <div className="scenario-list-loading" role="status" aria-live="polite">
      <div className="lesson-wave" aria-hidden="true">
        <span />
        <span />
        <span />
        <span />
        <span />
      </div>
      <p>Đang tải các kịch bản hội thoại...</p>
    </div>
  );
}

function ScenarioPreparingOverlay({ scenario }: { scenario: ScenarioSummary }) {
  return (
    <div className="scenario-preparing" role="status" aria-live="polite">
      <div className={`scenario-preparing-card ${getScenarioClass(scenario)}`}>
        <span className="scenario-preparing-kana">Đang chuẩn bị hội thoại</span>
        <div className="scenario-preparing-icon">
          <ScenarioCardIcon scenario={scenario} />
        </div>
        <div className="lesson-wave" aria-hidden="true">
          <span />
          <span />
          <span />
          <span />
          <span />
        </div>
        <h2>Đang chuẩn bị hội thoại...</h2>
        <p>
          AI đang mở cảnh “{scenario.title_vi}” để bạn bắt đầu luyện nói.
        </p>
      </div>
    </div>
  );
}

function ScenarioCardIcon({ scenario }: { scenario: ScenarioSummary }) {
  if (!isDirectionScenario(scenario)) {
    return (
      <span className="scenario-card-icon scenario-card-icon--emoji" aria-hidden="true">
        {getScenarioIcon(scenario)}
      </span>
    );
  }

  const type = getScenarioIconType(scenario);

  return (
    <span className={`scenario-card-icon scenario-card-icon--${type}`} aria-hidden="true">
      <span />
      <span />
      <span />
      <span />
    </span>
  );
}
