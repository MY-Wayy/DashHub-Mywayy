# Cross-OS Session Handoff Rule

This project uses `AI_HANDOFF.md` at the repository root to continue AI sessions across macOS/Windows and across different AI tools (Kilo Code, Antigravity).

## When the user says "이어가자", "resume", or starts a new session referencing handoff:

- Read `AI_HANDOFF.md` first before making any edits.
- Verify the current git status and key referenced files against `AI_HANDOFF.md`.
- Briefly summarize the current goal and next step, flag any discrepancies or OS-specific issues, and wait for confirmation (unless the user explicitly asks to proceed immediately).

## When the user says "핸드오프 저장", "save handoff", or ends a session:

- Update `AI_HANDOFF.md` in place with the latest snapshot (do not append full transcripts).
- Include: Metadata (timestamp, OS, tool, git branch/status), Current Goal, Done vs In Progress, Key Decisions & Rejected Approaches, Touched Files, OS/Environment Notes, Exact Next Steps, Open Questions, and a rolling Session Log (keep only the latest 5 entries).
- NEVER write OS-specific absolute paths (`/Users/...`, `C:\...`); always use forward-slash relative paths from the project root.
- NEVER write secrets, tokens, passwords, or `.env` values.
