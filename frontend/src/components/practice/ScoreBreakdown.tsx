import type { ScoreBreakdown as ScoreBreakdownType } from '../../types/practice';

interface Props {
  breakdown: ScoreBreakdownType;
}

function BreakdownBar({
  label, score, max, feedback,
}: {
  label: string; score: number; max: number; feedback: string;
}) {
  const pct = max > 0 ? Math.round((score / max) * 100) : 0;
  const color = pct >= 80 ? 'bg-green-500' : pct >= 50 ? 'bg-yellow-500' : 'bg-red-500';

  return (
    <div className="mb-4">
      <div className="flex justify-between items-baseline mb-1">
        <span className="text-sm font-medium text-gray-700">{label}</span>
        <span className="text-sm font-bold text-gray-800">{score}/{max}</span>
      </div>
      <div className="h-2 bg-gray-100 rounded-full overflow-hidden">
        <div
          className={`h-full rounded-full transition-all duration-500 ${color}`}
          style={{ width: `${pct}%` }}
        />
      </div>
      {feedback && (
        <p className="text-xs text-gray-500 mt-1">{feedback}</p>
      )}
    </div>
  );
}

export function ScoreBreakdown({ breakdown }: Props) {
  return (
    <div>
      <BreakdownBar
        label="Ngữ điệu (Intonation)"
        score={breakdown.intonation_score}
        max={breakdown.intonation_max}
        feedback={breakdown.intonation_feedback}
      />
      <BreakdownBar
        label="Thanh điệu từ (Downstep)"
        score={breakdown.downstep_score}
        max={breakdown.downstep_max}
        feedback={breakdown.downstep_feedback}
      />
      <BreakdownBar
        label="Mora chính xác"
        score={breakdown.mora_score}
        max={breakdown.mora_max}
        feedback={breakdown.mora_feedback}
      />
      {breakdown.model_note && (
        <p className="text-xs text-gray-400 mt-2 italic">{breakdown.model_note}</p>
      )}
    </div>
  );
}
