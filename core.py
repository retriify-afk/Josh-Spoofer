"""JoshSpoofer core: Roblox download/upload, disk export, and the Studio bridge server.
No Qt in here so it can be tested on its own (see test_core.py)."""
import gzip
import json
import os
import re
import struct
import threading
import time
import uuid
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import anim

VERSION = "1.0.0"
BRIDGE_HEADER = "X-Josh-Spoofer"
UA = "JoshSpoofer/1.0"
KINDS = ("Animation", "Sound", "Mesh")
BATCH_SIZE = 250  # ids per assetdelivery batch request
# assetdelivery assetTypeId -> our kind (used for ids found in scripts/values, sent as kind "auto")
TYPE_IDS = {24: "Animation", 3: "Sound", 4: "Mesh", 40: "Mesh"}
CONTENT_TYPES = {".rbxm": "model/x-rbxm", ".rbxmx": "model/x-rbxm", ".ogg": "audio/ogg",
                 ".mp3": "audio/mpeg", ".wav": "audio/wav", ".flac": "audio/flac", ".obj": "model/obj"}
OPEN_CLOUD_TYPE = {"Animation": "Animation", "Sound": "Audio", "Mesh": "Mesh"}


class RobloxError(Exception):
    def __init__(self, code, msg):
        super().__init__(f"HTTP {code}: {msg}" if code else msg)
        self.code = code


# ---------------------------------------------------------------- secrets

def clean_cookie(text):
    m = re.search(r'(_\|WARNING:[^\s";,]+)', text)  # the real value always starts like this
    return m.group(1) if m else text.strip().removeprefix(".ROBLOSECURITY=").split(";")[0].strip()


def whoami(cookie):
    """-> (user id, username) of the account a cookie belongs to. Raises if the cookie doesn't work."""
    info = json.loads(Roblox(cookie)._req("GET", "https://users.roblox.com/v1/users/authenticated",
                                          headers={"Cookie": f".ROBLOSECURITY={cookie}"}, tries=2))
    return int(info["id"]), info.get("name", "")


def key_owner(api_key):
    """-> user id that owns an Open Cloud API key, or None if Roblox won't say."""
    try:
        info = json.loads(Roblox(api_key=api_key)._req(
            "POST", "https://apis.roblox.com/api-keys/v1/introspect", json.dumps({"apiKey": api_key}).encode(),
            {"Content-Type": "application/json"}, tries=2))
        return int(info["authorizedUserId"]) if str(info.get("authorizedUserId", "")).isdigit() else None
    except (RobloxError, ValueError, KeyError):
        return None


# ---------------------------------------------------------------- names / paths

_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


def safe_name(name):
    n = _BAD.sub("_", str(name)).strip().rstrip(". ")[:100] or "_"
    return "_" + n if n.split(".")[0].upper() in _RESERVED else n


def plan_paths(entries, root, keep_hierarchy=True):
    """entries: [(studio_path_list, ext)] -> absolute file paths, unique within this run
    (same name in the same folder gets ' (2)', ' (3)'...). Existing files on disk are overwritten."""
    used, out = set(), []
    for parts, ext in entries:
        parts = [safe_name(p) for p in parts] or ["asset"]
        folder = os.path.join(root, *parts[:-1]) if keep_hierarchy else root
        stem, k = os.path.join(folder, parts[-1]), 2
        cand = stem + ext
        while cand.lower() in used:
            cand, k = f"{stem} ({k}){ext}", k + 1
        used.add(cand.lower())
        out.append(cand)
    return out


def sniff_ext(data, kind):
    if kind == "Animation":
        return ".rbxm" if data.startswith(b"<roblox!") else ".rbxmx"
    if kind == "Mesh":
        return ".mesh"
    for magic, ext in ((b"OggS", ".ogg"), (b"RIFF", ".wav"), (b"fLaC", ".flac")):
        if data.startswith(magic):
            return ext
    return ".mp3"


