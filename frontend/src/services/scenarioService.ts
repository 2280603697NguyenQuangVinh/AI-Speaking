import apiClient from './apiClient';
import type {
  ScenarioSummary,
  CreateSessionResponse,
  ChatResponse,
  DoneResponse,
} from '../types/scenario';

export const scenarioService = {
  async list(): Promise<ScenarioSummary[]> {
    const res = await apiClient.get<ScenarioSummary[]>('/api/v1/scenarios/');
    return res.data;
  },

  async createSession(scenarioId: string): Promise<CreateSessionResponse> {
    const res = await apiClient.post<CreateSessionResponse>(
      `/api/v1/scenarios/${scenarioId}/sessions`
    );
    return res.data;
  },

  async chat(
    sessionId: string,
    message: string,
    audioId: string | null = null
  ): Promise<ChatResponse> {
    const res = await apiClient.post<ChatResponse>(
      `/api/v1/scenarios/sessions/${sessionId}/chat`,
      { message, audio_id: audioId }
    );
    return res.data;
  },

  async done(sessionId: string, userInput: string | null): Promise<DoneResponse> {
    const res = await apiClient.post<DoneResponse>(
      `/api/v1/scenarios/sessions/${sessionId}/done`,
      { user_input: userInput }
    );
    return res.data;
  },

  async getSessionResult(sessionId: string): Promise<DoneResponse> {
    const res = await apiClient.get<DoneResponse>(
      `/api/v1/scenarios/sessions/${sessionId}/result`
    );
    return res.data;
  },

  async uploadForTranscript(audioBlob: Blob): Promise<{ audio_id: string; transcript: string }> {
    const form = new FormData();
    form.append('audio_file', audioBlob, 'recording.wav');
    const res = await apiClient.post<{ audio_id: string; transcript: string; confidence: number }>(
      '/api/v1/asr/upload',
      form,
      { headers: { 'Content-Type': 'multipart/form-data' } }
    );
    return { audio_id: res.data.audio_id, transcript: res.data.transcript };
  },
};
