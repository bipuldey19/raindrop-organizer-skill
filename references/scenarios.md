# Scenarios and edge cases

Find the situation, then do what it says. "Ask" always means an explicit
question with options. A scheduled (unattended) run never asks; it does the
routine work and **queues** the rest (see the bottom of this file).

## A. Library states (from `rd scan` → `library_state`)

### A1. `empty`: no bookmarks
- Say so. Offer to set up a structure now (preset or custom) so future saves
  get sorted, and offer to schedule runs.
- Creating collections in an empty library still needs explicit approval of
  the exact names.

### A2. `unorganized`: no collections, or 70%+ unsorted
- Recommend: propose a structure from their bookmarks (`classifying.md` →
  "Designing a structure"), or a preset.
- Present names, descriptions, examples and estimated counts. Wait for
  explicit approval, then create them via `collection_ops` with
  `--confirm-collection-ops`.
- If collections exist but are mostly empty, include them in the proposal:
  keep the good ones and suggest renaming or merging the vague ones (each
  approved).
- Tags: usually there are few; build a fresh vocabulary.

### A3. `partial`: some collections, some tagged, some unsorted
- Recommend: keep the collections, fill gaps, and suggest improvements
  individually.
- Learn each collection's meaning from its sample titles, domains and top
  tags before filing anything into it.
- Existing tags: if they look intentional (consistent and reused), keep them
  (`add-only`) and adopt them into the vocabulary. If they look chaotic,
  recommend `normalize`.

### A4. `organized`: under 10% unsorted, under 20% untagged, clean structure
- Recommend: lock in what exists. Collections stay as they are (`ask` or
  `locked`), `existing_bookmarks: leave`, `tags: add-only`.
- Build the vocabulary from their real tags per collection. Don't invent a
  new style.
- Only new, unsorted and untagged bookmarks get processed.

