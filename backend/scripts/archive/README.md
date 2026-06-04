# Archive Scripts

Scripts trong thư mục này đã hoàn thành
nhiệm vụ và không cần chạy lại.
Output đã được lưu vào:
  backend/data/prosody_data/
  backend/data/models/
  backend/data/collected_audio_metadata.json

| Script | Output |
|--------|--------|
| filter_jsut.py | jsut_metadata.json |
| filter_cv.py | cv_metadata.json |
| acoustic_relabel.py | acoustic_labels.json |
| analyze_features.py | stdout only |
| deep_analyze_features.py | stdout only |
| generate_pseudo_labels.py | dataset_v2.json |
| extract_embeddings.py | embeddings.json |
| test_wav2vec2_m3.py | test only |
| compute_model_metrics.py | model_registry DB |
| train_xgb_v2.py | accent_xgb_v2.json |
| process_collected_audio.py | collected_audio_metadata.json |
