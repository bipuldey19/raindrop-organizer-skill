# Classifying bookmarks

## Evidence, in order of weight
1. **The user's note and `preferences.notes`.** Explicit wishes win.
2. **The user's own filing.** The current collection and tags, if set deliberately.
3. **The description**: `excerpt`, or `page_desc` / `page_h1` from `enrich`. What the site *does*.
4. **The title.**
5. **The domain and URL path.** `/title/tt…` on imdb.com is a specific film or series; `github.com/<user>/<repo>` is a code repo; a raw IP with a port is a self-hosted panel.
6. **Consistency.** Other bookmarks from the same site should usually be filed the same way. Check `duplicate_of` and earlier decisions in this run.

Judge by meaning, never by substring. "rom" in "from", "anima" in
"animation", "mail" in "Gmail generator" and "app" in "happy" are all traps.

## Choosing the collection
- Use the collection **descriptions in the config**: each says what belongs there.
- Ask "what will the user be doing when they look for this again?" Building
  something → the dev or tools collection. Watching → media. Studying →
  learning. Buying → shopping.
- When two fit, prefer the one that matches the bookmark's **primary
  purpose**, not incidental features. A movie site hosted on `netlify.app` is
  media, not hosting; a PDF converter with an "AI" feature is a tool, not AI.
- An article or tutorial *about* a library goes to learning/tutorials, if such
  a collection exists. The library's own homepage goes to development.
- If nothing fits well: interactive runs ask; unattended runs file it in the
  closest match and note it in the report ("needs your decision").

## Choosing tags
- 1 to `max_tags`, most specific first; 2–3 is typical.
- Pick from the collection's vocabulary in the config, plus `global_tags`.
- Tags exist for **searching and filtering across collections**. Good tags
  describe the kind of thing or the topic (`tutorial`, `icons`, `self-hosted`,
  `python`, `recipes`). Bad tags repeat the collection name, name the brand
  (`netflix`), or are vague (`stuff`, `useful`, `cool`).
- Same concept, same tag everywhere: `tv-series`, not sometimes `tv-shows`.
- Format: lowercase kebab-case ASCII (`machine-learning`). The script enforces it.
- Special tags:
  - `dead-link` and `duplicate` are added by the duplicate and dead-link policies and don't count toward `max_tags`.
  - `watchlist` suits specific films or series the user wants to see, if it's in their vocabulary.

## Designing a structure (first run or redesign)
Use the scan: top domains, sample titles, existing collections and tags.

**Collections**
- **5–12 collections** for most libraries; fewer for small ones (under 100
  bookmarks → 3–6). Each should hold at least ~5 bookmarks.
- Names of 1–3 words that a stranger would understand: "Development",
  "Recipes", "Travel", "Learning & Research". A pair joined with "&" is fine
  when the two belong together.
- **No vague buckets**: Misc, Other, Stuff, Random, Temp, To sort, Read later,
  General. The script refuses them.
- Boundaries should be clear. If you can't explain in one sentence why
  something is in A and not B, merge them or sharpen the descriptions.
- Prefer flat. Suggest sub-collections only when a collection would have
  150+ bookmarks with clear subgroups, or the user asked.
- Write a one-line description for every collection. Future runs classify
  from these.
- Build on what the user has: reuse good existing names, and keep the user's
  wording style (language, "&" vs "and", emoji prefixes if they use them).

**Tag vocabulary**
- 5–25 tags per collection, drawn from what's actually in the library.
- Reuse the user's existing tags when they're meaningful; normalize their
  spelling only with permission.
- Include a few cross-cutting tags in `global_tags` if the user wants them
  (e.g. `watchlist`, `piracy`, `work`).

**Presenting it for approval**
```
Proposed collections (8):
1. Development (≈180): libraries, APIs, docs, repos. e.g. Tailwind docs, Supabase, anime.js
2. Design (≈95): UI kits, fonts, colours, icons, templates. e.g. Coolors, Lucide, uiverse
...
Create these 8 collections? (yes / change: …)
```
Wait for an explicit yes. Partial approvals are fine: create only what was approved.

## Writing the plan
`~/.config/raindrop-organizer-skill/plan.json` (any path works):
```json
{
  "collection_ops": [
    {"op": "create", "name": "Recipes", "description": "Cooking recipes and food blogs",
     "tags": ["vegetarian", "baking", "quick"], "approved": true}
  ],
  "new_tags": [
    {"collection": "Development", "tag": "rust", "approved": true}
  ],
  "items": [
    {"id": 123, "collection": "Development", "tags": ["rust", "tutorial"], "why": "Rust async guide"},
    {"id": 124, "collection": "Recipes", "tags": ["baking"]},
    {"id": 125, "action": "delete", "reason": "duplicate of 98"},
    {"id": 126, "collection": "Design", "tags": ["icons"], "approved": true, "why": "user approved move from Tools"},
    {"id": 127, "action": "skip", "why": "user asked to leave it"}
  ]
}
```
- `collection_ops` op types:
  - `create` (`name`, `description`, `tags`, optional `parent`)
  - `rename` (`id`, `new_name`)
  - `merge` (`from_id`, `into_id`)
  - `move` (`id`, `parent` name/id or `"root"`)
  - `delete` (`id`; empty collections only)

  Every op needs `"approved": true`, and executing them needs
  `--confirm-collection-ops`. Shared collections also need `"shared_ack": true`.
- `"approved": true` on an item is needed only when the config says `ask` for
  that kind of change (moving a filed bookmark, replacing tags), and only after
  the user said yes.
- `delete` reasons:
  - `duplicate…` when `duplicates: trash`
  - `dead…` when `dead_links: trash`
  - `user-request…` when the user asked, interactive runs only
- `why` is for the report; the script ignores it.
- Always `--dry-run` first. Fix every `Plan rejected` line rather than working
  around it.
