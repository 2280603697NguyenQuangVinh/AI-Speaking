import { useEffect, useState, type ReactNode } from 'react';
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, Legend,
  ResponsiveContainer, ReferenceLine, Cell,
} from 'recharts';
import { AdminNavbar } from '../../components/layout/AdminNavbar';
import { LoadingSpinner } from '../../components/ui/LoadingSpinner';
import { showToast } from '../../components/ui/Toast';
import { adminService, type ProsodyStats } from '../../services/adminService';

function ExplainBox({ children }: { children: ReactNode }) {
  return (
    <div style={{
      background: '#F8FAFC',
      borderLeft: '3px solid #3B82F6',
      padding: '12px 16px',
      fontSize: '13px',
      color: '#374151',
      marginBottom: '16px',
      lineHeight: '1.6',
      borderRadius: '0 4px 4px 0',
    }}>
      {children}
    </div>
  );
}

function SectionTitle({ main, sub }: { main: string; sub?: string }) {
  return (
    <div className="mb-4">
      <h2 className="text-lg font-semibold text-gray-800">{main}</h2>
      {sub && <p className="text-sm text-gray-500 mt-0.5">{sub}</p>}
    </div>
  );
}

function ExplainMetricCard({ label, value, explain }: { label: string; value: string; explain: string }) {
  return (
    <div className="bg-white rounded-xl border border-gray-200 p-5">
      <div className="text-2xl font-bold text-blue-600 mb-1">{value}</div>
      <div className="text-sm font-semibold text-gray-700 mb-2">{label}</div>
      <div style={{ fontSize: '12px', color: '#6B7280', lineHeight: '1.5' }}>{explain}</div>
    </div>
  );
}

