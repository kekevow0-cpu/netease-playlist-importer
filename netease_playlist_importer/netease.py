from __future__ import annotations

import base64
import ctypes
import ctypes.wintypes
import json
import os
import re
import sqlite3
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


NETEASE_COOKIE_NAMES = ("MUSIC_U", "__csrf")


class DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ("cbData", ctypes.wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_char)),
    ]


def default_profile_dir() -> Path:
    custom = os.environ.get("NETEASE_CLOUDMUSIC_PROFILE")
    if custom:
        return Path(custom).expanduser()
    local_app_data = os.environ.get("LOCALAPPDATA")
    if not local_app_data:
        raise RuntimeError("LOCALAPPDATA is not set. This tool currently expects Windows.")
    return Path(local_app_data) / "NetEase" / "CloudMusic" / "webapp91x64"


def dpapi_decrypt(ciphertext: bytes) -> bytes:
    if sys.platform != "win32":
        raise RuntimeError("Cookie decryption currently requires Windows DPAPI.")
    blob_in = DATA_BLOB(
        len(ciphertext),
        ctypes.cast(ctypes.create_string_buffer(ciphertext), ctypes.POINTER(ctypes.c_char)),
    )
    blob_out = DATA_BLOB()
    ok = ctypes.windll.crypt32.CryptUnprotectData(
        ctypes.byref(blob_in),
        None,
        None,
        None,
        None,
        0,
        ctypes.byref(blob_out),
    )
    if not ok:
        raise ctypes.WinError()
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)


def chromium_key(profile_dir: Path | None = None) -> bytes:
    profile_dir = profile_dir or default_profile_dir()
    prefs_path = profile_dir / "LocalPrefs.json"
    if not prefs_path.exists():
        raise FileNotFoundError(f"NetEase LocalPrefs.json was not found: {prefs_path}")
    prefs = json.loads(prefs_path.read_text(encoding="utf-8"))
    encrypted_key = base64.b64decode(prefs["os_crypt"]["encrypted_key"])
    if encrypted_key.startswith(b"DPAPI"):
        encrypted_key = encrypted_key[5:]
    return dpapi_decrypt(encrypted_key)


def decrypt_cookie_value(key: bytes, encrypted_value: bytes) -> str:
    if encrypted_value.startswith(b"v10") or encrypted_value.startswith(b"v11"):
        nonce = encrypted_value[3:15]
        payload = encrypted_value[15:]
        plaintext = AESGCM(key).decrypt(nonce, payload, None)
        return plaintext.decode("utf-8", "replace")
    return dpapi_decrypt(encrypted_value).decode("utf-8", "replace")


def load_cookies(profile_dir: Path | None = None) -> dict[str, str]:
    profile_dir = profile_dir or default_profile_dir()
    cookie_db = profile_dir / "Cookies"
    if not cookie_db.exists():
        raise FileNotFoundError(f"NetEase Cookies database was not found: {cookie_db}")

    key = chromium_key(profile_dir)
    connection = sqlite3.connect(f"file:{cookie_db}?mode=ro", uri=True)
    cursor = connection.cursor()
    rows = cursor.execute(
        """
        select host_key, name, value, encrypted_value
        from cookies
        where host_key like '%music.163.com%' or host_key like '%.163.com'
        order by host_key, name
        """
    ).fetchall()

    cookies: dict[str, str] = {}
    for _, name, value, encrypted_value in rows:
        if value:
            cookies[name] = value
        elif encrypted_value:
            try:
                cookies[name] = decrypt_cookie_value(key, encrypted_value)
            except Exception:
                continue

    missing = [name for name in NETEASE_COOKIE_NAMES if not cookies.get(name)]
    if missing:
        raise RuntimeError(
            "Could not read a logged-in NetEase session. "
            "Open NetEase Cloud Music on this Windows user and sign in first."
        )
    return cookies


def cookie_header(cookies: dict[str, str]) -> str:
    return "; ".join(f"{key}={value}" for key, value in cookies.items() if value)


def http_post(url: str, data: dict, cookies: dict[str, str] | None = None) -> dict:
    body = urllib.parse.urlencode(data).encode("utf-8")
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
        "Referer": "https://music.163.com/",
        "Origin": "https://music.163.com",
        "Content-Type": "application/x-www-form-urlencoded",
    }
    if cookies:
        headers["Cookie"] = cookie_header(cookies)
    request = urllib.request.Request(url, data=body, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        text = response.read().decode("utf-8", "replace")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {"raw": text}


def http_get(url: str, cookies: dict[str, str] | None = None) -> dict:
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
        "Referer": "https://music.163.com/",
    }
    if cookies:
        headers["Cookie"] = cookie_header(cookies)
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        text = response.read().decode("utf-8", "replace")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {"raw": text}


