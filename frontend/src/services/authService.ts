import apiClient from './apiClient';
import type { AuthLoginRequest, AuthLoginResponse, AuthRegisterRequest, User } from '../types/auth';

export const authService = {
  async login(data: AuthLoginRequest): Promise<AuthLoginResponse> {
    const res = await apiClient.post<AuthLoginResponse>('/auth/login', data);
    return res.data;
  },

  async register(data: AuthRegisterRequest): Promise<{ user: User }> {
    const res = await apiClient.post<{ user: User }>('/auth/register', data);
    return res.data;
  },

  async me(): Promise<User> {
    const res = await apiClient.get<User>('/auth/me');
    return res.data;
  },

  async logout(): Promise<void> {
    await apiClient.post('/auth/logout');
  },
};