# ---------------------------------------------------------------- .mesh -> .obj (for mesh reupload)

def _parse_mesh(data):
    nl = data.index(b"\n")
    ver = data[:nl].decode("ascii", "replace").strip().split()[-1]
    p = nl + 1
    lods = None
    if ver.startswith(("6.", "7.")):
        verts = faces = None
        while p + 16 <= len(data):
            ctype, (cver, size) = data[p:p + 8], struct.unpack_from("<II", data, p + 8)
            body, p = data[p + 16:p + 16 + size], p + 16 + size
            if ctype == b"COREMESH":
                if cver != 1:
                    raise RobloxError(0, f"compressed mesh (COREMESH v{cver}) can't be converted yet")
                nv, = struct.unpack_from("<I", body, 0)
                verts = [struct.unpack_from("<8f", body, 4 + i * 40) for i in range(nv)]
                q = 4 + nv * 40
                nf, = struct.unpack_from("<I", body, q)
                faces = [struct.unpack_from("<3I", body, q + 4 + i * 12) for i in range(nf)]
            elif ctype.rstrip(b"\0") == b"LODS" and cver == 1:
                _, _, n = struct.unpack_from("<HBI", body, 0)
                lods = struct.unpack_from(f"<{n}I", body, 7)
        if verts is None:
            raise RobloxError(0, "mesh has no COREMESH chunk")
    elif ver.startswith(("2.", "3.", "4.", "5.")):
        hsize, = struct.unpack_from("<H", data, p)
        nlod = nbones = 0
        if ver.startswith("2."):
            _, vsz, _, nv, nf = struct.unpack_from("<HBBII", data, p)
        elif ver.startswith("3."):
            _, vsz, _, _, nlod, nv, nf = struct.unpack_from("<HBBHHII", data, p)
        else:
            _, _, nv, nf, nlod, nbones = struct.unpack_from("<HHIIHH", data, p)
            vsz = 40
        p += hsize
        verts = [struct.unpack_from("<8f", data, p + i * vsz) for i in range(nv)]
        p += nv * vsz + (nv * 8 if nbones else 0)  # skip skinning envelopes
        faces = [struct.unpack_from("<3I", data, p + i * 12) for i in range(nf)]
        p += nf * 12
        if nlod:
            lods = struct.unpack_from(f"<{nlod}I", data, p)
    else:
        raise RobloxError(0, f"mesh version {ver} can't be converted")
    if lods and len(lods) >= 2:
        faces = faces[lods[0]:lods[1]]  # highest detail LOD only
    return verts, faces


def mesh_to_obj(data):
    verts, faces = _parse_mesh(data)
    lines = [f"v {x} {y} {z}" for x, y, z, *_ in verts]
    lines += [f"vn {v[3]} {v[4]} {v[5]}" for v in verts]
    lines += [f"vt {v[6]} {1 - v[7]}" for v in verts]
    lines += ["f " + " ".join(f"{i + 1}/{i + 1}/{i + 1}" for i in f) for f in faces]
    return ("\n".join(lines) + "\n").encode()


# ---------------------------------------------------------------- Roblox HTTP

