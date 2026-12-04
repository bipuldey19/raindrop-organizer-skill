# Everyday control: every Raindrop feature, with safety levels

`rd` = `python3 <skill-dir>/scripts/raindrop.py`. `C` = a collection id, or an
exact name / `Parent / Child` path. `rd --help` lists every flag.

Every command that changes something:
- writes an undo log in `runs/`, so `rd undo <log>` reverts it
- takes a fresh snapshot in `snapshots/` (see `snapshots.md`)

## Safety levels
| Level | What | Rule |
|---|---|---|
| 🟢 Read | search, get, list, info, filters, duplicates, check-links, export, backups, snapshot diff | Do it whenever useful. |
| 🟡 Routine | add, edit, cover, restore, highlights add/edit, filing and tagging via `apply` | Do it when the user asked for it, or within the config's permissions during an organizing run. |
| 🟠 Visible / bulk | `trash`, `bulk`, `import`, `tags rename/merge/delete`, collection display settings (`set`, `cover`, `sort-all`, `expand-all`), `groups hide/show/order`, highlight removal | Say exactly what changes and how many items. Run after an OK (`--yes`). Never in unattended runs. |
| 🔴 Structural / affects others / permanent | collections create, rename, move, delete, merge, clean; `set --public`; groups create, rename, delete, assign; sharing invite, role, remove, unshare; `trash --permanent`; `empty-trash`; raw `api` writes | Explicit yes to the **exact** change (`--approved` / `--yes`). Never in unattended runs. Shared or public collections also need `--shared-ack`. |

## Bookmarks
| User says | Do |
|---|---|
| "Save this link" | `rd add URL --collection C --tags a,b` (choose with the classifier rules). Options: `--title`, `--note`, `--excerpt`, `--important`, `--reminder 2026-12-24T09:00`, `--no-parse`. Duplicates are refused unless `--allow-duplicate`. |
| "Save these 30 links" | Write them to a file (one URL per line, or JSON `[{url, collection, tags, title, note}]`), then `rd add-many FILE --dry-run`, then run it without `--dry-run`. Already-saved links are skipped. |
| "Import my Chrome/Firefox/Pocket/Instapaper export" | `rd import FILE --dry-run` shows folders and counts. Bookmarks go to Unsorted, or `--collection C`. `--folder-tags` turns folder names into tags. After `--yes`, run the organizer to file them. Folders are **not** turned into collections automatically: propose that as a structure change if wanted. |
| "Upload this PDF/image" | `rd upload FILE --collection C`. |
| "Find…" | `rd search "QUERY"` (`--collection C`, `--nested` includes sub-collections). Operators: `#tag`, `-#tag`, `"phrase"`, `-word`, `match:OR`, `title:`, `excerpt:`, `note:`, `link:`, `type:article\|image\|video\|audio\|document`, `created:>2026-01`, `lastUpdate:`, `❤️` (favorites), `notag:true`, `reminder:true`, `file:true`. |
| "Is this already saved?" | `rd exists URL…`. |
| "What is this link?" | `rd parse URL` (title, type, excerpt as Raindrop sees them). |
| "Move / retag / rename / add a note" | `rd edit ID --collection C --add-tags x --remove-tags y --title "…" --note "…"`. Titles and notes only on explicit request. |
| "Mark as favorite" / "unfavorite" | `rd edit ID --important yes\|no`. List with `rd favorites`. |
| "Remind me about this on Friday" | `rd edit ID --reminder 2026-12-11T09:00` (`--reminder none` clears it). List with `rd reminders`. |
| "Fix the cover/thumbnail" | `rd cover ID --url IMG` / `--file PATH` / `--screenshot`. |
| "Refresh this bookmark's info" | `rd edit ID --reparse`. |
| "Put this at the top of the collection" | `rd edit ID --order 0`. |
| "Delete these" | Confirm the list, then `rd trash ID…` (goes to Trash; restorable). Items already in Trash need `--permanent --yes`, and only on explicit request: that deletion can't be undone. |
| "What's in the trash?" / "restore it" | `rd trash-list`, then `rd restore ID --collection C`. |
| "Empty the trash" | Say how many items and that it's permanent. Only after an explicit yes: `rd empty-trash --yes`. |
| "Move all X to Y" / "tag all of these" / "favorite all" | `rd bulk --from C --search "Q" --move-to Y` (or `--add-tags a,b`, `--clear-tags`, `--important yes`, `--cover screenshot`, `--trash`). Always `--dry-run` first, show the count and sample, then `--yes`. `--from all` works; the script batches per collection. |
| "Find duplicates" | `rd duplicates` lists groups and suggests the copy to keep: favorites, notes, highlights or reminders win, then most tags, then oldest. Confirm, then `rd trash` the extras. |
| "Find dead links" | `rd check-links [--collection C]` reports parked or dead pages. Unreadable ≠ dead. Confirm before trashing. |

