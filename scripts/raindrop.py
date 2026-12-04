#!/usr/bin/env python3
"""raindrop-organizer-skill: one CLI for everything the skill does with Raindrop.io.

Standard library only (Python 3.9+). Auth: RAINDROP_TOKEN environment variable, or a
RAINDROP_TOKEN=... line in $RAINDROP_ORGANIZER_HOME/.env (private file, chmod 600).
Per-user data (config, state, backups, run logs) lives in $RAINDROP_ORGANIZER_HOME
(default ~/.config/raindrop-organizer-skill). Nothing personal is stored in the skill folder.

ORGANIZING (classifier workflow)
  env [--init-token-file]        environment check: platform, token source, python, network
  status                         token check + one-line summary
  scan [--samples N]             library profile (first run / health check)
  snapshot [take|list|diff A B]  library snapshot (fixed format) + compare; auto after every change
  backup [--out FILE]            export all bookmarks + collections to JSON
  config path|show|init|sync|save FILE
  fetch [--scope S] [--since D|--days N]   collect bookmarks needing work
  pending [--offset N --limit N] print a compact slice of the work list
  enrich [--force]               page descriptions + dead-link detection
  apply PLAN [--dry-run] [--unattended] [--confirm-collection-ops]
  undo LOG                       revert an applied run or any logged change
  proposals [--clear]            changes queued by unattended runs
  finish                         close the run

EVERYDAY CONTROL (only when the user asks)   safety: R read-only, W routine, Y needs --yes, A needs --approved
  Bookmarks
    add URL [--collection C --tags a,b --title --note --excerpt --cover --important --reminder DATE]   W
    add-many FILE [--collection C] [--dry-run]       JSON list or one URL per line (100 per request)   W
    import FILE [--collection C] [--folder-tags] [--dry-run]  browser/Pocket/Instapaper HTML   Y
    upload FILE [--collection C]                     upload a file (PDF, image...) as a bookmark       W
    search [QUERY] [--collection C] [--sort S] [--nested]   Raindrop search operators work          R
    get ID | parse URL | exists URL...                                                                R
    edit ID [--title --note --excerpt --link --cover --collection --tags --add-tags --remove-tags
             --important yes|no --reminder DATE|none --order N --reparse]                              W
    cover ID --url U | --file F | --screenshot                                                        W
    trash ID... [--permanent --yes]   | restore ID... [--collection C] | trash-list                  W
    bulk --from C [--search Q] [--ids 1,2] [--nested] --move-to C | --add-tags | --clear-tags |
         --important yes|no | --cover URL|screenshot | --trash   [--dry-run]                          Y
    duplicates [--collection C] | check-links [--collection C]  | reminders | favorites               R
    highlights [list] [--collection C] | add --id ID --text T [--note --color] |
               edit --id ID --hid H [--note --color] | remove --id ID --hid H --yes                   W
  Tags
    tags list [--collection C] | rename OLD NEW | merge A,B --into NEW | delete TAG...  [--collection C]  Y
  Collections & sidebar
    collections list | info C | covers [TEXT]                                                         R
    collections create NAME [--parent C --group G --view V --public yes] | rename C NEW |
                move C --parent P|root [--group G] | delete C [--with-subcollections] |
                merge C... --into C | clean                                                           A
    collections set C [--view list|simple|grid|masonry --expanded yes|no --sort N] | cover C --url|--file |
                sort-all title|-title|-count | expand-all | collapse-all                              Y
                (set --public yes|no                                                                  A)
    groups list | create NAME | rename OLD NEW | delete NAME --move-to G | assign C... --group G     A
    groups hide|show NAME | order "A,B,C"                                                             Y
    sharing list C | invite C --emails a,b --role member|viewer | role C --user ID --role R |
            remove C --user ID | unshare C                                                            A
    sharing join C --token T                                                                          Y
  Account & data
    filters [--collection C] [--search Q] | user                                                      R
    export [--format csv|html|zip] [--collection C] [--search Q] [--out FILE]                         R
    backups list | create | download --id ID [--format html|csv]                                      R
    empty-trash --yes                PERMANENT; only on explicit user request                         Y
    api METHOD PATH [--data JSON] [--yes]   raw escape hatch; non-GET needs --yes                     Y

Every command that changes something writes an undo log in runs/ and a new snapshot in snapshots/.
C may be a collection id or an exact collection name ('Parent / Child' for nested ones).
"""
import argparse, datetime as dt, html, ipaddress, json, os, re, sys, time
import urllib.error, urllib.parse, urllib.request
from pathlib import Path
from urllib.parse import parse_qsl, quote, urlencode, urlparse

API = "https://api.raindrop.io/rest/v1"
HOME = Path(os.environ.get("RAINDROP_ORGANIZER_HOME", Path.home() / ".config" / "raindrop-organizer-skill"))
TOKEN_FILE = HOME / ".env"
CONFIG, STATE, PENDING = HOME / "config.json", HOME / "state.json", HOME / "pending.json"
RUNS, BACKUPS, SNAPS = HOME / "runs", HOME / "backups", HOME / "snapshots"
CHANGED = False                                # set by call() after any successful write
READ_ONLY_POSTS = {"/import/url/exists"}   # POSTs that change nothing
TEMPLATE = Path(__file__).resolve().parent.parent / "templates" / "config.example.json"
UNSORTED, TRASH = -1, -99
PAUSE = 0.55                                   # Raindrop: 120 requests/minute per user
TAG_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SYSTEM_TAGS = {"dead-link", "duplicate"}
DEAD_PATTERNS = [
    r"domain (is|may be) for sale", r"buy this domain", r"this domain has expired",
    r"parked free", r"hostname_not_found", r"error 1016", r"deployment is unavailable",
    r"no active service", r"account has been suspended", r"hosting (has )?expired",
    r"is your first and best source for (all of the )?information", r"related searches",
    r"find information, resources and relevant links", r"get this domain",
]
VAGUE = re.compile(r"^(misc|miscellaneous|other|others|stuff|random|temp|temporary|new|untitled|"
                   r"to ?sort|later|read ?later|bookmarks?|links?|general|various|saved|inbox)$", re.I)


# ================================================================== basics ==
def die(msg, code=1):
    print(msg, file=sys.stderr)
    sys.exit(code)


def read_json(path, default=None):
    p = Path(path)
    return json.loads(p.read_text()) if p.exists() else default


def write_json(path, data):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False))
    tmp.replace(p)


def iso(t=None):
    """Raindrop's own timestamp format, so string comparison is safe."""
    t = t or dt.datetime.now(dt.timezone.utc)
    return t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def norm_since(s):
    if not s:
        return None
    try:
        t = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
        if t.tzinfo is None:
            t = t.replace(tzinfo=dt.timezone.utc)
        return iso(t)
    except ValueError:
        die(f"Cannot parse date {s!r}; use e.g. 2026-12-01 or 2026-12-01T09:00:00Z")


def stamp():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def load_config(required=True):
    cfg = read_json(CONFIG)
    if cfg is None and required:
        die(f"No config at {CONFIG}. First run: follow references/first-run.md "
            "(scan -> interview the user -> `config save`).", 3)
    return cfg


def load_state():
    return read_json(STATE, {}) or {}


def save_state(s):
    write_json(STATE, s)


def split_tags(s):
    return [t.strip() for t in (s or "").split(",") if t.strip()]


# ===================================================================== api ==
def token_source():
    """Where the token comes from: ('env'|'file'|None, value). Never print the value."""
    t = os.environ.get("RAINDROP_TOKEN", "").strip()
    if t:
        return "env", t
    if TOKEN_FILE.exists():
        for line in TOKEN_FILE.read_text().splitlines():
            k, _, v = line.strip().removeprefix("export ").partition("=")
            v = v.strip().strip('"').strip("'")
            if k.strip() == "RAINDROP_TOKEN" and v and v != "paste-your-token-here":
                return "file", v
    return None, ""


def token():
    src, t = token_source()
    if not t:
        die("RAINDROP_TOKEN is not set. Create one: https://app.raindrop.io/settings/integrations -> "
            "'Create new app' -> open it -> 'Create test token'. Then set RAINDROP_TOKEN in the agent's "
            f"environment, or put RAINDROP_TOKEN=<token> in {TOKEN_FILE} (run `env --init-token-file`).", 4)
    return t


def call(method, path, body=None, raw=None, ctype=None, binary=False):
    """One API request with retries. body=JSON; raw=bytes (with ctype) for uploads; binary=return bytes."""
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    for attempt in range(6):
        req = urllib.request.Request(API + path, method=method, data=data, headers={
            "Authorization": f"Bearer {token()}", "Content-Type": ctype or "application/json",
            "User-Agent": "raindrop-organizer-skill/1"})
        try:
            with urllib.request.urlopen(req, timeout=120 if binary or raw else 40) as r:
                content = r.read()
                if method != "GET" and path.split("?")[0] not in READ_ONLY_POSTS:
                    global CHANGED
                    CHANGED = True
                if binary:
                    return content
                return json.loads(content) if content else {}
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(int(e.headers.get("Retry-After") or 20) + 1)
                continue
            if e.code == 401:
                die("Raindrop rejected the token (HTTP 401). It may be wrong, revoked, or an expired OAuth "
                    "token. Create a new test token and update RAINDROP_TOKEN.", 4)
            if e.code >= 500 and attempt < 5:
                time.sleep(3 * (attempt + 1))
                continue
            msg = e.read()[:300].decode("utf-8", "ignore")
            raise RuntimeError(f"{method} {path} -> HTTP {e.code}: {msg}")
        except urllib.error.URLError as e:
            if attempt < 5:
                time.sleep(3 * (attempt + 1))
                continue
            die(f"Cannot reach api.raindrop.io ({e.reason}). Check the network / proxy allowlist.", 5)
    raise RuntimeError(f"{method} {path}: gave up after retries")


def multipart(fields=None, files=None):
    """Build a multipart/form-data body with the standard library. files: {field: path}."""
    import mimetypes
    import uuid
    bnd = "----rdorg" + uuid.uuid4().hex
    out = bytearray()
    for k, v in (fields or {}).items():
        out += f'--{bnd}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
    for k, path in (files or {}).items():
        path = Path(path).expanduser()
        if not path.is_file():
            die(f"File not found: {path}")
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        out += (f'--{bnd}\r\nContent-Disposition: form-data; name="{k}"; filename="{path.name}"\r\n'
                f"Content-Type: {mime}\r\n\r\n").encode() + path.read_bytes() + b"\r\n"
    out += f"--{bnd}--\r\n".encode()
    return bytes(out), f"multipart/form-data; boundary={bnd}"


def change_log(kind, entries, **extra):
    """Log a write with before-state so `undo` can revert it. entries: [{"id", "before": {...}}]."""
    path = RUNS / f"{kind}-{stamp()}.json"
    write_json(path, {"kind": kind, "applied_at": iso(), "dry_run": False, "items": entries, **extra})
    return path


def before_of(item, fields=("collection_id", "tags")):
    b = {}
    for f in fields:
        if f == "collection_id":
            b[f] = cid_of(item)
        elif f == "reminder":
            b[f] = {"date": reminder_date(item)} if reminder_date(item) else None
        else:
            b[f] = item.get(f)
    return b


def access_level(col):
    """1 public read-only, 2 collaborator read-only, 3 collaborator write, 4 owner."""
    return (col.get("access") or {}).get("level", 4)


def descendants(cid, cols):
    kids = [c["_id"] for c in cols if parent_of(c) == cid]
    return kids + [d for k in kids for d in descendants(k, cols)]


def get_groups():
    return call("GET", "/user")["user"].get("groups", [])


def put_groups(new, cols=None):
    """Replace the sidebar groups after checking no root collection gets lost or duplicated."""
    cols = cols if cols is not None else all_collections()
    roots = {c["_id"] for c in cols if not parent_of(c)}
    listed = [x for g in new for x in g.get("collections", [])]
    dup = {x for x in listed if listed.count(x) > 1}
    if dup:
        die(f"Collections {sorted(dup)} would be in more than one group.")
    lost = roots - set(listed)
    old_listed = {x for g in get_groups() for x in g.get("collections", [])}
    lost &= old_listed                         # only complain about ones that were grouped before
    if lost:
        die(f"Collections {sorted(lost)} would be dropped from every group (they'd vanish from the sidebar).")
    for i, g in enumerate(new):
        g["sort"] = i
    call("PUT", "/user", {"groups": new})


def ensure_grouped(cid, group_title=None):
    """New root collections must sit in a sidebar group or they don't show in the app."""
    groups = get_groups()
    if any(cid in g.get("collections", []) for g in groups):
        return None
    if not groups:
        groups = [{"title": group_title or "My Collections", "hidden": False, "sort": 0, "collections": []}]
    g = next((g for g in groups if g.get("title") == group_title), groups[0])
    g.setdefault("collections", []).insert(0, cid)
    call("PUT", "/user", {"groups": groups})
    return g["title"]


def reminder_date(item):
    r = item.get("reminder") or {}
    return r.get("date") or r.get("data") if isinstance(r, dict) else None


def curated(item):
    """User-invested bookmarks: never auto-trash these as duplicate/dead."""
    why = []
    if item.get("important"):
        why.append("favorite")
    if (item.get("note") or "").strip():
        why.append("note")
    if item.get("highlights"):
        why.append("highlights")
    if reminder_date(item):
        why.append("reminder")
    return why


def all_items(collection=0, search=None):
    items, page = [], 0
    while True:
        q = f"/raindrops/{collection}?perpage=50&page={page}&sort=-created"
        if search:
            q += "&search=" + quote(search)
        batch = call("GET", q).get("items", [])
        items += batch
        if len(batch) < 50:
            return items
        page += 1
        time.sleep(PAUSE)


def all_collections():
    seen, out = set(), []
    for path in ("/collections", "/collections/childrens"):
        for c in call("GET", path).get("items", []):
            if c["_id"] not in seen:
                seen.add(c["_id"])
                out.append(c)
    return out


def all_tags(collection=0):
    return call("GET", f"/tags/{collection}").get("items", [])


def cid_of(item):
    return (item.get("collection") or {}).get("$id", UNSORTED)


def parent_of(col):
    return (col.get("parent") or {}).get("$id")


def is_shared(col):
    return bool(col.get("collaborators")) or bool(col.get("public"))


def path_names(cols):
    by = {c["_id"]: c for c in cols}

    def name(c, depth=0):
        p = parent_of(c)
        return (name(by[p], depth + 1) + " / " if p in by and depth < 8 else "") + c["title"]
    return {c["_id"]: name(c) for c in cols}


def resolve_collection(ref, cols=None, allow_special=True):
    """Collection id or exact name / 'Parent / Child' path -> id. Fails on ambiguity."""
    if ref is None:
        return None
    s = str(ref).strip()
    special = {"unsorted": UNSORTED, "-1": UNSORTED, "trash": TRASH, "-99": TRASH, "all": 0, "0": 0}
    if allow_special and s.lower() in special:
        return special[s.lower()]
    cols = cols if cols is not None else all_collections()
    if s.lstrip("-").isdigit():
        cid = int(s)
        if any(c["_id"] == cid for c in cols):
            return cid
        die(f"No collection with id {cid}.")
    names = path_names(cols)
    exact = [cid for cid, n in names.items() if n == s]
    if len(exact) == 1:
        return exact[0]
    by_title = [c["_id"] for c in cols if c["title"] == s]
    if len(by_title) == 1:
        return by_title[0]
    if len(by_title) > 1:
        die(f"Collection name {s!r} is ambiguous: " + ", ".join(f"{names[i]} (id {i})" for i in by_title)
            + ". Use the id or the full 'Parent / Child' path.")
    die(f"No collection named {s!r}. Existing: " + ", ".join(sorted(names.values())))


