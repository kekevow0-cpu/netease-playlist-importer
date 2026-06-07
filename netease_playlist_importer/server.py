from __future__ import annotations

import base64
import json
import mimetypes
import threading
import time
import uuid
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import netease
from .spreadsheet import parse_text_tracks, parse_tracks


APP_DIR = Path(__file__).resolve().parent
WORK_DIR = Path.cwd() / "jobs"
STATIC_DIR = APP_DIR / "static"
PLAYLIST_ID_CACHE = WORK_DIR / "playlist_ids.json"
WORK_DIR.mkdir(parents=True, exist_ok=True)

jobs: dict[str, dict] = {}
jobs_lock = threading.Lock()


def set_job(job_id: str, **updates) -> None:
    with jobs_lock:
        job = jobs.setdefault(job_id, {})
        job.update(updates)
        job["updatedAt"] = time.time()


def get_job(job_id: str) -> dict | None:
    with jobs_lock:
        job = jobs.get(job_id)
        return json.loads(json.dumps(job, ensure_ascii=False)) if job else None


def ordered_unique_ids(matches: list[dict]) -> list[int]:
    ids = []
    for match in sorted(matches, key=lambda item: item["index"]):
        if match.get("matched") and match.get("id"):
            song_id = int(match["id"])
            if song_id not in ids:
                ids.append(song_id)
    return ids


