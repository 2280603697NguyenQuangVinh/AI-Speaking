import { useState } from 'react';
import { Navbar } from '../../components/layout/Navbar';
import { Card } from '../../components/ui/Card';
import { Button } from '../../components/ui/Button';
import { LoadingSpinner } from '../../components/ui/LoadingSpinner';
import { AudioRecorder } from '../../components/practice/AudioRecorder';
import { PitchContourChart } from '../../components/practice/PitchContourChart';
import { ScoreDisplay } from '../../components/practice/ScoreDisplay';
import { AudioPlayer } from '../../components/practice/AudioPlayer';
import { SentenceSelector } from '../../components/practice/SentenceSelector';
import { ScoreBreakdown } from '../../components/practice/ScoreBreakdown';
import { usePoll } from '../../hooks/usePoll';
import { sentencePracticeService } from '../../services/sentencePracticeService';
import { showToast } from '../../components/ui/Toast';
import type { SentencePracticeResult, TokenResult, PracticeStatus, SentenceItem } from '../../types/practice';

type Phase = 'idle' | 'selected' | 'uploading' | 'polling' | 'done' | 'error';
const MODEL_UNAVAILABLE_MSG = 'Chức năng phân tích câu đơn đang được hoàn thiện. Vui lòng thử lại sau.';

const DONE_STATUSES: PracticeStatus[] = ['COMPLETED', 'FEEDBACK_COMPLETE'];

function TokenChip({ token, onClick }: { token: TokenResult; onClick: () => void }) {
  return (
    <button
      onClick={onClick}
      className={`px-2 py-1 rounded-lg text-lg font-medium border transition-all hover:scale-105
        ${token.is_error
          ? 'bg-red-50 border-red-300 text-red-700'
          : 'bg-green-50 border-green-300 text-green-700'}`}
    >
      {token.surface}
      <span className="block text-xs text-gray-400">{token.reading}</span>
    </button>
  );
}

