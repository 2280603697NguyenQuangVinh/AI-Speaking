import type { RuntimeDisplay } from '../../types/scenario';

interface ScenarioVisualProps {
  runtimeDisplay: RuntimeDisplay;
  scenarioId: string;
}

const STATIC_BASE = (import.meta.env.VITE_API_BASE_URL as string) + '/static/';

export function ScenarioVisual({ runtimeDisplay }: ScenarioVisualProps) {
  const { user_destination, user_starting_point, user_order, map_image, menu_image } = runtimeDisplay;

  // KC1: user asks for directions — has destination, no map
  if (user_destination != null) {
    return (
      <div className="scene-briefing-card scene-briefing-card--station">
        <div className="scene-briefing-item">
          <span className="scene-briefing-label">
            <span className="scene-briefing-icon scene-briefing-icon--pin" aria-hidden="true" />
            Vị trí của bạn
          </span>
          <p>Bạn đang đứng trước:</p>
          <strong>{user_starting_point ?? '—'}</strong>
        </div>
        <div className="scene-briefing-item">
          <span className="scene-briefing-label">
            <span className="scene-briefing-icon scene-briefing-icon--target" aria-hidden="true" />
            Mục tiêu
          </span>
          <p>Bạn muốn đến:</p>
          <strong>{user_destination}</strong>
        </div>
        <div className="scene-briefing-task">
          <span className="scene-briefing-icon scene-briefing-icon--chat" aria-hidden="true" />
          <p>Hãy hỏi người địa phương!</p>
        </div>
      </div>
    );
  }

  // KC2: user gives directions — has map image + starting point, no destination shown
  if (map_image != null) {
    return (
      <div className="scene-briefing-card scene-briefing-card--map">
        {user_starting_point && (
          <div className="scene-briefing-item scene-briefing-item--compact">
            <span className="scene-briefing-label">
              <span className="scene-briefing-icon scene-briefing-icon--pin" aria-hidden="true" />
              Bạn đang đứng ở
            </span>
            <strong>{user_starting_point}</strong>
          </div>
        )}
        <div className="scene-briefing-image">
          <img
            src={STATIC_BASE + map_image}
            alt="Bản đồ khu vực"
            className="w-full object-contain"
            onError={(e) => {
              (e.target as HTMLImageElement).style.display = 'none';
            }}
          />
        </div>
      </div>
    );
  }

  // KC4: user orders — has menu image + target order
  if (menu_image != null && user_order != null) {
    return (
      <div className="scene-briefing-card scene-briefing-card--cafe">
        <div className="scene-briefing-item">
          <span className="scene-briefing-label">
            <span className="scene-briefing-icon scene-briefing-icon--cup" aria-hidden="true" />
            Hôm nay bạn muốn gọi
          </span>
          <strong>{user_order}</strong>
        </div>
        <div className="scene-briefing-image">
          <img
            src={STATIC_BASE + menu_image}
            alt="Menu"
            className="w-full object-contain"
            onError={(e) => {
              (e.target as HTMLImageElement).style.display = 'none';
            }}
          />
        </div>
      </div>
    );
  }

  // KC3: user is waiter — show menu image only, hide LLM's order
  if (menu_image != null) {
    return (
      <div className="scene-briefing-card scene-briefing-card--restaurant">
        <div className="scene-briefing-image">
          <img
            src={STATIC_BASE + menu_image}
            alt="Menu"
            className="w-full object-contain"
            onError={(e) => {
              (e.target as HTMLImageElement).style.display = 'none';
            }}
          />
        </div>
      </div>
    );
  }

  // Fallback
  return (
    <div className="scene-briefing-card scene-briefing-card--empty">
      <p>Không có thông tin hiển thị</p>
    </div>
  );
}