def analyze_tracks_job(job_id: str, tracks: list[dict], source_label: str) -> None:
    try:
        set_job(job_id, status="running", stage=f"Reading {source_label}", progress=0)
        matches = []
        for index, track in enumerate(tracks, 1):
            set_job(
                job_id,
                stage=f"Matching {index}/{len(tracks)}",
                progress=round(index / len(tracks) * 100),
            )
            matches.append(netease.search_track(track))
            time.sleep(0.05)

        ids = ordered_unique_ids(matches)
        result = {
            "trackCount": len(tracks),
            "matchedCount": sum(1 for item in matches if item.get("matched")),
            "uniqueCount": len(ids),
            "unmatched": [item for item in matches if not item.get("matched")],
            "matches": matches,
            "orderedIds": ids,
        }
        (WORK_DIR / job_id / "analysis.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        set_job(job_id, status="done", stage="Match complete", progress=100, result=result)
    except Exception as exc:
        set_job(job_id, status="error", error=str(exc), stage="Error")


def playlist_cache() -> dict:
    if PLAYLIST_ID_CACHE.exists():
        try:
            return json.loads(PLAYLIST_ID_CACHE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def save_playlist_cache(cache: dict) -> None:
    PLAYLIST_ID_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")


def find_playlist_id(cookies: dict[str, str], name: str) -> int | None:
    cache = playlist_cache()
    data = netease.user_playlists(cookies)
    for playlist in data.get("playlists", {}).get("playlist", []):
        if playlist.get("name") == name:
            cache[name] = int(playlist["id"])
            save_playlist_cache(cache)
            return int(playlist["id"])
    if name in cache:
        cache.pop(name, None)
        save_playlist_cache(cache)
    return None


def summarize_tracks(tracks: list[dict]) -> list[dict]:
    output = []
    for track in tracks:
        artists = track.get("ar") or track.get("artists") or []
        output.append(
            {
                "id": track.get("id"),
                "name": track.get("name"),
                "artists": " / ".join(artist.get("name", "") for artist in artists),
            }
        )
    return output


def clean_ordered_ids(raw_ids: list[int] | None) -> list[int]:
    ids = []
    for raw_id in raw_ids or []:
        try:
            song_id = int(raw_id)
        except (TypeError, ValueError):
            continue
        if song_id and song_id not in ids:
            ids.append(song_id)
    return ids


def ensure_netease_success(result: dict, action: str) -> None:
    if result.get("code") in (200, "200"):
        return
    message = result.get("message") or result.get("msg") or json.dumps(result, ensure_ascii=False)[:500]
    raise RuntimeError(f"{action} failed: {message}")


def import_job(
    job_id: str,
    analysis_job_id: str | None,
    playlist_name: str,
    replace: bool,
    ordered_ids_override: list[int] | None = None,
) -> None:
    try:
        ordered_ids = clean_ordered_ids(ordered_ids_override)
        if not ordered_ids:
            analysis = get_job(analysis_job_id or "")
            if not analysis or analysis.get("status") != "done":
                raise ValueError("Run matching before importing.")
            ordered_ids = clean_ordered_ids(analysis["result"]["orderedIds"])
        if not ordered_ids:
            raise ValueError("No matched tracks are available to import.")

        set_job(job_id, status="running", stage="Reading NetEase session", progress=5)
        cookies = netease.load_cookies()
        playlist_id = find_playlist_id(cookies, playlist_name)

        created = False
        if playlist_id is None:
            set_job(job_id, stage="Creating playlist", progress=15)
            playlist_id = netease.create_playlist(cookies, playlist_name)
            cache = playlist_cache()
            cache[playlist_name] = playlist_id
            save_playlist_cache(cache)
            created = True
            time.sleep(1)

        removed = 0
        if replace:
            set_job(job_id, stage="Clearing existing playlist", progress=35)
            detail = netease.playlist_detail(cookies, playlist_id)
            ensure_netease_success(detail, "Read playlist")
            current_ids = [
                int(track["id"])
                for track in detail.get("playlist", {}).get("tracks", [])
                if track.get("id")
            ]
            if current_ids:
                remove_result = netease.remove_tracks(cookies, playlist_id, current_ids)
                ensure_netease_success(remove_result, "Clear playlist")
                removed = len(current_ids)
                time.sleep(2)

        set_job(job_id, stage="Writing tracks", progress=65)
        # NetEase prepends tracks when adding them, so add reversed IDs to display the spreadsheet order.
        add_result = netease.add_tracks(cookies, playlist_id, list(reversed(ordered_ids)))
        ensure_netease_success(add_result, "Write tracks")
        time.sleep(3)

        set_job(job_id, stage="Verifying order", progress=90)
        detail = netease.playlist_detail(cookies, playlist_id)
        ensure_netease_success(detail, "Read playlist")
        tracks = detail.get("playlist", {}).get("tracks", [])
        actual_ids = [int(track["id"]) for track in tracks if track.get("id")]
        expected_count = len(ordered_ids)
        if replace:
            order_matches = actual_ids == ordered_ids
            order_scope = "full_playlist"
        else:
            order_matches = actual_ids[:expected_count] == ordered_ids
            order_scope = "new_tracks_at_top"
        result = {
            "playlistName": playlist_name,
            "playlistId": playlist_id,
            "created": created,
            "removed": removed,
            "added": expected_count,
            "apiCount": add_result.get("count"),
            "trackCount": detail.get("playlist", {}).get("trackCount"),
            "orderMatches": order_matches,
            "orderScope": order_scope,
            "first": summarize_tracks(tracks[:8]),
            "last": summarize_tracks(tracks[-8:]),
        }
        set_job(job_id, status="done", stage="Done", progress=100, result=result)
    except Exception as exc:
        set_job(job_id, status="error", error=str(exc), stage="Error")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:
        return

    def send_json(self, payload: dict, status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def serve_static(self, url_path: str) -> None:
        file_path = STATIC_DIR / "index.html" if url_path == "/" else STATIC_DIR / url_path.lstrip("/")
        if not file_path.exists() or not file_path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        content = file_path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mimetypes.guess_type(file_path.name)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/job":
            job_id = parse_qs(parsed.query).get("id", [""])[0]
            job = get_job(job_id)
            if not job:
                self.send_json({"error": "Job not found."}, HTTPStatus.NOT_FOUND)
                return
            self.send_json(job)
            return
        self.serve_static(parsed.path)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/analyze":
            self.handle_analyze()
            return
        if parsed.path == "/api/analyze-text":
            self.handle_analyze_text()
            return
        if parsed.path == "/api/import":
            self.handle_import()
            return
        self.send_error(HTTPStatus.NOT_FOUND)

    def handle_analyze(self) -> None:
        try:
            payload = self.read_json()
            file_data = payload.get("fileData", "")
            if "," in file_data:
                file_data = file_data.split(",", 1)[1]
            file_bytes = base64.b64decode(file_data)

            job_id = uuid.uuid4().hex
            job_dir = WORK_DIR / job_id
            job_dir.mkdir(parents=True, exist_ok=True)
            filename = payload.get("filename") or "playlist.xlsx"
            safe_name = "".join(ch for ch in filename if ch.isalnum() or ch in "._- ") or "playlist.xlsx"
            xlsx_path = job_dir / safe_name
            xlsx_path.write_bytes(file_bytes)
            tracks = parse_tracks(xlsx_path)

            set_job(job_id, status="queued", stage="Queued", progress=0)
            threading.Thread(target=analyze_tracks_job, args=(job_id, tracks, "spreadsheet"), daemon=True).start()
            self.send_json({"jobId": job_id})
        except Exception as exc:
            self.send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    def handle_analyze_text(self) -> None:
        try:
            payload = self.read_json()
            tracks = parse_text_tracks(payload.get("text", ""), payload.get("mode", "song_artist"))

            job_id = uuid.uuid4().hex
            job_dir = WORK_DIR / job_id
            job_dir.mkdir(parents=True, exist_ok=True)
            (job_dir / "pasted_tracks.json").write_text(
                json.dumps(tracks, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

            set_job(job_id, status="queued", stage="Queued", progress=0)
            threading.Thread(target=analyze_tracks_job, args=(job_id, tracks, "pasted text"), daemon=True).start()
            self.send_json({"jobId": job_id})
        except Exception as exc:
            self.send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    def handle_import(self) -> None:
        try:
            payload = self.read_json()
            job_id = uuid.uuid4().hex
            playlist_name = str(payload.get("playlistName") or "Imported Playlist").strip()
            replace = bool(payload.get("replace", True))
            ordered_ids = payload.get("orderedIds")
            set_job(job_id, status="queued", stage="Queued", progress=0)
            threading.Thread(
                target=import_job,
                args=(job_id, payload.get("analysisJobId"), playlist_name, replace, ordered_ids),
                daemon=True,
            ).start()
            self.send_json({"jobId": job_id})
        except Exception as exc:
            self.send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    def read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        return json.loads(self.rfile.read(length).decode("utf-8"))


def main() -> None:
    host = "127.0.0.1"
    port = 8765
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"Netease Playlist Importer is running at http://{host}:{port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