export default function MLVisualizationPage() {
  const [stats, setStats] = useState<ProsodyStats | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    adminService.getProsodyStats()
      .then(setStats)
      .catch(() => showToast('Không tải được ML stats', 'error'))
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-50">
        <AdminNavbar />
        <div className="flex justify-center py-20"><LoadingSpinner size={40} /></div>
      </div>
    );
  }

  if (!stats) return null;

  const datasetChartData = [
    {
      name: 'JSUT',
      Statement: stats.data.jsut_statements,
      Question: stats.data.jsut_questions,
      Learner: 0,
    },
    {
      name: 'Common Voice',
      Statement: stats.data.cv_statements,
      Question: stats.data.cv_questions,
      Learner: 0,
    },
    {
      name: 'Learner',
      Statement: 0,
      Question: 0,
      Learner: stats.data.learner_samples,
    },
  ];

  const ablationData = [
    { name: 'With F0 (leakage)', r: stats.ablation.with_f0.pearson_r, fill: '#EF4444' },
    { name: 'Without F0 (fixed)', r: stats.ablation.without_f0.pearson_r, fill: '#22C55E' },
  ];

  const fs = stats.feature_separation;
  const featureData = [
    { feature: 'corr', Statement: fs.statement.corr, Question: fs.question.corr },
    { feature: 'dtw_sim', Statement: fs.statement.dtw_sim, Question: fs.question.dtw_sim },
    { feature: 'pitch_range', Statement: fs.statement.pitch_range, Question: fs.question.pitch_range },
    { feature: 'slope', Statement: fs.statement.slope, Question: fs.question.slope },
  ];

  const distData = [
    { label: 'High (>0.7)', count: stats.pseudo_label_distribution.high_above_07, fill: '#22C55E' },
    { label: 'Mid (0.4–0.7)', count: stats.pseudo_label_distribution.mid_04_to_07, fill: '#F59E0B' },
    { label: 'Low (<0.4)', count: stats.pseudo_label_distribution.low_below_04, fill: '#EF4444' },
  ];

  return (
    <div className="min-h-screen bg-gray-50">
      <AdminNavbar />
      <div className="max-w-5xl mx-auto px-4 py-8 space-y-10">

        {/* Section 1: Problem Intro */}
        <div>
          <h1 className="text-2xl font-bold text-gray-800">Prosody Deviation Estimation</h1>
          <p className="text-sm text-gray-500 mt-1">
            Hệ thống đánh giá độ lệch ngữ điệu của người học tiếng Nhật so với người bản xứ
          </p>
          <div className="mt-4">
            <ExplainBox>
              <p className="font-semibold mb-2">Bài toán:</p>
              <p className="mb-2">
                Khi người học tiếng Nhật nói một câu, hệ thống phân tích F0 (tần số cơ bản của giọng nói)
                và so sánh pattern ngữ điệu với người bản xứ.
              </p>
              <p className="mb-2">
                Output là điểm số 0–1 (regression), không phải đúng/sai (classification),
                vì ngữ điệu là đặc trưng liên tục, không có ranh giới rõ ràng.
              </p>
              <p>
                <strong>Kiến trúc không đồng nhất (heterogeneous):</strong>
                <br />
                — Câu thường (statement): ML regression — dữ liệu có tín hiệu phân biệt rõ
                <br />
                — Câu hỏi (question): Rule-based — ML không tin cậy do Vietnamese tonal language interference
              </p>
            </ExplainBox>
          </div>
        </div>

        {/* Section 2: Metric Cards */}
        <div>
          <SectionTitle
            main="Model Performance"
            sub="Hiệu suất model — Statement prosody (ML)"
          />
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <ExplainMetricCard
              label="Pearson r"
              value={stats.model.pearson_r.toFixed(4)}
              explain="Tương quan Pearson giữa điểm model dự đoán và pseudo-label. r = 0.286 là believable sau khi fix F0 leakage (trước đó r = 0.9964 do shortcut reconstruction)."
            />
            <ExplainMetricCard
              label="Native Mean"
              value={stats.model.native_mean.toFixed(3)}
              explain="Điểm trung bình của người bản xứ Nhật (JSUT + Common Voice). Cao hơn = ngữ điệu tự nhiên hơn."
            />
            <ExplainMetricCard
              label="Learner Mean"
              value={stats.model.learner_mean.toFixed(3)}
              explain="Điểm trung bình của người học tiếng Nhật (7 người Việt, trình độ N5/N4/N3)."
            />
            <ExplainMetricCard
              label="Gap"
              value={stats.model.gap.toFixed(3)}
              explain="Khoảng cách điểm trung bình giữa native và learner. Gap > 0.10 = model có khả năng phân biệt hai nhóm."
            />
          </div>
          <p className="text-xs text-gray-400 mt-3 text-center">
            Statement prosody (ML · {stats.model.training_samples.toLocaleString()} samples) &nbsp;|&nbsp;
            Question prosody (Rule-based)
          </p>
        </div>

        {/* Section 3: Dataset Pipeline */}
        <div className="bg-white rounded-xl border border-gray-200 p-6">
          <SectionTitle
            main="Training Data Sources"
            sub="Nguồn dữ liệu huấn luyện"
          />
          <ExplainBox>
            <p className="mb-2">Dữ liệu được lấy từ 3 nguồn:</p>
            <p className="mb-1">
              <strong>JSUT (Japanese Speech Corpus):</strong> Audio studio chất lượng cao,
              1 female speaker Tokyo, dùng làm reference chuẩn.
            </p>
            <p className="mb-1">
              <strong>Common Voice Japanese (Mozilla):</strong> 7,813 speakers đa dạng,
              crowd-sourced, nhiều môi trường.
            </p>
            <p>
              <strong>Learner audio:</strong> 148 file ghi âm từ 7 người Việt học tiếng Nhật (N5/N4/N3),
              dùng làm negative examples.
            </p>
          </ExplainBox>
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={datasetChartData} margin={{ top: 4, right: 16, bottom: 4, left: 0 }}>
              <XAxis dataKey="name" tick={{ fontSize: 12 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              <Bar dataKey="Statement" stackId="a" fill="#3B82F6" name="Statement" />
              <Bar dataKey="Question" stackId="a" fill="#8B5CF6" name="Question" />
              <Bar dataKey="Learner" stackId="a" fill="#F97316" name="Learner" />
            </BarChart>
          </ResponsiveContainer>
          <p className="text-xs text-gray-400 mt-2 text-center">
            Statement = câu thường (có tín hiệu ML) &nbsp;·&nbsp;
            Question = câu hỏi (rule-based) &nbsp;·&nbsp;
            Learner = người học, augmented x10
          </p>
        </div>

        {/* Section 4: Ablation Study */}
        <div className="bg-white rounded-xl border border-gray-200 p-6">
          <SectionTitle
            main="Ablation Study — F0 Leakage Detection"
            sub="Thí nghiệm kiểm tra data leakage"
          />
          <ExplainBox>
            <p className="mb-2">
              <strong>Leakage</strong> là hiện tượng model học shortcut thay vì học đặc trưng thật.
            </p>
            <p className="mb-1">
              <strong>Khi đưa F0 contour vào model input</strong> (cùng với embeddings):
              r = 0.9964 — gần hoàn hảo, nhưng model chỉ reconstruct lại heuristic của chính pseudo-label,
              không học prosody thật từ audio.
            </p>
            <p className="mb-1">
              <strong>Sau khi loại F0 khỏi input:</strong> r = 0.286 — thấp hơn nhưng believable,
              model buộc phải học từ Wav2Vec2 speech embeddings.
            </p>
            <p>
              <strong>Kết luận:</strong> r thấp sau fix là dấu hiệu model đang học đúng cách.
            </p>
          </ExplainBox>
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={ablationData} margin={{ top: 4, right: 16, bottom: 4, left: 0 }}>
              <XAxis dataKey="name" tick={{ fontSize: 12 }} />
              <YAxis domain={[0, 1.05]} tick={{ fontSize: 11 }} />
              <Tooltip formatter={(v: unknown) => typeof v === 'number' ? v.toFixed(4) : ''} />
              <ReferenceLine
                y={0.4}
                stroke="#6B7280"
                strokeDasharray="4 2"
                label={{ value: 'Believable threshold (r=0.4)', position: 'right', fontSize: 11, fill: '#6B7280' }}
              />
              <Bar dataKey="r" name="Pearson r" radius={[4, 4, 0, 0]}>
                {ablationData.map((entry, i) => (
                  <Cell key={i} fill={entry.fill} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>

        {/* Section 5: Feature Separability */}
        <div className="bg-white rounded-xl border border-gray-200 p-6">
          <SectionTitle
            main="Feature Separability Analysis"
            sub="Phân tích khả năng phân biệt đặc trưng"
          />
          <ExplainBox>
            <p className="mb-2">
              <strong>Cohen's d</strong> đo khoảng cách giữa phân phối của native và learner theo từng đặc trưng.
              d &gt; 0.5 = phân biệt tốt &nbsp;·&nbsp; d &lt; 0.2 = phân biệt kém.
            </p>
            <p className="mb-1">
              <strong>Câu thường (statement):</strong> corr có d = 0.811 — tốt nhất.
              Native correlate cao hơn với reference contour.
            </p>
            <p>
              <strong>Câu hỏi (question):</strong> pitch_range có d = 0.445 nhưng hướng ngược —
              learner (117 Hz) cao hơn native (92 Hz). Người Việt over-exaggerate pitch khi hỏi
              do ảnh hưởng của 6 thanh điệu tiếng Việt (L1 interference).
              Đây là lý do câu hỏi dùng rule-based thay vì ML.
            </p>
          </ExplainBox>
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={featureData} margin={{ top: 4, right: 16, bottom: 4, left: 0 }}>
              <XAxis dataKey="feature" tick={{ fontSize: 12 }} />
              <YAxis domain={[0, 1]} tick={{ fontSize: 11 }} />
              <Tooltip formatter={(v: unknown) => typeof v === 'number' ? v.toFixed(3) : ''} />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              <ReferenceLine
                y={0.5}
                stroke="#6B7280"
                strokeDasharray="4 2"
                label={{ value: 'Good separation (d=0.5)', position: 'right', fontSize: 11, fill: '#6B7280' }}
              />
              <Bar dataKey="Statement" fill="#3B82F6" name="Statement" radius={[2, 2, 0, 0]} />
              <Bar dataKey="Question" fill="#8B5CF6" name="Question" radius={[2, 2, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>

        {/* Section 6: Architecture Decision */}
        <div>
          <SectionTitle
            main="System Architecture"
            sub="Thiết kế kiến trúc hệ thống"
          />
          <ExplainBox>
            <p className="mb-2">
              Kiến trúc được chọn dựa trên bằng chứng thực nghiệm từ data, không phải giả định trước.
            </p>
            <p className="mb-1">
              <strong>Câu thường → ML Regression:</strong> Cohen's d = 0.811 cho feature corr,
              đủ tín hiệu để học supervised.
            </p>
            <p>
              <strong>Câu hỏi → Rule-based:</strong> ML không đáng tin do người Việt over-exaggerate
              pitch khi hỏi (117 Hz vs 92 Hz native), khiến learner score cao hơn native —
              ngược chiều với kỳ vọng. Rule-based với rise_presence, timing, smoothness
              phản ánh đúng bản chất bài toán hơn.
            </p>
          </ExplainBox>
          <div className="grid md:grid-cols-2 gap-4">
            <div className="bg-white rounded-xl border border-blue-200 p-5">
              <div className="flex items-center gap-2 mb-3">
                <span className="font-semibold text-gray-800">Statement Branch</span>
                <span className="ml-auto text-xs bg-blue-100 text-blue-700 px-2 py-0.5 rounded-full">ML Regression</span>
              </div>
              <div className="text-xs text-gray-600 space-y-1">
                <div><span className="font-medium">Model:</span> Frozen Wav2Vec2 + MLP (1028→256→64→1)</div>
                <div><span className="font-medium">Input:</span> embeddings(1024) + acoustic(4)</div>
                <div><span className="font-medium">Label:</span> corr×0.50 + dtw×0.30 + rhythm×0.10 + voiced_ratio×0.10</div>
                <div className="mt-2 pt-2 border-t border-gray-100">
                  <span className="font-medium text-blue-700">Pearson r = 0.286 · Gap = 0.123</span>
                </div>
              </div>
            </div>
            <div className="bg-white rounded-xl border border-purple-200 p-5">
              <div className="flex items-center gap-2 mb-3">
                <span className="font-semibold text-gray-800">Question Branch</span>
                <span className="ml-auto text-xs bg-purple-100 text-purple-700 px-2 py-0.5 rounded-full">Rule-based</span>
              </div>
              <div className="text-xs text-gray-600 space-y-1">
                {stats.question_evaluator.components.map((c) => (
                  <div key={c.name} className="flex justify-between">
                    <span>{c.name.replace(/_/g, ' ')}</span>
                    <span className={`font-mono font-medium ${c.weight < 0 ? 'text-red-500' : 'text-gray-700'}`}>
                      ×{c.weight > 0 ? '+' : ''}{c.weight}
                    </span>
                  </div>
                ))}
                <div className="mt-2 pt-2 border-t border-gray-100 text-purple-700 font-medium">
                  {stats.question_evaluator.justified_by}
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Section 7: Score Distribution */}
        <div className="bg-white rounded-xl border border-gray-200 p-6">
          <SectionTitle
            main="Pseudo-label Score Distribution"
            sub="Phân phối pseudo-label (chỉ câu thường)"
          />
          <ExplainBox>
            <p className="mb-2">
              <strong>Pseudo-label</strong> được tính từ:
              <br />
              DTW similarity × 0.50 + Contour correlation × 0.30 + Rhythm score × 0.10 + Voiced ratio × 0.10
            </p>
            <p className="mb-1">
              Đây là <strong>weak supervision</strong> — không phải human annotation.
            </p>
            <p>
              Label thấp (&lt;0.4) chủ yếu từ learner audio (ngữ điệu không tự nhiên).
              Label cao (&gt;0.7) chủ yếu từ native audio (JSUT + Common Voice).
            </p>
          </ExplainBox>
          <ResponsiveContainer width="100%" height={200}>
            <BarChart data={distData} margin={{ top: 4, right: 16, bottom: 4, left: 0 }}>
              <XAxis dataKey="label" tick={{ fontSize: 12 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Bar dataKey="count" name="Samples" radius={[4, 4, 0, 0]}>
                {distData.map((entry, i) => (
                  <Cell key={i} fill={entry.fill} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>

      </div>
    </div>
  );
}
