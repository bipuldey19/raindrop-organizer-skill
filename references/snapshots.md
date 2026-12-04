# Snapshots: the library in one fixed-format JSON

A snapshot is a complete, sorted, diff-friendly record of the library:
- every bookmark, with its collection and tags
- every collection, with its settings
- the sidebar groups
- the tag list
- filter counts

Comparing any two snapshots shows exactly what changed, whether the skill or
the user (in the Raindrop app) made the change.

## When snapshots are taken
- **First run**: `rd snapshot take --reason first-run`. The first snapshot ever is also saved as `baseline.json` and never pruned.
- **Automatically after every command that changed something** (`apply`, `edit`, `bulk`, `trash`, `tags …`, `collections …`, `groups …`, `undo`…). Even a partly failed command gets one. The script prints `Snapshot: <file> (3 moved, 2 retagged…)`.
- **Start of every organizing run**: `rd snapshot diff` compares the last snapshot with the live library, revealing changes the user made in the app since. Use them as hints: a bookmark the user moved by hand shows their intent, so don't move it back.

Config: `snapshot_after_changes` (default `true`) and `snapshots_keep`
(default 50, older ones pruned; the baseline is kept).

## Files
`~/.config/raindrop-organizer-skill/snapshots/`:
- `snapshot-<UTC stamp>.json`: one per change
- `latest.json`: copy of the newest
- `baseline.json`: the first snapshot ever

## Commands
```
rd snapshot take [--reason TEXT]
rd snapshot list
rd snapshot diff [A] [B] [--json] [--limit N]
```
`A` and `B` can each be `latest`, `baseline`, `previous`, `live` (fetched
now, not saved), a file name in the snapshots folder, or a path. The default
is `latest` → `live`.

Examples:
- "What changed since last week?" → `rd snapshot list`, then `rd snapshot diff snapshot-2026….json live`.
- "What did the skill change since I set it up?" → `rd snapshot diff baseline latest`.
- Machine-readable for the agent → add `--json`.

## Format (version 1)
```json
{
  "format": "raindrop-organizer-skill.snapshot",
  "version": 1,
  "taken_at": "2026-12-04T17:07:09.000Z",
  "reason": "after apply",
  "user_id": 123,
  "counts": {"bookmarks": 619, "unsorted": 0, "trash": 78, "collections": 9, "groups": 1, "tags": 114},
  "groups": [
    {"title": "My Collections", "hidden": false, "sort": 0,
     "collection_ids": [69653896, 69653417], "collections": ["Servers & Hosting", "Learning & Research"]}
  ],
  "collections": [
    {"id": 69653322, "name": "AI", "path": "AI", "parent_id": null, "group": "My Collections",
     "count": 46, "shared": false, "public": false, "access_level": 4, "view": "list", "sort": 69653322,
     "expanded": true, "color": null, "cover": null, "collaborators": [],
     "created": "…", "updated": "…"}
  ],
  "tags": [{"name": "api", "count": 30}],
  "filters": {"important": 3, "untagged": 0, "with_notes": 0, "with_highlights": 1, "with_reminders": 0,
              "duplicate_urls": 0, "types": {"link": 581}, "top_domains": {"github.com": 15}},
  "bookmarks": [
    {"id": 385949279, "url": "http://…", "title": "…", "domain": "justinaguilar.com",
     "collection_id": 69653417, "collection": "Learning & Research", "tags": ["css", "tutorial"],
     "type": "link", "important": false, "note": "", "excerpt": "…(≤300 chars)", "cover": "…",
     "reminder": null, "highlights": 0, "file": false, "creator_id": 123,
     "created": "…", "updated": "…"}
  ]
}
```

Rules that keep diffs clean:
- Bookmarks are sorted by `id`, collections by `path`, and tags by `name`; each bookmark's tags are sorted too.
- Unsorted shows as `collection_id: -1`, `collection: "Unsorted"`. Trash items aren't listed, only counted.
- Collaborators list `id`, `name` and `role`. Emails of other people are never stored.
- `access_level`: 1 public read-only, 2 read-only, 3 collaborator, 4 owner.

## Diff output (`--json`)
| Key | Contents |
|---|---|
| `bookmarks_added` / `bookmarks_removed` | id, title, url, collection |
| `bookmarks_moved` | id, title, from, to |
| `bookmarks_retagged` | id, title, added, removed |
| `bookmarks_edited` | id, title, fields (title/url/note/excerpt/cover/important/type/reminder/highlights) |
| `collections_added` / `collections_removed` / `collections_renamed` | paths (renamed has from/to) |
| `collections_changed` | parent, group, shared, public, view, expanded, cover, access, collaborators changes |
| `collection_counts` | path → [before, after] |
| `groups_changed` | group titles whose members, order or visibility changed |
| `tags_added` / `tags_removed` / `tag_counts` | |
| `filters_changed` / `counts` | [before, after] |