def norm_url(u):
    p = urlparse(u.strip())
    host = p.netloc.lower().removeprefix("www.")
    q = urlencode(sorted((k, v) for k, v in parse_qsl(p.query)
                         if not k.lower().startswith(("utm_", "fbclid", "gclid", "_ga", "mc_", "igshid"))))
    return f"{p.scheme in ('http', 'https') and 'web' or p.scheme}:{host}{p.path.rstrip('/').lower()}" + (f"?{q}" if q else "")


def domain(u):
    return urlparse(u).netloc.lower().removeprefix("www.")


def top(values, n):
    counts = {}
    for v in values:
        counts[v] = counts.get(v, 0) + 1
    return [k for k, _ in sorted(counts.items(), key=lambda kv: -kv[1])[:n]]


def line(i, names):
    c = cid_of(i)
    where = "Unsorted" if c == UNSORTED else "Trash" if c == TRASH else names.get(c, str(c))
    return f"{i['_id']} | {i.get('title', '')[:70]} | {domain(i.get('link', ''))} | {where} [{', '.join(i.get('tags', []))}]"


# ============================================================ organizing ==
def detect_platform():
    e, h = os.environ, Path.home()
    if e.get("CLAUDECODE") or e.get("CLAUDE_CODE_ENTRYPOINT"):
        return "claude-code"
    if e.get("HERMES_HOME") or any(k.startswith("HERMES_") for k in e):
        return "hermes"
    if e.get("OPENCLAW_HOME") or any(k.startswith("OPENCLAW_") for k in e):
        return "openclaw"
    here = str(Path(__file__).resolve())
    for name, marker in (("hermes", ".hermes"), ("openclaw", ".openclaw"), ("claude-code", ".claude")):
        if f"/{marker}/" in here.replace("\\", "/"):
            return name
    return "unknown"


def cmd_env(a):
    """Environment report for first run / troubleshooting. Never prints the token."""
    if a.init_token_file:
        HOME.mkdir(parents=True, exist_ok=True)
        if TOKEN_FILE.exists():
            print(f"{TOKEN_FILE} already exists; not overwriting.")
        else:
            TOKEN_FILE.write_text("# Raindrop test token for raindrop-organizer-skill. Keep private.\n"
                                  "RAINDROP_TOKEN=paste-your-token-here\n")
            print(f"Created {TOKEN_FILE}. Open it in an editor and replace paste-your-token-here.")
        try:
            os.chmod(TOKEN_FILE, 0o600)
        except OSError:
            pass
        return
    src, t = token_source()
    report = {
        "platform_guess": detect_platform(),
        "os": sys.platform,
        "python": sys.version.split()[0],
        "python_ok": sys.version_info >= (3, 9),
        "data_dir": str(HOME),
        "config_present": CONFIG.exists(),
        "token_source": {"env": "environment variable RAINDROP_TOKEN",
                         "file": str(TOKEN_FILE)}.get(src, "MISSING"),
        "token_file_exists": TOKEN_FILE.exists(),
        "timezone": time.strftime("%Z") or "unknown",
        "utc_offset": time.strftime("%z"),
    }
    if src == "file" and TOKEN_FILE.exists() and os.name == "posix" and TOKEN_FILE.stat().st_mode & 0o077:
        report["warning"] = f"{TOKEN_FILE} is readable by others; run: chmod 600 {TOKEN_FILE}"
    if t:
        try:
            report["raindrop_api"] = f"ok (user {call('GET', '/user')['user']['_id']})"
        except SystemExit:
            report["raindrop_api"] = "FAILED (see message above)"
    else:
        report["raindrop_api"] = "not tested (no token)"
    try:
        urllib.request.urlopen(urllib.request.Request("https://example.com", method="HEAD",
                               headers={"User-Agent": "raindrop-organizer-skill"}), timeout=8)
        report["web_access"] = "ok (page checks possible)"
    except Exception as ex:                                # noqa: BLE001
        report["web_access"] = f"blocked or offline ({type(ex).__name__}); page checks will be skipped"
    cfg = load_config(required=False)
    if cfg:
        report["config_environment"] = cfg.get("environment", {})
    print(json.dumps(report, indent=1))



# ================================================================ snapshots ==
# One fixed, sorted, diff-friendly JSON of the whole library. Written at first run (baseline)
# and automatically after every command that changed something. See references/snapshot.md.
SNAP_FORMAT, SNAP_VERSION = "raindrop-organizer-skill.snapshot", 1


def build_snapshot(reason="manual"):
    user = call("GET", "/user")["user"]
    cols = all_collections()
    names = path_names(cols)
    names[UNSORTED] = "Unsorted"
    group_of = {cid: g.get("title") for g in user.get("groups", []) for cid in g.get("collections", [])}
    items = all_items(0)
    unsorted_n = sum(1 for i in items if cid_of(i) == UNSORTED)
    trash_n = call("GET", f"/raindrops/{TRASH}?perpage=1").get("count", 0)
    tags = all_tags()
    f = call("GET", "/filters/0")
    count = lambda k: (f.get(k) or {}).get("count", 0) if isinstance(f.get(k), dict) else 0
    bookmarks = [{
        "id": i["_id"], "url": i.get("link", ""), "title": i.get("title", ""), "domain": i.get("domain", ""),
        "collection_id": cid_of(i), "collection": names.get(cid_of(i), str(cid_of(i))),
        "tags": sorted(i.get("tags", [])), "type": i.get("type", "link"), "important": bool(i.get("important")),
        "note": i.get("note", ""), "excerpt": (i.get("excerpt") or "")[:300], "cover": i.get("cover", ""),
        "reminder": reminder_date(i), "highlights": len(i.get("highlights") or []),
        "file": bool(i.get("file")), "creator_id": (i.get("creatorRef") or {}).get("_id"),
        "created": i.get("created", ""), "updated": i.get("lastUpdate", ""),
    } for i in sorted(items, key=lambda x: x["_id"])]
    per_col = {}
    for b in bookmarks:
        per_col[b["collection_id"]] = per_col.get(b["collection_id"], 0) + 1
    collections = sorted(({
        "id": c["_id"], "name": c["title"], "path": names[c["_id"]], "parent_id": parent_of(c),
        "group": group_of.get(c["_id"]), "count": per_col.get(c["_id"], 0), "shared": is_shared(c),
        "public": bool(c.get("public")), "access_level": access_level(c), "view": c.get("view"),
        "sort": c.get("sort"), "expanded": c.get("expanded"), "color": c.get("color"),
        "cover": (c.get("cover") or [None])[0], "collaborators": collaborators_of(c),
        "created": c.get("created", ""), "updated": c.get("lastUpdate", ""),
    } for c in cols), key=lambda c: c["path"].lower())
    groups = [{"title": g.get("title"), "hidden": bool(g.get("hidden")), "sort": g.get("sort"),
               "collection_ids": g.get("collections", []),
               "collections": [names.get(x, str(x)) for x in g.get("collections", [])]}
              for g in user.get("groups", [])]
    return {
        "format": SNAP_FORMAT, "version": SNAP_VERSION, "taken_at": iso(), "reason": reason,
        "user_id": user["_id"],
        "counts": {"bookmarks": len(bookmarks), "unsorted": unsorted_n, "trash": trash_n,
                   "collections": len(collections), "groups": len(groups), "tags": len(tags)},
        "groups": groups,
        "collections": collections,
        "tags": sorted(({"name": t["_id"], "count": t.get("count", 0)} for t in tags), key=lambda t: t["name"]),
        "filters": {"important": count("important"), "untagged": count("notag"),
                    "with_notes": sum(1 for b in bookmarks if b["note"].strip()),
                    "with_highlights": sum(1 for b in bookmarks if b["highlights"]),
                    "with_reminders": sum(1 for b in bookmarks if b["reminder"]),
                    "duplicate_urls": len(bookmarks) - len({norm_url(b["url"]) for b in bookmarks}),
                    "types": {t["_id"]: t.get("count", 0) for t in f.get("types", [])},
                    "top_domains": {d["_id"]: d.get("count", 0) for d in f.get("domains", [])[:30]}},
        "bookmarks": bookmarks,
    }


def collaborators_of(c):
    """Names + roles of collaborators (no e-mails: they're other people's data)."""
    if not c.get("collaborators"):
        return []
    try:
        return sorted(({"id": x["_id"], "name": x.get("fullName", ""), "role": x.get("role")}
                       for x in call("GET", f"/collection/{c['_id']}/sharing").get("items", [])), key=lambda x: x["id"])
    except RuntimeError:
        return [{"unreadable": True}]


def snap_files():
    return sorted(SNAPS.glob("snapshot-*.json")) if SNAPS.exists() else []


def save_snapshot(reason):
    snap = build_snapshot(reason)
    SNAPS.mkdir(parents=True, exist_ok=True)
    path = SNAPS / f"snapshot-{stamp()}.json"
    prev = read_json(SNAPS / "latest.json")
    for target in (path, SNAPS / "latest.json"):
        write_json(target, snap)
    if not (SNAPS / "baseline.json").exists():
        write_json(SNAPS / "baseline.json", snap)          # first snapshot ever; never pruned
    keep = int((load_config(required=False) or {}).get("snapshots_keep", 50))
    for old in snap_files()[:-keep] if keep > 0 else []:
        old.unlink()
    return path, snap, prev


def load_snap(ref):
    ref = (ref or "latest").strip()
    if ref == "live":
        return build_snapshot("live (not saved)")
    if ref in ("latest", "baseline"):
        d = read_json(SNAPS / f"{ref}.json")
    elif ref == "previous":
        files = snap_files()
        d = read_json(files[-2]) if len(files) >= 2 else None
    else:
        p = Path(ref)
        d = read_json(p if p.exists() else SNAPS / ref)
    if not d:
        die(f"No snapshot {ref!r}. Take one with: snapshot take")
    if d.get("format") != SNAP_FORMAT:
        die(f"{ref}: not a raindrop-organizer-skill snapshot")
    return d


def diff_snapshots(a, b):
    """Structured differences from snapshot a (older) to b (newer)."""
    out = {"from": a.get("taken_at"), "to": b.get("taken_at")}
    A, B = {x["id"]: x for x in a["bookmarks"]}, {x["id"]: x for x in b["bookmarks"]}
    brief = lambda x: {"id": x["id"], "title": x["title"][:80], "url": x["url"], "collection": x["collection"]}
    out["bookmarks_added"] = [brief(B[i]) for i in sorted(B.keys() - A.keys())]
    out["bookmarks_removed"] = [brief(A[i]) for i in sorted(A.keys() - B.keys())]
    moved, retag, edited = [], [], []
    for i in sorted(A.keys() & B.keys()):
        x, y = A[i], B[i]
        if x["collection_id"] != y["collection_id"]:
            moved.append({"id": i, "title": y["title"][:80], "from": x["collection"], "to": y["collection"]})
        if x["tags"] != y["tags"]:
            retag.append({"id": i, "title": y["title"][:80], "added": sorted(set(y["tags"]) - set(x["tags"])),
                          "removed": sorted(set(x["tags"]) - set(y["tags"]))})
        ch = [k for k in ("title", "url", "note", "excerpt", "cover", "important", "type", "reminder", "highlights")
              if x.get(k) != y.get(k)]
        if ch:
            edited.append({"id": i, "title": y["title"][:80], "fields": ch})
    out["bookmarks_moved"], out["bookmarks_retagged"], out["bookmarks_edited"] = moved, retag, edited
    CA, CB = {c["id"]: c for c in a["collections"]}, {c["id"]: c for c in b["collections"]}
    out["collections_added"] = [CB[i]["path"] for i in sorted(CB.keys() - CA.keys())]
    out["collections_removed"] = [CA[i]["path"] for i in sorted(CA.keys() - CB.keys())]
    out["collections_renamed"] = [{"id": i, "from": CA[i]["path"], "to": CB[i]["path"]}
                                  for i in sorted(CA.keys() & CB.keys()) if CA[i]["path"] != CB[i]["path"]]
    out["collections_changed"] = [{"id": i, "path": CB[i]["path"],
                                   **{k: [CA[i].get(k), CB[i].get(k)] for k in ("parent_id", "group", "shared", "public", "view", "expanded", "cover", "access_level", "collaborators")
                                      if CA[i].get(k) != CB[i].get(k)}}
                                  for i in sorted(CA.keys() & CB.keys())
                                  if any(CA[i].get(k) != CB[i].get(k) for k in ("parent_id", "group", "shared", "public", "view", "expanded", "cover", "access_level", "collaborators"))]
    out["collection_counts"] = {CB[i]["path"]: [CA[i]["count"], CB[i]["count"]]
                                for i in sorted(CA.keys() & CB.keys()) if CA[i]["count"] != CB[i]["count"]}
    GA, GB = {g["title"]: g for g in a["groups"]}, {g["title"]: g for g in b["groups"]}
    out["groups_changed"] = sorted(t for t in GA.keys() | GB.keys()
                                   if GA.get(t, {}).get("collection_ids") != GB.get(t, {}).get("collection_ids")
                                   or GA.get(t, {}).get("hidden") != GB.get(t, {}).get("hidden"))
    TA, TB = {t["name"]: t["count"] for t in a["tags"]}, {t["name"]: t["count"] for t in b["tags"]}
    out["tags_added"] = sorted(TB.keys() - TA.keys())
    out["tags_removed"] = sorted(TA.keys() - TB.keys())
    out["tag_counts"] = {t: [TA[t], TB[t]] for t in sorted(TA.keys() & TB.keys()) if TA[t] != TB[t]}
    fa, fb = a["filters"], b["filters"]
    out["filters_changed"] = {k: [fa.get(k), fb.get(k)] for k in fb if not isinstance(fb.get(k), dict)
                              and fa.get(k) != fb.get(k)}
    out["counts"] = {k: [a["counts"].get(k), b["counts"].get(k)] for k in b["counts"]
                     if a["counts"].get(k) != b["counts"].get(k)}
    return out


def diff_summary(d):
    parts = []
    for key, label in (("bookmarks_added", "added"), ("bookmarks_removed", "removed"), ("bookmarks_moved", "moved"),
                       ("bookmarks_retagged", "retagged"), ("bookmarks_edited", "edited"),
                       ("collections_added", "new collections"), ("collections_removed", "deleted collections"),
                       ("collections_renamed", "renamed collections"), ("collections_changed", "changed collections"),
                       ("groups_changed", "changed groups"), ("tags_added", "new tags"),
                       ("tags_removed", "gone tags")):
        if d.get(key):
            parts.append(f"{len(d[key])} {label}")
    return ", ".join(parts) or "no differences"


def auto_snapshot(cmd):
    """After any command that wrote to Raindrop (even partially), record the new state."""
    if not CHANGED or cmd == "snapshot":
        return
    if (load_config(required=False) or {}).get("snapshot_after_changes", True) is False:
        return
    try:
        time.sleep(PAUSE)
        path, snap, prev = save_snapshot(f"after {cmd}")
        print(f"Snapshot: {path.name} ({diff_summary(diff_snapshots(prev, snap)) if prev else 'first snapshot'})")
    except (RuntimeError, SystemExit, OSError) as e:      # never let snapshotting break the real work
        print(f"Warning: snapshot after {cmd} failed ({e}); run `snapshot take` later.", file=sys.stderr)