class Roblox:
    def __init__(self, cookie="", api_key=""):
        self.cookie, self.api_key = cookie, api_key

    def _req(self, method, url, data=None, headers=None, tries=5):
        for attempt in range(tries):
            req = urllib.request.Request(url, data=data, method=method, headers={"User-Agent": UA, **(headers or {})})
            try:
                with urllib.request.urlopen(req, timeout=90) as r:
                    body = r.read()
                return gzip.decompress(body) if body[:2] == b"\x1f\x8b" else body
            except urllib.error.HTTPError as e:
                if e.code in (429, 500, 502, 503, 504) and attempt < tries - 1:
                    try:
                        wait = float(e.headers.get("Retry-After") or 0)
                    except ValueError:
                        wait = 0
                    time.sleep(min(wait or 2 ** attempt, 60))
                    continue
                raise RobloxError(e.code, e.read()[:300].decode("utf-8", "replace")) from None
            except urllib.error.URLError as e:
                if attempt < tries - 1:
                    time.sleep(2 ** attempt)
                    continue
                raise RobloxError(0, str(e.reason)) from None

    def locate(self, ids, place_ids=()):
        """Batch lookup of download links -> ({id: (url, assetTypeId)}, {id: error}).
        Ids that fail are retried with each place id as Roblox-Place-Id, then without one."""
        found, errors, todo = {}, {}, list(ids)
        for pid in [*place_ids, None]:
            if not todo:
                break
            h = {"Cookie": f".ROBLOSECURITY={self.cookie}", "Content-Type": "application/json",
                 "Accept": "application/json"}
            if pid:
                h["Roblox-Place-Id"] = str(pid)
            left = []
            for i in range(0, len(todo), BATCH_SIZE):
                chunk = todo[i:i + BATCH_SIZE]
                body = json.dumps([{"assetId": a, "requestId": str(a)} for a in chunk]).encode()
                try:
                    reply = json.loads(self._req("POST", "https://assetdelivery.roblox.com/v2/assets/batch", body, h))
                except RobloxError as e:
                    errors.update((a, str(e)) for a in chunk)
                    left += chunk
                    continue
                answered = set()
                for x in reply:
                    a = int(x.get("requestId") or 0)
                    answered.add(a)
                    locs = x.get("locations") or []
                    if locs:
                        found[a] = (locs[0]["location"], x.get("assetTypeId"))
                    else:
                        errs = x.get("errors") or [{}]
                        errors[a] = f"{errs[0].get('code', '')} {errs[0].get('message', 'no download link')}".strip()
                        left.append(a)
                for a in chunk:
                    if a not in answered:
                        errors[a] = "no reply for this id"
                        left.append(a)
            todo = left
        return found, {a: e for a, e in errors.items() if a not in found}

    def fetch(self, url):
        return self._req("GET", url)

    def assets_info(self, ids):
        """-> {id: (creator_type, creator_id)} from develop.roblox.com, chunked with retries."""
        out, h = {}, {"Cookie": f".ROBLOSECURITY={self.cookie}", "Accept": "application/json"}
        for i in range(0, len(ids), 50):
            url = "https://develop.roblox.com/v1/assets?assetIds=" + ",".join(str(a) for a in ids[i:i + 50])
            try:
                data = json.loads(self._req("GET", url, headers=h))
            except RobloxError:
                continue
            for a in data.get("data", []):
                c = a.get("creator") or {}
                if str(a.get("id", "")).isdigit() and c.get("targetId"):
                    out[int(a["id"])] = (c.get("type"), int(c["targetId"]))
        return out

    def creator_places(self, creator_type, creator_id):
        """-> [root place ids] of a user's or group's games (for use as Roblox-Place-Id)."""
        url = (f"https://games.roblox.com/v2/groups/{creator_id}/gamesV2?limit=100" if creator_type == "Group"
               else f"https://games.roblox.com/v2/users/{creator_id}/games?limit=50")
        try:
            data = json.loads(self._req("GET", url, headers={"Cookie": f".ROBLOSECURITY={self.cookie}",
                                                             "Accept": "application/json"}))
        except RobloxError:
            return []
        out = []
        for g in data.get("data", []):
            rp = g.get("rootPlace") or g.get("rootPlaceId")
            pid = rp.get("id") if isinstance(rp, dict) else rp
            if pid:
                out.append(int(pid))
        return out

    def upload(self, data, kind, name, creator_id, is_group, ext):
        if kind == "Mesh":
            data, ext = mesh_to_obj(data), ".obj"
        meta = {"assetType": OPEN_CLOUD_TYPE[kind], "displayName": (name.strip() or "Asset")[:50],
                "description": "", "creationContext": {"creator": {("groupId" if is_group else "userId"): str(creator_id)}}}
        b = uuid.uuid4().hex
        body = (f'--{b}\r\nContent-Disposition: form-data; name="request"\r\n\r\n{json.dumps(meta)}\r\n'
                f'--{b}\r\nContent-Disposition: form-data; name="fileContent"; filename="asset{ext}"\r\n'
                f'Content-Type: {CONTENT_TYPES[ext]}\r\n\r\n').encode() + data + f"\r\n--{b}--\r\n".encode()
        op = json.loads(self._req("POST", "https://apis.roblox.com/assets/v1/assets", body,
                                  {"x-api-key": self.api_key, "Content-Type": f"multipart/form-data; boundary={b}"}, tries=3))
        op_id = op.get("operationId") or op.get("path", "").split("/")[-1]
        for i in range(80):
            if op.get("done"):
                if op.get("error"):
                    raise RobloxError(0, json.dumps(op["error"])[:300])
                return int(op["response"]["assetId"])
            time.sleep(min(1 + i * 0.5, 5))
            op = json.loads(self._req("GET", f"https://apis.roblox.com/assets/v1/operations/{op_id}",
                                      headers={"x-api-key": self.api_key}))
        raise RobloxError(0, "upload is still processing after ~5 minutes")


