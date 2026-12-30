"""Check that syncing from an Audition session writes a correct synced copy of it."""
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import smoke_make  # noqa: F401  (writes "ref.wav" and "mic 2.wav" into argv[1])

rec = Path(sys.argv[1])
proj = rec.parent
clip = '<audioClip fileID="{}" name="{}" startPoint="{}" sourceInPoint="{}" sourceOutPoint="960000"/>'
track = "<audioTrack><trackParameters><name>{}</name></trackParameters>{}</audioTrack>"
file = '<file absolutePath="C:\\gone\\{0}" id="{1}" mediaHandler="AmioWav" relativePath="' + rec.name + '/{0}"/>'
text = ('<?xml version="1.0" encoding="UTF-8" standalone="no" ?>\r\n<!DOCTYPE sesx>\r\n<sesx version="1.9"><session><tracks>'
        + track.format("Host &amp; co", clip.format(0, "ref", 0, 0))
        + track.format("Lapel", clip.format(7, "mic 2", 0, 0) + clip.format(7, "my edit", 5000, 4000))
        + track.format("Lost", clip.format(9, "lost", 0, 0))
        + "</tracks><note>caf\u00e9 &lt;files&gt;</note></session>\r\n<files>"
        + file.format("ref.wav", 0) + file.format("mic 2.wav", 7) + file.format("lost.wav", 9) + "</files></sesx>\r\n")
src = proj / "my take.sesx"
src.write_bytes(text.encode("utf-8"))
tool = [str(Path(sys.argv[2]).resolve())] if len(sys.argv) > 2 else [sys.executable, "micsync.py"]


def run(*extra):
    r = subprocess.run([*tool, str(src), *extra], capture_output=True, text=True)
    print(r.stdout, r.stderr)
    assert r.returncode == 0
    return r.stdout


def files(session):
    return {f.get("id"): f for f in ET.parse(session).iterfind("files/file")}


out = run()
assert "a clip on Lapel had been moved" in out
new = proj / "my take-synced.sesx"
f = files(new)
assert f["0"].get("relativePath") == f"{rec.name}/ref.wav" and Path(f["0"].get("absolutePath")).is_file()
assert f["7"].get("relativePath") == f"{rec.name}/mic 2-synced.wav" and Path(f["7"].get("absolutePath")).is_file()
assert f["9"].get("absolutePath") == "C:\\gone\\lost.wav", "a missing file must be left alone"
assert [c.get("name") for c in ET.parse(new).iter("audioClip")] == ["ref", "mic 2-synced", "my edit", "lost"]
assert src.read_bytes() == text.encode("utf-8"), "the original session changed"
assert "caf\u00e9".encode() in new.read_bytes() and new.read_bytes().count(b"\r\n") == text.count("\r\n")

new.write_text("edited by the user")
run()  # again: must not overwrite the earlier copy
assert new.read_text() == "edited by the user" and (proj / "my take-synced (2).sesx").is_file()

run("--out", str(proj / "elsewhere"))
moved = proj / "elsewhere" / "my take-synced.sesx"
for fid in ("0", "7"):
    assert (moved.parent / files(moved)[fid].get("relativePath")).is_file()
assert not (proj / "elsewhere" / "ref.wav").exists()

full = proj / "complete set"
run("--out", str(full), "--copy-reference")
assert (full / "ref.wav").read_bytes() == (rec / "ref.wav").read_bytes()
assert files(full / "my take-synced.sesx")["0"].get("relativePath") == "ref.wav"
assert "already there" in run("--out", str(full), "--copy-reference")
(full / "ref.wav").write_bytes(b"someone else's file")
run("--out", str(full), "--copy-reference")
assert (full / "ref.wav").read_bytes() == b"someone else's file" and (full / "ref (2).wav").is_file()
assert "not needed" in run("--out", str(rec), "--copy-reference")
print("OK: session copy and reference copy are correct")