def cmd_snapshot(a):
    if a.action == "take":
        path, snap, prev = save_snapshot(a.reason or "manual")
        c = snap["counts"]
        print(f"Snapshot saved: {path}\n  {c['bookmarks']} bookmarks, {c['collections']} collections, "
              f"{c['groups']} group(s), {c['tags']} tags, {c['unsorted']} unsorted, {c['trash']} in Trash")
        if prev:
            print("  vs previous: " + diff_summary(diff_snapshots(prev, snap)))
    elif a.action == "list":
        for f in snap_files():
            d = read_json(f) or {}
            print(f"{f.name}  {d.get('reason', ''):<14} {d.get('counts', {}).get('bookmarks', '?')} bookmarks")
        print(f"baseline: {(SNAPS / 'baseline.json').exists()}  latest: {(SNAPS / 'latest.json').exists()}  dir: {SNAPS}")
    else:
        old, new = load_snap(a.a or "latest"), load_snap(a.b or "live")
        d = diff_snapshots(old, new)
        if a.json:
            print(json.dumps(d, indent=1, ensure_ascii=False))
            return
        print(f"From {d['from']} to {d['to']}: {diff_summary(d)}")
        lim = a.limit
        for key in ("bookmarks_added", "bookmarks_removed"):
            for x in d[key][:lim]:
                print(f"  {'+' if key.endswith('added') else '-'} {x['id']} {x['title']} [{x['collection']}]")
        for x in d["bookmarks_moved"][:lim]:
            print(f"  > {x['id']} {x['title']}: {x['from']} -> {x['to']}")
        for x in d["bookmarks_retagged"][:lim]:
            print(f"  # {x['id']} {x['title']}: +{x['added']} -{x['removed']}")
        for x in d["bookmarks_edited"][:lim]:
            print(f"  ~ {x['id']} {x['title']}: {', '.join(x['fields'])}")
        for key in ("collections_added", "collections_removed", "collections_renamed", "collections_changed",
                    "groups_changed", "tags_added", "tags_removed", "filters_changed", "counts"):
            if d[key]:
                print(f"  {key}: {json.dumps(d[key], ensure_ascii=False)[:400]}")
        print("(--json for everything; lists capped at --limit)")


def cmd_status(_):
    me = call("GET", "/user")["user"]
    cols = all_collections()
    total = call("GET", "/raindrops/0?perpage=1").get("count", 0)
    unsorted = call("GET", f"/raindrops/{UNSORTED}?perpage=1").get("count", 0)
    cfg, st = load_config(required=False), load_state()
    print(f"Token OK (user {me['_id']}).")
    print(f"Bookmarks: {total} | unsorted: {unsorted} | collections: {len(cols)} | tags: {len(all_tags())}")
    print(f"Config: {'present' if cfg else 'MISSING -> first run'} ({CONFIG})")
    if cfg:
        print(f"Last finished run: {st.get('last_run', 'never')} | run in progress: {'run_started' in st} | "
              f"queued proposals: {len(st.get('pending_proposals', []))}")


def cmd_scan(a):
    cols = all_collections()
    names = path_names(cols)
    items = all_items(0)
    tags = all_tags()
    total = len(items)
    unsorted = [i for i in items if cid_of(i) == UNSORTED]
    untagged = [i for i in items if not i.get("tags")]
    by_col = {}
    for i in items:
        by_col.setdefault(cid_of(i), []).append(i)
    rows = []
    for c in cols:
        its = by_col.get(c["_id"], [])
        rows.append({"id": c["_id"], "name": names[c["_id"]], "count": len(its), "parent_id": parent_of(c),
                     "shared": is_shared(c), "access": {1: "public-read-only", 2: "read-only", 3: "collaborator",
                                                         4: "owner"}.get(access_level(c), "owner"), "sample_titles": [i.get("title", "")[:80] for i in its[:a.samples]],
                     "top_domains": top([domain(i["link"]) for i in its], 5),
                     "top_tags": top([t for i in its for t in i.get("tags", [])], 8)})

    def key(t):
        k = re.sub(r"[\s_\-.]+", "", t.lower())
        return k[:-1] if k.endswith("s") and len(k) > 3 else k
    groups = {}
    for t in tags:
        groups.setdefault(key(t["_id"]), []).append(t["_id"])
    variants = [g for g in groups.values() if len(g) > 1]
    bad_fmt = [t["_id"] for t in tags if not TAG_RE.match(t["_id"])]
    small = [r["name"] for r in rows if 0 < r["count"] <= 2]
    empty = [r["name"] for r in rows if r["count"] == 0]
    vague = [r["name"] for r in rows if VAGUE.match(r["name"].split(" / ")[-1].strip())]
    dups = {}
    for i in items:
        dups.setdefault(norm_url(i["link"]), []).append(i["_id"])
    dup_groups = [v for v in dups.values() if len(v) > 1]
    types = {}
    for i in items:
        types[i.get("type", "link")] = types.get(i.get("type", "link"), 0) + 1

    groups_raw = get_groups()
    features = {
        "groups": [{"title": g.get("title"), "hidden": bool(g.get("hidden")), "collections": len(g.get("collections", []))}
                   for g in groups_raw],
        "ungrouped_top_level": [names[c["_id"]] for c in cols if not parent_of(c)
                                and not any(c["_id"] in g.get("collections", []) for g in groups_raw)],
        "public_collections": [names[c["_id"]] for c in cols if c.get("public")],
        "shared_collections": [names[c["_id"]] for c in cols if c.get("collaborators")],
        "read_only_collections": [names[c["_id"]] for c in cols if access_level(c) < 3],
        "collaborator_collections": [names[c["_id"]] for c in cols if access_level(c) == 3],
        "custom_views": {names[c["_id"]]: c["view"] for c in cols if c.get("view") not in (None, "list")},
        "favorites": sum(1 for i in items if i.get("important")),
        "with_notes": sum(1 for i in items if (i.get("note") or "").strip()),
        "with_highlights": sum(1 for i in items if i.get("highlights")),
        "with_reminders": sum(1 for i in items if reminder_date(i)),
        "uploaded_files": sum(1 for i in items if i.get("file") or i.get("domain") == "raindrop.io"),
        "trash": call("GET", f"/raindrops/{TRASH}?perpage=1").get("count", 0),
    }
    pu = len(unsorted) / total if total else 0
    pt = len(untagged) / total if total else 0
    if total == 0:
        state = "empty"
    elif not cols or pu >= 0.7:
        state = "unorganized"
    elif len(small) + len(empty) > max(2, len(cols) / 3) or len(variants) > 10 or len(vague) > 1 \
            or (total > 50 and len(tags) > total * 0.8):
        state = "messy"
    elif pu <= 0.1 and pt <= 0.2:
        state = "organized"
    else:
        state = "partial"

    out = {"library_state": state,
           "totals": {"bookmarks": total, "unsorted": len(unsorted), "untagged": len(untagged),
                      "collections": len(cols), "nested_collections": sum(1 for c in cols if parent_of(c)),
                      "shared_collections": sum(1 for c in cols if is_shared(c)), "tags": len(tags),
                      "duplicate_groups": len(dup_groups), "types": types},
           "features_in_use": features,
           "collections": sorted(rows, key=lambda r: -r["count"]),
           "tags_top": [{"tag": t["_id"], "count": t["count"]} for t in sorted(tags, key=lambda t: -t["count"])[:80]],
           "tag_issues": {"variant_groups": variants[:50], "not_kebab_case": bad_fmt[:50],
                          "used_once": sum(1 for t in tags if t["count"] == 1)},
           "collection_issues": {"tiny": small, "empty": empty, "vague_names": vague},
           "unsorted_sample": [{"title": i.get("title", "")[:80], "domain": domain(i["link"])}
                               for i in unsorted[:a.samples * 6]],
           "top_domains": top([domain(i["link"]) for i in items], 30)}
    write_json(HOME / "scan.json", out)
    print(json.dumps(out, indent=1, ensure_ascii=False))


def cmd_backup(a):
    data = {"exported_at": iso(), "collections": all_collections(), "bookmarks": all_items(0),
            "trash": all_items(TRASH), "tags": all_tags()}
    out = Path(a.out) if a.out else BACKUPS / f"backup-{stamp()}.json"
    write_json(out, data)
    print(f"Backed up {len(data['bookmarks'])} bookmarks, {len(data['trash'])} in trash, "
          f"{len(data['collections'])} collections -> {out}")


def validate_config(cfg):
    errs = []
    perms = cfg.get("permissions", {})
    choices = {"collections": {"locked", "ask"}, "existing_bookmarks": {"leave", "ask", "reorganize"},
               "tags": {"add-only", "normalize", "ask"}, "new_tags": {"never", "propose", "allow"}}
    for k, opts in choices.items():
        if perms.get(k) not in opts:
            errs.append(f"permissions.{k} must be one of {sorted(opts)}")
    for k in ("duplicates", "dead_links"):
        if cfg.get(k) not in {"trash", "tag", "report"}:
            errs.append(f"{k} must be trash|tag|report")
    if cfg.get("scope", "default") not in {"default", "new", "unsorted"}:
        errs.append("scope must be default|new|unsorted")
    if not isinstance(cfg.get("max_tags"), int) or not 1 <= cfg["max_tags"] <= 8:
        errs.append("max_tags must be an integer 1-8")
    if cfg.get("environment", {}).get("page_checks", True) not in (True, False):
        errs.append("environment.page_checks must be true or false")
    if cfg.get("new_collection_group") is not None and not isinstance(cfg["new_collection_group"], str):
        errs.append("new_collection_group must be a group title or null")
    if not cfg.get("collections"):
        errs.append("collections: list at least one collection")
    seen = set()
    for c in cfg.get("collections", []):
        n = c.get("name")
        if not n:
            errs.append("every collection needs a name")
        elif n in seen:
            errs.append(f"duplicate collection name {n!r}")
        seen.add(n)
        for t in c.get("tags", []):
            if not TAG_RE.match(t):
                errs.append(f"{n}: tag {t!r} must be lowercase-kebab-case")
    for t in cfg.get("global_tags", []):
        if not TAG_RE.match(t):
            errs.append(f"global tag {t!r} must be lowercase-kebab-case")
    return errs


def cmd_config(a):
    if a.action == "path":
        print(CONFIG)
    elif a.action == "show":
        print(json.dumps(load_config(), indent=1, ensure_ascii=False))
    elif a.action == "init":
        if CONFIG.exists():
            die(f"Config already exists at {CONFIG}; not overwriting.")
        write_json(CONFIG, json.loads(TEMPLATE.read_text()))
        print(f"Wrote starter config to {CONFIG}.")
    elif a.action == "save":
        if not a.file:
            die("usage: config save FILE")
        cfg = json.loads(Path(a.file).read_text())
        errs = validate_config(cfg)
        if errs:
            die("Config rejected:\n  - " + "\n  - ".join(errs), 2)
        cols = all_collections()
        names = path_names(cols)
        for c in cfg["collections"]:
            if c.get("id"):
                if not any(x["_id"] == c["id"] for x in cols):
                    die(f"Config collection {c['name']!r} has id {c['id']} which does not exist in Raindrop.")
                continue
            hits = [i for i, n in names.items() if n == c["name"]] or \
                   [x["_id"] for x in cols if x["title"] == c["name"]]
            if len(hits) == 1:
                c["id"] = hits[0]
            elif len(hits) > 1:
                die(f"{c['name']!r} matches several collections; set its id explicitly.")
        old = load_config(required=False) or {}
        cfg["configured_at"] = old.get("configured_at", iso())
        cfg["updated_at"] = iso()
        write_json(CONFIG, cfg)
        missing = [c["name"] for c in cfg["collections"] if not c.get("id")]
        print(f"Saved config to {CONFIG}.")
        if missing:
            print("Not in Raindrop yet (create via an approved collection_ops plan): " + ", ".join(missing))
    elif a.action == "sync":
        cfg = load_config()
        cols = all_collections()
        live = {c["_id"]: c for c in cols}
        names = path_names(cols)
        renamed, gone, managed = [], [], set()
        for c in cfg["collections"]:
            cid = c.get("id")
            if not cid:
                continue
            managed.add(cid)
            if cid not in live:
                gone.append(c["name"])
            elif names[cid] != c["name"]:
                renamed.append([c["name"], names[cid]])
                c["name"] = names[cid]
        cfg["collections"] = [c for c in cfg["collections"] if not c.get("id") or c["id"] in live]
        ignored = set(cfg.get("ignored_collection_ids", []))
        unmanaged = [{"id": i, "name": names[i], "count": live[i].get("count", 0), "shared": is_shared(live[i])}
                     for i in live if i not in managed and i not in ignored]
        cfg["updated_at"] = iso()
        write_json(CONFIG, cfg)
        print(json.dumps({"renamed_in_raindrop": renamed, "deleted_in_raindrop": gone,
                          "unmanaged_collections": unmanaged}, indent=1, ensure_ascii=False))


def cmd_fetch(a):
    cfg, st = load_config(), load_state()
    cols = all_collections()
    names = path_names(cols)
    managed = {c["id"] for c in cfg["collections"] if c.get("id")}
    ignored = set(cfg.get("ignored_collection_ids", []))
    scope = a.scope or cfg.get("scope", "default")
    if a.since:
        since = norm_since(a.since)
    elif a.days:
        since = iso(dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=a.days))
    else:
        since = st.get("last_run")
    if "run_started" not in st:
        st["run_started"] = iso()
        st["processed_ids"] = []
    done = set(st.get("processed_ids", []))
    everything = all_items(0)
    first = {}                                   # the copy to KEEP per URL: most curated, then oldest
    for i in sorted(everything, key=lambda x: (-len(curated(x)), x.get("created", ""))):
        first.setdefault(norm_url(i["link"]), i)
    readonly = {c["_id"] for c in cols if access_level(c) < 3}
    rows = []
    for i in everything:
        cid = cid_of(i)
        if i["_id"] in done or cid in ignored or cid in readonly:
            continue
        r = []
        if cid == UNSORTED:
            r.append("unsorted")
        if not i.get("tags"):
            r.append("untagged")
        if since and i.get("created", "") > since:
            r.append("new")
        if cid not in (UNSORTED,) and cid not in managed:
            r.append("outside-managed")
        if scope == "all":
            r = r or ["reorganize"]
        elif scope.startswith("collection:"):
            target = resolve_collection(scope.split(":", 1)[1], cols)
            r = ["in-collection"] if cid == target else []
        elif scope == "unsorted":
            r = [x for x in r if x == "unsorted"]
        elif scope == "new":
            r = [x for x in r if x in ("new", "unsorted")]
        if not r:
            continue
        row = {"id": i["_id"], "title": i.get("title", ""), "link": i["link"], "domain": domain(i["link"]),
               "type": i.get("type", "link"), "excerpt": (i.get("excerpt") or "").strip()[:400],
               "note": (i.get("note") or "").strip()[:400], "created": i.get("created"),
               "current_collection": "Unsorted" if cid == UNSORTED else names.get(cid, str(cid)),
               "current_collection_id": cid, "current_tags": i.get("tags", []), "reasons": r}
        flags = curated(i) + (["uploaded-file"] if i.get("file") or i.get("domain") == "raindrop.io" else []) \
            + (["added-by-collaborator"] if (i.get("creatorRef") or {}).get("_id") not in (None, i.get("user", {}).get("$id")) else [])
        if flags:
            row["flags"] = flags
        o = first.get(norm_url(i["link"]))
        if o and o["_id"] != i["_id"]:
            row["duplicate_of"] = {"id": o["_id"], "title": o.get("title", ""), "tags": o.get("tags", []),
                                   "collection": "Unsorted" if cid_of(o) == UNSORTED else names.get(cid_of(o), "?")}
        rows.append(row)
    rows.sort(key=lambda x: x.get("created") or "")
    write_json(PENDING, {"run_started": st["run_started"], "since": since, "scope": scope,
                         "count": len(rows), "items": rows})
    save_state(st)
    print(f"{len(rows)} bookmark(s) need work (scope={scope}, new-since={since or 'n/a'}). Saved to {PENDING}. "
          f"Read with: pending --offset 0 --limit 50")


