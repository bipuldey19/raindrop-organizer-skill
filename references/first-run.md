# First run: scan, interview, set up

Run this when `rd status` says **Config: MISSING**, or when the user asks to
"set up", "start over" or "reconfigure" the organizer.

Goal: understand the library, agree on a structure and permissions with the
user, save them to the config, test on a small batch, then do the full run and
(optionally) set up a schedule.

**Ask questions using your platform's multiple-choice question tool if it has
one** (Claude Code: AskUserQuestion; others: their equivalent). Otherwise ask
as a short numbered list. Ask one group at a time, mark one option as
**(recommended)** based on the scan, and accept free-text answers. Never ask
for the token in chat (see Step 0).

Order: **Step 0 environment questions (E1–E3)** → scan → setup questions (Q1–Q11) → structure → backup + baseline snapshot → trial → full run → schedule.

---

## Step 0: Environment (ask before anything else)
Run `rd env`. It reports, **without printing the token**:
- `platform_guess`
- `token_source` (environment variable / private file / MISSING)
- Python version
- whether `api.raindrop.io` and the general web are reachable
- the data folder and the local timezone

Summarize it in 2–3 lines, then ask the **environment questions** (skip any
already settled by the report, such as a token that already works):

**E1. Which agent am I running in?** Pre-select `platform_guess`.
- Claude Code · Hermes Agent · OpenClaw · Other (say which)

The answer decides where the token goes (E2) and how scheduling works later (Q10).

**E2. Where should your Raindrop token be kept?** Ask only if `token_source`
is MISSING, or the user wants to move it. First give the steps to create
one: https://app.raindrop.io/settings/integrations → **Create new app** (any
name, redirect URL `http://localhost`) → open the app → **Create test token**
→ copy it. Options (recommend the first that fits E1):
- **In my agent's settings** (recommended):
  - Claude Code: `"env": {"RAINDROP_TOKEN": "…"}` in `~/.claude/settings.json`
  - Hermes: `RAINDROP_TOKEN=…` in `~/.hermes/.env` (or the secure prompt Hermes shows when the skill loads)
  - OpenClaw: `skills.entries.raindrop-organizer-skill.apiKey` in the OpenClaw config
- **A private file for this skill**: run `rd env --init-token-file`. It creates
  `~/.config/raindrop-organizer-skill/.env` (chmod 600). The user opens it in an
  editor and replaces `paste-your-token-here`. Best when env vars are hard to
  set, or for system-cron runs.
- **My shell profile**: `export RAINDROP_TOKEN=…` in `~/.zshrc` / `~/.bashrc`. Only works when the agent starts from that shell.

**Never ask for the token in chat, and never write it yourself.** If the user
pastes it anyway, don't repeat it. Tell them to regenerate it after setup
(chat logs keep it), and to put the new one in the chosen place.
After they say it's done, run `rd env` again (a restart may be needed for
agent settings) until `raindrop_api` is `ok`.

**E3. May I open the bookmarked web pages to read descriptions and spot dead links?**
- **Yes** (recommended; much better sorting, and dead-link detection)
- No, use only title, URL and Raindrop's saved excerpt (more private; no dead-link checks)

If `web_access` is blocked, say so: page checks will be skipped until the
user allows web access for the agent, or chooses "No".

**Network problems.** If `raindrop_api` says it can't reach api.raindrop.io,
the agent's sandbox blocks it. Ask the user to allow `api.raindrop.io` (plus
general web, for E3 = yes) in their agent's network settings.

Remember the answers (`environment` in the config, Step 3):
```json
"environment": {"platform": "hermes", "token_location": "agent-settings", "page_checks": true}
```
`token_location` is one of `agent-settings`, `skill-file`, `shell-profile`,
`other`. It records **where** the token lives, never the token itself.

## Step 1: Scan and explain
Run `rd scan`. Read `library_state` and summarize it for the user in 3–6
lines, in plain language. For example:

> You have **842 bookmarks**: 610 unsorted, 12 collections (3 of them hold
> fewer than 3 bookmarks, and "Misc" is vague), 390 tags (many used once, and
> some variants like `JS`/`javascript`). Most saved domains: github.com,
> youtube.com, dev.to…

Also summarize `features_in_use` in one line, but only the parts that apply:
- sidebar groups (and any top-level collections not in a group)
- shared, public, read-only and collaborator collections
- favorites, notes, highlights, reminders
- uploaded files, custom views

For example:

> You use 2 sidebar groups (Home, Work). "Recipes" is public and "Team
> links" is shared with you read-only (I can't change it). 12 favorites and
> 4 bookmarks with reminders: I'll never trash or alter those on my own.

Then follow the branch for that state in `scenarios.md` (section F covers
these features). It decides which
options to recommend below.

If `library_state` is `empty`: say there's nothing to sort yet. Offer to set
up a structure now (preset or custom) so future bookmarks get sorted, and
skip to Step 3.

## Step 2: The interview
Ask these in order. Skip any question whose answer is already obvious from
the user's request (for example, "don't touch my folders" answers Q2).

**Q1. What should I do with your collections?** (options depend on the state)
- *organized*: **Keep them exactly; just sort new bookmarks into them** (recommended) · Keep them, but suggest improvements for me to approve · Redesign the structure from scratch (each change approved)
- *partial / messy*: Keep them; just sort new bookmarks · **Keep them, but suggest improvements for me to approve** (recommended) · Redesign from scratch
- *unorganized / no collections*: **Propose a structure based on my bookmarks** (recommended) · Start from a preset (see `presets.md`) · I'll tell you the collection names

**Q2. Collection changes (create / rename / merge / delete)**
- **Ask me before every change** (recommended): nothing structural happens without my explicit yes
- Never touch my collections: only sort into the ones that exist

There is deliberately **no "change collections automatically" option**.
Structural changes always need an explicit yes, and scheduled runs never make
them; they queue a proposal instead.

**Q3. Bookmarks that are already in a collection**
- **Leave them where they are**; only sort new and unsorted ones (recommended for organized/partial)
- Suggest moves for misfiled ones, and I approve the list
- Re-file everything into the agreed structure (recommended only after a redesign the user approved)

**Q4. Existing tags**
- **Keep my tags; only add missing ones** (recommended if their tags look intentional)
- Replace them with a clean, consistent set (old tags kept in the backup) (recommended for messy tags)
- Show me the tag changes first

**Q5. New tags in the future**
- **Allow new tags when needed, up to N per run** (recommended, N=5; extras wait for approval)
- Propose new tags to me first
- Never add new tags; use only the agreed list

**Q6. Tags per bookmark**: 1–2 · **up to 3** (recommended) · up to 4 · up to 5

**Q7. Duplicates (the same URL saved twice)**
- **Move the newer copy to Trash** (recommended; restorable for a while)
- Tag it `duplicate`
- Just tell me

**Q8. Dead links (domain for sale, expired, shut down)**
- **Tag them `dead-link`** so I can review them (recommended)
- Move them to Trash
- Just tell me

**Q9. Sub-collections** (ask only if the library has nested collections, or the user mentions them)
- Keep it flat · Allow one level (e.g. `Development / Python`) · Keep my existing hierarchy as it is

**Q9b. Sidebar groups** (ask only if there's more than one group, or a top-level collection isn't in any group)
- *Several groups*: "When I create a new collection, which group should it go in?" Options: each group's title (recommend the one holding most collections) · Ask me each time.
  Store the title in `new_collection_group` (`null` = ask each time).
- *Ungrouped top-level collections*: "X and Y aren't in any sidebar group, so the app hides them. Put them in [group]?" Changing groups is structural: it needs a yes, then `rd groups assign X Y --group "…" --approved`.
- Groups themselves are never created, renamed, reordered or deleted without an explicit request.

