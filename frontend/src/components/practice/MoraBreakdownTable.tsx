import type { MoraBreakdownItem } from '../../types/practice';

export function MoraBreakdownTable({ items }: { items: MoraBreakdownItem[] }) {
  if (!items.length) return null;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="bg-gray-50 text-gray-500 text-left">
            <th className="px-3 py-2 font-medium">Mora</th>
            <th className="px-3 py-2 font-medium">Chuẩn</th>
            <th className="px-3 py-2 font-medium">Bạn</th>
            <th className="px-3 py-2 font-medium">Kết quả</th>
          </tr>
        </thead>
        <tbody>
          {items.map((m) => (
            <tr key={m.index} className="border-t border-gray-100">
              <td className="px-3 py-2 font-bold text-lg">{m.mora}</td>
              <td className="px-3 py-2">
                <span className={`px-2 py-0.5 rounded text-xs font-mono
                  ${m.expected_hl === 'H' ? 'bg-blue-100 text-blue-700' : 'bg-gray-100 text-gray-600'}`}>
                  {m.expected_hl ?? '?'}
                </span>
              </td>
              <td className="px-3 py-2">
                <span className={`px-2 py-0.5 rounded text-xs font-mono
                  ${m.detected_hl === 'H' ? 'bg-orange-100 text-orange-700' : 'bg-gray-100 text-gray-600'}`}>
                  {m.detected_hl ?? '?'}
                </span>
              </td>
              <td className="px-3 py-2">
                {m.is_uncertain
                  ? <span className="text-yellow-500">⚡ Không chắc</span>
                  : m.is_correct
                  ? <span className="text-green-500">✅ Đúng</span>
                  : <span className="text-red-500">❌ Sai</span>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
