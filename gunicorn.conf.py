# Gunicorn 設定：NLLB CPU 推論較慢，延長 worker timeout 避免中途被 SIGKILL
timeout = 180
graceful_timeout = 30