**Q9c. Public collections** (ask only if any exist)
- "'Recipes' is public: anyone with the link sees it. Should I file new bookmarks into it?" Options: **Only bookmarks that clearly belong there** (recommended) · Never file into public collections (add them to `ignored_collection_ids`).

**Q10. Automatic runs**
- **Weekly** (recommended) · Daily · Monthly · No, I'll run it myself

If they pick one, ask for the day and time (suggest Monday 09:00 in the
timezone `rd env` reported; confirm it, because servers often run on UTC).
Scheduled runs happen on the platform from E1, and need the token to be
available there without a shell. If E2 was "shell profile", recommend moving
it to agent settings or the skill file (`rd env --init-token-file`), and how to get the report: **summary in chat/notification**
(recommended), or also save a markdown report file.

Then explain what scheduled runs will do on their own, in one or two lines:
> Each run sorts new bookmarks into your existing collections, adds tags,
> handles duplicates and dead links as you chose, and sends a short report.
> Anything structural (a new collection, renaming one, or moving
> already-filed bookmarks if you chose "ask") waits for your approval next
> time we talk.

**Q11. Anything to always or never do?** (free text, optional)
For example: "recipes go to Food", "never touch Work", "tag YouTube links `video`".
Store the answer in `preferences.notes` and follow it on every run.

## Step 3: Design or adopt the structure
Follow `classifying.md` → "Designing a structure".
- **Keep existing**: build `collections` from the scan. Write a one-line
  description and an initial tag list for each, taken from its sample titles,
  top domains and top tags.
- **Improve**: same, plus a short numbered list of suggested changes (merge X
  into Y, rename "Misc", delete empty Z). Each is approved individually; the
  user may accept some and not others.
- **New structure**: propose 5–12 collections. For each, give the name, a
  one-line description, about 3 example bookmarks from their library, and the
  estimated count. Ask: "Create these N collections?" Allow edits, and repeat
  until they explicitly say yes. Only then put them in a plan's
  `collection_ops` with `"approved": true`.

Present the tag vocabulary per collection compactly (one line each), and ask
for a quick OK.

Save the config:
1. Write it to a temp file, including the `environment` block from Step 0.
2. `rd config save /tmp/raindrop-config.json`. This validates it and links
   collections that already exist.
3. Approved new collections are created by the first `apply`, using
   `--confirm-collection-ops`.

## Step 4: Safety net
1. `rd backup`: a full JSON backup, including Trash.
2. `rd snapshot take --reason first-run`. This writes the **baseline
   snapshot**: every bookmark with its collection and tags, plus collections,
   groups, tags and filter counts, in one fixed format (`snapshots.md`). From
   then on, a snapshot is saved automatically after every change, and
   `rd snapshot diff` shows exactly what changed between any two points.

Tell the user where both files are.

## Step 5: Trial batch
1. `rd fetch` (on first run, the default scope picks up unsorted and untagged bookmarks).
2. `rd enrich`.
3. Classify the first 15–20 items. Run `rd apply plan.json --dry-run`.
4. Show the user the result as a compact table: bookmark → collection → tags.
5. Ask: **"Does this look right?"** Options: Yes, continue with the rest ·
   Adjust (tell me what to change) · Stop here.
6. Fold their corrections into the config (descriptions, tags, preferences)
   before continuing.

## Step 6: Full run
Process the rest in batches of 50–100 (`pending --offset N --limit 100`). For
each batch: write a plan, apply it, then move to the next batch. After the
last batch, run `rd finish` and send the report (format in SKILL.md).

## Step 7: Schedule (if chosen in Q10)
Follow `scheduling.md` for the platform you're running on. Write the result
into `schedule` in the config (`platform`, `job_ref`), so later runs and the
user know it exists. If you can't create schedules on this platform, tell the
user the exact command or prompt to set it up themselves.

## Re-running the interview
If the user asks to change a setting later, re-ask only that question, update
the config with `config save`, and confirm. Don't redo the whole interview.
