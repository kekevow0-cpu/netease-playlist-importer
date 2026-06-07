# Contributing

Thanks for improving Netease Playlist Importer.

## Local setup

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m netease_playlist_importer.server
```

Open `http://127.0.0.1:8765`.

## Development notes

- Keep the app local-first. Do not add telemetry, remote uploads, or external storage.
- Never log Cookie values or decrypted session data.
- Keep NetEase API calls isolated in `netease_playlist_importer/netease.py`.
- Keep spreadsheet parsing isolated in `netease_playlist_importer/spreadsheet.py`.
- Prefer deterministic matching rules that users can understand and audit.

## Pull requests

Please include:

- What changed.
- How you tested it.
- Any NetEase client version or Windows version relevant to the change.

Do not include personal Cookie files, exported browser profiles, or real account data in issues or pull requests.
