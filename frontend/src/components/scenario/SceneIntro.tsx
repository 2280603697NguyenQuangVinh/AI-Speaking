import { useEffect, useState } from 'react';
import type { SceneIntroItem, ScenarioSummary } from '../../types/scenario';

interface SceneIntroProps {
  items: SceneIntroItem[];
  onReady: () => void;
  scenario?: ScenarioSummary | null;
}

export function SceneIntro({ items, onReady, scenario }: SceneIntroProps) {
  const [visible, setVisible] = useState<number[]>([]);
  const [canStart, setCanStart] = useState(false);

  useEffect(() => {
    items.forEach((item, i) => {
      setTimeout(() => {
        setVisible((prev) => [...prev, i]);
        if (item.action === 'enable_mic') {
          setTimeout(() => setCanStart(true), 500);
        }
        if (i === items.length - 1 && !item.action) {
          setTimeout(() => setCanStart(true), 800);
        }
      }, item.delay_ms);
    });
  }, [items]);

  const sceneType = getSceneType(scenario);
  const environment = getEnvironmentLabel(scenario);
  const aiRole = scenario?.llm_speaks_first ? 'AI mở đầu hội thoại' : 'AI lắng nghe trước';

  return (
    <div className={`scene-intro-page scene-intro-page--${sceneType}`}>
      <span className="scene-particle scene-particle--one" aria-hidden="true" />
      <span className="scene-particle scene-particle--two" aria-hidden="true" />
      <span className="scene-particle scene-particle--three" aria-hidden="true" />

      <section className="scene-intro-card" aria-labelledby="scene-intro-title">
        <div className="scene-visual" aria-hidden="true">
          <div className="scene-visual-sky" />
          <div className="scene-visual-sign">
            <span />
            <span />
          </div>
          <div className="scene-visual-main">
            <span />
            <span />
            <span />
          </div>
          <div className="scene-visual-path" />
          <div className="scene-ai-core">
            <span />
            <span />
            <span />
          </div>
        </div>

        <div className="scene-intro-content">
          <span className="scene-subtitle">会話の準備</span>
          <h1 id="scene-intro-title">{scenario?.title_vi ?? 'Chuẩn bị hội thoại'}</h1>
          <p className="scene-description">
            AI đang dựng bối cảnh và nhịp hội thoại để bạn luyện nói tự nhiên hơn.
          </p>

          <div className="scene-tags" aria-label="Thông tin tình huống">
            <span>{environment}</span>
            <span>{scenario?.level ?? 'JLPT'}</span>
            <span>{aiRole}</span>
          </div>

          <div className="scene-lines">
            {items.map((item, i) => (
              <p
                key={i}
                className={visible.includes(i) ? 'scene-line scene-line--visible' : 'scene-line'}
              >
                {item.text_vi}
              </p>
            ))}
          </div>

          <div className="scene-audio-wave" aria-hidden="true">
            <span />
            <span />
            <span />
            <span />
            <span />
          </div>

          {canStart && (
            <button
              onClick={onReady}
              className="scene-start-button"
            >
              Bắt đầu hội thoại
              <span aria-hidden="true" />
            </button>
          )}
        </div>
      </section>
    </div>
  );
}

function getSceneType(scenario?: ScenarioSummary | null) {
  if (scenario?.id === 'SC01' || scenario?.title_vi.toLowerCase().includes('hỏi đường')) return 'ask-directions';
  if (scenario?.visual_type === 'map') return 'station';
  if (scenario?.title_vi.toLowerCase().includes('order')) return 'restaurant';
  return 'cafe';
}

function getEnvironmentLabel(scenario?: ScenarioSummary | null) {
  if (scenario?.id === 'SC01' || scenario?.title_vi.toLowerCase().includes('hỏi đường')) return 'Bối cảnh hỏi đường';
  if (scenario?.visual_type === 'map') return 'Bối cảnh nhà ga';
  if (scenario?.title_vi.toLowerCase().includes('order')) return 'Bối cảnh nhà hàng';
  return 'Bối cảnh quán cà phê';
}
