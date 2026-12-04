# AGENTS.md

Instructions for AI agents working with this repository: either **installing
and using** it as a skill, or **developing** it.

## If a user gave you this repo URL to install

1. **Find your skills directory** and clone into a folder named
   `raindrop-organizer-skill` (the folder name must match the skill name):
   - Claude Code: `~/.claude/skills/raindrop-organizer-skill` (or `.claude/skills/raindrop-organizer-skill` inside a project)
   - Hermes Agent: `~/.hermes/skills/productivity/raindrop-organizer-skill`
   - OpenClaw: `openclaw skills install <repo-url> --global`, or clone into `~/.openclaw/skills/raindrop-organizer-skill`
   - Other Agent Skills–compatible agents: their skills folder
   - No skills support: clone anywhere and follow `SKILL.md` as instructions.
   ```bash
   git clone <repo-url> <skills-dir>/raindrop-organizer-skill
   ```
2. **Check prerequisites**: `python3 --version` (needs 3.9+). No packages to install.
3. **Environment and token**: run `python3 <dir>/scripts/raindrop.py env`. It
   reports platform, token source, Python and network without printing the
   token. If the token is missing, ask the first-run environment questions
   (`references/first-run.md` Step 0): give the user the steps in `README.md` → "Get a
   Raindrop token" and tell them where to set it for this agent. **Never ask
   them to paste the token into chat**, and never write it into repo files.
4. **Network**: the agent needs to reach `api.raindrop.io` (and general web,
   for dead-link and description checks). If a sandbox blocks it, ask the user
   to allow it.
5. **Start**: read `SKILL.md`, then follow `references/first-run.md`.
   - If your platform needs a restart or reload to pick up new skills, tell the
     user (for example "start a new session").
   - Until then you can still follow `SKILL.md` directly.

## If you are using the skill
`SKILL.md` is the entry point and is authoritative. Key rules:
- Collection create, rename, merge, move or delete requires an explicit user yes for that exact change.
- Routine filing and tagging needs no confirmation, including in scheduled runs.
- Use `scripts/raindrop.py` for every Raindrop call.

## If you are developing this repo

**Layout**
```
SKILL.md                 entry point (frontmatter works for Claude Code, Hermes, OpenClaw)
scripts/raindrop.py      single-file CLI; stdlib only; Python 3.9+
references/*.md          loaded on demand by the agent (progressive disclosure)
templates/config.example.json
README.md · AGENTS.md · LICENSE
```

**Conventions**
- `scripts/raindrop.py` stays dependency-free and single-file. Every write must:
  - go through `call()`, which handles rate limits and retries
  - sleep `PAUSE` between writes
  - be logged in a run log with the before-state, so `undo` can revert it
- Safety gates live in the script, not only in prose:
  - collection ops need `approved` + `--confirm-collection-ops`
  - `--unattended` queues instead of asking
  - tag-wide and permanent operations need `--yes`

  Don't weaken these.
- The skill only edits collection and tags while organizing. Title, note,
  cover, highlights, reminders, favorites, groups and sharing change only on
  explicit request.
- Writes take a snapshot automatically (`auto_snapshot` in `main`). New write
  commands must log their before-state with `change_log()` so `undo` works.
- No Raindrop Pro dependencies: every feature must work on a free account.
- No personal data in the repo. User data belongs in `~/.config/raindrop-organizer-skill/`.
- Keep `SKILL.md` lean; put detail in `references/`.
- Never commit tokens. `.gitignore` excludes `.env` and local data.

**Testing** (needs a token; use a test account or rely on `--dry-run`):
```bash
python3 -m py_compile scripts/raindrop.py
RAINDROP_ORGANIZER_HOME=/tmp/ro-test python3 scripts/raindrop.py status
RAINDROP_ORGANIZER_HOME=/tmp/ro-test python3 scripts/raindrop.py scan --samples 3
RAINDROP_ORGANIZER_HOME=/tmp/ro-test python3 scripts/raindrop.py config save templates/config.example.json
RAINDROP_ORGANIZER_HOME=/tmp/ro-test python3 scripts/raindrop.py fetch --days 7
RAINDROP_ORGANIZER_HOME=/tmp/ro-test python3 scripts/raindrop.py apply plan.json --dry-run
```
Using a separate `RAINDROP_ORGANIZER_HOME` keeps tests away from a real config.

**Raindrop API notes**
- Base `https://api.raindrop.io/rest/v1`, Bearer token, 120 requests/minute.
- System collections: `0` all, `-1` Unsorted, `-99` Trash.
- Docs: https://developer.raindrop.io
