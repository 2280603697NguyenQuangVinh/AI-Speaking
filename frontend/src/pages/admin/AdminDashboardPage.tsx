import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { AdminNavbar } from '../../components/layout/AdminNavbar';
import { Card } from '../../components/ui/Card';
import { Button } from '../../components/ui/Button';
import { LoadingSpinner } from '../../components/ui/LoadingSpinner';
import { showToast } from '../../components/ui/Toast';
import { adminService, type AdminStats, type ModelRegistryItem, type AdminUser } from '../../services/adminService';

const MODEL_DESCRIPTIONS: Record<string, string> = {
  prosody_mlp:
    'Model hồi quy đánh giá ngữ điệu câu thường (statement). Input: Wav2Vec2 embeddings (1024 chiều) + 4 acoustic features. Metric: Pearson r (tương quan), không phải accuracy phân loại.',
  accent_xgb:
    'Model phân loại pitch accent từ đơn — ĐÃ BỎ. 99.9% do data leakage từ synthetic training data, không phản ánh thực tế.',
  accent_cnn:
    'CNN phân loại pitch accent từ đơn — ĐÃ BỎ. 26.4% trên real held-out test set.',
  sentence_bilstm:
    'Bi-LSTM phân loại intonation câu đơn standalone — ĐÃ BỎ. 50% accuracy do label noise từ text-based annotation.',
};