# ---------------------------------------------------------------- jobs

def validate_job(req):
    """Trust boundary: the request comes over HTTP."""
    if req.get("action") not in ("reupload", "export", "both"):
        raise ValueError("action must be reupload, export or both")
    items = req.get("items")
    if not isinstance(items, list) or not items:
        raise ValueError("no items")
    for it in items:
        if not (isinstance(it, dict) and isinstance(it.get("id"), int) and it["id"] > 0
                and it.get("kind") in (*KINDS, "auto")
                and isinstance(it.get("path"), list) and all(isinstance(p, str) for p in it["path"])):
            raise ValueError(f"bad item: {str(it)[:120]}")
    types = req.get("types") or list(KINDS)
    return {"action": req["action"], "items": items, "types": [t for t in types if t in KINDS],
            "placeIds": [int(p) for p in [req.get("placeId"), *(req.get("placeIds") or [])] if str(p).isdigit() and int(p)],
            "label": str(req.get("label") or "Studio")[:80], "place": str(req.get("place") or "")[:100]}


class Job:
    def __init__(self, req):
        self.id = uuid.uuid4().hex[:8]
        self.req = req
        self.status = "running"
        self.total = len({it["id"] for it in req["items"]})
        self.done = 0
        self.pairs, self.errors, self.files = [], [], []
        self.lock = threading.Lock()

    def state(self, frm=0):
        with self.lock:
            return {"status": self.status, "done": self.done, "total": self.total,
                    "pairs": self.pairs[frm:], "errors": self.errors[-20:], "files": len(self.files)}


