import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer,
} from 'recharts';
import type { F0Point } from '../../types/practice';

interface Props {
  user: F0Point[];
  reference?: F0Point[];
}

export function PitchContourChart({ user, reference = [] }: Props) {
  const data = user.map((pt, i) => ({
    time: Math.round(pt.time_ms),
    bạn: pt.f0_hz,
    mẫu: reference[i]?.f0_hz ?? null,
  }));

  return (
    <ResponsiveContainer width="100%" height={200}>
      <LineChart data={data} margin={{ top: 5, right: 10, left: 0, bottom: 5 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
        <XAxis dataKey="time" unit="ms" tick={{ fontSize: 11 }} />
        <YAxis unit="Hz" tick={{ fontSize: 11 }} domain={['auto', 'auto']} />
        <Tooltip formatter={(v) => (v != null && typeof v === 'number') ? `${v.toFixed(0)} Hz` : '—'} />
        <Legend />
        <Line
          type="monotone"
          dataKey="mẫu"
          stroke="#3B82F6"
          dot={false}
          strokeWidth={2}
          connectNulls
        />
        <Line
          type="monotone"
          dataKey="bạn"
          stroke="#F97316"
          dot={false}
          strokeWidth={2}
          connectNulls
        />
      </LineChart>
    </ResponsiveContainer>
  );
}
