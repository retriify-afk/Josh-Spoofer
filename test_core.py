"""Offline self-test (no Roblox calls):  python test_core.py"""
import json
import os
import struct
import tempfile
import time
import urllib.error
import urllib.request

import anim
import core


class FakeRoblox:
    def __init__(self, cookie="", api_key=""):
        self.cookie = cookie

    def locate(self, ids, place_ids=()):
        found = {a: (f"png:{a}" if a == 5555555 else f"anim:{a}", 1 if a == 5555555 else 24)
                 for a in ids if a != 9999999 and not (a == 7777777 and self.cookie == "main")}
        # 5555555 = an image id found in a script -> skipped; 7777777 = only the "alt" account can reach it
        return found, {a: "403 User is not authorized to access Asset." for a in ids if a not in found}

    def fetch(self, url):
        return b"\x89PNG" if url.startswith("png") else b"<roblox!fake"

    def assets_info(self, ids):
        return {}  # no creator lookup in the offline test

    def creator_places(self, creator_type, creator_id):
        return []

    def upload(self, data, kind, name, creator_id, is_group, ext):
        return 100000000 + len(name)


def mesh_v2():
    verts = [(0, 0, 0, 0, 1, 0, 0, 0), (1, 0, 0, 0, 1, 0, 1, 0), (0, 0, 1, 0, 1, 0, 0, 1)]
    body = struct.pack("<HBBII", 12, 36, 12, 3, 1)
    body += b"".join(struct.pack("<8f", *v) + b"\0" * 4 for v in verts) + struct.pack("<3I", 0, 1, 2)
    return b"version 2.00\n" + body


def main():
    # names / paths
    assert core.safe_name('a<b>:c') == "a_b__c" and core.safe_name("CON") == "_CON" and core.safe_name(" x. ") == "x"
    tmp = tempfile.mkdtemp()
    p = core.plan_paths([(["R", "A"], ".rbxm"), (["R", "A"], ".rbxm"), (["R", "F", "B"], ".rbxm")], tmp)
    assert p == [os.path.join(tmp, "R", "A.rbxm"), os.path.join(tmp, "R", "A (2).rbxm"),
                 os.path.join(tmp, "R", "F", "B.rbxm")], p
    flat = core.plan_paths([(["R", "F", "B"], ".ogg")], tmp, keep_hierarchy=False)
    assert flat == [os.path.join(tmp, "B.ogg")]
    assert core.sniff_ext(b"OggS..", "Sound") == ".ogg" and core.sniff_ext(b"ID3", "Sound") == ".mp3"

    # mesh -> obj
    obj = core.mesh_to_obj(mesh_v2()).decode()
    assert obj.count("\nv ") + obj.startswith("v ") == 3 and "f 1/1/1 2/2/2 3/3/3" in obj, obj

    # validation at the HTTP boundary
    for bad in [{}, {"action": "x", "items": [{}]}, {"action": "export", "items": [{"id": "1", "kind": "Sound", "path": []}]}]:
        try:
            core.validate_job(bad)
            raise AssertionError(f"accepted {bad}")
        except ValueError:
            pass

    # full job through the server, with the user's example tree
    core.Roblox = FakeRoblox
    settings = {"cookies": [{"cookie": "main"}, {"cookie": "alt"}],
                "upload": {"api_key": "k", "creator_id": 1, "is_group": False}, "export_dir": os.path.join(tmp, "out"),
                "keep_hierarchy": True, "save_map": True, "map_dir": os.path.join(tmp, "maps")}
    bridge = core.Bridge(lambda: settings)
    srv = core.serve(bridge, 0)
    port = srv.server_address[1]

    def call(method, path, body=None, header=True):
        req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", method=method,
                                     data=json.dumps(body).encode() if body else None,
                                     headers={core.BRIDGE_HEADER: "1"} if header else {})
        with urllib.request.urlopen(req) as r:
            return json.loads(r.read())

    try:
        call("GET", "/ping", header=False)
        raise AssertionError("request without bridge header was allowed")
    except urllib.error.HTTPError as e:
        assert e.code == 403

    bridge.push_command({"cmd": "run", "action": "export"})
    assert call("GET", "/ping")["commands"] == [{"cmd": "run", "action": "export"}]
    assert call("GET", "/ping")["commands"] == []

    tree = [(1111111, ["RootFolder", "Anim1"]), (2222222, ["RootFolder", "Anim2"]),
            (3333333, ["RootFolder", "Folder2", "Anim3"]), (4444444, ["RootFolder", "Folder2", "Anim4"]),
            (7777777, ["RootFolder", "Folder2", "FromAlt"]), (9999999, ["RootFolder", "Broken"]), (5555555, ["RootFolder", "Script_5555555"])]
    items = [{"id": i, "kind": "auto" if "Script" in p[-1] else "Animation", "path": p} for i, p in tree]
    jid = call("POST", "/job", {"action": "both", "items": items, "creatorId": 1, "placeId": 0,
                                "types": ["Animation"], "label": "RootFolder"})["jobId"]
    for _ in range(100):
        st = call("GET", f"/job/{jid}")
        if st["status"] != "running":
            break
        time.sleep(0.05)
    assert st["status"] == "done" and st["done"] == 7 and len(st["pairs"]) == 5 and len(st["errors"]) == 1, st
    assert call("GET", f"/job/{jid}?from=5")["pairs"] == []
    out = settings["export_dir"]
    got = sorted(os.path.relpath(os.path.join(d, f), out) for d, _, fs in os.walk(out) for f in fs)
    want = sorted(os.path.join(*p) + ".rbxm" for i, p in tree[:5])
    assert got == want, got
    maps = os.listdir(settings["map_dir"])
    rows = json.load(open(os.path.join(settings["map_dir"], maps[0])))
    assert len(rows) == 5 and all(r["newId"] and r["files"] for r in rows), rows
    assert len(bridge.anim_bytes) == 5  # kept for the animation preview

    # JSON animation export: the fake bytes can't be decoded, so the .rbxm is kept and the error reported
    settings.update(anim_format="json", export_dir=os.path.join(tmp, "out_json"), save_map=False)
    jid = call("POST", "/job", {"action": "export", "items": items[:1], "label": "J"})["jobId"]
    for _ in range(100):
        st = call("GET", f"/job/{jid}")
        if st["status"] != "running":
            break
        time.sleep(0.05)
    assert st["status"] == "done" and st["files"] == 1 and "JSON export" in st["errors"][0], st
    srv.shutdown()

    # animation preview decoder pieces (a real file is checked by hand against Studio)
    assert anim.lz4_block(b"\x32abc\x03\x00", 9) == b"abcabcabc"
    assert anim._rot_from_id(2) == [1, 0, 0, 0, 1, 0, 0, 0, 1]
    assert anim._rot_from_id(3) == [1, 0, 0, 0, 0, -1, 0, 1, 0]  # columns +X, +Z, -Y
    try:
        anim.decode(b"<roblox fake")
        raise AssertionError("decoded a non-rbxm")
    except anim.AnimError:
        pass
    print("all JoshSpoofer core tests passed")


if __name__ == "__main__":
    main()
