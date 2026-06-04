import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from 'recharts';
import type { ProsodyReport as ProsodyReportType, ProsodyTurn } from '../../types/scenario';

interface ProsodyReportProps {
  report: ProsodyReportType;
}

function scoreColor(score: number | null): string {
  if (score === null) return 'text-gray-400';
  if (score >= 0.75) return 'text-green-500';
  if (score >= 0.55) return 'text-yellow-500';
  return 'text-red-500';
}

function scoreIcon(score: number | null): string {
  if (score === null) return '';
  if (score >= 0.75) return '✅';
  if (score >= 0.55) return '⚠️';
  return '❌';
}

function F0Chart({ turn }: { turn: ProsodyTurn }) {
  const len = Math.max(turn.f0_user.length, turn.f0_reference.length, 1);
  const data = Array.from({ length: len }, (_, i) => ({
    frame: i,
    user: turn.f0_user[i] ?? null,
    ref: turn.f0_reference[i] ?? null,
  }));

  const hasData =
    turn.f0_user.some((v) => v !== 0) || turn.f0_reference.some((v) => v !== 0);
  if (!hasData) return null;

  return (
    <div className="mt-2 mb-1">
      <ResponsiveContainer width="100%" height={80}>
        <LineChart data={data} margin={{ top: 4, right: 8, bottom: 0, left: -32 }}>
          <XAxis dataKey="frame" hide />
          <YAxis hide />
          <Tooltip
            formatter={(v: unknown) => typeof v === 'number' ? v.toFixed(2) : ''}
            contentStyle={{ fontSize: 11 }}
          />
          <Legend
            iconType="line"
            wrapperStyle={{ fontSize: 11, paddingTop: 2 }}
          />
          <Line
            type="monotone"
            dataKey="ref"
            name="Chuẩn"
            stroke="#3B82F6"
            dot={false}
            strokeWidth={1.5}
            connectNulls
          />
          <Line
            type="monotone"
            dataKey="user"
            name="Bạn"
            stroke="#F97316"
            dot={false}
            strokeWidth={1.5}
            connectNulls
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

function TurnCard({ turn }: { turn: ProsodyTurn }) {
  const typeLabel = turn.sentence_type === 'question' ? 'Câu hỏi' : 'Câu trần thuật';
  const methodLabel = turn.method === 'rule' ? 'Rule' : 'AI';

  return (
    <div className={`border rounded-lg p-3 mb-3 ${turn.low_confidence ? 'opacity-70' : ''}`}>
      <div className="flex items-start justify-between gap-2 mb-1">
        <p className="text-sm font-medium text-gray-800 truncate flex-1">
          Lượt {turn.turn + 1}: &ldquo;{turn.transcript}&rdquo;
        </p>
        {turn.low_confidence && (
          <span className="text-xs bg-yellow-100 text-yellow-700 px-2 py-0.5 rounded-full whitespace-nowrap shrink-0">
            ⚠️ Độ tin cậy thấp
          </span>
        )}
      </div>

      <div className="flex items-center gap-2 text-xs text-gray-500 mb-2">
        <span className="bg-gray-100 px-2 py-0.5 rounded">{typeLabel}</span>
        <span className="bg-gray-100 px-2 py-0.5 rounded">{methodLabel}</span>
      </div>

      {turn.score === null ? (
        <p className="text-xs text-gray-400 italic">Không phân tích được</p>
      ) : (
        <div className={`text-sm font-semibold ${turn.low_confidence ? 'opacity-50' : ''} ${scoreColor(turn.score)}`}>
          {scoreIcon(turn.score)} Điểm: {(turn.score * 100).toFixed(0)}/100
        </div>
      )}

      <F0Chart turn={turn} />

      {turn.feedback_vi && (
        <p className="text-xs text-gray-600 mt-1">{turn.feedback_vi}</p>
      )}
    </div>
  );
}

export default function ProsodyReport({ report }: ProsodyReportProps) {
  if (!report || report.per_turn.length === 0) return null;

  const pct =
    report.overall_prosody_score !== null
      ? Math.round(report.overall_prosody_score * 100)
      : null;

  return (
    <div className="bg-white rounded-2xl border border-gray-200 p-6 mb-6">
      <h2 className="font-semibold text-gray-700 mb-4 flex items-center gap-2">
        🎵 Phân tích ngữ điệu
      </h2>

      {/* Overall score */}
      {pct !== null ? (
        <div className="mb-4">
          <div className="flex justify-between text-sm mb-1">
            <span className="text-gray-600">Điểm tổng</span>
            <span className={`font-bold ${scoreColor(report.overall_prosody_score)}`}>
              {(report.overall_prosody_score! * 100).toFixed(0)}/100
            </span>
          </div>
          <div className="h-2 bg-gray-100 rounded-full overflow-hidden">
            <div
              className="h-full rounded-full transition-all duration-1000"
              style={{
                width: `${pct}%`,
                backgroundColor:
                  pct >= 75 ? '#22c55e' : pct >= 55 ? '#eab308' : '#ef4444',
              }}
            />
          </div>
        </div>
      ) : (
        <p className="text-sm text-gray-400 italic mb-4">Không đủ dữ liệu</p>
      )}

      {/* Summary feedback */}
      <p className="text-sm text-gray-700 bg-blue-50 border border-blue-100 rounded-lg px-3 py-2 mb-5">
        {report.summary_feedback}
      </p>

      {/* Per-turn breakdown */}
      <h3 className="text-sm font-medium text-gray-600 mb-3">Chi tiết từng lượt</h3>
      {report.per_turn.map((turn) => (
        <TurnCard key={turn.turn} turn={turn} />
      ))}
    </div>
  );
}
