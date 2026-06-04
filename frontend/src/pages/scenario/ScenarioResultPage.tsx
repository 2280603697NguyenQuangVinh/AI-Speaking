import { useEffect, useState } from 'react';
import { useLocation, useNavigate, Navigate, useSearchParams } from 'react-router-dom';
import { Navbar } from '../../components/layout/Navbar';
import { Button } from '../../components/ui/Button';
import { ScoreDisplay } from '../../components/practice/ScoreDisplay';
import { LoadingSpinner } from '../../components/ui/LoadingSpinner';
import ProsodyReport from '../../components/scenario/ProsodyReport';
import { WaveformChart } from '../../components/practice/WaveformChart';
import { scenarioService } from '../../services/scenarioService';
import type { ScenarioResultState, CriteriaScore, DoneResponse, TurnResult } from '../../types/scenario';

export default function ScenarioResultPage() {
  const location = useLocation();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const state = location.state as ScenarioResultState | null;
  const sessionId = state?.sessionId ?? searchParams.get('session');

  const [result, setResult] = useState<DoneResponse | null>(state?.result ?? null);
  const [loading, setLoading] = useState(!state?.result && !!sessionId);
  const scenarioTitle = state?.scenarioTitle ?? 'Kịch bản';
  const scenarioId = state?.scenarioId ?? '';

  useEffect(() => {
    if (result || !sessionId) return;
    scenarioService
      .getSessionResult(sessionId)
      .then(setResult)
      .catch(() => setResult(null))
      .finally(() => setLoading(false));
  }, [sessionId, result]);

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-50 flex justify-center items-center">
        <LoadingSpinner size={40} />
      </div>
    );
  }

  if (!result) {
    return <Navigate to="/scenarios" replace />;
  }

  return (
    <div className="min-h-screen bg-gray-50">
      <Navbar />
      <div className="max-w-3xl mx-auto px-4 py-10">
        <h1 className="text-2xl font-bold text-gray-800 mb-2 text-center">
          Kết quả — {scenarioTitle}
        </h1>
        <p className="text-center text-sm text-gray-500 mb-8">
          Đánh giá theo phiên hội thoại (giao tiếp + ngữ điệu từng lượt)
        </p>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mb-8">
          <ScoreCard label="Tổng hợp" score={result.overall_score} primary />
          <ScoreCard label="Giao tiếp" score={result.conversation_score} />
          <ScoreCard
            label="Ngữ điệu"
            score={result.prosody_score}
            placeholder={result.prosody_score == null ? 'Chưa đủ dữ liệu' : undefined}
          />
        </div>

        <div className="bg-white rounded-2xl border border-gray-200 p-6 mb-6">
          <h2 className="font-semibold text-gray-700 mb-4">Chi tiết tiêu chí giao tiếp</h2>
          {result.criteria_scores.map((cs: CriteriaScore) => (
            <div key={cs.criteria} className="mb-4">
              <div className="flex justify-between text-sm mb-1">
                <span className="font-medium">{cs.criteria}</span>
                <span className="text-gray-500">
                  {cs.score}/{cs.max_score}
                </span>
              </div>
              <div className="h-2 bg-gray-100 rounded-full overflow-hidden">
                <div
                  className="h-full bg-blue-500 rounded-full transition-all duration-1000"
                  style={{ width: `${(cs.score / cs.max_score) * 100}%` }}
                />
              </div>
              <p className="text-xs text-gray-500 mt-1">
                {cs.score === cs.max_score ? '✅' : '⚠️'} {cs.feedback_vi}
              </p>
            </div>
          ))}
        </div>

        {result.per_turn.length > 0 && (
          <div className="bg-white rounded-2xl border border-gray-200 p-6 mb-6">
            <h2 className="font-semibold text-gray-700 mb-4">Từng lượt nói của bạn</h2>
            {result.per_turn.map((turn: TurnResult) => (
              <TurnSummaryCard key={turn.turn} turn={turn} />
            ))}
          </div>
        )}

        {result.asr_quality && (
          <div className="bg-white rounded-2xl border border-gray-200 p-6 mb-6">
            <h2 className="font-semibold text-gray-700 mb-3">ASR Quality</h2>
            {result.asr_quality.issues.length === 0 ? (
              <p className="text-sm text-gray-500">{result.asr_quality.summary_vi}</p>
            ) : (
              <div className="space-y-3">
                {result.asr_quality.issues.map((issue) => (
                  <div key={`${issue.turn}-${issue.recognized}`} className="rounded-lg bg-amber-50 border border-amber-100 p-3 text-sm">
                    <p className="font-medium text-amber-800">Turn {issue.turn + 1}</p>
                    <p className="text-gray-700">Expected: {issue.expected}</p>
                    <p className="text-gray-700">Recognized: {issue.recognized}</p>
                    <p className="text-amber-700 mt-1">{issue.message_vi}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        <div className="bg-blue-50 border border-blue-100 rounded-xl p-4 mb-6 text-sm text-gray-700">
          {result.overall_feedback_vi}
        </div>

        {result.prosody_report && <ProsodyReport report={result.prosody_report} />}

        <div className="flex gap-4 justify-center mt-8">
          {scenarioId && (
            <Button variant="secondary" onClick={() => navigate(`/scenarios/${scenarioId}/play`)}>
              Thử lại
            </Button>
          )}
          <Button onClick={() => navigate('/scenarios')}>Kịch bản khác</Button>
        </div>
      </div>
    </div>
  );
}

function TurnSummaryCard({ turn }: { turn: TurnResult }) {
  const semPct = turn.semantic_score != null ? Math.round(turn.semantic_score * 100) : null;
  const proPct = turn.prosody_score != null ? Math.round(turn.prosody_score * 100) : null;

  return (
    <div className="border border-gray-100 rounded-lg p-4 mb-3">
      <div className="mb-2">
        <p className="text-xs font-medium text-gray-500">Bạn đã nói (ASR):</p>
        <p className="text-sm font-semibold text-gray-800">{turn.transcript || '—'}</p>
        {turn.expected_transcript && (
          <p className="text-xs text-gray-500 mt-1">Expected: {turn.expected_transcript}</p>
        )}
        {turn.asr_warning && (
          <p className="text-xs text-amber-700 mt-1">⚠️ Có thể ASR nhận diện sai.</p>
        )}
      </div>
      <div className="flex flex-wrap gap-2 text-xs text-gray-500 mb-2">
        <span className="bg-gray-100 px-2 py-0.5 rounded">
          {turn.sentence_type === 'question' ? 'Câu hỏi' : 'Câu trần thuật'}
        </span>
        {turn.reference_source && (
          <span className="bg-gray-100 px-2 py-0.5 rounded">Ref: {turn.reference_source}</span>
        )}
      </div>
      <div className="grid grid-cols-2 gap-2 text-xs mb-2">
        <span>
          Giao tiếp: {semPct != null ? `${semPct}/100` : '—'}
          {turn.semantic_ok === true ? ' ✅' : turn.semantic_ok === false ? ' ⚠️' : ''}
        </span>
        <span>
          Ngữ điệu: {proPct != null ? `${proPct}/100` : '—'}
          {turn.low_confidence ? ' (độ tin cậy thấp)' : ''}
        </span>
      </div>
      {turn.semantic_feedback_vi && (
        <p className="text-xs text-gray-600 mb-1">{turn.semantic_feedback_vi}</p>
      )}
      {turn.feedback_vi && <p className="text-xs text-gray-600 mb-2">{turn.feedback_vi}</p>}
      {(turn.waveform_user.length > 0 || turn.waveform_reference.length > 0) && (
        <div className="mt-2 mb-2">
          <WaveformChart user={turn.waveform_user} reference={turn.waveform_reference} />
        </div>
      )}
      <div className="flex flex-col sm:flex-row gap-2 mt-2">
        {turn.user_audio_url && (
          <div className="flex-1">
            <p className="text-xs text-gray-400 mb-1">Audio của bạn</p>
            <audio controls src={turn.user_audio_url} className="w-full h-8" preload="none">
              <track kind="captions" />
            </audio>
          </div>
        )}
        {turn.reference_audio_url && (
          <div className="flex-1">
            <p className="text-xs text-gray-400 mb-1">Audio mẫu</p>
            <audio controls src={turn.reference_audio_url} className="w-full h-8" preload="none">
              <track kind="captions" />
            </audio>
          </div>
        )}
      </div>
    </div>
  );
}

function ScoreCard({
  label,
  score,
  primary = false,
  placeholder,
}: {
  label: string;
  score: number | null;
  primary?: boolean;
  placeholder?: string;
}) {
  return (
    <div
      className={`rounded-2xl border p-5 text-center ${
        primary ? 'border-blue-300 bg-blue-50' : 'border-gray-200 bg-white'
      }`}
    >
      <p className="text-xs text-gray-500 mb-2">{label}</p>
      {score != null ? (
        <ScoreDisplay score={score} label="" />
      ) : (
        <p className="text-sm text-gray-400 italic">{placeholder ?? '—'}</p>
      )}
    </div>
  );
}
