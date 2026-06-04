import apiClient from './apiClient';
import type { WordPracticeResult, PracticeStatus, WordItem } from '../types/practice';

export const wordPracticeService = {
  async upload(audioBlob: Blob, word: string, reading: string): Promise<{ audio_id: string }> {
    const form = new FormData();
    form.append('audio_file', audioBlob, 'recording.wav');
    form.append('word', word);
    form.append('reading', reading);
    const res = await apiClient.post<{ audio_id: string; status: string }>(
      '/api/v1/word-practice/upload',
      form,
      { headers: { 'Content-Type': 'multipart/form-data' } }
    );
    return { audio_id: res.data.audio_id };
  },

  async getStatus(audioId: string): Promise<PracticeStatus> {
    const res = await apiClient.get<{ status: PracticeStatus }>(
      `/api/v1/word-practice/${audioId}/status`
    );
    return res.data.status;
  },

  async getResult(audioId: string): Promise<WordPracticeResult> {
    const res = await apiClient.get<WordPracticeResult>(
      `/api/v1/word-practice/${audioId}/result`
    );
    return res.data;
  },

  async getWords(level?: string, accentType?: string, limit = 20): Promise<{ total: number; words: WordItem[] }> {
    const params: Record<string, string | number> = { limit };
    if (level) params.level = level;
    if (accentType) params.accent_type = accentType;
    const res = await apiClient.get<{ total: number; words: WordItem[] }>(
      '/api/v1/word-practice/words',
      { params }
    );
    return res.data;
  },

  async submitFeedback(audioId: string, isCorrect: boolean): Promise<void> {
    await apiClient.post(`/api/v1/word-practice/${audioId}/feedback`, {
      is_correct: isCorrect,
      note: null,
    });
  },
};
