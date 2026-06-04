export interface User {
  id: string;
  email: string;
  displayName: string | null;
  avatarUrl: string | null;
  jlptLevel: string | null;
  isAdmin: boolean;
}

export interface AuthLoginRequest {
  email: string;
  password: string;
}

export interface AuthRegisterRequest {
  email: string;
  password: string;
  displayName?: string;
  jlptLevel?: string;
}

export interface AuthLoginResponse {
  user: User;
  accessToken: string;
}
