# Raindrop Organizer: an AI skill for Raindrop.io

Give your AI agent full, safe control of your [Raindrop.io](https://raindrop.io)
bookmarks. It sorts everything into clear collections with consistent tags,
removes duplicates, flags dead links, keeps things tidy on a schedule, and
handles everyday requests like "save this", "find my bookmark about X" or
"clean up my tags".

Works with **Claude Code**, **Hermes Agent**, **OpenClaw**, and any agent that
supports the open [Agent Skills](https://agentskills.io) format (`SKILL.md`).

## What it does
- **First-run setup that fits your library.** It scans your bookmarks, tells you
  what it found (empty, chaotic, half-sorted, already tidy), and asks a few
  multiple-choice questions:
  - keep, improve or redesign your collections
  - what may change without asking
  - how to treat your existing tags, duplicates and dead links
  - how many tags per bookmark
  - whether to run automatically (daily, weekly or monthly)
- **Sorts and tags** new, unsorted and untagged bookmarks into your
  collections, using page descriptions, your notes and your existing filing.
- **Never changes your structure behind your back.** Creating, renaming,
  merging or deleting a collection always needs your explicit yes. Scheduled
  runs only do routine filing and tagging and save structural suggestions for
  you to approve.
- **Duplicates and dead links**: moved to Trash, tagged, or just reported, your choice.
- **Full Raindrop control.** Every feature in the API:
  - bookmarks: save, bulk-add, import browser/Pocket/Instapaper exports, upload files
  - search with Raindrop operators, edit, bulk move/tag/favorite, trash/restore
  - tags (rename/merge/delete), collections (nested, views, icons, public/private, merge, clean-up)
  - sidebar **groups**, **sharing** and collaborators
  - **highlights**, **reminders**, **favorites**, covers, filters
  - CSV/HTML/ZIP **export** and Raindrop's server **backups**
- **No Raindrop Pro needed.** Collection and tag suggestions, duplicate
  detection and dead-link checks are done by the skill itself.
- **Snapshots**: one fixed-format JSON of your whole library, saved at setup
  and after every change. `snapshot diff` shows exactly what changed between
  any two points.
- **Protects what you care about**:
  - favorites and bookmarks with notes, highlights or reminders are never auto-deleted
  - read-only shared collections are left alone
  - deleting a collection never silently takes its sub-collections with it
- **Safe by design**:
  - backups before big changes
  - every run logged and undoable (`undo`)
  - deletes go to Trash
  - titles and notes untouched unless you ask
  - the token never handled in chat

## Install

You need **Python 3.9+** (standard library only, no `pip install`) and a
**Raindrop token**.

### 1. Get a Raindrop token
1. Open https://app.raindrop.io/settings/integrations
2. **Create new app** (any name; redirect URL can be `http://localhost`)
3. Open the app, then **Create test token**, then copy it

A test token gives access to your own account only, and it doesn't expire.
Keep it private.

### 2. Install the skill and the token

**Claude Code**
```bash
git clone https://github.com/bipuldey19/raindrop-organizer-skill ~/.claude/skills/raindrop-organizer-skill
```
Make the token available, either in your shell profile:
```bash
echo 'export RAINDROP_TOKEN=your-token' >> ~/.zshrc   # or ~/.bashrc
```
or in `~/.claude/settings.json`: `{"env": {"RAINDROP_TOKEN": "your-token"}}`,
or in the skill's private file: run `python3 ~/.claude/skills/raindrop-organizer-skill/scripts/raindrop.py env --init-token-file`
and edit `~/.config/raindrop-organizer-skill/.env`. This is best for scheduled or cron runs.
Then, in Claude Code: *"Organize my Raindrop bookmarks"* or `/raindrop-organizer-skill`.

**Hermes Agent**
```bash
git clone https://github.com/bipuldey19/raindrop-organizer-skill ~/.hermes/skills/productivity/raindrop-organizer-skill
echo 'RAINDROP_TOKEN=your-token' >> ~/.hermes/.env
```
Hermes also asks for the token securely the first time the skill loads in the
CLI. Use it with `/raindrop-organizer-skill`, or just ask.

**OpenClaw**
```bash
openclaw skills install https://github.com/bipuldey19/raindrop-organizer-skill --global
# or: git clone https://github.com/bipuldey19/raindrop-organizer-skill ~/.openclaw/skills/raindrop-organizer-skill
```
Set the token in your OpenClaw config under
`skills.entries.raindrop-organizer-skill.apiKey` (or `.env.RAINDROP_TOKEN`).

**Any other agent:** clone the repo into the agent's skills folder, set
`RAINDROP_TOKEN`, and tell the agent to read `SKILL.md`.

**Lazy option:** paste the repo URL to your agent and say *"install this skill
and organize my Raindrop"*. `AGENTS.md` tells it how.

### 3. First run
Say *"Set up my Raindrop organizer"*. The agent will:
1. check your environment (`env`): which agent you're in, where the token
   lives, Python, network. It asks where to keep the token (agent settings, a
   private skill file, or your shell profile) and whether it may open pages
   for better sorting. Then it scans your library
2. explain what it found and ask its setup questions
3. propose a structure, and create collections only after you approve the exact names
4. back up your library
5. sort a trial batch of about 20 and show you the result
6. sort the rest after you OK it
7. set up a recurring run, if you want one

## Automatic runs
During setup you can choose daily, weekly or monthly runs. The agent schedules
them with its own scheduler (Hermes cron, OpenClaw jobs, Claude scheduled tasks,
or a system cron entry running `claude -p`); see
[`references/scheduling.md`](references/scheduling.md). Scheduled runs:
- ✅ file new, unsorted and untagged bookmarks into existing collections and add tags
- ✅ handle duplicates and dead links the way you chose
- ✅ send you a short report
- ⏸️ never create, rename, merge or delete collections, or do anything else
  you marked "ask me". Those wait for your approval in your next chat.

## Using it day to day
- *"Save https://example.com"*: added to the right collection with tags (duplicates detected)
- *"Find my bookmarks about Rust async"*
- *"Move the last 5 YouTube links to Entertainment"*
- *"Merge the tags js and javascript"*
- *"Create a Recipes collection and move my food links there"*: asks you to confirm first
- *"Undo the last run"*
- *"Back up my bookmarks"*

## Where your data lives
Nothing personal is stored in the skill folder, so you can update it with
`git pull` safely. Your settings and history live in
`~/.config/raindrop-organizer-skill/` (override with `RAINDROP_ORGANIZER_HOME`):
- `.env` (optional): your token, if you chose the private-file option (chmod 600)
- `config.json`: your collections, tag vocabulary and permissions
- `state.json`: last run and queued proposals
- `runs/`: one log per change set (used by undo)
- `backups/`: full exports
- `snapshots/`: the baseline plus one snapshot per change (`snapshot diff` compares them)

## Command line (optional)
The agent uses `scripts/raindrop.py`, and you can too:
```bash
python3 scripts/raindrop.py --help
python3 scripts/raindrop.py env        # environment check (never prints the token)
python3 scripts/raindrop.py status
python3 scripts/raindrop.py search "#tutorial python"
python3 scripts/raindrop.py backup
python3 scripts/raindrop.py snapshot diff baseline live   # what changed since setup
python3 scripts/raindrop.py collections list               # sidebar tree with groups
python3 scripts/raindrop.py undo ~/.config/raindrop-organizer-skill/runs/run-<timestamp>.json
```

## Privacy and network
- Talks to `api.raindrop.io` with your token. During sorting it may also fetch
  bookmarked pages to read their description and detect dead links. Private
  and local addresses are skipped.
- The token is read from the environment, or from the private file you
  create yourself. The skill never writes it and never shows it in output.

## Contributing
Issues and PRs welcome. Keep `scripts/raindrop.py` dependency-free, and keep
the safety rules in `SKILL.md` intact. See `AGENTS.md` for repo conventions.

## License
MIT. See [LICENSE](LICENSE). Not affiliated with Raindrop.io.