def cmd_pending(a):
    data = read_json(PENDING) or die("No pending.json; run `fetch` first.")
    rows = data["items"][a.offset:a.offset + a.limit]
    for r in rows:
        desc = r.get("excerpt") or r.get("page_desc") or r.get("page_h1") or r.get("page_title") or ""
        extra = []
        if r.get("type") not in (None, "link", "article"):
            extra.append(f"type={r['type']}")
        if r.get("fetch_status") and r["fetch_status"] != "ok":
            extra.append(f"fetch={r['fetch_status']}")
        if r.get("duplicate_of"):
            d = r["duplicate_of"]
            extra.append(f"DUPLICATE-of={d['id']}({d['collection']})")
        if r.get("note"):
            extra.append(f"note={r['note'][:100]!r}")
        if r.get("flags"):
            extra.append("flags=" + ",".join(r["flags"]))
        print(f"{r['id']} | {r['title'][:80]} | {r['domain']} | now: {r['current_collection']} "
              f"[{', '.join(r['current_tags'])}] | {','.join(r['reasons'])} | {desc[:160]}"
              + (f" | {' '.join(extra)}" if extra else ""))
    print(f"-- {a.offset}-{a.offset + len(rows)} of {data['count']}")


def _private(host):
    host = host.split(":")[0].strip("[]")
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
    except ValueError:
        return host in ("localhost", "") or host.endswith((".local", ".lan", ".internal", ".home", ".localhost"))


def grab(url):
    p = urlparse(url)
    if p.scheme not in ("http", "https") or _private(p.netloc):
        return {"fetch_status": "private"}
    if p.netloc.endswith("raindrop.io"):
        return {"fetch_status": "uploaded-file"}
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
        "Accept-Language": "en"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            ctype = r.headers.get("Content-Type", "")
            if "html" not in ctype and "xml" not in ctype:
                return {"fetch_status": "ok", "page_title": f"[{ctype.split(';')[0] or 'file'}]"}
            body = r.read(400_000).decode("utf-8", "ignore")
    except urllib.error.HTTPError as e:
        return {"fetch_status": f"http_{e.code}"}
    except Exception as e:
        m = str(e).lower()
        return {"fetch_status": "dns" if any(x in m for x in ("name or service", "nodename", "getaddrinfo"))
                else "timeout" if "timed out" in m else "ssl" if "ssl" in m or "certificate" in m else "error"}

    def meta(pat):
        m = re.search(pat, body, re.I | re.S)
        return html.unescape(re.sub(r"\s+", " ", m.group(1))).strip()[:300] if m else ""
    title = meta(r"<title[^>]*>(.*?)</title>")
    desc = (meta(r'<meta[^>]+(?:name|property)=["\'](?:og:|twitter:)?description["\'][^>]+content=["\'](.*?)["\']')
            or meta(r'<meta[^>]+content=["\'](.*?)["\'][^>]+(?:name|property)=["\'](?:og:|twitter:)?description'))
    h1 = re.sub(r"<[^>]+>", "", meta(r"<h1[^>]*>(.*?)</h1>"))[:150]
    text = f"{title} {desc} {h1} {body[:4000]}".lower()
    parked = any(re.search(p, text) for p in DEAD_PATTERNS)
    return {"fetch_status": "parked" if parked else "ok", "page_title": title, "page_desc": desc, "page_h1": h1}


def cmd_enrich(a):
    data = read_json(PENDING) or die("No pending.json; run `fetch` first.")
    cfg = load_config(required=False) or {}
    if cfg.get("environment", {}).get("page_checks", True) is False and not a.force:
        print("Page checks are off (config environment.page_checks=false). Classify from title, "
              "URL, excerpt and note only; dead links can't be detected.")
        return
    n = 0
    for r in data["items"]:
        if (r.get("excerpt") or r.get("fetch_status")) and not a.force:
            continue
        r.update(grab(r["link"]))
        n += 1
        if n % 25 == 0:
            write_json(PENDING, data)                 # checkpoint on big runs
    write_json(PENDING, data)
    bad = [r for r in data["items"] if r.get("fetch_status") not in (None, "ok")]
    parked = sum(1 for r in bad if r["fetch_status"] == "parked")
    print(f"Checked {n} page(s). {parked} look dead/parked, {len(bad) - parked} could not be read "
          "(blocked, private, timeout; NOT proof of death).")


# ----------------------------------------------------------------- apply ----
def cmd_apply(a):
    cfg, st = load_config(), load_state()
    perms = cfg["permissions"]
    plan = json.loads(Path(a.plan).read_text())
    ops, new_tags, rows = plan.get("collection_ops", []), plan.get("new_tags", []), plan.get("items", [])
    cols = all_collections()
    live = {c["_id"]: c for c in cols}
    snap = {i["_id"]: i for i in all_items(0)}           # current state of every bookmark, one pass
    errors, queued, notes = [], [], []

    def gate(kind, obj, why):
        """True = blocked (needs approval). Interactive: error. Unattended: queue + skip."""
        if obj.get("approved") is True and not a.unattended:
            return False
        if a.unattended:
            queued.append({"kind": kind, "why": why, "data": obj, "queued_at": iso()})
        else:
            errors.append(f"{kind}: {why} -> ask the user, then set \"approved\": true")
        return True

    # ---- 1. collection operations (never automatic)
    ok_ops = []
    for op in ops:
        k = op.get("op")
        label = op.get("name") or op.get("new_name") or op.get("id") or op.get("from_id")
        if k not in ("create", "rename", "merge", "delete", "move"):
            errors.append(f"collection op {op}: unknown op")
            continue
        if perms["collections"] == "locked":
            errors.append(f"collection op {k} {label!r}: collections are locked (permissions.collections=locked)")
            continue
        if gate("collection_op", op, f"{k} collection {label!r}"):
            continue
        if not a.confirm_collection_ops and not a.dry_run:
            errors.append(f"collection op {k} {label!r}: add --confirm-collection-ops (user already said yes)")
            continue
        tgt = op.get("id") or op.get("from_id")
        if k != "create":
            if tgt not in live:
                errors.append(f"collection op {k}: id {tgt} does not exist")
                continue
            if is_shared(live[tgt]) and not op.get("shared_ack"):
                errors.append(f"collection op {k} on shared/public {live[tgt]['title']!r}: warn the user, "
                              "then add \"shared_ack\": true")
                continue
        if k != "create" and access_level(live[tgt]) < 4:
            errors.append(f"collection op {k} on {live[tgt]['title']!r}: you're not the owner (shared with you)")
            continue
        if k == "delete":
            subs = descendants(tgt, cols)
            n = sum(live[x].get("count", 0) for x in [tgt] + subs if x in live)
            if n:
                errors.append(f"delete {live[tgt]['title']!r}: it (with sub-collections) holds {n} bookmark(s); "
                              "merge instead")
                continue
            if subs and not op.get("with_subcollections"):
                errors.append(f"delete {live[tgt]['title']!r}: Raindrop also deletes its {len(subs)} sub-collection(s); "
                              "add \"with_subcollections\": true once the user agreed")
                continue
        if k == "merge" and op.get("into_id") not in live:
            errors.append(f"merge: into_id {op.get('into_id')} does not exist")
            continue
        if k == "create":
            if not op.get("name"):
                errors.append("create: needs a name")
                continue
            if VAGUE.match(op["name"].strip()):
                errors.append(f"create {op['name']!r}: vague name; pick a descriptive one")
                continue
        ok_ops.append(op)

    known = {c["name"]: dict(c) for c in cfg["collections"]}
    for op in ok_ops:
        if op["op"] == "create":
            known.setdefault(op["name"], {"name": op["name"], "tags": op.get("tags", []), "id": None})
        elif op["op"] == "rename":
            for c in cfg["collections"]:
                if c.get("id") == op["id"]:
                    known[op["new_name"]] = dict(c, name=op["new_name"])
        elif op["op"] == "merge":
            known = {n: c for n, c in known.items() if c.get("id") != op["from_id"]}

    # ---- 2. new tags (routine when allowed, but capped per run so tags can't sprawl)
    approved_new = set()
    limit = int(cfg.get("max_new_tags_per_run", 5))

    def new_budget():
        return len(approved_new) < limit
    for nt in new_tags:
        col, tag = nt.get("collection"), nt.get("tag", "")
        if not TAG_RE.match(tag):
            errors.append(f"new tag {tag!r}: must be lowercase-kebab-case")
        elif col not in known and col != "*":
            errors.append(f"new tag {tag!r}: unknown collection {col!r}")
        elif perms["new_tags"] == "never":
            errors.append(f"new tag {tag!r}: config forbids new tags (permissions.new_tags=never)")
        elif (perms["new_tags"] == "allow" and new_budget()) or not gate("new_tag", nt, f"add tag {tag!r} to {col}"):
            approved_new.add((col, tag))

    def vocab(col):
        return set(known.get(col, {}).get("tags", [])) | set(cfg.get("global_tags", [])) | SYSTEM_TAGS | \
               {t for c, t in approved_new if c in (col, "*")}

    # ---- 3. items: validate everything BEFORE touching anything
    managed_ids = {c.get("id") for c in known.values() if c.get("id")}
    work, maxt, seen = [], cfg["max_tags"], set()
    for r in rows:
        rid, action = r.get("id"), r.get("action", "file")
        if not isinstance(rid, int):
            errors.append(f"item {r}: id must be an integer")
            continue
        if rid in seen:
            errors.append(f"{rid}: appears twice in the plan")
            continue
        seen.add(rid)
        if action == "skip":
            continue
        cur = snap.get(rid)
        if cur is None:
            notes.append(f"{rid}: no longer exists (deleted or trashed since fetch); skipped")
            continue
        if cid_of(cur) in live and access_level(live[cid_of(cur)]) < 3:
            notes.append(f"{rid}: in a collection shared with you read-only; can't be changed, skipped")
            continue
        if action == "delete":
            why = (r.get("reason") or "").lower()
            keep = curated(cur)
            if keep and not why.startswith("user-request") and \
                    gate("delete_curated", r, f"trash bookmark {rid} ({cur.get('title', '')[:40]!r}) although it "
                                              f"has {', '.join(keep)}: {why}"):
                continue
            if (why.startswith("duplicate") and cfg["duplicates"] == "trash") or \
               (why.startswith("dead") and cfg["dead_links"] == "trash") or \
               (why.startswith("user-request") and not a.unattended):
                work.append((r, cur, None, None))
            else:
                errors.append(f"{rid}: delete allowed only with reason 'duplicate…' (duplicates=trash), "
                              f"'dead…' (dead_links=trash) or 'user-request…' (interactive); config has "
                              f"duplicates={cfg['duplicates']}, dead_links={cfg['dead_links']}")
            continue
        col, tags = r.get("collection"), list(dict.fromkeys(r.get("tags", [])))
        if col not in known:
            errors.append(f"{rid}: collection {col!r} not in config (known: {sorted(known)})")
            continue
        bad = [t for t in tags if not TAG_RE.match(t)]
        if bad:
            errors.append(f"{rid}: tags {bad} must be lowercase-kebab-case")
            continue
        n = sum(1 for t in tags if t not in SYSTEM_TAGS)
        if n == 0 or n > maxt:
            errors.append(f"{rid}: needs 1-{maxt} tags (dead-link/duplicate don't count)")
            continue
        unknown = [t for t in tags if t not in vocab(col)]
        if unknown:
            fresh = [t for t in unknown if (col, t) not in approved_new]
            if perms["new_tags"] == "allow" and len(approved_new) + len(fresh) <= limit:
                approved_new.update((col, t) for t in unknown)
            elif perms["new_tags"] != "never" and a.unattended:
                gate("new_tag", {"collection": col, "tags": unknown, "item": rid},
                     f"new tag(s) {unknown} for {col} (bookmark {rid})")
                tags = [t for t in tags if t not in unknown]
                if not [t for t in tags if t not in SYSTEM_TAGS]:
                    notes.append(f"{rid}: only had new tags; left for approval")
                    continue
            else:
                errors.append(f"{rid}: tags {unknown} not in the {col} vocabulary (add them under new_tags)")
                continue
        cur_c, cur_t = cid_of(cur), cur.get("tags", [])
        target_ref = col
        if cur_c not in (UNSORTED,) and cur_c in managed_ids and known[col].get("id") != cur_c:
            here = next((n for n, c in known.items() if c.get("id") == cur_c), col)
            why_move = f"move filed bookmark {rid} ({cur.get('title', '')[:40]!r}) from {here} to {col}"
            stay = False
            if perms["existing_bookmarks"] == "leave":
                stay = not (r.get("approved") is True and not a.unattended)   # explicit user yes overrides
                if stay and a.unattended:
                    queued.append({"kind": "move", "why": why_move + " (existing_bookmarks=leave)",
                                   "data": {**r, "from": here}, "queued_at": iso()})
                elif stay:
                    notes.append(f"{rid}: kept in {here} (existing_bookmarks=leave). If the move to {col} "
                                 "is really needed, ask the user and re-plan with \"approved\": true")
            elif perms["existing_bookmarks"] == "ask":
                stay = gate("move", {**r, "from": here}, why_move)
            if stay:
                target_ref = here
                # tags were chosen for the other collection: keep only ones that fit where it stays
                fit = [t for t in tags if t in vocab(here) or t in SYSTEM_TAGS]
                dropped = [t for t in tags if t not in fit]
                for t in dropped:
                    approved_new.discard((col, t))
                if dropped:
                    notes.append(f"{rid}: tags {dropped} don't fit {here}; not added")
                tags = fit
        if not [t for t in tags if t not in SYSTEM_TAGS] and target_ref != col:
            final = cur_t                                   # stayed put, nothing fitting to add
        elif perms["tags"] == "add-only":
            final = cur_t + [t for t in tags if t not in cur_t]
        elif perms["tags"] == "ask" and set(cur_t) - set(tags) and \
                gate("retag", r, f"replace tags {cur_t} -> {tags} on {rid}"):
            final = cur_t + [t for t in tags if t not in cur_t]
        else:
            final = tags
        work.append((r, cur, target_ref, final))

    if errors:
        print("Plan rejected; nothing was changed:")
        for e in errors:
            print("  -", e)
        sys.exit(2)

    # ---- 4. execute
    log = {"applied_at": iso(), "dry_run": a.dry_run, "unattended": a.unattended,
           "collection_ops": [], "items": [], "queued": queued, "notes": notes}
    say = (lambda m: print(("DRY  " if a.dry_run else "OK   ") + m))
    new_ids = {}
    for op in ok_ops:
        k = op["op"]
        try:
            if k == "create":
                body = {"title": op["name"]}
                if op.get("parent"):
                    body["parent"] = {"$id": known.get(op["parent"], {}).get("id") or
                                      resolve_collection(op["parent"], cols, allow_special=False)}
                if not a.dry_run:
                    cid = call("POST", "/collection", body)["item"]["_id"]
                    if not op.get("parent"):          # top-level collections must sit in a sidebar group
                        ensure_grouped(cid, op.get("group") or cfg.get("new_collection_group"))
                    new_ids[op["name"]] = cid
                    known[op["name"]]["id"] = cid
                    cfg["collections"].append({"id": cid, "name": op["name"], "description": op.get("description", ""),
                                               "tags": op.get("tags", [])})
                log["collection_ops"].append({"op": k, "name": op["name"], "id": new_ids.get(op["name"])})
                say(f"create collection {op['name']!r}")
            elif k == "rename":
                old = live[op["id"]]["title"]
                if not a.dry_run:
                    call("PUT", f"/collection/{op['id']}", {"title": op["new_name"]})
                    for c in cfg["collections"]:
                        if c.get("id") == op["id"]:
                            c["name"] = op["new_name"]
                log["collection_ops"].append({"op": k, "id": op["id"], "old": old, "new": op["new_name"]})
                say(f"rename {old!r} -> {op['new_name']!r}")
            elif k == "move":
                parent = op.get("parent")
                body = {"parent": {"$id": resolve_collection(parent, cols, allow_special=False)}} \
                    if parent not in (None, "root") else {"parent": {"$id": None}}
                if not a.dry_run:
                    call("PUT", f"/collection/{op['id']}", body)
                log["collection_ops"].append({"op": k, "id": op["id"], "old_parent": parent_of(live[op["id"]]),
                                              "new_parent": parent})
                say(f"move collection {live[op['id']]['title']!r} under {parent or 'root'}")
            elif k == "merge":
                src, dst = op["from_id"], op["into_id"]
                moved = [i["_id"] for i in snap.values() if cid_of(i) == src]
                if not a.dry_run:
                    call("PUT", f"/raindrops/{src}", {"collection": {"$id": dst}})
                    time.sleep(PAUSE)
                    left = call("GET", f"/raindrops/{src}?perpage=1").get("count", 0)
                    if left:
                        raise RuntimeError(f"{left} bookmark(s) still in source after merge; not deleting it")
                    call("DELETE", f"/collection/{src}")
                    cfg["collections"] = [c for c in cfg["collections"] if c.get("id") != src]
                log["collection_ops"].append({"op": k, "from_id": src, "from_title": live[src]["title"],
                                              "from_parent": parent_of(live[src]), "into_id": dst, "moved_ids": moved})
                say(f"merge {live[src]['title']!r} ({len(moved)}) into {live[dst]['title']!r}")
            elif k == "delete":
                if not a.dry_run:
                    call("DELETE", f"/collection/{op['id']}")
                    cfg["collections"] = [c for c in cfg["collections"] if c.get("id") != op["id"]]
                log["collection_ops"].append({"op": k, "id": op["id"], "title": live[op["id"]]["title"]})
                say(f"delete empty collection {live[op['id']]['title']!r}")
            if not a.dry_run:
                time.sleep(PAUSE)
        except Exception as e:
            log["collection_ops"].append({"op": k, "error": str(e)})
            if not a.dry_run:
                write_json(CONFIG, cfg)
            path = write_log(log)
            die(f"ERR  collection op {k}: {e}\nStopped; no bookmarks were changed. Log: {path}", 1)

    def target_id(name):
        return new_ids.get(name) or known.get(name, {}).get("id")

    fails = 0
    for r, cur, target_ref, final in work:
        rid = r["id"]
        before = {"collection_id": cid_of(cur), "tags": cur.get("tags", [])}
        try:
            if r.get("action") == "delete":
                if not a.dry_run:
                    call("DELETE", f"/raindrop/{rid}")
                log["items"].append({"id": rid, "action": "trash", "reason": r["reason"], "before": before})
                say(f"{rid} -> Trash ({r['reason']})")
            else:
                tid = target_id(target_ref)
                if tid is None and not a.dry_run:
                    raise RuntimeError(f"collection {target_ref!r} has no Raindrop id (create it first)")
                if not a.dry_run and (tid != before["collection_id"] or final != before["tags"]):
                    call("PUT", f"/raindrop/{rid}", {"collection": {"$id": tid}, "tags": final})
                log["items"].append({"id": rid, "action": "file", "collection": target_ref, "tags": final,
                                     "before": before})
                say(f"{rid} -> {target_ref} [{', '.join(final)}]")
            st.setdefault("processed_ids", []).append(rid)
        except Exception as e:
            fails += 1
            log["items"].append({"id": rid, "error": str(e), "before": before})
            print(f"ERR  {rid}: {e}")
        if not a.dry_run:
            time.sleep(PAUSE)
            if len(log["items"]) % 25 == 0:
                save_state(st)

    if not a.dry_run:
        for col, tag in approved_new:
            for c in cfg["collections"]:
                if (c["name"] == col or col == "*") and tag not in c.setdefault("tags", []):
                    c["tags"].append(tag)
        cfg["updated_at"] = iso()
        write_json(CONFIG, cfg)
        if queued:
            st.setdefault("pending_proposals", []).extend(queued)
        save_state(st)
    for n in notes:
        print("NOTE ", n)
    path = write_log(log)
    print(f"\n{len(work) - fails} ok, {fails} failed, {len(queued)} queued for approval"
          f"{' (dry run: nothing changed)' if a.dry_run else ''}. Log: {path}")
    sys.exit(1 if fails else 0)


