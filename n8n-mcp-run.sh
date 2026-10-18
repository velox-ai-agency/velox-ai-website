#!/usr/bin/env bash
# Recreate the n8n-mcp container. Run this if the container is ever lost.
# Secrets: N8N_API_KEY (n8n public API key) and AUTH_TOKEN live in
#   /home/ubuntu/backups/n8n-mcp-authtoken.txt  (chmod 600)
# The n8n API key is stored in /home/ubuntu/backups/n8n-env-current.txt and also
# set below via N8N_API_KEY_FILE-free inline value. Update the key here if rotated.
set -euo pipefail

KEY='eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiI3MjgwNmRjZS0xMWNmLTRhMDUtYjhhZS0wZmEwMDNkMDg3OWUiLCJpc3MiOiJuOG4iLCJhdWQiOiJwdWJsaWMtYXBpIiwianRpIjoiMmYyNjEzNDktOTkxMC00NzBjLWIwZDQtNjQ2M2NhMzgzMzBkIiwiaWF0IjoxNzkwMjY5OTY5fQ.XNwUe1SUxqCanAliMeQW0gNQSW919qSS7NBkt02sl2Y'
TOK="$(cat /home/ubuntu/backups/n8n-mcp-authtoken.txt)"

# velox-n8n is the container alias on velox-network; 'n8n' is not resolvable.
# permissive SSRF mode is required because n8n listens on a private Docker IP.
docker run -d \
  --name n8n-mcp \
  --restart unless-stopped \
  --network velox-network \
  -p 3000:3000 \
  -e MCP_MODE=http \
  -e N8N_API_URL=http://velox-n8n:5678 \
  -e N8N_API_KEY="$KEY" \
  -e AUTH_TOKEN="$TOK" \
  -e WEBHOOK_SECURITY_MODE=permissive \
  -e LOG_LEVEL=info \
  ghcr.io/czlonkowski/n8n-mcp:latest

echo "n8n-mcp started. Health: http://localhost:3000/health"
echo "MCP endpoint: http://localhost:3000/mcp  (Bearer \$AUTH_TOKEN)"