export default function AdminDashboardPage() {
  const navigate = useNavigate();
  const [stats, setStats] = useState<AdminStats | null>(null);
  const [models, setModels] = useState<ModelRegistryItem[]>([]);
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [loading, setLoading] = useState(true);
  const [retraining, setRetraining] = useState(false);
  const [confirmRetrain, setConfirmRetrain] = useState(false);

  useEffect(() => {
    Promise.all([
      adminService.getStats(),
      adminService.getModelRegistry(),
      adminService.getUsers(20),
    ]).then(([s, m, u]) => {
      setStats(s);
      setModels(m);
      setUsers(u);
    }).catch(() => showToast('Không tải được dữ liệu admin', 'error'))
      .finally(() => setLoading(false));
  }, []);

  const handleRetrain = async () => {
    if (!confirmRetrain) {
      setConfirmRetrain(true);
      return;
    }
    setConfirmRetrain(false);
    setRetraining(true);
    try {
      const res = await adminService.triggerRetrain();
      showToast(`Đã bắt đầu retrain — ${res.samples_available} samples`, 'success');
    } catch {
      showToast('Retrain thất bại', 'error');
    } finally {
      setRetraining(false);
    }
  };

  if (loading) return (
    <div className="min-h-screen bg-gray-50">
      <AdminNavbar />
      <div className="flex justify-center py-20"><LoadingSpinner size={40} /></div>
    </div>
  );

  const activeModels = models.filter((m) => m.is_active);
  const deprecatedModels = models.filter(
    (m) => !m.is_active && !(m.model_type === 'accent_xgb' && m.version === 'v1'),
  );

  const statCards = stats ? [
    {
      labelEN: 'Users',
      labelVI: 'Người dùng đã đăng ký',
      value: stats.total_users,
      sub: undefined as string | undefined,
    },
    {
      labelEN: 'Audio Uploads',
      labelVI: 'Tổng số file âm thanh đã upload',
      value: stats.total_audio_records,
      sub: undefined as string | undefined,
    },
    {
      labelEN: 'Completed Analyses',
      labelVI: 'Số lần phân tích hoàn thành',
      value: stats.total_completed_audio,
      sub: undefined as string | undefined,
    },
    {
      labelEN: 'Scenario Sessions',
      labelVI: 'Phiên hội thoại (hoàn thành / đang mở)',
      value: stats.total_sessions,
      sub: `${stats.completed_sessions} xong · ${stats.active_sessions} đang mở`,
    },
    {
      labelEN: 'Scoring Records',
      labelVI: 'Bản ghi chấm điểm (legacy)',
      value: stats.total_scoring_records,
      sub: undefined as string | undefined,
    },
    {
      labelEN: 'Dataset Balance',
      labelVI: 'Nguồn dữ liệu huấn luyện',
      value: stats.dataset_balance.training_pool_total,
      sub: `JSUT ${stats.dataset_balance.jsut_samples} · CV ${stats.dataset_balance.cv_samples} · Learner ${stats.dataset_balance.learner_samples} · Synthetic ${stats.dataset_balance.training_pool_synthetic_pct}%`,
    },
    {
      labelEN: 'Average Score',
      labelVI: 'Điểm trung bình các phiên luyện tập',
      value: stats.avg_overall_score != null ? stats.avg_overall_score.toFixed(1) : '—',
      sub: undefined as string | undefined,
    },
  ] : [];

  return (
    <div className="min-h-screen bg-gray-50">
      <AdminNavbar />
      <div className="max-w-5xl mx-auto px-4 py-8">
        <div className="flex items-center justify-between mb-6">
          <h1 className="text-2xl font-bold text-gray-800">Admin Dashboard</h1>
          <button
            onClick={() => navigate('/admin/ml')}
            className="px-4 py-2 bg-blue-600 text-white text-sm font-medium rounded-lg hover:bg-blue-700 transition-colors"
          >
            ML Visualization
          </button>
        </div>

        {/* Stats */}
        {stats && (
          <div className="grid grid-cols-2 md:grid-cols-3 gap-4 mb-8">
            {statCards.map((s) => (
              <Card key={s.labelEN} className="text-center">
                <div className="text-3xl font-bold text-blue-600">{s.value}</div>
                <div className="text-sm font-semibold text-gray-700 mt-1">{s.labelEN}</div>
                <div className="text-xs text-gray-400 mt-0.5">{s.labelVI}</div>
                {s.sub && (
                  <div className="text-xs text-gray-400 mt-1">{s.sub}</div>
                )}
              </Card>
            ))}
          </div>
        )}

        {/* Model Registry */}
        <Card className="mb-8">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="font-semibold text-gray-700">ML Model Registry</h2>
              <p className="text-xs text-gray-400 mt-0.5">Danh sách model đang và đã được triển khai</p>
            </div>
            <div className="flex gap-2">
              {confirmRetrain && (
                <span className="text-sm text-red-600 self-center">Xác nhận retrain?</span>
              )}
              <Button
                variant={confirmRetrain ? 'danger' : 'secondary'}
                size="sm"
                onClick={handleRetrain}
                loading={retraining}
              >
                {confirmRetrain ? 'Xác nhận' : 'Retrain'}
              </Button>
              {confirmRetrain && (
                <Button variant="ghost" size="sm" onClick={() => setConfirmRetrain(false)}>Hủy</Button>
              )}
            </div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-gray-50 text-gray-500 text-left">
                  <th className="px-3 py-2 font-medium">Model</th>
                  <th className="px-3 py-2 font-medium">Version</th>
                  <th className="px-3 py-2 font-medium">Metric</th>
                  <th className="px-3 py-2 font-medium">Samples</th>
                  <th className="px-3 py-2 font-medium">Description</th>
                  <th className="px-3 py-2 font-medium">Status</th>
                  <th className="px-3 py-2 font-medium">Deployed</th>
                </tr>
              </thead>
              <tbody>
                {/* Active models */}
                {activeModels.map((m) => (
                  <tr key={m.id} className="border-t border-gray-100">
                    <td className="px-3 py-2 font-mono text-xs">{m.model_type}</td>
                    <td className="px-3 py-2">{m.version}</td>
                    <td className="px-3 py-2 font-medium text-blue-700">
                      {m.model_type === 'prosody_mlp' && m.accuracy != null
                        ? `Pearson r: ${m.accuracy.toFixed(3)}`
                        : m.accuracy != null ? `${(m.accuracy * 100).toFixed(1)}%` : '—'}
                    </td>
                    <td className="px-3 py-2">{m.training_samples?.toLocaleString() ?? '—'}</td>
                    <td className="px-3 py-2 text-xs text-gray-600" style={{ maxWidth: '260px' }}>
                      {MODEL_DESCRIPTIONS[m.model_type] ?? '—'}
                    </td>
                    <td className="px-3 py-2">
                      <span className="text-green-600 font-medium">Active</span>
                    </td>
                    <td className="px-3 py-2 text-gray-400 text-xs">
                      {m.deployed_at ? new Date(m.deployed_at).toLocaleDateString('vi-VN') : '—'}
                    </td>
                  </tr>
                ))}
                {/* Deprecated models */}
                {deprecatedModels.map((m) => (
                  <tr key={m.id} className="border-t border-gray-100 opacity-50">
                    <td className="px-3 py-2 font-mono text-xs text-gray-400">{m.model_type}</td>
                    <td className="px-3 py-2 text-gray-400">{m.version}</td>
                    <td className="px-3 py-2 text-gray-400">
                      {m.accuracy != null ? `${(m.accuracy * 100).toFixed(1)}%` : '—'}
                    </td>
                    <td className="px-3 py-2 text-gray-400">{m.training_samples?.toLocaleString() ?? '—'}</td>
                    <td className="px-3 py-2 text-xs text-gray-400" style={{ maxWidth: '260px' }}>
                      {MODEL_DESCRIPTIONS[m.model_type] ?? '—'}
                    </td>
                    <td className="px-3 py-2">
                      <span className="text-xs bg-gray-100 text-gray-500 px-2 py-0.5 rounded-full">Deprecated</span>
                    </td>
                    <td className="px-3 py-2 text-gray-400 text-xs">
                      {m.deployed_at ? new Date(m.deployed_at).toLocaleDateString('vi-VN') : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div
            className="mt-4 rounded-r-lg"
            style={{
              background: '#F8FAFC',
              borderLeft: '3px solid #3B82F6',
              padding: '12px 16px',
              fontSize: '13px',
              color: '#374151',
            }}
          >
            Hệ thống hiện chỉ sử dụng <strong>prosody_mlp v1</strong> cho chức năng phân tích ngữ điệu
            trong luyện kịch bản. Các model khác đã được deprecated do thay đổi hướng thiết kế hệ thống.
          </div>
        </Card>

        {/* Users */}
        <Card>
          <h2 className="font-semibold text-gray-700 mb-4">Người dùng gần đây</h2>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-gray-50 text-gray-500 text-left">
                  <th className="px-3 py-2 font-medium">Tên</th>
                  <th className="px-3 py-2 font-medium">Email</th>
                  <th className="px-3 py-2 font-medium">Trình độ</th>
                  <th className="px-3 py-2 font-medium">Đăng ký</th>
                </tr>
              </thead>
              <tbody>
                {users.map((u) => (
                  <tr key={u.id} className="border-t border-gray-100">
                    <td className="px-3 py-2">{u.name ?? '—'}</td>
                    <td className="px-3 py-2 text-gray-500">{u.email ?? '—'}</td>
                    <td className="px-3 py-2">
                      <span className="bg-blue-100 text-blue-700 px-2 py-0.5 rounded text-xs">
                        {u.jlpt_level ?? 'N/A'}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-gray-400 text-xs">
                      {new Date(u.created_at).toLocaleDateString('vi-VN')}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      </div>
    </div>
  );
}