def write_log(log):
    path = RUNS / f"run-{stamp()}{'-dry' if log.get('dry_run') else ''}.json"
    write_json(path, log)
    return path


def cmd_undo(a):
    """Revert any logged change: organizer runs, edits, bulk changes, trash, tags, collections, groups."""
    log = read_json(a.runlog) or die(f"Cannot read {a.runlog}")
    if log.get("dry_run"):
        die("That was a dry run; nothing to undo.")
    kind = log.get("kind", "run")
    if kind == "groups":
        put_groups(log["groups_before"])
        print("Sidebar groups restored.")
        return
    if kind == "highlights":
        for it in log.get("items", []):
            print(f"Bookmark {it['id']}: highlights before the change were:\n"
                  + json.dumps(it.get("highlights_before", []), indent=1, ensure_ascii=False)
                  + "\nRe-add any missing one with: highlights add --id ID --text ...")
        return
    restored, recreated = 0, {}
    for op in reversed(log.get("collection_ops", [])):
        if op.get("error"):
            continue
        k = op["op"]
        if k == "rename":
            call("PUT", f"/collection/{op['id']}", {"title": op["old"]})
            print(f"Renamed back to {op['old']!r}")
        elif k == "move":
            old = op.get("old_parent")
            call("PUT", f"/collection/{op['id']}", {"parent": {"$id": old} if old else None})
            if not old:
                ensure_grouped(op["id"])
            print(f"Moved collection {op['id']} back")
        elif k == "set":
            call("PUT", f"/collection/{op['id']}", op.get("old", {}))
            print(f"Restored settings of collection {op['id']}")
        elif k == "merge":
            body = {"title": op["from_title"]}
            if op.get("from_parent"):
                body["parent"] = {"$id": op["from_parent"]}
            new = call("POST", "/collection", body)["item"]["_id"]
            if not op.get("from_parent"):
                ensure_grouped(new)
            recreated[op["from_id"]] = new
            logged = {it["id"] for it in log.get("items", []) if it.get("before")}
            for rid in op.get("moved_ids", []):
                if rid not in logged:             # organizer-run merges log moved ids only here
                    call("PUT", f"/raindrop/{rid}", {"collection": {"$id": new}})
                    time.sleep(PAUSE)
            print(f"Recreated {op['from_title']!r} as id {new}")
        elif k == "delete":
            print(f"{op.get('title')!r} was an empty collection; recreate by hand if wanted")
        time.sleep(PAUSE)
    trashed_created = 0
    for it in reversed(log.get("items", [])):
        if it.get("error"):
            continue
        if it.get("created"):                     # undo an add/import: send it to Trash
            if it.get("id"):
                call("DELETE", f"/raindrop/{it['id']}")
                trashed_created += 1
                time.sleep(PAUSE)
            continue
        b = it.get("before")
        if not b:
            continue
        body = {}
        for f, v in b.items():
            if f == "collection_id":
                body["collection"] = {"$id": recreated.get(v, v)}
            elif f == "reminder":
                body["reminder"] = v or {}
            else:
                body[f] = v if v is not None else ("" if f in ("title", "note", "excerpt", "cover") else v)
        body = {k: v for k, v in body.items() if v is not None}
        call("PUT", f"/raindrop/{it['id']}", body)
        restored += 1
        time.sleep(PAUSE)
    for op in log.get("collection_ops", []):
        if op["op"] == "create" and op.get("id"):
            left = call("GET", f"/raindrops/{op['id']}?perpage=1").get("count", 0)
            if left == 0:
                call("DELETE", f"/collection/{op['id']}")
                print(f"Removed created collection {op['name']!r}")
            else:
                print(f"Kept created collection {op['name']!r}: it holds {left} bookmark(s) now")
    print(f"Restored {restored} bookmark(s)" + (f", moved {trashed_created} added bookmark(s) to Trash" if trashed_created else "")
          + ". Run `config sync` to refresh the config.")


def cmd_proposals(a):
    st = load_state()
    if a.clear:
        st["pending_proposals"] = []
        save_state(st)
        print("Cleared queued proposals.")
    else:
        print(json.dumps(st.get("pending_proposals", []), indent=1, ensure_ascii=False))


def cmd_finish(_):
    st = load_state()
    if "run_started" not in st:
        die("No run in progress; run `fetch` first.")
    st["last_run"] = st.pop("run_started")
    st["processed_ids"] = []
    save_state(st)
    print(f"Run closed. Next fetch treats bookmarks created after {st['last_run']} as new.")


# ======================================================= everyday control ==
def need_yes(a, what):
    if not getattr(a, "yes", False):
        die(f"{what} Confirm with the user, then re-run with --yes.")


def need_approved(a, what):
    if not getattr(a, "approved", False):
        die(f"{what} is a structural change. Ask the user to approve this exact change, then add --approved.")


def reminder_body(v):
    if v in (None, ""):
        return None
    if v.lower() in ("none", "off", "clear"):
        return {}
    return {"date": norm_since(v)}


def check_tags(tags, raw=False):
    bad = [t for t in tags if not TAG_RE.match(t)]
    if bad and not raw:
        die(f"Tags {bad} are not lowercase-kebab-case (use --raw-tags to keep them as typed).")
    return tags


def existing_copies(urls):
    """Already-saved copies, via Raindrop's own check plus a normalized-URL comparison."""
    found = {}
    try:
        for k in range(0, len(urls), 100):
            res = call("POST", "/import/url/exists", {"urls": urls[k:k + 100]})
            hits = {norm_url(d.get("link", "")): d.get("_id") for d in res.get("duplicates", []) or []}
            for u in urls[k:k + 100]:
                if hits.get(norm_url(u)):
                    found[u] = hits[norm_url(u)]
    except RuntimeError:
        pass
    left = [u for u in urls if u not in found]
    if left:
        index = {}
        for i in all_items(0):
            index.setdefault(norm_url(i["link"]), i["_id"])
        for u in left:
            if norm_url(u) in index:
                found[u] = index[norm_url(u)]
    return found


def cmd_add(a):
    cols = all_collections()
    body = {"link": a.url}
    if not a.no_parse:
        body["pleaseParse"] = {}
    if a.collection:
        body["collection"] = {"$id": resolve_collection(a.collection, cols)}
    if a.tags:
        body["tags"] = check_tags(split_tags(a.tags), a.raw_tags)
    for k in ("title", "note", "excerpt", "cover"):
        if getattr(a, k):
            body[k] = getattr(a, k)
    if a.important:
        body["important"] = True
    if a.reminder:
        body["reminder"] = reminder_body(a.reminder)
    if not a.allow_duplicate:
        dup = existing_copies([a.url])
        if dup:
            die(f"Already saved as bookmark {dup[a.url]} (use --allow-duplicate to add anyway).")
    item = call("POST", "/raindrop", body)["item"]
    change_log("add", [{"id": item["_id"], "created": True}])
    print("Added: " + line(item, path_names(cols)))


def cmd_add_many(a):
    """JSON list of {url|link, collection, tags, title, note, important} or a text file with one URL per line."""
    src = Path(a.file).read_text()
    try:
        rows = json.loads(src)
    except json.JSONDecodeError:
        rows = [{"url": u.strip()} for u in src.splitlines() if u.strip() and not u.startswith("#")]
    cols = all_collections()
    default_cid = resolve_collection(a.collection, cols) if a.collection else UNSORTED
    items = []
    for r in rows:
        url = r.get("url") or r.get("link")
        if not url:
            continue
        it = {"link": url, "pleaseParse": {},
              "collection": {"$id": resolve_collection(r["collection"], cols) if r.get("collection") else default_cid}}
        if r.get("tags"):
            it["tags"] = check_tags(r["tags"] if isinstance(r["tags"], list) else split_tags(r["tags"]), a.raw_tags)
        for k in ("title", "note", "excerpt", "important"):
            if r.get(k):
                it[k] = r[k]
        items.append(it)
    skipped = []
    if not a.allow_duplicate:
        dup = existing_copies([i["link"] for i in items])
        skipped = [i["link"] for i in items if i["link"] in dup]
        items = [i for i in items if i["link"] not in dup]
    if a.dry_run:
        print(f"Would add {len(items)} bookmark(s); {len(skipped)} already saved.")
        return
    created = []
    for k in range(0, len(items), 100):                 # API max 100 per request
        res = call("POST", "/raindrops", {"items": items[k:k + 100]})
        created += [i["_id"] for i in res.get("items", [])]
        time.sleep(PAUSE)
    log = change_log("add", [{"id": i, "created": True} for i in created])
    print(f"Added {len(created)} bookmark(s); skipped {len(skipped)} already saved. Undo: undo {log}")


def parse_bookmark_file(path):
    """Browser / Pocket / Instapaper export -> [(folder_path_tuple, {link, title, tags, excerpt})].
    Netscape HTML (Chrome, Firefox, Safari, Edge, Pocket, Instapaper) or CSV with a url column."""
    import csv
    import html.parser
    text = Path(path).expanduser().read_text(encoding="utf-8", errors="replace")
    if not text.lstrip().startswith("<"):
        rows = []
        for r in csv.DictReader(text.splitlines()):
            r = {k.lower().strip(): (v or "") for k, v in r.items() if k}
            url = r.get("url") or r.get("link") or r.get("href")
            if url:
                tags = [t.strip() for t in re.split(r"[|,]", r.get("tags", "")) if t.strip()]
                folder = tuple(x for x in [r.get("folder") or r.get("collection")] if x)
                rows.append((folder, {"link": url, "title": r.get("title", ""), "tags": tags,
                                      "excerpt": r.get("excerpt") or r.get("description") or ""}))
        return rows

    class P(html.parser.HTMLParser):
        def __init__(self):
            super().__init__()
            self.stack, self.pending, self.rows, self.cur, self.grab = [], None, [], None, None

        def handle_starttag(self, tag, attrs):
            at = dict(attrs)
            if tag == "h3":
                self.grab, self.pending = "folder", ""
            elif tag == "a" and at.get("href", "").startswith(("http://", "https://")):
                tags = [t.strip() for t in (at.get("tags") or "").split(",") if t.strip()]
                self.cur = {"link": at["href"], "title": "", "tags": tags, "excerpt": ""}
                self.grab = "title"
            elif tag == "dl":
                if self.pending is not None:
                    self.stack.append(self.pending.strip())
                    self.pending = None
                else:
                    self.stack.append(None)

        def handle_endtag(self, tag):
            if tag == "dl" and self.stack:
                self.stack.pop()
            elif tag == "a" and self.cur:
                self.rows.append((tuple(x for x in self.stack if x), self.cur))
                self.cur, self.grab = None, None
            elif tag == "h3":
                self.grab = None

        def handle_data(self, data):
            if self.grab == "folder" and self.pending is not None:
                self.pending += data
            elif self.grab == "title" and self.cur:
                self.cur["title"] += data

    pr = P()
    pr.feed(text)
    return pr.rows


