import apiClient from './apiClient';

export interface DatasetBalance {
  jsut_samples: number;
  cv_samples: number;
  learner_samples: number;
  training_pool_total: number;
  training_pool_synthetic_pct: number;
}

export interface AdminStats {
  total_users: number;
  total_audio_records: number;
  total_completed_audio: number;
  total_scoring_records: number;
  total_training_samples: number;
  total_sessions: number;
  active_sessions: number;
  completed_sessions: number;
  avg_overall_score: number | null;
  dataset_balance: DatasetBalance;
}

export interface ModelRegistryItem {
  id: string;
  model_type: string;
  version: string;
  accuracy: number | null;
  training_samples: number | null;
  model_path: string;
  is_active: boolean;
  deployed_at: string | null;
  created_at: string;
}

export interface AdminUser {
  id: string;
  email: string | null;
  name: string | null;
  jlpt_level: string | null;
  created_at: string;
}

export interface ProsodyStats {
  model: {
    pearson_r: number;
    native_mean: number;
    native_std: number;
    learner_mean: number;
    learner_std: number;
    gap: number;
    training_samples: number;
  };
  data: {
    jsut_samples: number;
    cv_samples: number;
    learner_samples: number;
    total_usable: number;
    jsut_questions: number;
    jsut_statements: number;
    cv_questions: number;
    cv_statements: number;
  };
  ablation: {
    with_f0: { pearson_r: number; label: string; color: string };
    without_f0: { pearson_r: number; label: string; color: string };
  };
  feature_separation: {
    statement: { corr: number; dtw_sim: number; pitch_range: number; slope: number };
    question: { corr: number; dtw_sim: number; pitch_range: number; slope: number };
  };
  question_evaluator: {
    method: string;
    components: { name: string; weight: number }[];
    justified_by: string;
  };
  pseudo_label_distribution: {
    high_above_07: number;
    mid_04_to_07: number;
    low_below_04: number;
  };
}

export const adminService = {
  async getStats(): Promise<AdminStats> {
    const res = await apiClient.get<AdminStats>('/api/v1/admin/stats');
    return res.data;
  },

  async getModelRegistry(): Promise<ModelRegistryItem[]> {
    const res = await apiClient.get<ModelRegistryItem[]>('/api/v1/admin/model-registry');
    return res.data;
  },

  async getUsers(limit = 50, offset = 0): Promise<AdminUser[]> {
    const res = await apiClient.get<AdminUser[]>('/api/v1/admin/users', {
      params: { limit, offset },
    });
    return res.data;
  },

  async triggerRetrain(): Promise<{ status: string; message: string; samples_available: number }> {
    const res = await apiClient.post('/api/v1/admin/retrain');
    return res.data;
  },

  async getProsodyStats(): Promise<ProsodyStats> {
    const res = await apiClient.get<ProsodyStats>('/api/v1/admin/prosody-stats');
    return res.data;
  },
};
