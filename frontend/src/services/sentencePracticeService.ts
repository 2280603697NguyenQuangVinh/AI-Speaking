import apiClient from './apiClient';
import type { SentencePracticeResult, PracticeStatus, SentenceItem } from '../types/practice';

export const sentencePracticeService = {
  async upload(audioBlob: Blob, transcript: string): Promise<{ audio_id: string }> {
    const form = new FormData();
    form.append('audio_file', audioBlob, 'recording.wav');
    form.append('transcript', transcript);
    const res = await apiClient.post<{ audio_id: string; status: string }>(
      '/api/v1/sentence-practice/upload',
      form,
      { headers: { 'Content-Type': 'multipart/form-data' } }
    );
    return { audio_id: res.data.audio_id };
  },

  async getStatus(audioId: string): Promise<PracticeStatus> {
    const res = await apiClient.get<{ status: PracticeStatus }>(
      `/api/v1/sentence-practice/${audioId}/status`
    );
    return res.data.status;
  },

  async getSentences(level?: string, sentenceType?: string): Promise<SentenceItem[]> {
    const params: Record<string, string> = {};
    if (level) params.level = level;
    if (sentenceType) params.sentence_type = sentenceType;
    const res = await apiClient.get<{ sentences: SentenceItem[] }>(
      '/api/v1/sentence-practice/sentences',
      { params }
    );
    return res.data.sentences;
  },

  async getResult(audioId: string): Promise<SentencePracticeResult> {
    const res = await apiClient.get<SentencePracticeResult>(
      `/api/v1/sentence-practice/${audioId}/result`
    );
    return res.data;
  },
};