def cmd_import(a):
    """Browser/Pocket/Instapaper HTML export -> bookmarks (Unsorted by default; the organizer files them)."""
    rows = parse_bookmark_file(a.file)
    if not rows:
        die("No bookmarks found. Supported: browser/Pocket/Instapaper HTML exports, or CSV with a url column.")
    folders = {}
    for p, _ in rows:
        folders[" / ".join(p) or "(top level)"] = folders.get(" / ".join(p) or "(top level)", 0) + 1
    print(f"{len(rows)} bookmark(s) in {len(folders)} folder(s):")
    for f, n in sorted(folders.items(), key=lambda x: -x[1])[:40]:
        print(f"  {n:>5}  {f}")
    if a.dry_run:
        print("Dry run: nothing imported. Folders are NOT turned into collections; bookmarks go to "
              f"{a.collection or 'Unsorted'}" + (" with folder names as tags." if a.folder_tags else "."))
        return
    need_yes(a, f"Importing adds {len(rows)} bookmarks.")
    cols = all_collections()
    cid = resolve_collection(a.collection, cols) if a.collection else UNSORTED
    items = []
    for p, b in rows:
        tags = [t for t in b.get("tags", []) if t]
        if a.folder_tags:
            tags += [re.sub(r"[^a-z0-9]+", "-", x.lower()).strip("-") for x in p if x]
        it = {"link": b["link"], "title": b.get("title", ""), "collection": {"$id": cid},
              "tags": list(dict.fromkeys(t for t in tags if t)), "pleaseParse": {}}
        if b.get("excerpt"):
            it["excerpt"] = b["excerpt"]
        items.append(it)
    dup = {} if a.allow_duplicate else existing_copies([i["link"] for i in items])
    items = [i for i in items if i["link"] not in dup]
    created = []
    for k in range(0, len(items), 100):
        created += [i["_id"] for i in call("POST", "/raindrops", {"items": items[k:k + 100]}).get("items", [])]
        time.sleep(PAUSE)
    log = change_log("add", [{"id": i, "created": True} for i in created])
    print(f"Imported {len(created)} bookmark(s), skipped {len(dup)} already saved. Undo: undo {log}\n"
          "Next: run the organizer (fetch -> classify -> apply) to file them.")


def cmd_upload(a):
    cols = all_collections()
    fields = {"collectionId": str(resolve_collection(a.collection, cols))} if a.collection else {}
    body, ctype = multipart(fields, {"file": a.file})
    item = call("PUT", "/raindrop/file", raw=body, ctype=ctype).get("item", {})
    change_log("add", [{"id": item.get("_id"), "created": True}])
    print(f"Uploaded {Path(a.file).name} as bookmark {item.get('_id')}")


def cmd_search(a):
    cols = all_collections()
    names = path_names(cols)
    cid = resolve_collection(a.collection, cols) if a.collection else 0
    q = f"/raindrops/{cid}?perpage={min(a.limit, 50)}&search={quote(a.query)}&sort={a.sort or ('score' if a.query else '-created')}"
    if a.nested:
        q += "&nested=true"
    res = call("GET", q)
    for i in res.get("items", [])[:a.limit]:
        flags = curated(i)
        print(line(i, names) + (f"  ({', '.join(flags)})" if flags else ""))
    print(f"-- {min(a.limit, len(res.get('items', [])))} shown of {res.get('count', 0)} match(es)")


def cmd_get(a):
    print(json.dumps(call("GET", f"/raindrop/{a.id}")["item"], indent=1, ensure_ascii=False))


def cmd_edit(a):
    cur = call("GET", f"/raindrop/{a.id}")["item"]
    body = {}
    for k in ("title", "note", "excerpt", "link", "cover"):
        if getattr(a, k) is not None:
            body[k] = getattr(a, k)
    if a.collection:
        body["collection"] = {"$id": resolve_collection(a.collection)}
    tags = cur.get("tags", [])
    if a.tags is not None:
        tags = split_tags(a.tags)
    tags = tags + [t for t in split_tags(a.add_tags) if t not in tags]
    tags = [t for t in tags if t not in split_tags(a.remove_tags)]
    if tags != cur.get("tags", []):
        body["tags"] = check_tags(tags, a.raw_tags)
    if a.important:
        body["important"] = a.important == "yes"
    if a.reminder:
        body["reminder"] = reminder_body(a.reminder)
    if a.order is not None:
        body["order"] = a.order
    if a.reparse:
        body["pleaseParse"] = {}
    if not body:
        die("Nothing to change.")
    fields = ["collection_id" if k == "collection" else k for k in body if k not in ("pleaseParse", "order")]
    before = before_of(cur, fields)
    item = call("PUT", f"/raindrop/{a.id}", body)["item"]
    change_log("edit", [{"id": a.id, "before": before}])
    print("Updated: " + line(item, path_names(all_collections())))


def cmd_cover(a):
    if a.file:
        body, ctype = multipart(files={"cover": a.file})
        before = before_of(call("GET", f"/raindrop/{a.id}")["item"], ("cover",))
        call("PUT", f"/raindrop/{a.id}/cover", raw=body, ctype=ctype)
    else:
        url = "<screenshot>" if a.screenshot else a.url
        if not url:
            die("Give --url URL, --file PATH or --screenshot.")
        before = before_of(call("GET", f"/raindrop/{a.id}")["item"], ("cover",))
        call("PUT", f"/raindrop/{a.id}", {"cover": url})
    change_log("edit", [{"id": a.id, "before": before}])
    print(f"Cover updated for {a.id}")


def cmd_trash(a):
    entries = []
    for rid in a.ids:
        cur = call("GET", f"/raindrop/{rid}")["item"]
        if cid_of(cur) == TRASH:
            if not (a.permanent and a.yes):
                print(f"{rid} is already in Trash; deleting it again is PERMANENT. Skipped "
                      "(needs --permanent --yes after the user explicitly asked).")
                continue
            call("DELETE", f"/raindrop/{rid}")
            print(f"{rid} permanently deleted")
        else:
            call("DELETE", f"/raindrop/{rid}")
            entries.append({"id": rid, "before": before_of(cur)})
            print(f"{rid} -> Trash")
        time.sleep(PAUSE)
    if entries:
        print(f"Undo: undo {change_log('trash', entries)}")


def cmd_restore(a):
    cols = all_collections()
    dest = resolve_collection(a.collection, cols) if a.collection else UNSORTED
    entries = []
    for rid in a.ids:
        cur = call("GET", f"/raindrop/{rid}")["item"]
        call("PUT", f"/raindrop/{rid}", {"collection": {"$id": dest}})
        entries.append({"id": rid, "before": before_of(cur)})
        print(f"{rid} restored to {'Unsorted' if dest == UNSORTED else path_names(cols).get(dest, dest)}")
        time.sleep(PAUSE)
    change_log("restore", entries)


def cmd_trash_list(a):
    names = path_names(all_collections())
    items = all_items(TRASH)
    for i in items[:a.limit]:
        print(line(i, names))
    print(f"-- {min(a.limit, len(items))} shown of {len(items)} in Trash")


def cmd_bulk(a):
    """Update/move/trash many bookmarks at once (Raindrop's batch endpoints), with an undo log."""
    cols = all_collections()
    names = path_names(cols)
    src = resolve_collection(a.source, cols)
    ids = [int(x) for x in split_tags(a.ids)] if a.ids else None
    pool = all_items(src, search=a.search or None)
    if a.nested and src > 0:
        for d in descendants(src, cols):
            pool += all_items(d, search=a.search or None)
    if ids:
        pool = [i for i in pool if i["_id"] in set(ids)]
    if not pool:
        die("No bookmarks match.")
    body, what = {}, []
    if a.move_to:
        dest = resolve_collection(a.move_to, cols)
        body["collection"] = {"$id": dest}
        what.append(f"move to {names.get(dest, 'Unsorted' if dest == UNSORTED else dest)}")
    if a.add_tags:
        body["tags"] = check_tags(split_tags(a.add_tags), a.raw_tags)
        what.append(f"add tags {body['tags']}")
    if a.clear_tags:
        body["tags"] = []
        what.append("REMOVE ALL TAGS")
    if a.important:
        body["important"] = a.important == "yes"
        what.append(f"favorite={a.important}")
    if a.cover:
        body["cover"] = "<screenshot>" if a.cover == "screenshot" else a.cover
        what.append("set cover")
    if a.trash:
        what = ["PERMANENTLY DELETE" if src == TRASH else "move to Trash"]
    if not what:
        die("Nothing to do: give --move-to, --add-tags, --clear-tags, --important, --cover or --trash.")
    label = {0: "all collections", UNSORTED: "Unsorted", TRASH: "Trash"}.get(src) or names.get(src, src)
    print(f"{len(pool)} bookmark(s) from {label}{' matching ' + repr(a.search) if a.search else ''}: "
          + "; ".join(what))
    for i in pool[:8]:
        print("   " + line(i, names))
    if a.dry_run:
        print("Dry run: nothing changed.")
        return
    if a.trash and src == TRASH and not a.permanent:
        die("These are already in Trash: deleting is permanent. Needs --permanent --yes after an explicit request.")
    need_yes(a, f"Bulk change of {len(pool)} bookmark(s).")
    fields = ("collection_id", "tags", "important", "cover")
    entries = [{"id": i["_id"], "before": before_of(i, fields)} for i in pool]
    by_col = {}
    for i in pool:                                # batch endpoints need a concrete collection, not 0
        by_col.setdefault(cid_of(i), []).append(i["_id"])
    for cid, chunk_ids in by_col.items():
        for k in range(0, len(chunk_ids), 100):
            part = chunk_ids[k:k + 100]
            if a.trash:
                call("DELETE", f"/raindrops/{cid}", {"ids": part})
            else:
                call("PUT", f"/raindrops/{cid}", {**body, "ids": part})
            time.sleep(PAUSE)
    log = change_log("bulk", [] if (a.trash and src == TRASH) else entries)
    print(f"Done. Undo: undo {log}")


def cmd_duplicates(a):
    """Find duplicates by normalized URL and suggest which copy to keep."""
    cols = all_collections()
    names = path_names(cols)
    cid = resolve_collection(a.collection, cols) if a.collection else 0
    groups = {}
    for i in all_items(cid):
        groups.setdefault(norm_url(i["link"]), []).append(i)
    found = [g for g in groups.values() if len(g) > 1]
    for g in found:
        g.sort(key=lambda i: (-len(curated(i)), -len(i.get("tags", [])), i.get("created", "")))
        print(f"KEEP {line(g[0], names)}" + (f"  ({', '.join(curated(g[0]))})" if curated(g[0]) else ""))
        for d in g[1:]:
            print(f"  dup {line(d, names)}" + (f"  ({', '.join(curated(d))}: review first)" if curated(d) else ""))
    print(f"-- {len(found)} duplicate group(s), {sum(len(g) - 1 for g in found)} extra copies. "
          "Trash extras with: trash ID...")


def cmd_check_links(a):
    """Check bookmarks for dead/parked pages. Read-only; reports, never deletes."""
    cols = all_collections()
    names = path_names(cols)
    cid = resolve_collection(a.collection, cols) if a.collection else 0
    items = all_items(cid, search=a.search or None)[:a.limit]
    dead, unknown = [], []
    for n, i in enumerate(items, 1):
        r = grab(i["link"])
        st = r.get("fetch_status")
        if st == "parked":
            dead.append((i, st))
        elif st not in ("ok", "private", "file"):
            unknown.append((i, st))
        if n % 25 == 0:
            print(f"  checked {n}/{len(items)}", file=sys.stderr)
    for i, st in dead:
        print(f"DEAD  {line(i, names)}  [{st}]" + (f"  ({', '.join(curated(i))})" if curated(i) else ""))
    for i, st in unknown[:a.show_unknown]:
        print(f"??    {line(i, names)}  [{st}]")
    print(f"-- {len(items)} checked: {len(dead)} dead/parked, {len(unknown)} unreadable (403/timeout/DNS are NOT "
          "proof of death).")


def cmd_parse(a):
    print(json.dumps(call("GET", f"/import/url/parse?url={quote(a.url, safe='')}").get("item", {}),
                     indent=1, ensure_ascii=False))


def cmd_exists(a):
    found = existing_copies(a.urls)
    for u in a.urls:
        print(f"{'SAVED as ' + str(found[u]) if u in found else 'not saved'}  {u}")


def cmd_reminders(a):
    names = path_names(all_collections())
    items = all_items(0, search="reminder:true")
    items = [i for i in items if reminder_date(i)]
    for i in sorted(items, key=lambda i: reminder_date(i)):
        print(f"{reminder_date(i)[:16]}  {line(i, names)}")
    print(f"-- {len(items)} bookmark(s) with reminders. Set/clear with: edit ID --reminder DATE|none")


def cmd_favorites(a):
    names = path_names(all_collections())
    items = all_items(0, search="❤️")
    for i in items[:a.limit]:
        print(line(i, names))
    print(f"-- {len(items)} favorite(s). Toggle with: edit ID --important yes|no")


def cmd_tags(a):
    cid = resolve_collection(a.collection) if a.collection else 0
    scope = f"in {a.collection}" if cid else "everywhere"
    if a.action == "list":
        for t in sorted(all_tags(cid), key=lambda t: -t["count"]):
            print(f"{t['count']:>6}  {t['_id']}")
        return
    if a.action in ("rename", "merge"):
        new = a.args[1] if a.action == "rename" else a.into
        if not new or (a.action == "rename" and len(a.args) != 2):
            die("usage: tags rename OLD NEW --yes | tags merge a,b --into NEW --yes")
        check_tags([new], a.raw_tags)
    need_yes(a, f"Tag changes affect every bookmark with that tag ({scope}).")
    affected = []
    olds = [a.args[0]] if a.action == "rename" else (split_tags(",".join(a.args)) if a.action == "merge" else a.args)
    for t in olds:                               # before-state for undo
        affected += [i for i in all_items(cid, search=f'#"{t}"') if t in i.get("tags", [])]
    entries = list({i["_id"]: {"id": i["_id"], "before": before_of(i, ("tags",))} for i in affected}.values())
    if a.action == "rename":
        call("PUT", f"/tags/{cid}", {"replace": a.args[1], "tags": [a.args[0]]})
        print(f"Renamed tag {a.args[0]!r} -> {a.args[1]!r} {scope}")
    elif a.action == "merge":
        call("PUT", f"/tags/{cid}", {"replace": a.into, "tags": olds})
        print(f"Merged {olds} into {a.into!r} {scope}")
    elif a.action == "delete":
        call("DELETE", f"/tags/{cid}", {"tags": a.args})
        print(f"Removed tag(s) {a.args} {scope}")
    print(f"Undo: undo {change_log('tags', entries)}")
    cfg = load_config(required=False)
    if cfg and not cid:                           # keep the vocabulary in step
        for c in cfg["collections"]:
            ts = c.get("tags", [])
            if a.action == "rename":
                ts = [a.args[1] if t == a.args[0] else t for t in ts]
            elif a.action == "merge":
                ts = [a.into if t in olds else t for t in ts]
            elif a.action == "delete":
                ts = [t for t in ts if t not in a.args]
            c["tags"] = list(dict.fromkeys(ts))
        write_json(CONFIG, cfg)


