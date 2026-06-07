from __future__ import annotations

import re
from pathlib import Path

import openpyxl


ARTIST_HEADERS = (
    "artist",
    "artists",
    "artistname",
    "singer",
    "singers",
    "performer",
    "歌手",
    "艺人",
    "艺术家",
    "演唱者",
)
SONG_HEADERS = (
    "song",
    "songs",
    "title",
    "track",
    "trackname",
    "name",
    "songname",
    "歌曲",
    "歌名",
    "曲名",
    "标题",
)


def parse_tracks(path: Path) -> list[dict]:
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    sheet = workbook[workbook.sheetnames[0]]
    rows = [[cell if cell is not None else "" for cell in row] for row in sheet.iter_rows(values_only=True)]
    if not rows:
        raise ValueError("Spreadsheet is empty.")

    header = detect_header(rows)
    if header:
        header_index, artist_index, song_index = header
        data_rows = rows[header_index + 1 :]
        row_offset = header_index + 2
    else:
        artist_index, song_index = infer_columns(rows)
        data_rows = rows
        row_offset = 1

    tracks = tracks_from_rows(data_rows, row_offset, artist_index, song_index)
    if not tracks:
        raise ValueError("No songs were found in the spreadsheet.")
    return tracks


def detect_header(rows: list[list]) -> tuple[int, int, int] | None:
    for row_index, row in enumerate(rows[:10]):
        normalized = [normalize_header(value) for value in row]
        artist_index = first_header_match(normalized, ARTIST_HEADERS)
        song_index = first_header_match(normalized, SONG_HEADERS)
        if artist_index is not None and song_index is not None and artist_index != song_index:
            return row_index, artist_index, song_index
    return None


def first_header_match(headers: list[str], candidates: tuple[str, ...]) -> int | None:
    normalized_candidates = {normalize_header(candidate) for candidate in candidates}
    for index, header in enumerate(headers):
        if header in normalized_candidates:
            return index
    return None


def normalize_header(value) -> str:
    text = str(value or "").strip().lower()
    return re.sub(r"[\s_\-:：/（）()\[\]]+", "", text)


def infer_columns(rows: list[list]) -> tuple[int, int]:
    max_cols = max(len(row) for row in rows)
    scored = []
    for col in range(max_cols):
        values = [str(row[col]).strip() for row in rows if col < len(row) and str(row[col]).strip()]
        if not values:
            continue
        numeric_count = sum(1 for value in values if value.replace(".", "", 1).isdigit())
        text_values = [value for value in values if not value.replace(".", "", 1).isdigit()]
        if not text_values or numeric_count / len(values) > 0.8:
            continue
        avg_len = sum(len(value) for value in text_values) / len(text_values)
        avg_words = sum(len(value.split()) for value in text_values) / len(text_values)
        scored.append((col, len(text_values), avg_len, avg_words))

    if len(scored) >= 2:
        scored.sort(key=lambda item: (item[1], item[2]), reverse=True)
        first, second = scored[0], scored[1]
        if first[2] >= second[2]:
            return second[0], first[0]
        return first[0], second[0]

    if len(scored) == 1:
        return -1, scored[0][0]

    raise ValueError("Could not identify artist/song columns. Add Artist/Song or 歌手/歌名 headers.")


def tracks_from_rows(rows: list[list], row_offset: int, artist_index: int, song_index: int) -> list[dict]:
    tracks = []
    for offset, row in enumerate(rows):
        row_number = row_offset + offset
        if not row or song_index == -1 or song_index >= len(row):
            continue
        artist = (
            str(row[artist_index]).strip()
            if artist_index >= 0 and artist_index < len(row) and row[artist_index]
            else ""
        )
        song = str(row[song_index] if row[song_index] is not None else "").strip()
        if not artist and song:
            song, artist = split_track_line(song, "song_artist")
        if song:
            tracks.append(make_track(len(tracks) + 1, row_number, song, artist))
    return tracks


def parse_text_tracks(text: str, mode: str = "song_artist") -> list[dict]:
    tracks = []
    for line_number, raw_line in enumerate(text.splitlines(), 1):
        line = raw_line.strip()
        if not line:
            continue
        song, artist = split_track_line(line, mode)
        if song:
            tracks.append(make_track(len(tracks) + 1, line_number, song, artist))

    if not tracks:
        raise ValueError("No songs were found in the pasted text.")
    return tracks


def split_track_line(line: str, mode: str) -> tuple[str, str]:
    parts = split_line(line, mode)
    first = parts[0].strip() if parts else line.strip()
    second = parts[1].strip() if len(parts) > 1 else ""
    if mode.startswith("artist_song"):
        return second or first, first if second else ""
    return first, second


def split_line(line: str, mode: str = "song_artist") -> list[str]:
    if "\t" in line:
        return [part.strip() for part in line.split("\t") if part.strip()]
    if mode.endswith("_space"):
        parts = re.split(r"\s{2,}", line, maxsplit=1)
        if len(parts) > 1:
            return [part.strip() for part in parts if part.strip()]
        return [line.strip()]
    for pattern in (r"\s+-\s+", r"\s+–\s+", r"\s+—\s+", r"\s+\|\s+", r"\s*,\s*"):
        parts = re.split(pattern, line, maxsplit=1)
        if len(parts) > 1:
            return [part.strip() for part in parts if part.strip()]
    return [line.strip()]


def make_track(index: int, row: int, song: str, artist: str) -> dict:
    return {
        "row": row,
        "index": index,
        "artist": artist,
        "song": song,
        "query": f"{song} {artist}".strip(),
    }
