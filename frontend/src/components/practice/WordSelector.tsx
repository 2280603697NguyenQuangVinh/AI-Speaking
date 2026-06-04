import { useState, useEffect } from 'react';
import { wordPracticeService } from '../../services/wordPracticeService';
import { LoadingSpinner } from '../ui/LoadingSpinner';
import type { WordItem } from '../../types/practice';

const ACCENT_LABELS: Record<string, string> = {
  heiban: '平板',
  atamadaka: '頭高',
  nakadaka: '中高',
  odaka: '尾高',
};

const ACCENT_COLORS: Record<string, string> = {
  heiban: 'bg-blue-100 text-blue-700',
  atamadaka: 'bg-red-100 text-red-700',
  nakadaka: 'bg-yellow-100 text-yellow-700',
  odaka: 'bg-green-100 text-green-700',
};

interface WordSelectorProps {
  onSelect: (word: WordItem) => void;
}

export function WordSelector({ onSelect }: WordSelectorProps) {
  const [level, setLevel] = useState('');
  const [accentType, setAccentType] = useState('');
  const [words, setWords] = useState<WordItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      const res = await wordPracticeService.getWords(level || undefined, accentType || undefined, 20);
      setWords(res.words);
      setTotal(res.total);
    } catch {
      setWords([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, [level, accentType]);

  return (
    <div>
      <div className="flex flex-wrap gap-3 mb-4">
        <select
          value={level}
          onChange={(e) => setLevel(e.target.value)}
          className="px-3 py-1.5 border border-gray-300 rounded-lg text-sm focus:outline-none focus:border-blue-500"
        >
          <option value="">Tất cả trình độ</option>
          <option value="N5">N5</option>
          <option value="N4">N4</option>
          <option value="N3">N3</option>
        </select>
        <select
          value={accentType}
          onChange={(e) => setAccentType(e.target.value)}
          className="px-3 py-1.5 border border-gray-300 rounded-lg text-sm focus:outline-none focus:border-blue-500"
        >
          <option value="">Tất cả loại</option>
          <option value="heiban">平板 (Heiban)</option>
          <option value="atamadaka">頭高 (Atamadaka)</option>
          <option value="nakadaka">中高 (Nakadaka)</option>
          <option value="odaka">尾高 (Odaka)</option>
        </select>
        <button
          onClick={load}
          disabled={loading}
          className="px-3 py-1.5 border border-gray-300 rounded-lg text-sm hover:bg-gray-50 disabled:opacity-50"
        >
          🔀 Random
        </button>
        <span className="self-center text-xs text-gray-400">{total} từ</span>
      </div>

      {loading ? (
        <div className="flex justify-center py-8"><LoadingSpinner size={24} /></div>
      ) : (
        <div className="space-y-1.5 max-h-64 overflow-y-auto">
          {words.map((w) => (
            <button
              key={`${w.surface}-${w.reading}`}
              onClick={() => onSelect(w)}
              className="w-full flex items-center justify-between px-3 py-2 rounded-lg
                border border-gray-100 hover:border-blue-300 hover:bg-blue-50 transition-colors text-left"
            >
              <div className="flex items-center gap-3">
                <span className="text-xl font-bold text-gray-800">{w.surface}</span>
                <span className="text-sm text-gray-400">{w.reading}</span>
              </div>
              <div className="flex items-center gap-2">
                <span className={`text-xs px-1.5 py-0.5 rounded font-medium ${ACCENT_COLORS[w.accent_type] ?? 'bg-gray-100 text-gray-600'}`}>
                  {ACCENT_LABELS[w.accent_type] ?? w.accent_type}
                </span>
                <span className="text-xs text-gray-400">{w.level}</span>
              </div>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