export default function SentencePracticePage() {
  const [transcript, setTranscript] = useState('');
  const [selectedSentence, setSelectedSentence] = useState<SentenceItem | null>(null);
  const [phase, setPhase] = useState<Phase>('idle');
  const [audioId, setAudioId] = useState<string | null>(null);
  const [result, setResult] = useState<SentencePracticeResult | null>(null);
  const [selectedToken, setSelectedToken] = useState<TokenResult | null>(null);
  const [modelUnavailable, setModelUnavailable] = useState(false);

  usePoll(
    async () => {
      if (!audioId) return true;
      try {
        const status = await sentencePracticeService.getStatus(audioId);
        if (DONE_STATUSES.includes(status) || status === 'COMPLETED') {
          const r = await sentencePracticeService.getResult(audioId);
          setResult(r);
          setPhase('done');
          return true;
        }
        if (status === 'FAILED') {
          setPhase('error');
          showToast('Phân tích thất bại', 'error');
          return true;
        }
      } catch {
        setPhase('error');
        return true;
      }
      return false;
    },
    1500,
    phase === 'polling'
  );

  const handleSentenceSelect = (s: SentenceItem) => {
    setSelectedSentence(s);
    setTranscript(s.text);
    setPhase('selected');
    setResult(null);
    setSelectedToken(null);
  };

  const handleRecorded = async (blob: Blob) => {
    const text = transcript.trim();
    if (!text) {
      showToast('Vui lòng chọn hoặc nhập câu tiếng Nhật trước khi ghi âm', 'error');
      return;
    }
    setPhase('uploading');
    setResult(null);
    setSelectedToken(null);
    try {
      const { audio_id } = await sentencePracticeService.upload(blob, text);
      setAudioId(audio_id);
      setPhase('polling');
    } catch (err: unknown) {
      const resp = (err as { response?: { status?: number; data?: { detail?: { feedback_vi?: string } } } })?.response;
      if (resp?.status === 503) {
        setModelUnavailable(true);
      } else if (resp?.status === 422 && resp?.data?.detail?.feedback_vi) {
        showToast(resp.data.detail.feedback_vi, 'error');
      } else {
        showToast('Upload thất bại', 'error');
      }
      setPhase('selected');
    }
  };

  const handleReset = () => {
    setPhase('idle');
    setSelectedSentence(null);
    setTranscript('');
    setResult(null);
    setAudioId(null);
    setSelectedToken(null);
    setModelUnavailable(false);
  };

  return (
    <div className="min-h-screen bg-gray-50">
      <Navbar />
      <div className="max-w-3xl mx-auto px-4 py-8">
        <div className="flex items-center gap-3 mb-6">
          <h1 className="text-2xl font-bold text-gray-800">📝 Luyện câu đơn</h1>
          <span className="bg-purple-100 text-purple-700 text-xs px-2 py-1 rounded-full font-medium">Beta</span>
        </div>

        {modelUnavailable && (
          <div className="mb-5 flex items-start gap-3 bg-yellow-50 border border-yellow-300 rounded-xl px-4 py-3">
            <span className="text-yellow-500 text-xl">⚠️</span>
            <div>
              <p className="text-yellow-800 font-medium text-sm">{MODEL_UNAVAILABLE_MSG}</p>
              <button
                className="mt-1 text-xs text-yellow-600 underline"
                onClick={handleReset}
              >
                Đóng thông báo
              </button>
            </div>
          </div>
        )}

        {/* Sentence selector (idle) */}
        {phase === 'idle' && (
          <Card className="mb-6">
            <h2 className="font-semibold text-gray-700 mb-3">Chọn câu để luyện</h2>
            <SentenceSelector onSelect={handleSentenceSelect} />
          </Card>
        )}

        {/* Recording section (selected/uploading/polling) */}
        {(phase === 'selected' || phase === 'uploading' || phase === 'polling') && (
          <Card className="mb-6">
            <div className="flex items-start justify-between mb-4">
              <div className="flex-1">
                <p className="text-2xl font-bold text-gray-800">{transcript}</p>
                {selectedSentence && (
                  <p className="text-sm text-gray-400 mt-1">{selectedSentence.reading}</p>
                )}
              </div>
              <button
                onClick={handleReset}
                className="text-xs text-gray-400 hover:text-gray-600 underline ml-4 shrink-0"
              >
                Đổi câu
              </button>
            </div>
            <div className="flex flex-col items-center gap-3">
              <AudioRecorder onRecorded={handleRecorded} disabled={phase !== 'selected'} />
              {phase === 'uploading' && (
                <div className="flex items-center gap-2 text-sm text-gray-500">
                  <LoadingSpinner size={16} /> Đang tải lên...
                </div>
              )}
              {phase === 'polling' && (
                <div className="flex items-center gap-2 text-sm text-blue-600">
                  <LoadingSpinner size={16} /> Đang phân tích...
                </div>
              )}
            </div>
          </Card>
        )}

        {phase === 'done' && result && (
          <div className="space-y-4">
            <Card>
              <ScoreDisplay score={result.sentence_score ?? 0} label="Điểm câu" />
              <div className="text-center mt-2 text-sm text-gray-500">
                Ngữ điệu:{' '}
                <span className="font-semibold text-blue-600">
                  {result.intonation_type === 'question' ? '❓ Câu hỏi' : '✅ Câu khẳng định'}
                </span>
              </div>
            </Card>

            {(result.audio?.user_url || result.audio?.reference_url) && (
              <Card>
                <h3 className="font-semibold text-gray-700 mb-3">Nghe lại</h3>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <AudioPlayer url={result.audio.reference_url} label="🔵 Chuẩn" />
                  <AudioPlayer url={result.audio.user_url} label="🟠 Của bạn" />
                </div>
              </Card>
            )}

            {result.tokens.length > 0 && (
              <Card>
                <h3 className="font-semibold text-gray-700 mb-3">Phân tích từng từ</h3>
                <div className="flex flex-wrap gap-2 mb-4">
                  {result.tokens.map((t, i) => (
                    <TokenChip
                      key={i}
                      token={t}
                      onClick={() => setSelectedToken(selectedToken?.surface === t.surface ? null : t)}
                    />
                  ))}
                </div>
                {selectedToken && (
                  <div className="mt-3 p-3 bg-gray-50 rounded-lg text-sm space-y-1 border border-gray-200">
                    <p className="font-bold text-lg">{selectedToken.surface}
                      <span className="text-gray-400 text-sm ml-2">{selectedToken.reading}</span>
                    </p>
                    <p><span className="text-gray-500">Loại: </span>
                      {selectedToken.is_particle ? '助詞 (trợ từ)' : selectedToken.detected_accent_type}</p>
                    <p><span className="text-gray-500">Điểm: </span>
                      <span className={selectedToken.pitch_score >= 70 ? 'text-green-600' : 'text-red-600'}>
                        {selectedToken.pitch_score}/100
                      </span>
                    </p>
                    <p className={selectedToken.is_error ? 'text-red-600' : 'text-green-600'}>
                      {selectedToken.feedback_vi}
                    </p>
                  </div>
                )}
              </Card>
            )}

            {result.pitch_contour.length > 0 && (
              <Card>
                <h3 className="font-semibold text-gray-700 mb-3">Pitch Contour</h3>
                <PitchContourChart user={result.pitch_contour} />
              </Card>
            )}

            {result.score_breakdown && (
              <Card>
                <h3 className="font-semibold text-gray-700 mb-3">Phân tích điểm chi tiết</h3>
                <ScoreBreakdown breakdown={result.score_breakdown} />
              </Card>
            )}

            {result.overall_feedback_vi && (
              <Card>
                <h3 className="font-semibold text-gray-700 mb-2">Nhận xét tổng thể</h3>
                <p className="text-sm text-gray-700 bg-blue-50 rounded-lg p-3">
                  {result.overall_feedback_vi}
                </p>
              </Card>
            )}

            <div className="flex gap-3">
              <Button variant="secondary" onClick={() => { setPhase('selected'); setResult(null); setSelectedToken(null); }}>
                ↩ Thử lại câu này
              </Button>
              <Button variant="secondary" onClick={handleReset}>← Chọn câu khác</Button>
            </div>
          </div>
        )}

        {phase === 'error' && (
          <Card>
            <p className="text-red-500 mb-4">Đã xảy ra lỗi khi phân tích.</p>
            <div className="flex gap-3">
              <Button variant="secondary" onClick={() => setPhase('selected')}>Thử lại</Button>
              <Button variant="secondary" onClick={handleReset}>← Chọn câu khác</Button>
            </div>
          </Card>
        )}
      </div>
    </div>
  );
}