class Bridge:
    """Shared by the HTTP server (plugin side) and the window (helper side)."""

    def __init__(self, get_settings, emit=lambda *a: None, workers=4):
        self.get_settings, self.emit = get_settings, emit
        self.jobs, self.commands = {}, []
        self.anim_bytes = {}  # asset id -> downloaded animation, for the preview
        self.last_seen = 0.0
        self.lock = threading.Lock()
        self.pool = ThreadPoolExecutor(workers)

    def studio_connected(self):
        return time.time() - self.last_seen < 3

    def push_command(self, cmd):
        with self.lock:
            self.commands.append(cmd)

    def take_commands(self):
        with self.lock:
            c, self.commands = self.commands, []
        return c

    def start_job(self, raw):
        job = Job(validate_job(raw))
        self.jobs[job.id] = job
        self.emit("job", job.id, job.req)
        threading.Thread(target=self._run, args=(job,), daemon=True).start()
        return job.id

    def _run(self, job):
        # settings: "cookies" = download accounts in the order to try, "upload" = {api_key, creator_id, is_group}
        r, s = job.req, self.get_settings()
        cookies, key = s.get("cookies") or [], s.get("upload") or {}
        problem = ("Add a cookie on the Accounts page first" if not cookies else
                   "Pick an API key with a user or group to upload to (Accounts page)" if r["action"] != "export" and not key.get("api_key")
                   else None)
        if problem:
            with job.lock:
                job.status, job.errors = "failed", [f"Setup: {problem}"]
            self.emit("done", job.id, job.state())
            return
        up = Roblox(api_key=key.get("api_key", ""))
        by_id = {}
        for it in r["items"]:
            by_id.setdefault(it["id"], []).append(it)
        downloaded = {}  # id -> (bytes, ext, kind); shortcut: held in memory, fine for a few hundred MB of assets

        # first cookie gets everything; anything it's refused goes to the next one
        located, refused, todo = {}, {}, list(by_id)
        for acc in cookies:
            if not todo:
                break
            rbx = Roblox(acc["cookie"])
            found, refused = rbx.locate(todo, r["placeIds"])
            located.update(found)
            todo = list(refused)
            # still refused? a private asset downloads inside a place that can use it, so find this
            # account's games (and the asset creators' games) and retry with those as Roblox-Place-Id
            if todo and s.get("auto_places", True):
                creators = rbx.assets_info(todo)
                places = []
                for ct, cid in {v for v in creators.values()} | {(None, acc.get("user_id"))}:
                    if str(cid).isdigit():
                        places += rbx.creator_places(ct, int(cid))
                if places:
                    found, refused = rbx.locate(todo, list(dict.fromkeys(places)))
                    located.update(found)
                    todo = list(refused)
        rb = Roblox()  # download links are pre-signed, so fetching them needs no login
        for aid, err in refused.items():
            with job.lock:
                job.errors.append(f"{aid}: {err}")
                job.done += 1
            self.emit("item", job.id, aid, by_id[aid][0]["kind"], f"error: {err}", None)
        if refused:
            self.emit("progress", job.id, job.done, job.total)

        def one(aid, its):
            kind = next((it["kind"] for it in its if it["kind"] != "auto"), "auto")
            new_id = None
            try:
                url, type_id = located[aid]
                data = rb.fetch(url)
                if kind == "auto":
                    kind = TYPE_IDS.get(type_id)
                if kind not in r["types"]:
                    self.emit("item", job.id, aid, kind or "?", "skipped", None)
                    return
                ext = sniff_ext(data, kind)
                downloaded[aid] = (data, ext, kind)
                if kind == "Animation":
                    self.anim_bytes[aid] = data
                if r["action"] != "export":
                    new_id = up.upload(data, kind, its[0]["path"][-1] if its[0]["path"] else str(aid),
                                       key["creator_id"], key["is_group"], ext)
                    with job.lock:
                        job.pairs.append({"oldId": aid, "newId": new_id})
                self.emit("item", job.id, aid, kind, "ok", new_id)
            except Exception as e:  # one bad asset must not stop the rest
                with job.lock:
                    job.errors.append(f"{aid}: {e}")
                self.emit("item", job.id, aid, kind, f"error: {e}", None)
            finally:
                with job.lock:
                    job.done += 1
                self.emit("progress", job.id, job.done, job.total)

        list(self.pool.map(lambda aid: one(aid, by_id[aid]), located))

        new_of = {p["oldId"]: p["newId"] for p in job.pairs}
        if r["action"] != "reupload" and downloaded:
            fmt = s.get("anim_format", "rbxm")  # rbxm, json or both
            as_json, entries = {}, []  # entries: (item, bytes, ext)
            for it in r["items"]:
                if it["id"] not in downloaded:
                    continue
                data, ext, kind = downloaded[it["id"]]
                if kind == "Animation" and fmt != "rbxm":
                    if it["id"] not in as_json:
                        try:
                            d = anim.to_vfx_json(data, "/".join(it["path"]), r["place"],
                                                 time.strftime("JoshSpoofer download %Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                                 {"assetId": it["id"]})
                            as_json[it["id"]] = json.dumps(d, separators=(",", ":")).encode()
                        except Exception as e:  # can't read it: keep the .rbxm so nothing is lost
                            as_json[it["id"]] = None
                            job.errors.append(f"{it['id']}: JSON export: {e} (saved the .rbxm instead)")
                    if as_json[it["id"]]:
                        entries.append((it, as_json[it["id"]], ".json"))
                        if fmt == "json":
                            continue
                entries.append((it, data, ext))
            paths = plan_paths([(it["path"], ext) for it, _, ext in entries], s["export_dir"], s["keep_hierarchy"])
            for (it, data, _), fp in zip(entries, paths):
                try:
                    os.makedirs(os.path.dirname(fp), exist_ok=True)
                    with open(fp, "wb") as f:
                        f.write(data)
                    job.files.append((it, fp))
                except OSError as e:
                    job.errors.append(f"write {fp}: {e}")
        if s.get("save_map") and downloaded:
            self._write_map(job, downloaded, new_of, s)
        with job.lock:
            job.status = "done"
        self.emit("done", job.id, job.state())

    def _write_map(self, job, downloaded, new_of, s):
        files = {}
        for it, fp in job.files:
            files.setdefault(it["id"], []).append(fp)
        rows = [{"oldId": aid, "newId": new_of.get(aid), "kind": downloaded[aid][2],
                 "paths": ["/".join(it["path"]) for it in job.req["items"] if it["id"] == aid],
                 "files": files.get(aid, [])} for aid in downloaded]
        name = f"JoshSpoofer_{safe_name(job.req['label'])}_{time.strftime('%Y%m%d_%H%M%S')}.json"
        try:
            os.makedirs(s["map_dir"], exist_ok=True)
            with open(os.path.join(s["map_dir"], name), "w", encoding="utf-8") as f:
                json.dump(rows, f, indent=2)
        except OSError as e:
            job.errors.append(f"ID map: {e}")


# ---------------------------------------------------------------- HTTP server (Studio talks to this)

class _Handler(BaseHTTPRequestHandler):
    bridge = None

    def _send(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _allowed(self):
        # Browsers can't add this header cross-site without a preflight we never answer,
        # so web pages can't drive uploads with your keys.
        if self.headers.get(BRIDGE_HEADER) != "1" or self.headers.get("Origin"):
            self._send({"error": "forbidden"}, 403)
            return False
        self.bridge.last_seen = time.time()
        return True

    def do_GET(self):
        if not self._allowed():
            return
        u = urlparse(self.path)
        if u.path == "/ping":
            # options = the app's "what to look for" toggles, so the plugin always scans with them
            self._send({"version": VERSION, "commands": self.bridge.take_commands(),
                        "options": self.bridge.get_settings().get("options") or {}})
        elif u.path.startswith("/job/") and u.path[5:] in self.bridge.jobs:
            frm = int((parse_qs(u.query).get("from") or ["0"])[0])
            self._send(self.bridge.jobs[u.path[5:]].state(frm))
        else:
            self._send({"error": "not found"}, 404)

    def do_POST(self):
        if not self._allowed():
            return
        n = int(self.headers.get("Content-Length") or 0)
        if n > 50_000_000:
            return self._send({"error": "request too large"}, 413)
        if urlparse(self.path).path != "/job":
            return self._send({"error": "not found"}, 404)
        try:
            self._send({"jobId": self.bridge.start_job(json.loads(self.rfile.read(n)))})
        except (ValueError, TypeError) as e:
            self._send({"error": str(e)}, 400)

    def log_message(self, *a):
        pass


def serve(bridge, port):
    handler = type("Handler", (_Handler,), {"bridge": bridge})
    srv = ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
