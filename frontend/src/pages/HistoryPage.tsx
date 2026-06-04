import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Navbar } from '../components/layout/Navbar';
import { Card } from '../components/ui/Card';
import { LoadingSpinner } from '../components/ui/LoadingSpinner';
import { Button } from '../components/ui/Button';
import apiClient from '../services/apiClient';

interface HistoryItem {
  session_id: string;
  scenario_id: string;
  scenario_title_vi: string | null;
  status: string;
  overall_score: number | null;
  conversation_score: number | null;
  prosody_score: number | null;
  created_at: string;
}

export default function HistoryPage() {
  const navigate = useNavigate();
  const [items, setItems] = useState<HistoryItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiClient
      .get<HistoryItem[]>('/api/v1/users/history')
      .then((res) => setItems(res.data))
      .catch(() => setItems([]))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="min-h-screen bg-gray-50">
      <Navbar />
      <div className="max-w-2xl mx-auto px-4 py-10">
        <div className="flex items-center justify-between mb-6">
          <h1 className="text-2xl font-bold text-gray-800">Lịch sử luyện tập</h1>
          <Button onClick={() => navigate('/scenarios')}>Luyện kịch bản mới</Button>
        </div>

        <p className="text-sm text-gray-500 mb-6">
          Các phiên hội thoại theo kịch bản — bấm để xem kết quả chi tiết.
        </p>

        {loading ? (
          <div className="flex justify-center py-16">
            <LoadingSpinner size={40} />
          </div>
        ) : items.length === 0 ? (
          <Card>
            <p className="text-gray-500 text-center py-8">
              Chưa có phiên nào. Hãy bắt đầu một kịch bản hội thoại.
            </p>
          </Card>
        ) : (
          <ul className="flex flex-col gap-3">
            {items.map((item) => (
              <li key={item.session_id}>
                <Card
                  className="cursor-pointer hover:border-blue-300 transition-colors"
                  onClick={() => {
                    if (item.status === 'completed') {
                      navigate(
                        `/scenarios/${item.scenario_id}/result?session=${item.session_id}`
                      );
                    }
                  }}
                >
                  <div className="flex justify-between items-start gap-4">
                    <div>
                      <p className="font-medium text-gray-800">
                        {item.scenario_title_vi ?? item.scenario_id}
                      </p>
                      <p className="text-xs text-gray-400 mt-1">
                        {new Date(item.created_at).toLocaleString('vi-VN')}
                      </p>
                      <span
                        className={`inline-block mt-2 text-xs px-2 py-0.5 rounded ${
                          item.status === 'completed'
                            ? 'bg-green-100 text-green-700'
                            : 'bg-yellow-100 text-yellow-700'
                        }`}
                      >
                        {item.status === 'completed' ? 'Hoàn thành' : 'Đang mở'}
                      </span>
                    </div>
                    {item.overall_score != null ? (
                      <div className="text-right shrink-0">
                        <p className="text-lg font-bold text-blue-600">
                          {item.overall_score}/100
                        </p>
                        <p className="text-xs text-gray-400">
                          GT {item.conversation_score ?? '—'} · ND {item.prosody_score ?? '—'}
                        </p>
                      </div>
                    ) : (
                      <span className="text-xs text-gray-400">Chưa chấm</span>
                    )}
                  </div>
                </Card>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
