import { useState, useEffect } from 'react';
import { sentencePracticeService } from '../../services/sentencePracticeService';
import { LoadingSpinner } from '../ui/LoadingSpinner';
import type { SentenceItem } from '../../types/practice';

interface SentenceSelectorProps {
  onSelect: (sentence: SentenceItem) => void;
}

export function SentenceSelector({ onSelect }: SentenceSelectorProps) {
  const [level, setLevel] = useState('');
  const [sentenceType, setSentenceType] = useState('');
  const [sentences, setSentences] = useState<SentenceItem[]>([]);
  const [loading, setLoading] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      const items = await sentencePracticeService.getSentences(
        level || undefined,
        sentenceType || undefined
      );
      setSentences(items);
    } catch {
      setSentences([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, [level, sentenceType]);

  const grouped = sentences.reduce<Record<number, SentenceItem[]>>((acc, s) => {
    (acc[s.group] ??= []).push(s);
    return acc;
  }, {});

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
          value={sentenceType}
          onChange={(e) => setSentenceType(e.target.value)}
          className="px-3 py-1.5 border border-gray-300 rounded-lg text-sm focus:outline-none focus:border-blue-500"
        >
          <option value="">Tất cả loại</option>
          <option value="statement">Câu khẳng định</option>
          <option value="question">Câu hỏi</option>
        </select>
        <span className="self-center text-xs text-gray-400">{sentences.length} câu</span>
      </div>

      {loading ? (
        <div className="flex justify-center py-8"><LoadingSpinner size={24} /></div>
      ) : (
        <div className="space-y-3 max-h-72 overflow-y-auto">
          {Object.entries(grouped).map(([group, items]) => (
            <div key={group}>
              <p className="text-xs font-semibold text-gray-400 uppercase tracking-wide mb-1 px-1">
                Nhóm {group}
              </p>
              {items.map((s) => (
                <button
                  key={s.id}
                  onClick={() => onSelect(s)}
                  className="w-full flex items-start justify-between px-3 py-2 rounded-lg
                    border border-gray-100 hover:border-blue-300 hover:bg-blue-50 transition-colors text-left mb-1"
                >
                  <div>
                    <p className="text-base font-semibold text-gray-800">{s.text}</p>
                    <p className="text-xs text-gray-400">{s.reading}</p>
                  </div>
                  <div className="flex items-center gap-2 ml-3 shrink-0">
                    <span className="text-xs px-1.5 py-0.5 rounded bg-purple-100 text-purple-700 font-medium">
                      {s.sentence_type_vi}
                    </span>
                    <span className="text-xs text-gray-400">{s.level}</span>
                  </div>
                </button>
              ))}
            </div>
          ))}
          {sentences.length === 0 && (
            <p className="text-center text-sm text-gray-400 py-6">Không có câu phù hợp</p>
          )}
        </div>
      )}
    </div>
  );
}
