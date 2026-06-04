interface ScoreDisplayProps {
  score: number;
  label?: string;
}

export function ScoreDisplay({ score, label = 'Điểm tổng' }: ScoreDisplayProps) {
  const color =
    score >= 80 ? 'text-green-500' :
    score >= 60 ? 'text-yellow-500' :
    'text-red-500';

  const stars = Math.round(score / 20);

  return (
    <div className="flex flex-col items-center gap-1">
      <span className="text-sm text-gray-500">{label}</span>
      <span className={`text-6xl font-bold tabular-nums ${color}`}>
        {Math.round(score)}
      </span>
      <span className="text-gray-300 text-sm">/100</span>
      <div className="flex gap-0.5 text-2xl mt-1">
        {Array.from({ length: 5 }).map((_, i) => (
          <span key={i} className={i < stars ? 'text-yellow-400' : 'text-gray-200'}>★</span>
        ))}
      </div>
    </div>
  );
}
