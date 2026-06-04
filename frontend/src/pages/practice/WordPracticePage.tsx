import { useState } from 'react';
import { Navbar } from '../../components/layout/Navbar';
import { Card } from '../../components/ui/Card';
import { Button } from '../../components/ui/Button';
import { LoadingSpinner } from '../../components/ui/LoadingSpinner';
import { AudioRecorder } from '../../components/practice/AudioRecorder';
import { PitchContourChart } from '../../components/practice/PitchContourChart';
import { MoraBreakdownTable } from '../../components/practice/MoraBreakdownTable';
import { ScoreDisplay } from '../../components/practice/ScoreDisplay';
import { FeedbackBox } from '../../components/practice/FeedbackBox';
import { AudioPlayer } from '../../components/practice/AudioPlayer';
import { WordSelector } from '../../components/practice/WordSelector';
import { usePoll } from '../../hooks/usePoll';
import { wordPracticeService } from '../../services/wordPracticeService';
import { showToast } from '../../components/ui/Toast';
import type { WordPracticeResult, PracticeStatus, WordItem } from '../../types/practice';

type Phase = 'idle' | 'selected' | 'uploading' | 'polling' | 'done' | 'error';

const DONE_STATUSES: PracticeStatus[] = ['FEEDBACK_COMPLETE', 'COMPLETED'];

