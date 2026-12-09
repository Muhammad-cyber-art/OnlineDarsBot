"""Download a pinned official Windows SFU, verify SHA256, stage for controlled upgrade."""
import hashlib
import json
from pathlib import Path
import zipfile
import httpx

VERSION='1.13.11'
ROOT=Path(__file__).resolve().parents[1]
def main():
    tools=ROOT/'.local/tools';tools.mkdir(parents=True,exist_ok=True)
    name=f'livekit_{VERSION}_windows_amd64.zip';archive=tools/name
    base=f'https://github.com/livekit/livekit/releases/download/v{VERSION}/'
    with httpx.Client(follow_redirects=True,timeout=90) as client:
        checks=client.get(base+'checksums.txt');checks.raise_for_status()
        expected=next(line.split()[0] for line in checks.text.splitlines() if line.split()[-1].lstrip('*')==name)
        with client.stream('GET',base+name) as response:
            response.raise_for_status()
            with archive.open('wb') as output:
                for chunk in response.iter_bytes():output.write(chunk)
    actual=hashlib.sha256(archive.read_bytes()).hexdigest()
    if actual!=expected:raise RuntimeError('Official archive SHA256 mismatch; executable was not installed')
    with zipfile.ZipFile(archive) as zipped:
        entry=next(n for n in zipped.namelist() if n.rsplit('/',1)[-1]=='livekit-server.exe')
        data=zipped.read(entry)
    binary=tools/f'livekit-server-{VERSION}.exe';binary.write_bytes(data)
    (tools/'livekit-verified.json').write_text(json.dumps({'version':VERSION,'archive_sha256':actual,'exe_sha256':hashlib.sha256(data).hexdigest()}),encoding='utf-8')
    archive.unlink()
    print(f'Verified and staged LiveKit {VERSION}. Run scripts/local.ps1 -Action upgrade-livekit to activate.')
if __name__=='__main__':main()