def normalize(text: str) -> str:
    text = text.lower().replace("$", "s")
    text = re.sub(r"\([^)]*\)|\[[^]]*\]", " ", text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    text = " ".join(text.split())
    return text.replace("a ap", "asap")


def compact(text: str) -> str:
    return normalize(text).replace(" ", "")


def search_queries(track: dict) -> list[str]:
    artist = track["artist"]
    song = track["song"]
    variants = [
        f"{song} {artist}",
        f"{song} {normalize(artist)}",
        f"{normalize(song)} {artist}",
        f"{normalize(song)} {normalize(artist)}",
        song,
        normalize(song),
    ]
    seen = set()
    output = []
    for variant in variants:
        value = " ".join(str(variant).split())
        key = value.lower()
        if value and key not in seen:
            seen.add(key)
            output.append(value)
    return output


def score_song(track: dict, candidate: dict) -> int:
    song = normalize(track["song"])
    artist = normalize(track.get("artist", ""))
    candidate_song = normalize(candidate.get("name", ""))
    candidate_artists = normalize(" ".join(artist.get("name", "") for artist in candidate.get("artists", [])))

    score = 0
    if candidate_song == song:
        score += 70
    elif song in candidate_song or candidate_song in song:
        score += 45
    elif compact(song) and compact(song) in compact(candidate_song):
        score += 45

    if artist and artist in candidate_artists:
        score += 30
    elif artist and compact(artist) in compact(candidate_artists):
        score += 30
    elif artist and any(part in candidate_artists for part in artist.split() if len(part) > 2):
        score += 15

    if candidate.get("status", 0) == 0:
        score += 3
    return score


def search_track(track: dict, threshold: int = 70) -> dict:
    candidates = []
    seen_ids = set()
    for query in search_queries(track):
        songs = []
        for attempt in range(3):
            result = http_post(
                "https://music.163.com/api/search/get/web",
                {"s": query, "type": 1, "limit": 10, "offset": 0},
            )
            songs = result.get("result", {}).get("songs", []) or []
            if songs:
                break
            time.sleep(0.35 + attempt * 0.35)

        for song in songs:
            song_id = song.get("id")
            if song_id not in seen_ids:
                seen_ids.add(song_id)
                song["_query"] = query
                candidates.append(song)
        if any(score_song(track, song) >= 85 for song in songs):
            break
        time.sleep(0.15)

    if not candidates:
        return {**track, "matched": False, "reason": "no_results"}

    best = max(candidates, key=lambda song: score_song(track, song))
    score = score_song(track, best)
    return {
        **track,
        "matched": score >= threshold,
        "score": score,
        "matched_query": best.get("_query"),
        "id": best.get("id"),
        "netease_song": best.get("name"),
        "netease_artists": ", ".join(artist.get("name", "") for artist in best.get("artists", [])),
    }


def create_playlist(cookies: dict[str, str], name: str) -> int:
    result = http_post(
        "https://music.163.com/api/playlist/create",
        {"name": name, "privacy": 0, "type": "NORMAL", "csrf_token": cookies.get("__csrf", "")},
        cookies,
    )
    if result.get("code") != 200 or "id" not in result:
        raise RuntimeError(f"Create playlist failed: {json.dumps(result, ensure_ascii=False)[:500]}")
    return int(result["id"])


def add_tracks(cookies: dict[str, str], playlist_id: int, ids: list[int]) -> dict:
    return manipulate_tracks(cookies, playlist_id, ids, "add")


def remove_tracks(cookies: dict[str, str], playlist_id: int, ids: list[int]) -> dict:
    return manipulate_tracks(cookies, playlist_id, ids, "del")


def manipulate_tracks(cookies: dict[str, str], playlist_id: int, ids: list[int], operation: str) -> dict:
    return http_post(
        "https://music.163.com/api/playlist/manipulate/tracks",
        {
            "op": operation,
            "pid": str(playlist_id),
            "trackIds": json.dumps(ids),
            "imme": "true",
            "csrf_token": cookies.get("__csrf", ""),
        },
        cookies,
    )


def playlist_detail(cookies: dict[str, str], playlist_id: int) -> dict:
    return http_post(
        "https://music.163.com/api/v6/playlist/detail",
        {"id": str(playlist_id), "n": "1000", "s": "8"},
        cookies,
    )


def user_playlists(cookies: dict[str, str]) -> dict:
    profile = http_get("https://music.163.com/api/nuser/account/get", cookies)
    user_id = profile.get("profile", {}).get("userId")
    if not user_id:
        return {"profile": profile}
    playlists = http_get(f"https://music.163.com/api/user/playlist/?offset=0&limit=1001&uid={user_id}", cookies)
    return {"profile": profile, "playlists": playlists}