def col_flags(c):
    f = []
    if c.get("public"):
        f.append("public")
    if c.get("collaborators"):
        f.append("shared")
    lvl = access_level(c)
    if lvl < 3:
        f.append("read-only")
    elif lvl == 3:
        f.append("collaborator")
    if c.get("view") and c["view"] != "list":
        f.append(f"view={c['view']}")
    return f


def cmd_collections(a):
    cols = all_collections()
    names = path_names(cols)
    by = {c["_id"]: c for c in cols}
    act = a.action
    if act == "list":
        groups = get_groups()
        shown = set()

        def tree(cid, depth):
            c = by.get(cid)
            if not c:
                return
            shown.add(cid)
            fl = col_flags(c)
            print(f"{c['_id']:>12}  {c.get('count', 0):>5}  {'    ' * depth}{c['title']}"
                  + (f"  ({', '.join(fl)})" if fl else ""))
            for k in sorted((x for x in cols if parent_of(x) == cid), key=lambda x: -(x.get("sort") or 0)):
                tree(k["_id"], depth + 1)
        for g in groups:
            print(f"[{g.get('title')}]" + ("  (hidden)" if g.get("hidden") else ""))
            for cid in g.get("collections", []):
                tree(cid, 1)
        rest = [c for c in cols if c["_id"] not in shown and not parent_of(c)]
        if rest:
            print("[not in any group]")
            for c in rest:
                tree(c["_id"], 1)
        st = call("GET", "/user/stats").get("items", [])
        cnt = {x["_id"]: x["count"] for x in st}
        print(f"Unsorted: {cnt.get(-1, 0)} | Trash: {cnt.get(-99, 0)} | All: {cnt.get(0, 0)}")
        return
    if act == "info":
        cid = resolve_collection(a.args[0], cols, allow_special=False)
        c = dict(by[cid])
        c["path"] = names[cid]
        c["subcollections"] = [names[d] for d in descendants(cid, cols)]
        c["group"] = next((g["title"] for g in get_groups() if cid in g.get("collections", [])), None)
        if c.get("collaborators"):
            try:
                c["collaborators"] = [{"id": x["_id"], "name": x.get("fullName"), "role": x.get("role")}
                                      for x in call("GET", f"/collection/{cid}/sharing").get("items", [])]
            except RuntimeError:
                pass
        f = call("GET", f"/filters/{cid}")
        c["filters"] = {k: (f.get(k) or {}).get("count") for k in ("important", "notag")
                        if isinstance(f.get(k), dict)}
        c["top_tags"] = [t["_id"] for t in f.get("tags", [])[:15]]
        print(json.dumps(c, indent=1, ensure_ascii=False))
        return
    if act == "covers":                          # icon search: read-only
        path = f"/collections/covers/{quote(' '.join(a.args))}" if a.args else "/collections/covers"
        for grp in call("GET", path).get("items", []):
            for ic in grp.get("icons", [])[:a.limit]:
                print(f"{grp.get('title', '')}: {ic.get('png')}")
        return

    cfg = load_config(required=False) or {}
    if act in ("sort-all", "expand-all", "collapse-all"):
        need_yes(a, f"`collections {act}` changes the sidebar for every collection.")
        if act == "sort-all":
            if not a.args or a.args[0] not in ("title", "-title", "-count"):
                die("usage: collections sort-all title|-title|-count --yes")
            call("PUT", "/collections", {"sort": a.args[0]})
        else:
            call("PUT", "/collections", {"expanded": act == "expand-all"})
        print("Done.")
        return
    if act == "clean":
        empty = [c for c in cols if not c.get("count") and not descendants(c["_id"], cols)]
        print("Empty collections: " + (", ".join(names[c["_id"]] for c in empty) or "none"))
        if not empty:
            return
        need_approved(a, "Removing empty collections")
        n = call("PUT", "/collections/clean").get("count", 0)
        print(f"Removed {n} empty collection(s). Run `config sync`.")
        return
    if act == "create":
        need_approved(a, f"Creating collection {a.args[0]!r}")
        if VAGUE.match(a.args[0].strip()):
            die(f"{a.args[0]!r} is a vague name; pick a descriptive one.")
        body = {"title": a.args[0]}
        if a.parent and a.parent != "root":
            body["parent"] = {"$id": resolve_collection(a.parent, cols, allow_special=False)}
        if a.view:
            body["view"] = a.view
        if a.public == "yes":
            body["public"] = True
        c = call("POST", "/collection", body)["item"]
        g = None if body.get("parent") else ensure_grouped(c["_id"], a.group or cfg.get("new_collection_group"))
        change_log("collections", [], collection_ops=[{"op": "create", "name": c["title"], "id": c["_id"]}])
        print(f"Created {c['title']!r} (id {c['_id']})" + (f" in group {g!r}" if g else ""))
        print("Run `config sync` and add a description + tags for it in the config.")
        return

    cid = resolve_collection(a.args[0], cols, allow_special=False)
    col = by[cid]
    if access_level(col) < 3:
        die(f"{col['title']!r} is shared with you read-only; it can't be changed.")
    if (col.get("collaborators") or col.get("public")) and act not in ("cover", "set") and not a.shared_ack:
        die(f"{col['title']!r} is shared/public; changing it affects other people. Add --shared-ack if the user "
            "accepted that.")
    if access_level(col) == 3 and act in ("delete", "merge", "rename", "move"):
        die(f"You're a collaborator on {col['title']!r}, not the owner; structural changes belong to the owner.")
    before = {"id": cid, "title": col["title"], "parent": parent_of(col), "view": col.get("view"),
              "public": col.get("public"), "expanded": col.get("expanded"), "cover": col.get("cover")}
    if act == "rename":
        need_approved(a, f"Renaming {col['title']!r}")
        call("PUT", f"/collection/{cid}", {"title": a.args[1]})
        change_log("collections", [], collection_ops=[{"op": "rename", "id": cid, "old": col["title"]}])
        print(f"Renamed {col['title']!r} -> {a.args[1]!r}")
    elif act == "move":
        need_approved(a, f"Moving {col['title']!r}")
        if a.parent in (None, "root"):
            call("PUT", f"/collection/{cid}", {"parent": None})
            g = ensure_grouped(cid, a.group or cfg.get("new_collection_group"))
            print(f"Moved {col['title']!r} to the top level" + (f" (group {g!r})" if g else ""))
        else:
            pid = resolve_collection(a.parent, cols, allow_special=False)
            if pid == cid or pid in descendants(cid, cols):
                die("Can't move a collection inside itself.")
            if col.get("access", {}).get("draggable") is False:
                die(f"Raindrop doesn't allow moving {col['title']!r}.")
            call("PUT", f"/collection/{cid}", {"parent": {"$id": pid}})
            print(f"Moved {col['title']!r} under {names[pid]}")
        change_log("collections", [], collection_ops=[{"op": "move", "id": cid, "old_parent": parent_of(col)}])
    elif act == "delete":
        need_approved(a, f"Deleting {col['title']!r}")
        subs = descendants(cid, cols)
        n = sum(call("GET", f"/raindrops/{x}?perpage=1").get("count", 0) for x in [cid] + subs)
        if subs and not a.with_subcollections:
            die(f"{col['title']!r} has {len(subs)} sub-collection(s) ({', '.join(names[x] for x in subs)}). Raindrop "
                "deletes them too. Move them out first, or add --with-subcollections if the user agreed.")
        if n:
            die(f"{col['title']!r} (with sub-collections) holds {n} bookmark(s); Raindrop would send them to Trash. "
                "Move them first, or merge the collection into another.")
        call("DELETE", f"/collection/{cid}")
        change_log("collections", [], collection_ops=[{"op": "delete", "id": cid, "title": col["title"]}])
        print(f"Deleted empty collection {col['title']!r}" + (f" and {len(subs)} empty sub-collection(s)" if subs else ""))
    elif act == "merge":
        if not a.into:
            die("usage: collections merge FROM [FROM...] --into TARGET --approved")
        need_approved(a, f"Merging into {a.into!r}")
        to = resolve_collection(a.into, cols, allow_special=False)
        froms = [resolve_collection(x, cols, allow_special=False) for x in a.args]
        if to in froms:
            die("Target can't be one of the merged collections.")
        moved = []
        for f in froms:
            moved += [{"id": i["_id"], "before": before_of(i)} for i in all_items(f)]
        call("PUT", "/collections/merge", {"to": to, "ids": froms})
        change_log("collections", moved, collection_ops=[
            {"op": "merge", "from_id": f, "from_title": by[f]["title"], "from_parent": parent_of(by[f]), "into_id": to,
             "moved_ids": [m["id"] for m in moved if m["before"]["collection_id"] == f]} for f in froms])
        print(f"Merged {[by[f]['title'] for f in froms]} into {names[to]} ({len(moved)} bookmark(s)).")
    elif act == "set":
        body = {}
        if a.view:
            body["view"] = a.view
        if a.expanded:
            body["expanded"] = a.expanded == "yes"
        if a.sort is not None:
            body["sort"] = a.sort
        if a.public:
            need_approved(a, f"Making {col['title']!r} {'public (anyone with the link can see it)' if a.public == 'yes' else 'private'}")
            body["public"] = a.public == "yes"
        if not body:
            die("Nothing to set: --view list|simple|grid|masonry, --expanded yes|no, --sort N, --public yes|no")
        need_yes(a, f"Changing display settings of {col['title']!r}.") if "public" not in body else None
        call("PUT", f"/collection/{cid}", body)
        change_log("collections", [], collection_ops=[{"op": "set", "id": cid, "old": {k: before[k] for k in body if k in before}}])
        print(f"Updated {col['title']!r}: {body}")
    elif act == "cover":
        need_yes(a, f"Changing the cover/icon of {col['title']!r}.")
        if a.file:
            body, ctype = multipart(files={"cover": a.file})
            call("PUT", f"/collection/{cid}/cover", raw=body, ctype=ctype)
        elif a.url:
            call("PUT", f"/collection/{cid}", {"cover": [a.url]})
        else:
            die("Give --url ICON_URL (find one with `collections covers rocket`) or --file PATH.")
        change_log("collections", [], collection_ops=[{"op": "set", "id": cid, "old": {"cover": before["cover"]}}])
        print(f"Cover updated for {col['title']!r}")
    print("Run `config sync` so the skill's config matches.") if act in ("rename", "move", "delete", "merge") else None


def cmd_groups(a):
    """Sidebar groups (e.g. 'Home', 'Work'): they hold the top-level collections and their order."""
    cols = all_collections()
    names = path_names(cols)
    groups = get_groups()
    find = lambda t: next((g for g in groups if g["title"] == t), None) or die(f"No group named {t!r}. "
                                                                               f"Groups: {[g['title'] for g in groups]}")
    if a.action == "list":
        for g in groups:
            print(f"{g['title']}{'  (hidden)' if g.get('hidden') else ''}: "
                  + ", ".join(names.get(c, str(c)) for c in g.get("collections", [])))
        ungrouped = [names[c["_id"]] for c in cols if not parent_of(c)
                     and not any(c["_id"] in g.get("collections", []) for g in groups)]
        if ungrouped:
            print("Not in any group: " + ", ".join(ungrouped))
        return
    old = json.loads(json.dumps(groups))
    if a.action in ("hide", "show", "order"):
        need_yes(a, "Changing the sidebar layout.")
    else:
        need_approved(a, f"Group change ({a.action})")
    if a.action == "create":
        if any(g["title"] == a.args[0] for g in groups):
            die("A group with that name exists.")
        groups.append({"title": a.args[0], "hidden": False, "sort": len(groups), "collections": []})
    elif a.action == "rename":
        find(a.args[0])["title"] = a.args[1]
    elif a.action == "delete":
        g = find(a.args[0])
        if g.get("collections"):
            if not a.move_to:
                die(f"Group {g['title']!r} holds {len(g['collections'])} collection(s); give --move-to GROUP.")
            find(a.move_to)["collections"] += g["collections"]
        groups.remove(g)
    elif a.action in ("hide", "show"):
        find(a.args[0])["hidden"] = a.action == "hide"
    elif a.action == "assign":                     # move top-level collection(s) to a group
        target = find(a.group or die("usage: groups assign COLLECTION... --group NAME --approved"))
        for ref in a.args:
            cid = resolve_collection(ref, cols, allow_special=False)
            if parent_of(next(c for c in cols if c["_id"] == cid)):
                die(f"{names[cid]} is a sub-collection; only top-level collections belong to groups.")
            for g in groups:
                if cid in g.get("collections", []):
                    g["collections"].remove(cid)
            target.setdefault("collections", []).append(cid)
    elif a.action == "order":                      # groups order "Work,Home"
        want = split_tags(",".join(a.args))
        if sorted(want) != sorted(g["title"] for g in groups):
            die(f"List every group exactly once: {[g['title'] for g in groups]}")
        groups.sort(key=lambda g: want.index(g["title"]))
    put_groups(groups, cols)
    log = change_log("groups", [], groups_before=old)
    print(f"Groups updated. Undo: undo {log}")


def cmd_sharing(a):
    """Collaborators on a collection. Invites send e-mails to other people: always explicit approval."""
    cols = all_collections()
    cid = resolve_collection(a.collection, cols, allow_special=False)
    col = next(c for c in cols if c["_id"] == cid)
    if a.action == "list":
        try:
            items = call("GET", f"/collection/{cid}/sharing").get("items", [])
        except RuntimeError as e:
            die(f"Can't read collaborators: {e}")
        for x in items:
            print(f"{x['_id']:>10}  {x.get('role', ''):<7} {x.get('fullName', '')}")
        print(f"-- {len(items)} collaborator(s); public link: {'on' if col.get('public') else 'off'}")
        return
    if a.action == "join":
        need_yes(a, "Joining a shared collection.")
        print(json.dumps(call("POST", f"/collection/{cid}/join", {"token": a.token})))
        return
    need_approved(a, f"Sharing change on {col['title']!r} ({a.action})")
    if a.action == "invite":
        emails = split_tags(a.emails)
        if not emails or len(emails) > 10:
            die("Give 1-10 addresses with --emails a@x,b@y")
        res = call("POST", f"/collection/{cid}/sharing", {"role": a.role, "emails": emails})
        print(f"Invited {res.get('emails', emails)} as {a.role}")
    elif a.action == "role":
        call("PUT", f"/collection/{cid}/sharing/{a.user}", {"role": a.role})
        print(f"User {a.user} is now {a.role}")
    elif a.action == "remove":
        call("DELETE", f"/collection/{cid}/sharing/{a.user}")
        print(f"Removed user {a.user}")
    elif a.action == "unshare":
        call("DELETE", f"/collection/{cid}/sharing")
        print("Unshared (owner) / left (collaborator) the collection.")


