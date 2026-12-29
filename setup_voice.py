"""Prepare optional browser-local Indian English speech assets. No audio is uploaded."""
from pathlib import Path
import hashlib
import io
import tarfile
import urllib.request
import zipfile

cache = Path("data/voice")
out = Path("web/voice")
cache.mkdir(parents=True, exist_ok=True)
out.mkdir(parents=True, exist_ok=True)

def asset(name, url, sha256):
    path = cache / name
    if not path.exists():
        with urllib.request.urlopen(url, timeout=120) as response:
            data = response.read()
    else:
        data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != sha256:
        raise ValueError(f"Invalid download: {name}")
    if not path.exists():
        path.write_bytes(data)
    return path

model = asset("en-in.zip", "https://alphacephei.com/vosk/models/vosk-model-small-en-in-0.4.zip",
              "20663dcac4d5cb783a579c54d98339344a688e4ec6e1b4a4b059fd1235454cc7")
library = asset("vosk-browser-0.0.8.tgz", "https://registry.npmjs.org/vosk-browser/-/vosk-browser-0.0.8.tgz",
                "fd16fc7e64c935d7a79cf07c8f67d84232b6485376a59144af8a234979a9a4b4")
with zipfile.ZipFile(model) as source, tarfile.open(out / "en-in.tar.gz", "w:gz", compresslevel=1) as dest:
    for member in source.infolist():
        info = tarfile.TarInfo("model/" + member.filename.split("/", 1)[1])
        if member.is_dir():
            info.type = tarfile.DIRTYPE
            info.mode = 0o755
            dest.addfile(info)
            continue
        info.size = member.file_size
        dest.addfile(info, io.BytesIO(source.read(member)))
with tarfile.open(library) as source:
    (out / "vosk.js").write_bytes(source.extractfile("package/dist/vosk.js").read())