### A5. `messy`: many tiny, empty or vague collections, tag chaos
- Show the specific problems from `collection_issues` and `tag_issues` (for
  example "8 collections hold 1–2 bookmarks", "`JS`, `js`, `javascript` are
  the same tag").
- Recommend "Keep, but suggest improvements" or "Redesign". Present
  improvements as a numbered list the user can accept item by item ("1, 3,
  4 yes; not 2").
- Tag clean-up: list the merges (`JS` + `js` → `javascript`), get one
  explicit OK for the list, then run `rd tags merge … --into … --yes`. Old tags
  are in the backup.

## B. Collection structure

| Case | What to do |
|---|---|
| Nested collections | Each collection, at any depth, is a valid target. Refer to them as `Parent / Child`. Keep the hierarchy unless the user approves a change. A new sub-collection needs approval like any other. |
| Two collections with the same name (different parents) | Always use the id or the full path. The script refuses ambiguous names. |
| Shared or public collections (`shared: true`) | Never rename, merge, move or delete one without warning that collaborators are affected, then pass `shared_ack`. Filing into it is fine if the config manages it. |
| Collection shared **with** the user read-only (`access: read-only`) | Can't be changed. `fetch` skips it and `apply` refuses it. Don't propose filing into it. Mention it once at setup. |
| User is a **collaborator** (`access: collaborator`) | Bookmarks can be filed into it, but structure belongs to the owner: no rename, move, merge or delete. Items added by others are flagged `added-by-collaborator`; don't move them out without asking. |
| Deleting a collection that has sub-collections | Raindrop deletes all sub-collections too, and trashes their bookmarks. The script refuses while any of them hold bookmarks, and needs explicit `with_subcollections` / `--with-subcollections` even when they're empty. Prefer moving the children out first. |
| A top-level collection isn't in any sidebar group | It's invisible in the app's sidebar. `scan` lists these under `ungrouped_top_level`; offer to assign them to a group. New collections are placed in a group automatically. |
| Collections the user doesn't want managed (e.g. "Work", "Client X") | Add their ids to `ignored_collection_ids`. Never read from them for filing, or move things into or out of them. |
| Unmanaged collection found later (`config sync` → `unmanaged_collections`) | Interactive: ask to adopt it (add to config with a description and tags) or ignore it. Unattended: leave its bookmarks untouched and mention it in the report. |
| User renamed a collection in the Raindrop app | `config sync` follows the rename automatically (ids are authoritative). Mention it in the report. |
| User deleted a collection in the app | `config sync` drops it from config. If future bookmarks would have gone there, propose a replacement (approval needed). |
| A bookmark clearly needs a collection that doesn't exist | Interactive: ask, with a name, description and a few example bookmarks that would go in. Unattended: file it in the closest existing collection and queue a `collection_op` create proposal listing the bookmark ids. Never create it silently. |
| One-off oddball bookmark | Don't propose a collection for a single bookmark. A new collection is worth proposing at about 5+ bookmarks, or when the user asks. |
| Vague names requested ("Misc", "Other", "Temp") | The script refuses them as new collection names. Suggest a descriptive name, or use the closest real collection. |
| Raindrop "Unsorted" | It's a system bucket, not a collection; never "create" it. After a run, Unsorted should be empty unless items were deliberately left there and reported. |
| Trash (id -99) | Ignored by fetch. `restore` moves items back. Never empty Trash unless the user asks (`empty-trash --yes`). |

## C. Bookmarks

| Case | What to do |
|---|---|
| User's note says where it belongs, or what it's for | The note wins over everything else. |
| New bookmark the user already put in a collection | Treat their choice as deliberate. With `existing_bookmarks: leave`, only add tags. |
| Already filed but clearly wrong (`existing_bookmarks: ask`) | Interactive: list the proposed moves for approval. Unattended: queue them. |
| Exact duplicate (`DUPLICATE-of` in `pending`) | Follow the config's `duplicates` setting. Keep the oldest copy; give the newer one the same collection and tags if it's kept. |
| Same site, different page (different video, folder, palette, API call, account) | Not a duplicate. File it normally, consistent with the other pages from that site. |
| Mirrors of one site on different domains (`site.com` / `site.net`) | Not an exact duplicate. Mention it in the report as "possible duplicate"; never auto-delete. |
| Dead or parked (`fetch=parked`) | Follow `dead_links`. Still classify it, so it sits in a sensible place if kept. |
| `fetch` = `http_403`, `timeout`, `dns`, `ssl`, `error`, `private` | **Not proof of death** (bot blocking, outages, LAN-only, proxies). Classify from the title, URL and domain. Never mark dead on these alone. |
| Login or dashboard pages (title like "Sign in", "Dashboard") | The user bookmarked their own account. Classify by the service (domain), not the login page text. |
| Local or LAN URLs (`192.168.*`, `10.*`, `localhost`, `:8080`) | Self-hosted tools or media servers. Classify by title and port conventions (Portainer `:9443`, Jellyfin `:8096`); usually a self-hosted/servers collection or media. |
| Uploaded files, images, PDFs (`type` = `image`/`document`, raindrop.io links) | Classify by title, note and type. Don't try to fetch them. |
| Notes or highlights-only items | Classify by title and note text. Never edit the note. |
| Search results, Google redirects, `translate.goog`, URL shorteners, proxy URLs | Classify by the destination or query intent (a Google search for a movie title is Entertainment). |
| Non-English titles | Classify by meaning. Keep tags in the user's tag language (`preferences.language`); default English kebab-case. |
| Adult, piracy or grey-area sites | Classify neutrally like anything else. Use a neutral tag (`piracy`, `nsfw`) only if that tag is in the user's vocabulary. Don't lecture, and don't refuse to sort. |
| Very long or empty titles | Use domain + description. Never rename the bookmark unless the user asks. |
| Bookmark deleted between fetch and apply | The script notes and skips it. |
| Edited in the app during a run | The script re-reads the current state just before applying. |

## D. Tags

| Case | What to do |
|---|---|
| Uppercase, spaces, emoji in existing tags | Allowed to stay under `add-only`. New tags the skill adds are always lowercase kebab-case. |
| Variants (`JS`, `js`, `javascript`) | Suggest a merge list (interactive only), then `rd tags merge … --into … --yes`. |
| Tag used once | Fine if meaningful. Suggest pruning only during an approved clean-up. |
| Brand or site names as tags (`netflix`) | Avoid; the domain already says it. Exception: if the user's own vocabulary uses them. |
| Tag equals the collection name | Avoid (no `design` tag inside Design). |
| More concepts than `max_tags` | Keep the most specific and most useful-for-search ones. |
| The vocabulary doesn't cover something | `new_tags: allow` adds it (up to `max_new_tags_per_run`), `propose` asks or queues it, `never` means choose the closest existing tag. |

## E. Scale and reliability

| Case | What to do |
|---|---|
| 1,000+ bookmarks | Back up first. Process in batches of 50–100. `processed_ids` makes reruns resume where they stopped. Expect about 0.55 s per change (Raindrop allows 120 requests per minute). |
| 10,000+ bookmarks | Same, but also tell the user how long it will take and offer to do the unsorted ones first. Sample (don't read everything) when designing the structure. |
| HTTP 429 | Handled by the script (waits and retries). |
| HTTP 401 | The token is wrong, revoked or expired (OAuth tokens expire; test tokens don't). Explain how to make a new one. |
| Network blocked (`Cannot reach api.raindrop.io`) | The user must allow the host in their agent's sandbox. |
| `apply` failed partway | Don't run `finish`. Report the failed ids; the next run retries them. `undo <runlog>` reverts what was applied. |
| User wants to revert | `rd undo ~/.config/raindrop-organizer-skill/runs/run-….json` restores collections and tags, recreates merged collections, and removes created ones if they're empty. |
| Run interrupted (Ctrl-C, crash) | State is checkpointed. Re-run `fetch`; processed items are skipped until `finish`. |

## F. Other Raindrop features (respect them even if you don't use them)

| Feature | Rule |
|---|---|
| **Groups** (sidebar sections such as "Home" and "Work") | They're part of the user's structure: creating, renaming, deleting or reassigning a group needs approval, like a collection. Put new top-level collections in `new_collection_group`. If it isn't set and there are several groups, ask during first run (Q9b). Never reorder groups or hide them unasked. |
| **Favorites** (`important`) | A strong user signal. Never unfavorite during organizing. In a duplicate group, keep the favorite. Never auto-trash a favorite. |
| **Notes / highlights / reminders** | The user invested in these bookmarks. `fetch` flags them; they're the preferred copy among duplicates. `apply` refuses to auto-trash them (interactive: needs `approved`; unattended: queued). Never edit or clear them while organizing. |
| **Uploaded files** (`file`, domain `raindrop.io`) | No web page to read. Classify by file name, title and type; never treat them as dead links. |
| **Views, covers, icons, colours, sort order, expanded state** | Cosmetic, but the user's choice. Never change them during organizing; only on request (🟠). |
| **Public collections** | Anything filed into a public collection becomes visible to anyone with the link. Never file a bookmark into a public collection unless it's clearly meant for it (its collection description says so, or the user asked). When unsure, file elsewhere and mention it. |
| **Sharing invitations** | They send emails to other people. Only on explicit request, only to the addresses the user gave. |
| **Trash** | Deleting from Trash is permanent. `trash` refuses items already in Trash unless `--permanent --yes`. `bulk --from trash --trash` needs `--permanent`. |
| **Collaborator-added bookmarks** (`added-by-collaborator`) | Belong to a shared collection's flow. Don't move them out or retag heavily without asking. |
| **Imports** | `import` drops bookmarks into Unsorted (or a chosen collection). Then the normal organizing run files them. Browser folders aren't turned into collections without approval; suggest it as a structure proposal if the folders are meaningful. |
| **Reminders on bookmarks being moved** | Moving keeps the reminder. Never clear it. |
| **Changes made in the Raindrop app between runs** | `rd snapshot diff` at the start of a run shows them. A bookmark the user moved or retagged by hand reflects their intent: don't undo it, and learn from it (update the collection description or vocabulary if it reveals a rule). |

## G. Scheduled (unattended) runs

Run with `--unattended`. Rules:
- **Do the routine job without asking:**
  - file new, unsorted and untagged bookmarks into existing collections
  - add tags from the vocabulary, plus new tags within `max_new_tags_per_run` when `new_tags: allow`
  - handle duplicates and dead links per config
- **Never, in an unattended run:**
  - create, rename, merge, move or delete collections
  - move already-filed bookmarks when the config says `ask`
  - replace tags when the config says `ask`
  - empty Trash
  - run tag rename/merge/delete
  - make raw API writes
  - change groups, sharing, public status, views or covers
  - auto-trash favorites or bookmarks with notes, highlights or reminders

  The script queues these as proposals (`rd proposals`).
- If a bookmark truly needs a non-existent collection, file it in the closest
  match and queue the create proposal, listing which bookmarks would move.
- End with a short report, including "N proposals waiting for you".
- The next interactive session starts by showing the queued proposals, asking
  for approval, applying the approved ones, then running `rd proposals --clear`.
