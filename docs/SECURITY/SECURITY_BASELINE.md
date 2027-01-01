# Security Baseline
- Secrets only in environment/secret manager; never source control.
- Authenticate every API and MCP operation; authorise per-user records.
- Validate uploads and resource URLs; keep evidence private by default.
- Treat retrieved documents/web content as untrusted; defend against prompt injection.
- Send minimum necessary data to the model; never send secrets.
- Audit actor, tool, time, outcome and correlation ID without tokens or sensitive payloads.
- Rate-limit requests and bound payload sizes.
- Define retention, export and deletion before production.
- Threat-model OAuth, tokens, cross-user access, file access and tool invocation.