def cmd_highlights(a):
    if a.action == "list":
        cid = resolve_collection(a.collection) if a.collection else 0
        out, page = [], 0
        while len(out) < a.limit:
            batch = call("GET", (f"/highlights/{cid}" if cid else "/highlights") + f"?perpage=50&page={page}").get("items", [])
            out += batch
            if len(batch) < 50:
                break
            page += 1
            time.sleep(PAUSE)
        for h in out[:a.limit]:
            print(f"- [{h.get('color', 'yellow')}] {h.get('text', '')[:200]!r}  ({h.get('title', '')[:50]}; "
                  f"{h.get('link', '')}; id {h.get('_id')})" + (f"\n    note: {h['note']}" if h.get("note") else ""))
        print(f"-- {min(len(out), a.limit)} highlight(s)")
        return
    rid = a.id or die("Give --id BOOKMARK_ID")
    cur = call("GET", f"/raindrop/{rid}")["item"]
    if a.action == "add":
        h = {"text": a.text or die("Give --text")}
        if a.note:
            h["note"] = a.note
        if a.color:
            h["color"] = a.color
    else:
        hid = a.hid or die("Give --hid HIGHLIGHT_ID (see `highlights list` or `get ID`)")
        if not any(x.get("_id") == hid for x in cur.get("highlights", [])):
            die(f"Bookmark {rid} has no highlight {hid}")
        h = {"_id": hid}
        if a.action == "remove":
            need_yes(a, "Removing a highlight can't be undone automatically.")
            h["text"] = ""
        else:
            for k in ("note", "color"):
                if getattr(a, k) is not None:
                    h[k] = getattr(a, k)
    call("PUT", f"/raindrop/{rid}", {"highlights": [h]})
    change_log("highlights", [{"id": rid, "highlights_before": cur.get("highlights", [])}])
    print(f"Highlight {a.action} done on {rid}")


def cmd_filters(a):
    cols = all_collections()
    cid = resolve_collection(a.collection, cols) if a.collection else 0
    q = f"/filters/{cid}?tagsSort=-count" + (f"&search={quote(a.search)}" if a.search else "")
    f = call("GET", q)
    cnt = lambda k: (f.get(k) or {}).get("count", 0) if isinstance(f.get(k), dict) else 0
    out = {"total": cnt("total"), "favorites": cnt("important"), "untagged": cnt("notag"),
           "types": {t["_id"]: t["count"] for t in f.get("types", [])},
           "top_tags": {t["_id"]: t["count"] for t in f.get("tags", [])[:a.limit]},
           "top_domains": {d["_id"]: d["count"] for d in f.get("domains", [])[:a.limit]}}
    print(json.dumps(out, indent=1, ensure_ascii=False))
    print("List matching bookmarks with search operators, e.g. search 'notag:true', search '❤️', "
          "search 'type:video', search 'reminder:true', search 'file:true', search '#tag -#other'.\n"
          "Duplicates: `duplicates`. Dead links: `check-links`.")


def cmd_user(a):
    u = call("GET", "/user")["user"]
    st = call("GET", "/user/stats")
    cnt = {x["_id"]: x["count"] for x in st.get("items", [])}
    meta = st.get("meta", {})
    print(json.dumps({
        "id": u["_id"], "name": u.get("fullName") or u.get("name"),
        "registered": u.get("registered"), "groups": [g.get("title") for g in u.get("groups", [])],
        "bookmarks": cnt.get(0), "unsorted": cnt.get(-1), "trash": cnt.get(-99),
        "files_used": (u.get("files") or {}).get("used"), "last_change": meta.get("changedBookmarksDate"),
        "app_settings": {k: (u.get("config") or {}).get(k) for k in ("raindrops_view", "raindrops_sort", "default_collection_view")},
    }, indent=1, ensure_ascii=False))


def cmd_export(a):
    cols = all_collections()
    cid = resolve_collection(a.collection, cols) if a.collection else 0
    q = f"/raindrops/{cid}/export.{a.format}" + (f"?search={quote(a.search)}" if a.search else "")
    data = call("GET", q, binary=True)
    out = Path(a.out or BACKUPS / f"export-{stamp()}.{a.format}")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    print(f"Exported {len(data)} bytes ({a.format}) -> {out}")


def cmd_backups(a):
    if a.action == "list":
        for b in call("GET", "/backups").get("items", []):
            print(f"{b['_id']}  {b.get('created', '')}")
        return
    if a.action == "create":
        call("GET", "/backup")
        print("Raindrop is generating a new backup (takes a while). Check with `backups list`; you'll also get an e-mail.")
        return
    if not a.id:
        die("usage: backups download --id BACKUP_ID [--format html|csv] [--out FILE]")
    data = call("GET", f"/backup/{a.id}.{a.format}", binary=True)
    out = Path(a.out or BACKUPS / f"raindrop-backup-{a.id}.{a.format}")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    print(f"Downloaded backup {a.id} ({len(data)} bytes) -> {out}")


def cmd_empty_trash(a):
    n = call("GET", f"/raindrops/{TRASH}?perpage=1").get("count", 0)
    need_yes(a, f"Emptying Trash PERMANENTLY deletes {n} bookmark(s). Only on the user's explicit request.")
    call("DELETE", f"/collection/{TRASH}")
    print(f"Permanently deleted {n} bookmark(s) from Trash.")


def cmd_api(a):
    m = a.method.upper()
    path = a.path if a.path.startswith("/") else "/" + a.path
    if m != "GET":
        need_yes(a, "Raw non-GET calls change data and skip the skill's safety checks.")
        if re.match(r"^/user/?$", path) and a.data and any(k in a.data for k in ("password", "email")):
            die("Changing the account e-mail or password is out of scope for this skill.")
    body = json.loads(a.data) if a.data else None
    print(json.dumps(call(m, path, body), indent=1, ensure_ascii=False))


# ===================================================================== cli ==
def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    x = sp.add_parser("snapshot"); x.add_argument("action", nargs="?", default="take", choices=["take", "list", "diff"])
    x.add_argument("a", nargs="?", help="diff: older side (latest|baseline|previous|live|file); default latest")
    x.add_argument("b", nargs="?", help="diff: newer side; default live")
    x.add_argument("--reason"); x.add_argument("--json", action="store_true"); x.add_argument("--limit", type=int, default=25)
    x = sp.add_parser("env"); x.add_argument("--init-token-file", action="store_true")
    sp.add_parser("status")
    x = sp.add_parser("scan"); x.add_argument("--samples", type=int, default=5)
    x = sp.add_parser("backup"); x.add_argument("--out")
    x = sp.add_parser("config"); x.add_argument("action", choices=["path", "show", "init", "save", "sync"])
    x.add_argument("file", nargs="?")
    x = sp.add_parser("fetch"); x.add_argument("--scope", help="default|new|unsorted|all|collection:<id or name>")
    x.add_argument("--since"); x.add_argument("--days", type=int)
    x = sp.add_parser("pending"); x.add_argument("--offset", type=int, default=0)
    x.add_argument("--limit", type=int, default=50)
    x = sp.add_parser("enrich"); x.add_argument("--force", action="store_true")
    x = sp.add_parser("apply"); x.add_argument("plan"); x.add_argument("--dry-run", action="store_true")
    x.add_argument("--unattended", action="store_true")
    x.add_argument("--confirm-collection-ops", action="store_true")
    x = sp.add_parser("undo"); x.add_argument("runlog")
    x = sp.add_parser("proposals"); x.add_argument("--clear", action="store_true")
    sp.add_parser("finish")
    x = sp.add_parser("add"); x.add_argument("url"); x.add_argument("--collection"); x.add_argument("--tags")
    for f in ("--title", "--note", "--excerpt", "--cover", "--reminder"):
        x.add_argument(f)
    x.add_argument("--important", action="store_true"); x.add_argument("--no-parse", action="store_true")
    x.add_argument("--raw-tags", action="store_true"); x.add_argument("--allow-duplicate", action="store_true")
    x = sp.add_parser("add-many"); x.add_argument("file"); x.add_argument("--collection")
    x.add_argument("--raw-tags", action="store_true"); x.add_argument("--allow-duplicate", action="store_true")
    x.add_argument("--dry-run", action="store_true")
    x = sp.add_parser("import"); x.add_argument("file"); x.add_argument("--collection")
    x.add_argument("--folder-tags", action="store_true"); x.add_argument("--allow-duplicate", action="store_true")
    x.add_argument("--dry-run", action="store_true"); x.add_argument("--yes", action="store_true")
    x = sp.add_parser("upload"); x.add_argument("file"); x.add_argument("--collection")
    x = sp.add_parser("search"); x.add_argument("query", nargs="?", default=""); x.add_argument("--collection")
    x.add_argument("--limit", type=int, default=20); x.add_argument("--sort"); x.add_argument("--nested", action="store_true")
    x = sp.add_parser("get"); x.add_argument("id", type=int)
    x = sp.add_parser("edit"); x.add_argument("id", type=int)
    for f in ("--title", "--note", "--excerpt", "--link", "--cover", "--collection", "--tags", "--reminder"):
        x.add_argument(f)
    x.add_argument("--add-tags", default=""); x.add_argument("--remove-tags", default="")
    x.add_argument("--important", choices=["yes", "no"]); x.add_argument("--order", type=int)
    x.add_argument("--reparse", action="store_true"); x.add_argument("--raw-tags", action="store_true")
    x = sp.add_parser("cover"); x.add_argument("id", type=int); x.add_argument("--url"); x.add_argument("--file")
    x.add_argument("--screenshot", action="store_true")
    x = sp.add_parser("trash"); x.add_argument("ids", type=int, nargs="+")
    x.add_argument("--permanent", action="store_true"); x.add_argument("--yes", action="store_true")
    x = sp.add_parser("restore"); x.add_argument("ids", type=int, nargs="+"); x.add_argument("--collection")
    x = sp.add_parser("trash-list"); x.add_argument("--limit", type=int, default=50)
    x = sp.add_parser("bulk"); x.add_argument("--from", dest="source", required=True,
                                              help="collection id/name, unsorted, trash or all")
    x.add_argument("--search"); x.add_argument("--ids"); x.add_argument("--nested", action="store_true")
    x.add_argument("--move-to"); x.add_argument("--add-tags"); x.add_argument("--clear-tags", action="store_true")
    x.add_argument("--important", choices=["yes", "no"]); x.add_argument("--cover", help="URL or 'screenshot'")
    x.add_argument("--trash", action="store_true"); x.add_argument("--permanent", action="store_true")
    x.add_argument("--raw-tags", action="store_true"); x.add_argument("--dry-run", action="store_true")
    x.add_argument("--yes", action="store_true")
    x = sp.add_parser("duplicates"); x.add_argument("--collection")
    x = sp.add_parser("check-links"); x.add_argument("--collection"); x.add_argument("--search")
    x.add_argument("--limit", type=int, default=200); x.add_argument("--show-unknown", type=int, default=20)
    x = sp.add_parser("parse"); x.add_argument("url")
    x = sp.add_parser("exists"); x.add_argument("urls", nargs="+")
    sp.add_parser("reminders")
    x = sp.add_parser("favorites"); x.add_argument("--limit", type=int, default=50)
    x = sp.add_parser("tags"); x.add_argument("action", choices=["list", "rename", "merge", "delete"])
    x.add_argument("args", nargs="*"); x.add_argument("--into"); x.add_argument("--collection")
    x.add_argument("--raw-tags", action="store_true"); x.add_argument("--yes", action="store_true")
    x = sp.add_parser("collections"); x.add_argument("action", choices=[
        "list", "info", "covers", "create", "rename", "move", "delete", "merge", "set", "cover",
        "clean", "sort-all", "expand-all", "collapse-all"])
    x.add_argument("args", nargs="*"); x.add_argument("--parent"); x.add_argument("--group"); x.add_argument("--into")
    x.add_argument("--view", choices=["list", "simple", "grid", "masonry"]); x.add_argument("--public", choices=["yes", "no"])
    x.add_argument("--expanded", choices=["yes", "no"]); x.add_argument("--sort", type=int)
    x.add_argument("--url"); x.add_argument("--file"); x.add_argument("--limit", type=int, default=5)
    x.add_argument("--with-subcollections", action="store_true")
    x.add_argument("--approved", action="store_true"); x.add_argument("--shared-ack", action="store_true")
    x.add_argument("--yes", action="store_true")
    x = sp.add_parser("groups"); x.add_argument("action", choices=["list", "create", "rename", "delete", "hide",
                                                                  "show", "assign", "order"])
    x.add_argument("args", nargs="*"); x.add_argument("--group"); x.add_argument("--move-to")
    x.add_argument("--approved", action="store_true"); x.add_argument("--yes", action="store_true")
    x = sp.add_parser("sharing"); x.add_argument("action", choices=["list", "invite", "role", "remove", "unshare", "join"])
    x.add_argument("collection"); x.add_argument("--emails"); x.add_argument("--role", choices=["member", "viewer"],
                                                                             default="viewer")
    x.add_argument("--user", type=int); x.add_argument("--token")
    x.add_argument("--approved", action="store_true"); x.add_argument("--yes", action="store_true")
    x = sp.add_parser("highlights"); x.add_argument("action", nargs="?", default="list",
                                                    choices=["list", "add", "edit", "remove"])
    x.add_argument("--collection"); x.add_argument("--limit", type=int, default=50); x.add_argument("--id", type=int)
    x.add_argument("--hid"); x.add_argument("--text"); x.add_argument("--note")
    x.add_argument("--color", choices=["blue", "brown", "cyan", "gray", "green", "indigo", "orange", "pink",
                                       "purple", "red", "teal", "yellow"])
    x.add_argument("--yes", action="store_true")
    x = sp.add_parser("filters"); x.add_argument("--collection"); x.add_argument("--search")
    x.add_argument("--limit", type=int, default=20)
    sp.add_parser("user")
    x = sp.add_parser("export"); x.add_argument("--format", choices=["csv", "html", "zip"], default="csv")
    x.add_argument("--collection"); x.add_argument("--search"); x.add_argument("--out")
    x = sp.add_parser("backups"); x.add_argument("action", choices=["list", "create", "download"])
    x.add_argument("--id"); x.add_argument("--format", choices=["html", "csv"], default="html"); x.add_argument("--out")
    x = sp.add_parser("empty-trash"); x.add_argument("--yes", action="store_true")
    x = sp.add_parser("api"); x.add_argument("method"); x.add_argument("path"); x.add_argument("--data")
    x.add_argument("--yes", action="store_true")
    a = p.parse_args()
    cmds = {"snapshot": cmd_snapshot, "env": cmd_env, "status": cmd_status, "scan": cmd_scan,
            "backup": cmd_backup, "config": cmd_config, "fetch": cmd_fetch, "pending": cmd_pending,
            "enrich": cmd_enrich, "apply": cmd_apply, "undo": cmd_undo, "proposals": cmd_proposals,
            "finish": cmd_finish, "add": cmd_add, "add-many": cmd_add_many, "import": cmd_import,
            "upload": cmd_upload, "search": cmd_search, "get": cmd_get, "edit": cmd_edit, "cover": cmd_cover,
            "trash": cmd_trash, "restore": cmd_restore, "trash-list": cmd_trash_list, "bulk": cmd_bulk,
            "duplicates": cmd_duplicates, "check-links": cmd_check_links, "parse": cmd_parse,
            "exists": cmd_exists, "reminders": cmd_reminders, "favorites": cmd_favorites, "tags": cmd_tags,
            "collections": cmd_collections, "groups": cmd_groups, "sharing": cmd_sharing,
            "highlights": cmd_highlights, "filters": cmd_filters, "user": cmd_user, "export": cmd_export,
            "backups": cmd_backups, "empty-trash": cmd_empty_trash, "api": cmd_api}
    try:
        try:
            cmds[a.cmd](a)
        finally:
            auto_snapshot(a.cmd)
    except RuntimeError as e:
        die(f"Error: {e}", 1)
    except KeyboardInterrupt:
        die("Interrupted. Applied changes are in the run log; re-running fetch picks up the rest.", 130)
    except BrokenPipeError:                       # output piped into head/less that closed early
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())


if __name__ == "__main__":
    main()