## Highlights
- List: `rd highlights [--collection C]`.
- Add: `rd highlights add --id ID --text "…" [--note "…" --color yellow|blue|…]`.
- Edit: `rd highlights edit --id ID --hid HIGHLIGHT_ID --note "…"` (highlight ids are shown in the list).
- Remove: `rd highlights remove --id ID --hid H --yes`. The log keeps the old text so it can be re-added.

## Tags
`rd tags list [--collection C]` · `rd tags rename OLD NEW --yes` ·
`rd tags merge a,b --into c --yes` · `rd tags delete x y --yes`.
- Add `--collection C` to limit any of them to one collection.
- Library-wide changes update the config vocabulary automatically.
- Undo logs record every affected bookmark's tags.

For "clean up my tags": `rd tags list`, propose merges and renames as one
list, get an OK, then apply them.

## Collections
| User says | Do |
|---|---|
| "Show my collections" | `rd collections list`: the sidebar tree by group, with flags (shared, public, read-only, view). |
| "Tell me about X" | `rd collections info C`: settings, sub-collections, group, collaborators (names and roles), counts, top tags. |
| "Create / rename / move / delete" | Show the exact change, get a yes, then run it with `--approved`: `create "Name" [--parent C] [--group G] [--view grid]`, `rename C "New"`, `move C --parent P` or `--parent root [--group G]`, `delete C`. A delete is refused while the collection or its sub-collections hold bookmarks; Raindrop would trash them and silently delete the sub-collections. Then `rd config sync`. |
| "Merge A into B" | Explicit yes, then `rd collections merge A --into B --approved` (undoable). Or in a plan: a `merge` collection op. |
| "Remove empty collections" | `rd collections clean` lists them; after a yes, add `--approved`. |
| "Show X as a grid" / "collapse X" | `rd collections set C --view grid\|list\|simple\|masonry` / `--expanded no`, with `--yes`. |
| "Make X public" / "private" | 🔴 Anyone with the link can see a public collection. `rd collections set C --public yes --approved`. |
| "Give X an icon" | `rd collections covers rocket` lists icon URLs. Then `rd collections cover C --url ICON --yes`, or `--file PNG`. |
| "Sort my collections A–Z" | `rd collections sort-all title --yes` (`-title`, `-count`). `expand-all` / `collapse-all` also exist. |

**Read-only collections** (shared with the user as a viewer) can't be changed:
the organizer skips them. **Collaborator** collections: bookmarks can be filed,
but structure belongs to the owner.

## Groups (sidebar sections such as "Home" and "Work")
Groups hold the top-level collections and their order. Sub-collections follow
their parent.
- `rd groups list`
- 🔴 `rd groups create "Work" --approved` · `rename "Old" "New" --approved` · `delete "X" --move-to "Y" --approved` · `assign C1 C2 --group "Work" --approved`
- 🟠 `rd groups hide|show "X" --yes` · `rd groups order "Work,Home" --yes`

The script refuses any change that would drop a collection from every group,
or put one in two groups. New top-level collections go into the config's
`new_collection_group` (default: the first group). Undo restores the previous
layout.

## Sharing
- `rd sharing list C` shows collaborators (names and roles).
- 🔴 Each of these affects other people and needs an explicit yes:
  - `rd sharing invite C --emails a@x,b@y --role viewer|member --approved` (max 10; Raindrop emails them)
  - `rd sharing role C --user ID --role member --approved`
  - `rd sharing remove C --user ID --approved`
  - `rd sharing unshare C --approved` (the owner removes everyone; a collaborator leaves)
- `rd sharing join C --token T --yes` accepts an invitation (token from the email).

Never invite anyone the user didn't name.

## Account, filters and data
- `rd user`: name, groups, counts, app view settings. Email and password changes are out of scope.
- `rd filters [--collection C] [--search Q]`: counts for favorites, untagged, types, top tags and domains.
- `rd export --format csv|html|zip [--collection C] [--search Q]`: a file in `backups/`.
- `rd backups list|create|download --id ID --format html|csv`: Raindrop's own server backups.
- `rd backup`: the skill's full JSON backup, including Trash.
- `rd snapshot take|list|diff`: see `snapshots.md`.
- Anything else in the API: `rd api GET <path>`. Writes: explain, get a yes, then `rd api PUT/POST/DELETE <path> --data '{…}' --yes`. API docs: https://developer.raindrop.io

## Undo
`ls ~/.config/raindrop-organizer-skill/runs/`, pick the newest matching log, then `rd undo <file>`.
- Covers: organizer runs, edits, bulk changes, trash/restore, tag changes, adds and imports (sends the added bookmarks to Trash), collection create/rename/move/merge/set, and group layout.
- Not covered: permanent deletes (they're gone), sharing invitations (already emailed), and removed highlights (the log shows the old text so they can be re-added).

## Never
- Print, log or echo the token.
- Edit titles, notes, excerpts, covers, highlights, reminders or favorites during organizing runs.
- Treat a 403, timeout or DNS error as proof a link is dead.
- Auto-trash a bookmark that's a favorite or has a note, highlights or a reminder. Ask.
- Make 🟠 or 🔴 changes in unattended runs.
