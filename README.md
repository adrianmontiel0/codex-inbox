# Codex Inbox
Set INBOX_PASSWORD to a strong secret. Username: codex.
Local: pip install -r requirements.txt; export INBOX_PASSWORD='your-secret'; uvicorn app:app --host 0.0.0.0 --port 8000
Deploy Dockerfile on an HTTPS hosting service with persistent volume mounted at /data. Set INBOX_PASSWORD in hosting secrets. Do not expose plain HTTP publicly. Use only for files permitted by your employer. Maximum 50 MB per file. Single shared account, no malware scanning. Back up the volume.
CLI: export INBOX_URL=https://your-host; export INBOX_PASSWORD=... (use a secure secret mechanism).
curl -fsS -u "codex:$INBOX_PASSWORD" "$INBOX_URL/api/files"
curl -fsS -u "codex:$INBOX_PASSWORD" "$INBOX_URL/api/files/FILE_ID/download" -o screenshot.png
