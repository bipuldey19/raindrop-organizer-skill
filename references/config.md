# Config reference

Path: `~/.config/raindrop-organizer-skill/config.json` (or `$RAINDROP_ORGANIZER_HOME/config.json`).
Written with `rd config save FILE`, which validates it and links collection
names to Raindrop ids. Never store the token here.

| Field | Values | Meaning |
|---|---|---|
| `permissions.collections` | `ask` · `locked` | `ask`: the agent may *propose* create/rename/merge/move/delete, each executed only after an explicit yes (never in unattended runs). `locked`: the script refuses every collection operation. |
| `permissions.existing_bookmarks` | `leave` · `ask` · `reorganize` | What happens to bookmarks already in a managed collection when the agent thinks another one fits better. `leave`: keep them, only add tags. `ask`: move only with approval (unattended runs queue it). `reorganize`: move freely. |
| `permissions.tags` | `add-only` · `normalize` · `ask` | `add-only`: keep the bookmark's existing tags and append new ones. `normalize`: replace with the planned tags. `ask`: replacing (removing) tags needs approval. |
| `permissions.new_tags` | `allow` · `propose` · `never` | Tags outside the vocabulary. `allow`: added automatically, up to `max_new_tags_per_run`, then queued. `propose`: always needs approval (queued when unattended). `never`: rejected. |
| `scope` | `default` · `new` · `unsorted` | Which bookmarks `fetch` picks up. `default`: unsorted + untagged + new since the last run + anything outside managed collections. `new`: new + unsorted. `unsorted`: only Unsorted. (`--scope all` and `--scope collection:X` are one-off options for re-sorting.) |
| `max_tags` | 1–8 | Tags per bookmark (system tags `dead-link`/`duplicate` don't count). |
| `max_new_tags_per_run` | integer (default 5) | Cap on automatically created tags per run. |
| `duplicates` | `trash` · `tag` · `report` | Newer copy of the same URL: move it to Trash, tag it `duplicate`, or just mention it. |
| `dead_links` | `tag` · `trash` · `report` | Parked or expired pages: tag `dead-link`, move to Trash, or just mention it. |
| `global_tags` | list | Tags allowed in every collection (e.g. `watchlist`). |
| `ignored_collection_ids` | list of ids | Collections the skill never touches (work, shared, private). |
| `collections[]` | `{id, name, description, tags[]}` | The managed collections. `id` is authoritative; `name` is the display path (`Parent / Child` for nested). `description` is one line saying what belongs there. `tags` is that collection's vocabulary. |
| `preferences.language` | e.g. `en` | Language for tags and reports. |
| `preferences.notes` | text | The user's standing rules. Read on every run. |
| `environment.platform` | `claude-code` · `hermes` · `openclaw` · `other` | Agent the user runs this in (first-run E1). Decides token placement and scheduling method. |
| `environment.token_location` | `agent-settings` · `skill-file` · `shell-profile` · `other` | **Where** the token lives (E2). Never the token itself. `skill-file` = `$RAINDROP_ORGANIZER_HOME/.env`, chmod 600. |
| `environment.page_checks` | `true` · `false` | E3. `false`: `enrich` skips opening pages, so classify from title, URL, excerpt and note; no dead-link detection. |
| `new_collection_group` | group title or `null` | Sidebar group that new top-level collections go into. `null`: the first group (ask the user if there are several). |
| `snapshot_after_changes` | `true` · `false` | Save a snapshot automatically after every command that changed something. Default `true`. |
| `snapshots_keep` | integer | How many `snapshot-*.json` to keep (oldest pruned; `baseline.json` always kept). Default 50. |
| `schedule` | object | Record of the automatic run the agent set up: `enabled`, `frequency`, `day`, `time`, `timezone`, `platform`, `job_ref`, `report`. Informational; the platform's scheduler is what actually runs it. |

Other files in the same folder (all managed by the script):
- `state.json`: `last_run`, the run in progress, `processed_ids`, `pending_proposals`
- `pending.json`: the current work list
- `scan.json`: the last library scan
- `runs/`: one log per apply (used by `undo`), plus manual edit logs
- `backups/`: full exports from `rd backup`
- `snapshots/`: `baseline.json`, `latest.json` and one `snapshot-<stamp>.json` per change (see `snapshots.md`).
- `.env`: optional private token file (chmod 600) when `token_location` is `skill-file`.
