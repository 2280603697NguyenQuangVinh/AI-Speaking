import { create } from 'zustand';
import type { User } from '../types/auth';
import { authService } from '../services/authService';

interface AuthState {
  user: User | null;
  token: string | null;
  isAuthenticated: boolean;
  isInitialized: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, displayName?: string, jlptLevel?: string) => Promise<void>;
  logout: () => void;
  setUser: (user: User) => void;
  initFromStorage: () => Promise<void>;
}

export const useAuthStore = create<AuthState>((set) => ({
  user: null,
  token: localStorage.getItem('access_token'),
  isAuthenticated: !!localStorage.getItem('access_token'),
  isInitialized: false,

  initFromStorage: async () => {
    const token = localStorage.getItem('access_token');
    if (!token) {
      set({ isInitialized: true });
      return;
    }
    set({ token, isAuthenticated: true });
    try {
      const user = await authService.me();
      set({ user, isInitialized: true });
    } catch {
      localStorage.removeItem('access_token');
      set({ token: null, isAuthenticated: false, user: null, isInitialized: true });
    }
  },

  setUser: (user) => set({ user }),

  login: async (email, password) => {
    const res = await authService.login({ email, password });
    localStorage.setItem('access_token', res.accessToken);
    set({ user: res.user, token: res.accessToken, isAuthenticated: true });
  },

  register: async (email, password, displayName, jlptLevel) => {
    await authService.register({ email, password, displayName, jlptLevel });
    const loginRes = await authService.login({ email, password });
    localStorage.setItem('access_token', loginRes.accessToken);
    set({ user: loginRes.user, token: loginRes.accessToken, isAuthenticated: true });
  },

  logout: () => {
    localStorage.removeItem('access_token');
    set({ user: null, token: null, isAuthenticated: false });
    window.location.href = '/login';
  },
}));
