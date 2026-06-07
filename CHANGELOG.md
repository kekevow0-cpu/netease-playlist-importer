# Changelog

## 0.1.1

- Added paste-text playlist input alongside spreadsheet import.
- Expanded spreadsheet column detection for offset headers and inferred song/artist columns.
- Added support for tab, pipe, comma, dash, and two-or-more-space text separators.
- Re-check same-name playlists against NetEase before using the local playlist ID cache.
- Preserve matched track IDs in the browser so imports can continue after the local server restarts.
- Report NetEase API failures during playlist read, clear, and write steps instead of showing a false success.
- Improve order verification for append mode by checking the newly added batch at the top of the playlist.

## 0.1.0

- Initial local web app.
- Excel playlist parsing.
- NetEase Cloud Music desktop session detection on Windows.
- Track matching with confidence scoring.
- Playlist create, replace, import, and order verification.