export default function WordPracticePage() {
  const [selectedWord, setSelectedWord] = useState<WordItem | null>(null);
  const [phase, setPhase] = useState<Phase>('idle');
  const [audioId, setAudioId] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState('');
  const [result, setResult] = useState<WordPracticeResult | null>(null);
  const [feedbackSent, setFeedbackSent] = useState<boolean | null>(null);

  const polling = phase === 'polling';

  usePoll(
    async () => {
      if (!audioId) return true;
      try {
        const status = await wordPracticeService.getStatus(audioId);
        setStatusMsg(status);
        if (DONE_STATUSES.includes(status)) {
          const r = await wordPracticeService.getResult(audioId);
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
    2000,
    polling
  );

  const handleWordSelect = (w: WordItem) => {
    setSelectedWord(w);
    setPhase('selected');
    setResult(null);
    setFeedbackSent(null);
  };

  const handleRecorded = async (blob: Blob) => {
    if (!selectedWord) {
      showToast('Vui lòng chọn từ trước khi ghi âm', 'error');
      return;
    }
    setPhase('uploading');
    setResult(null);
    setFeedbackSent(null);
    try {
      const { audio_id } = await wordPracticeService.upload(
        blob, selectedWord.surface, selectedWord.reading
      );
      setAudioId(audio_id);
      setPhase('polling');
      setStatusMsg('PENDING');
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: { feedback_vi?: string } } } })
        ?.response?.data?.detail;
      if (detail?.feedback_vi) {
        showToast(detail.feedback_vi, 'error');
      } else {
        showToast('Upload thất bại', 'error');
      }
      setPhase('selected');
    }
  };

  const handleFeedback = async (isCorrect: boolean) => {
    if (!audioId) return;
    try {
      await wordPracticeService.submitFeedback(audioId, isCorrect);
      setFeedbackSent(isCorrect);
      showToast(isCorrect ? 'Cảm ơn phản hồi! 👍' : 'Đã ghi nhận, sẽ cải thiện! 👎', 'success');
    } catch {
      showToast('Không gửi được phản hồi', 'error');
    }
  };

  const handleReset = () => {
    setPhase('idle');
    setSelectedWord(null);
    setResult(null);
    setAudioId(null);
    setFeedbackSent(null);
  };

  return (
    <div className="min-h-screen bg-gray-50">
      <Navbar />
      <div className="max-w-3xl mx-auto px-4 py-8">
        <h1 className="text-2xl font-bold text-gray-800 mb-6">🎤 Luyện từ đơn</h1>

        {/* Word selector */}
        {phase === 'idle' && (
          <Card className="mb-6">
            <h2 className="font-semibold text-gray-700 mb-3">Chọn từ để luyện</h2>
            <WordSelector onSelect={handleWordSelect} />
          </Card>
        )}

        {/* Recording section */}
        {(phase === 'selected' || phase === 'uploading' || phase === 'polling') && selectedWord && (
          <Card className="mb-6">
            <div className="flex items-center justify-between mb-4">
              <div>
                <span className="text-3xl font-bold text-gray-800">{selectedWord.surface}</span>
                <span className="ml-3 text-lg text-gray-400">{selectedWord.reading}</span>
                <span className="ml-2 text-xs px-2 py-0.5 rounded bg-blue-100 text-blue-700">{selectedWord.level}</span>
              </div>
              <button
                onClick={handleReset}
                className="text-xs text-gray-400 hover:text-gray-600 underline"
              >
                Đổi từ
              </button>
            </div>
            <div className="flex flex-col items-center gap-4">
              <AudioRecorder
                onRecorded={handleRecorded}
                disabled={phase !== 'selected'}
              />
              {phase === 'uploading' && (
                <div className="flex items-center gap-2 text-sm text-gray-500">
                  <LoadingSpinner size={16} /> Đang tải lên...
                </div>
              )}
              {phase === 'polling' && (
                <div className="flex items-center gap-2 text-sm text-blue-600">
                  <LoadingSpinner size={16} />
                  <span>Đang phân tích... ({statusMsg})</span>
                </div>
              )}
            </div>
          </Card>
        )}

        {/* Result section */}
        {phase === 'done' && result && (
          <div className="space-y-4">
            {/* Score */}
            <Card>
              <ScoreDisplay score={result.score ?? 0} />
            </Card>

            {/* Audio players */}
            {(result.audio.user_url || result.audio.reference_url) && (
              <Card>
                <h3 className="font-semibold text-gray-700 mb-3">Nghe lại</h3>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <AudioPlayer url={result.audio.reference_url} label="🔵 Chuẩn" />
                  <AudioPlayer url={result.audio.user_url} label="🟠 Của bạn" />
                </div>
              </Card>
            )}

            {/* Pitch contour */}
            {result.pitch_contour.user.length > 0 && (
              <Card>
                <h3 className="font-semibold text-gray-700 mb-3">Pitch Contour</h3>
                <PitchContourChart
                  user={result.pitch_contour.user}
                  reference={result.pitch_contour.reference}
                />
              </Card>
            )}

            {/* Mora breakdown */}
            {result.mora_breakdown.length > 0 && (
              <Card>
                <h3 className="font-semibold text-gray-700 mb-3">Chi tiết từng mora</h3>
                <MoraBreakdownTable items={result.mora_breakdown} />
              </Card>
            )}

            {/* Feedback */}
            {(result.feedback || result.skip_reason) && (
              <Card>
                <h3 className="font-semibold text-gray-700 mb-3">Nhận xét</h3>
                {result.feedback
                  ? <FeedbackBox feedback={result.feedback} skipReason={result.skip_reason} />
                  : <FeedbackBox feedback={{ main_error: '', correction_tip: '', example: '', encouragement: '' }} skipReason={result.skip_reason} />}
              </Card>
            )}

            {/* User feedback buttons */}
            {!result.skip_reason && (
              <Card>
                <p className="text-sm text-gray-600 mb-3">Kết quả phân tích có đúng không?</p>
                <div className="flex gap-3">
                  <Button
                    variant={feedbackSent === true ? 'primary' : 'secondary'}
                    onClick={() => handleFeedback(true)}
                    disabled={feedbackSent !== null}
                  >
                    👍 Đúng
                  </Button>
                  <Button
                    variant={feedbackSent === false ? 'danger' : 'secondary'}
                    onClick={() => handleFeedback(false)}
                    disabled={feedbackSent !== null}
                  >
                    👎 Sai
                  </Button>
                </div>
              </Card>
            )}

            <div className="flex gap-3">
              <Button variant="secondary" onClick={() => { setPhase('selected'); setResult(null); setFeedbackSent(null); }}>
                ↩ Thử lại từ này
              </Button>
              <Button variant="secondary" onClick={handleReset}>
                ← Chọn từ khác
              </Button>
            </div>
          </div>
        )}

        {phase === 'error' && (
          <Card>
            <p className="text-red-500 mb-4">Đã xảy ra lỗi khi phân tích.</p>
            <Button variant="secondary" onClick={handleReset}>Thử lại</Button>
          </Card>
        )}
      </div>
    </div>
  );
}
