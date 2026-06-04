interface WaveformChartProps {
  user: number[];
  reference?: number[];
  height?: number;
}

export function WaveformChart({ user, reference = [], height = 72 }: WaveformChartProps) {
  const w = 400;
  const h = height;
  const pad = 4;

  const series = [
    { data: reference, color: '#3B82F6', label: 'Mẫu' },
    { data: user, color: '#F97316', label: 'Bạn' },
  ].filter((s) => s.data.length > 0);

  if (series.length === 0) {
    return <p className="text-xs text-gray-400 italic">Không có dữ liệu waveform</p>;
  }

  const all = series.flatMap((s) => s.data);
  const min = Math.min(...all);
  const max = Math.max(...all);
  const span = max - min || 1;

  const toPoints = (data: number[]) =>
    data
      .map((v, i) => {
        const x = pad + (i / Math.max(data.length - 1, 1)) * (w - pad * 2);
        const y = h - pad - ((v - min) / span) * (h - pad * 2);
        return `${x},${y}`;
      })
      .join(' ');

  return (
    <div>
      <svg viewBox={`0 0 ${w} ${h}`} className="w-full" role="img" aria-label="So sánh waveform">
        {series.map((s) => (
          <polyline
            key={s.label}
            fill="none"
            stroke={s.color}
            strokeWidth="1.5"
            points={toPoints(s.data)}
          />
        ))}
      </svg>
      <div className="flex gap-3 text-xs text-gray-500 mt-1">
        {series.map((s) => (
          <span key={s.label} className="flex items-center gap-1">
            <span className="inline-block w-3 h-0.5 rounded" style={{ backgroundColor: s.color }} />
            {s.label}
          </span>
        ))}
      </div>
    </div>
  );
}
