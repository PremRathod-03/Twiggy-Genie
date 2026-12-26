"""Restore the official data for a clean clone, with hash verification."""
from pathlib import Path
import hashlib,sys,zipfile,io,urllib.request
filename="1797832421911-twiggy_genie_v1.zip"
data=Path(sys.argv[1]).read_bytes() if len(sys.argv)>1 else urllib.request.urlopen(
    "https://d2ufls9ug2ki79.cloudfront.net/uploaded/"+filename,timeout=30).read()
if hashlib.sha256(data).hexdigest()!="c05d33d4d9099778d618b759b38c6c995690047e83b50cb12ba56ad35ce5c68f":
    sys.exit("Unexpected dataset checksum")
Path("data").mkdir(exist_ok=True)
with zipfile.ZipFile(io.BytesIO(data)) as archive:
    for name in ("restaurants.json","dishes.json","intents.json"):
        Path("data",name).write_bytes(archive.read("twiggy_genie_v1/"+name))
