---
name: raindrop-organizer-skill
description: Organize and fully control a Raindrop.io bookmark library. Sorts new or unsorted bookmarks into collections with consistent tags (no Raindrop Pro needed), finds duplicates and dead links, and covers every other Raindrop feature: save, import, search, bulk edit, tags, collections, sidebar groups, sharing, highlights, reminders, favorites, covers, export, backups, snapshots and undo. Use for anything involving Raindrop or raindrop.io bookmarks.
version: 1.0.0
license: MIT
platforms: [macos, linux, windows]
required_environment_variables:
  - name: RAINDROP_TOKEN
    prompt: Raindrop.io access token
    help: app.raindrop.io/settings/integrations -> Create new app -> open it -> Create test token
    required_for: all Raindrop API calls
metadata:
  hermes:
    tags: [raindrop, bookmarks, organization, productivity]
    category: productivity
    requires_toolsets: [terminal]
  openclaw:
    requires:
      env: [RAINDROP_TOKEN]
      bins: [python3]
    primaryEnv: RAINDROP_TOKEN
    homepage: https://github.com/bipuldey19/raindrop-organizer-skill
---

# Raindrop Organizer

One skill for everything in Raindrop.io:
- **Keep the library organized.** Sorts new, unsorted and untagged bookmarks into the user's collections with consistent tags, handles duplicates and dead links, and can run on a schedule.
- **Do anything else the user asks.** Covers the whole Raindrop API:
  - bookmarks: save, import, upload, search, bulk edit, trash/restore
  - tags, collections, sidebar groups and sharing
  - highlights, reminders, favorites and covers
  - export, backups, snapshots and undo

  It needs no Raindrop Pro: suggestions, duplicate detection and dead-link checks are its own.

It works for any library (empty, chaotic or already tidy), because it learns
the user's structure and preferences on the first run and stores them in a
config outside the skill folder.

## Files
- `scripts/raindrop.py`: the only way this skill talks to Raindrop. Python 3.9+, standard library, no installs. In this file `rd` means `python3 <this-skill-dir>/scripts/raindrop.py`. Run `rd --help` for every command.
- `references/first-run.md`: environment check and questions, setup interview (questions with options), trial batch, schedule question.
- `references/scenarios.md`: what to do in every library state and edge case. **Consult it whenever something is unusual.**
- `references/classifying.md`: how to choose collections and tags, design a structure, and write plans.
- `references/commands.md`: every feature as user request → command, with safety levels (🟢🟡🟠🔴).
- `references/snapshots.md`: the fixed-format library snapshot (taken at first run and after every change) and `snapshot diff`.
- `references/config.md`: every config option. `references/scheduling.md`: automatic runs per platform. `references/presets.md`: starter structures.
- User data lives in `~/.config/raindrop-organizer-skill/` (override with `RAINDROP_ORGANIZER_HOME`): config, state, undo logs (`runs/`), backups, snapshots.

## Golden rules
1. **Structure needs an explicit yes.** Creating, renaming, merging, moving or
   deleting a collection only happens after the user approves that exact
   change. A plausible guess is not approval. The script enforces it
   (`"approved": true` plus `--confirm-collection-ops`, or
   `collections … --approved`). Scheduled runs never change structure; they
   queue proposals.
2. **Routine work just happens.** Filing bookmarks into existing collections
   and adding tags within the configured limits needs no questions, including
   in scheduled runs.
3. **Respect the user's own choices.** Their notes, their existing filing
   (unless the config allows moves), their tag style, their ignored collections.
4. **Everything is reversible.** Back up before big changes. Every `apply` is
   logged and `rd undo <log>` reverts it. Deletes go to Trash. Never empty
   Trash or bulk-rewrite tags without an explicit request.
5. **Only change collection and tags while organizing.** Never edit titles,
   notes, excerpts, highlights, reminders, favorites, covers, views, groups or
   sharing unless the user asks. Never auto-trash a favorite or a bookmark
   with a note, highlights or a reminder. Skip collections shared with the
   user read-only.
6. **Never handle the token in chat.** Don't ask users to paste it, and never
   print it.

## Which workflow?
Run `rd status` first. Then:

| Situation | Do |
|---|---|
| `Config: MISSING`, or the user wants to set up / start over | **First run**: follow `references/first-run.md` fully. It starts with `rd env` and the environment questions (agent, where the token lives, page checks), then the setup interview. |
| Token missing or rejected (`rd status` fails) | `rd env`, then first-run Step 0 (E2). Never ask for the token in chat. |
| Config present and the user asks to sort or organize, or a scheduled job fires | **Organizing run** (below). Scheduled: add `--unattended`. |
| `queued proposals` > 0 in an interactive session | Show them first (`rd proposals`), get approval, apply the approved ones, `rd proposals --clear`. Then continue. |
| A specific request (save, import, find, bulk move, tags, folders, groups, sharing, highlights, reminders, export…) | `references/commands.md`. |
| "What changed?" / "compare with last week" | `rd snapshot diff …` (`references/snapshots.md`). |

## Organizing run
0. **What changed since last time**: `rd snapshot diff` (last snapshot → live).
   Changes the user made in the app are intent: don't revert them, and learn
   from them.
1. **Sync**: `rd config sync`. Follows renames done in the Raindrop app and
   lists deleted or unmanaged collections. Interactive: ask about unmanaged
   ones (adopt or ignore). Unattended: leave them alone and mention them in
   the report.
2. **Fetch**: `rd fetch` collects unsorted, untagged, new-since-last-run and
   outside-managed bookmarks into `pending.json`. Options: `--days N`,
   `--since DATE`, `--scope new|unsorted|all|collection:C`. If the count is 0,
   go to step 6.
3. **Enrich**: `rd enrich` adds page descriptions and flags `parked` (dead)
   pages (skipped if the config has `environment.page_checks: false`). Errors such as 403, timeout or DNS are **not** proof of death. If you
   have a browser or web-extract tool, use it on important unreadable ones.
4. **Classify** in batches of 50–100. Read the batch with
   `rd pending --offset N --limit 100`. Decide the collection and tags for each
   item using `rd config show` (collection descriptions and vocabularies) and
   `references/classifying.md`. Write a plan JSON (format in classifying.md).
   - Duplicates and dead links: follow the config's `duplicates` / `dead_links` settings.
   - The bookmark needs a collection that doesn't exist: interactive → ask
     (name, description, example bookmarks). Unattended → file it in the
     closest collection and add the create proposal to the report. Never
     create it silently.
   - Unsure: interactive → ask briefly. Unattended → file it in the best guess
     and list it under "needs your decision".
5. **Apply**: `rd apply plan.json --dry-run`, fix anything rejected, then
   `rd apply plan.json` (add `--unattended` for scheduled runs; add
   `--confirm-collection-ops` only when the plan has approved collection
   ops). Repeat steps 4–5 per batch.
6. **Finish**: `rd finish` (only when all batches were applied without
   failures; otherwise leave the run open so the next run retries). Then send
   the report.

## Report format
Keep it short (≤ 25 lines). Lead with what changed:
```
Raindrop: sorted 23 bookmarks
• Development 9 · Design 5 · Entertainment 4 · Tools 3 · Learning 2
• New tags: rust, figma-plugins
• Duplicates: 2 moved to Trash · Dead links: 1 tagged dead-link (example.xyz: domain for sale)
• Needs your decision (1): "Foo dashboard", filed in Tools, couldn't load the page
• Waiting for approval (1): create collection "Recipes" for 6 bookmarks
Undo: rd undo ~/.config/raindrop-organizer-skill/runs/run-20261207T090001Z.json
```
For small runs, list each bookmark as `title → Collection [tags]`. If nothing
was new, say so in one line.

## Pitfalls
- **Inventing structure.** Don't create, rename or merge collections because it "seems cleaner". Propose; wait for a yes.
- **Over-tagging.** 2–3 precise tags beat 4 vague ones. No tags that repeat the collection name, no brand names, no "useful" or "misc".
- **Keyword matching instead of reading.** "rom" in "from", "anima" in "animation". Classify by what the site actually is.
- **Hosting vs. hosted.** A movie site on `*.netlify.app` or `*.pages.dev` belongs with media, not hosting.
- **Login pages.** "Sign in" text means the user saved their own account page; classify by the service.
- **Treating fetch errors as dead links.** Only `parked` (or a page clearly saying "domain for sale / expired / shut down") counts.
- **Running `finish` after a failed apply.** It skips the failed items until they change again.
- **Looping raw API calls yourself.** Use the script; it handles pagination, rate limits (120/min), retries and logs.
- **Very large libraries.** Process in batches and checkpoint. Tell the user the expected time (about 0.55 s per change).

## Verification
- `apply --dry-run` passes before every real apply.
- After a run, `rd status` shows Unsorted at 0, or only items you deliberately left and reported.
- `rd fetch` straight after `finish` returns 0 items, or only bookmarks added since.
- Spot-check 2–3 bookmarks in Raindrop.
