import type { FeedbackDetail } from '../../types/practice';

interface FeedbackBoxProps {
  feedback: FeedbackDetail;
  skipReason?: string | null;
}

export function FeedbackBox({ feedback, skipReason }: FeedbackBoxProps) {
  if (skipReason) {
    const messages: Record<string, string> = {
      word_not_in_lexicon: 'Từ này chưa có trong từ điển pitch accent.',
      audio_too_short: 'Audio quá ngắn. Vui lòng thử lại.',
      too_noisy: 'Không nhận được giọng nói rõ ràng. Kiểm tra micro.',
    };
    return (
      <div className="bg-yellow-50 border border-yellow-200 rounded-lg p-4 text-sm text-yellow-800">
        ⚠️ {messages[skipReason] ?? `Không thể phân tích (${skipReason})`}
      </div>
    );
  }

  return (
    <div className="bg-blue-50 border border-blue-100 rounded-lg p-4 space-y-2 text-sm">
      {feedback.main_error && (
        <p><span className="font-medium text-red-600">Lỗi chính: </span>{feedback.main_error}</p>
      )}
      {feedback.correction_tip && (
        <p><span className="font-medium text-blue-700">💡 Gợi ý: </span>{feedback.correction_tip}</p>
      )}
      {feedback.example && (
        <p><span className="font-medium text-gray-600">Ví dụ: </span>{feedback.example}</p>
      )}
      {feedback.encouragement && (
        <p className="text-green-700">🌟 {feedback.encouragement}</p>
      )}
    </div>
  );
}
