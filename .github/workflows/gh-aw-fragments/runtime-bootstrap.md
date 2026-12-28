---
steps:
  - name: Configure Copilot CLI settings
    shell: bash
    run: |
      set -euo pipefail
      mkdir -p ~/.copilot
      CONFIG="$HOME/.copilot/config.json"
      if [ -f "$CONFIG" ]; then
          jq '. + {"chat.customAgentInSubagent.enabled": true}' "$CONFIG" > "$CONFIG.tmp" && mv "$CONFIG.tmp" "$CONFIG"
      else
          echo '{"chat.customAgentInSubagent.enabled":true}' > "$CONFIG"
      fi

  - name: Fetch repository conventions
    shell: bash
    run: |
      set -euo pipefail
      if [ -f "AGENTS.md" ]; then
        cp AGENTS.md /tmp/agents.md
        echo "Repository conventions copied from AGENTS.md to /tmp/agents.md"
      else
        echo "No AGENTS.md found; continuing without repository conventions"
      fi
---

Repository conventions are pre-fetched to `/tmp/agents.md`. Read this file early in your task to understand the codebase's conventions, guidelines, and patterns. If the file doesn't exist, continue without it. When spawning sub-agents, include the contents of `/tmp/agents.md` in each sub-agent's prompt (or tell the sub-agent to read the file directly).
