#!/usr/bin/env python3
"""
Radio Streaming Server with yt-dlp + ffmpeg
=============================================
Standalone aiohttp server that:
  - Accepts song requests via REST API
  - Streams audio from YouTube using yt-dlp → ffmpeg → MP3
  - Serves an Icecast-compatible /stream endpoint
  - Manages a track queue with auto-advance
  - Falls back to silence when queue is empty

Deploy this as a separate Railway service.

Environment Variables:
    PORT              - Server port (default: 8080, Railway sets this)
    RADIO_NAME        - Station name (default: "ItachiHits Radio")
    MAX_SONG_DURATION - Max song length in seconds (default: 600)
    API_SECRET        - Optional shared secret for protected endpoints
"""

import asyncio
import json
import logging
import os
import shutil
import signal
import struct
import math
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set

from aiohttp import web

import ytdlp_utils

# ─── Configuration ────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("radio")

PORT = int(os.environ.get("PORT", 8080))
RADIO_NAME = os.environ.get("RADIO_NAME", "ItachiHits Radio")
MAX_SONG_DURATION = int(os.environ.get("MAX_SONG_DURATION", 600))
API_SECRET = os.environ.get("API_SECRET", "")
ICY_METAINT = 16000  # ICY metadata interval in bytes

# Autoplay playlist config
AUTOPLAYLIST_URLS = [
    item.strip() for item in os.environ.get("AUTOPLAYLIST_URLS", "").split(",") if item.strip()
]
AUTOPLAYLIST_FILE = os.environ.get("AUTOPLAYLIST_FILE", "")
AUTOPLAYLIST_REQUESTER = os.environ.get("AUTOPLAYLIST_REQUESTER", "AutoDJ")


def _resolve_ffmpeg_path() -> Optional[str]:
    """Resolve a usable ffmpeg executable path, if one is available."""
    env_path = os.environ.get("FFMPEG_PATH")
    if env_path:
        return env_path

    for candidate in ("ffmpeg", "ffmpeg.exe"):
        resolved = shutil.which(candidate)
        if resolved:
            return resolved

    return None


# ─── Data Models ──────────────────────────────────────────────────

@dataclass
class Track:
    """Represents a queued track."""
    title: str
    url: str  # YouTube URL
    video_id: str
    duration: int  # seconds
    duration_str: str
    channel: str
    requester: str = "AutoDJ"
    started_at: float = 0.0  # timestamp when playback started

    def to_dict(self) -> dict:
        return {
            "title": self.title,
            "url": self.url,
            "video_id": self.video_id,
            "duration": self.duration,
            "duration_str": self.duration_str,
            "channel": self.channel,
            "requester": self.requester,
        }

    def to_now_playing_dict(self) -> dict:
        elapsed = int(time.time() - self.started_at) if self.started_at else 0
        elapsed = min(elapsed, self.duration) if self.duration > 0 else elapsed
        return {
            **self.to_dict(),
            "elapsed": elapsed,
            "elapsed_str": ytdlp_utils._format_duration(elapsed),
        }


# ─── Listener Client ─────────────────────────────────────────────

class StreamListener:
    """Represents a connected stream listener."""

    def __init__(self, response: web.StreamResponse, supports_metadata: bool = False):
        self.response = response
        self.supports_metadata = supports_metadata
        self.bytes_since_meta = 0
        self.connected = True
        self.connected_at = time.time()

    async def send_audio(self, data: bytes, metadata: str = "") -> bool:
        """Send audio data, injecting ICY metadata if supported."""
        if not self.connected:
            return False

        try:
            if not self.supports_metadata:
                await self.response.write(data)
                return True

            # Inject ICY metadata at intervals
            offset = 0
            while offset < len(data):
                remaining = ICY_METAINT - self.bytes_since_meta
                chunk = data[offset:offset + remaining]

                await self.response.write(chunk)
                offset += len(chunk)
                self.bytes_since_meta += len(chunk)

                if self.bytes_since_meta >= ICY_METAINT:
                    await self._send_metadata(metadata)
                    self.bytes_since_meta = 0

            return True

        except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError, OSError):
            self.connected = False
            return False
        except Exception as e:
            logger.debug(f"Listener send error: {e}")
            self.connected = False
            return False

    async def _send_metadata(self, metadata: str):
        """Send an ICY metadata block."""
        if not metadata:
            await self.response.write(b"\x00")
            return

        meta_bytes = metadata.encode("utf-8", errors="replace")
        block_count = (len(meta_bytes) + 15) // 16
        block_count = min(block_count, 255)
        padded = meta_bytes[:block_count * 16].ljust(block_count * 16, b"\x00")
        await self.response.write(bytes([block_count]) + padded)


# ─── Silence Generator ───────────────────────────────────────────

class SilenceGenerator:
    """
    Generates valid MP3 silence frames for when nothing is playing.
    Uses ffmpeg to create a proper MP3 silence stream.
    """

    def __init__(self):
        self._silence_cache: Optional[bytes] = None
        self._cache_lock = asyncio.Lock()

    async def get_silence_chunk(self, size: int = 4096) -> bytes:
        """Get a chunk of MP3 silence."""
        if self._silence_cache is None:
            async with self._cache_lock:
                if self._silence_cache is None:
                    self._silence_cache = await self._generate_silence()

        # Return a portion of cached silence, cycling if needed
        if not self._silence_cache:
            return b"\x00" * size

        result = b""
        pos = 0
        while len(result) < size:
            chunk = self._silence_cache[pos:pos + (size - len(result))]
            if not chunk:
                pos = 0
                chunk = self._silence_cache[:size - len(result)]
            result += chunk
            pos += len(chunk)

        return result[:size]

    async def _generate_silence(self) -> bytes:
        """Generate 5 seconds of MP3 silence using ffmpeg when available."""
        ffmpeg_path = _resolve_ffmpeg_path()
        if not ffmpeg_path:
            logger.info("ffmpeg not available; using built-in silence fallback")
            return b"\xff\xfb\x90\x00" + b"\x00" * 413  # Minimal MP3 frame

        try:
            cmd = [
                ffmpeg_path,
                "-f", "lavfi",
                "-i", "anullsrc=r=44100:cl=stereo",
                "-t", "5",
                "-c:a", "libmp3lame",
                "-b:a", "128k",
                "-f", "mp3",
                "-",
            ]

            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=10)
            logger.info(f"Generated {len(stdout)} bytes of MP3 silence")
            return stdout

        except FileNotFoundError:
            logger.info("ffmpeg executable not found; using built-in silence fallback")
            return b"\xff\xfb\x90\x00" + b"\x00" * 413  # Minimal MP3 frame
        except Exception as e:
            logger.warning(f"Failed to generate silence with ffmpeg: {e}")
            return b"\xff\xfb\x90\x00" + b"\x00" * 413  # Minimal MP3 frame


# ─── Audio Streamer (yt-dlp → ffmpeg pipeline) ───────────────────

class AudioStreamer:
    """
    Streams audio from a YouTube URL using yt-dlp → ffmpeg pipeline.
    No temp files — everything is piped in memory.
    """

    def __init__(self):
        self._process: Optional[asyncio.subprocess.Process] = None
        self._active = False

    @property
    def is_active(self) -> bool:
        return self._active and self._process is not None

    async def start(self, youtube_url: str) -> bool:
        """
        Start streaming audio from a YouTube URL.
        Pipeline: yt-dlp extracts audio URL → ffmpeg transcodes to MP3 → stdout
        """
        await self.stop()

        ffmpeg_path = _resolve_ffmpeg_path()
        if not ffmpeg_path:
            logger.warning("ffmpeg not available; audio streaming disabled")
            return False

        try:
            # First, get the direct audio stream URL
            audio_url = await ytdlp_utils.get_audio_stream_url(youtube_url)
            if not audio_url:
                logger.error(f"Could not extract audio URL for: {youtube_url}")
                return False

            # Start ffmpeg to transcode the audio stream to MP3
            cmd = [
                ffmpeg_path,
                "-reconnect", "1",
                "-reconnect_streamed", "1",
                "-reconnect_delay_max", "5",
                "-i", audio_url,
                "-vn",                    # No video
                "-c:a", "libmp3lame",     # MP3 codec
                "-b:a", "128k",           # 128kbps bitrate
                "-ar", "44100",           # 44.1kHz sample rate
                "-ac", "2",               # Stereo
                "-f", "mp3",              # MP3 format
                "-fflags", "+nobuffer",   # Minimize buffering
                "-flush_packets", "1",    # Flush output immediately
                "-",                      # Output to stdout
            ]

            self._process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            self._active = True
            logger.info(f"Audio streamer started for: {youtube_url}")
            return True

        except Exception as e:
            logger.error(f"Failed to start audio streamer: {e}")
            self._active = False
            return False

    async def read_chunk(self, size: int = 4096) -> Optional[bytes]:
        """Read a chunk of MP3 audio data from the stream."""
        if not self.is_active:
            return None
        
        if self._process is None or self._process.stdout is None:
            return None

        try:
            data = await asyncio.wait_for(
                self._process.stdout.read(size),
                timeout=10,
            )

            if not data:
                # Stream ended
                self._active = False
                return None

            return data

        except asyncio.TimeoutError:
            logger.warning("Audio stream read timed out")
            return None
        except Exception as e:
            logger.error(f"Audio stream read error: {e}")
            self._active = False
            return None

    async def stop(self):
        """Stop the current stream."""
        self._active = False
        if self._process:
            try:
                self._process.kill()
                await asyncio.wait_for(self._process.wait(), timeout=5)
            except (ProcessLookupError, asyncio.TimeoutError):
                pass
            self._process = None


# ─── Track Queue Manager ─────────────────────────────────────────

class TrackQueue:
    """Manages the queue of tracks to play."""

    def __init__(self, max_size: int = 50):
        self.queue: deque[Track] = deque(maxlen=max_size)
        self.current: Optional[Track] = None
        self.history: deque[Track] = deque(maxlen=20)
        self._lock = asyncio.Lock()

    @property
    def length(self) -> int:
        return len(self.queue)

    @property
    def is_empty(self) -> bool:
        return len(self.queue) == 0

    async def add(self, track: Track) -> int:
        """Add a track to the queue. Returns position in queue."""
        async with self._lock:
            self.queue.append(track)
            position = len(self.queue)
            logger.info(f"Queued: {track.title} (position {position})")
            return position

    async def next(self) -> Optional[Track]:
        """Get and remove the next track from the queue."""
        async with self._lock:
            if self.current:
                self.history.appendleft(self.current)
            if self.queue:
                self.current = self.queue.popleft()
                self.current.started_at = time.time()
                logger.info(f"Now playing: {self.current.title}")
                return self.current
            self.current = None
            return None

    async def skip(self) -> Optional[Track]:
        """Skip current track and return what was skipped."""
        async with self._lock:
            skipped = self.current
            self.current = None
            return skipped

    async def finish_current(self) -> Optional[Track]:
        """Move the current track to history and clear now-playing state."""
        async with self._lock:
            finished = self.current
            if finished:
                self.history.appendleft(finished)
                logger.info(f"Finished: {finished.title}")
            self.current = None
            return finished

    async def clear(self) -> int:
        """Clear the queue. Returns number of tracks removed."""
        async with self._lock:
            count = len(self.queue)
            self.queue.clear()
            logger.info(f"Queue cleared: {count} tracks removed")
            return count

    async def get_queue_list(self) -> List[dict]:
        """Get the queue as a list of dicts."""
        async with self._lock:
            return [t.to_dict() for t in self.queue]


# ─── Radio Server ─────────────────────────────────────────────────

class RadioServer:
    """
    The main radio server. Manages streaming, queue, and API endpoints.
    """

    def __init__(self):
        self.queue = TrackQueue()
        self.streamer = AudioStreamer()
        self.silence = SilenceGenerator()
        self.listeners: Dict[int, StreamListener] = {}
        self._listener_id_counter = 0
        self._listeners_lock = asyncio.Lock()
        self._playback_task: Optional[asyncio.Task] = None
        self._running = False
        self._start_time = time.time()
        self._current_metadata = f"StreamTitle='{RADIO_NAME}';"
        self._last_search_results: Dict[str, List[dict]] = {}  # cache per-user

    @property
    def listener_count(self) -> int:
        return len(self.listeners)

    # ─── Playback Loop ────────────────────────────────────────────

    async def _load_autoplaylist_items(self) -> List[str]:
        """Load configured autoplay playlist items from env vars or a playlist file."""
        items: List[str] = []

        if AUTOPLAYLIST_URLS:
            items.extend(AUTOPLAYLIST_URLS)

        if AUTOPLAYLIST_FILE:
            if os.path.isfile(AUTOPLAYLIST_FILE):
                try:
                    with open(AUTOPLAYLIST_FILE, "r", encoding="utf-8") as f:
                        for line in f:
                            line = line.strip()
                            if not line or line.startswith("#"):
                                continue
                            items.append(line)
                except Exception as e:
                    logger.warning(f"Failed to read autoplaylist file '{AUTOPLAYLIST_FILE}': {e}")
            else:
                logger.warning(f"Autoplaylist file not found: {AUTOPLAYLIST_FILE}")

        return items

    async def _resolve_autoplay_track(self, item: str) -> Optional[Track]:
        """Resolve a playlist item into a queueable Track."""
        if ytdlp_utils.is_youtube_url(item):
            validation = await ytdlp_utils.validate_video(item, MAX_SONG_DURATION)
            if not validation["valid"]:
                logger.warning(f"Autoplayitem skipped (invalid video): {item} - {validation['message']}")
                return None
            info = validation["info"]
        else:
            info = await ytdlp_utils.search_and_pick_best(item)
            if not info:
                logger.warning(f"Autoplayitem skipped (no search result): {item}")
                return None
            if info.duration > MAX_SONG_DURATION:
                logger.warning(
                    f"Autoplayitem skipped (duration too long): {item} ({info.duration_str})"
                )
                return None

        return Track(
            title=info.title,
            url=info.url,
            video_id=info.video_id,
            duration=info.duration,
            duration_str=info.duration_str,
            channel=info.channel,
            requester=AUTOPLAYLIST_REQUESTER,
        )

    async def _queue_autoplaylist(self) -> int:
        """Queue configured autoplaylist items before playback begins."""
        items = await self._load_autoplaylist_items()
        if not items:
            return 0

        queued = 0
        for item in items:
            track = await self._resolve_autoplay_track(item)
            if track:
                await self.queue.add(track)
                queued += 1

        logger.info(f"Autoplaylist queued {queued} track(s)")
        return queued

    async def _playback_loop(self):
        """
        Main playback loop. Continuously streams audio to all listeners.
        When a track ends, advances to the next in queue.
        When queue is empty, streams silence.
        """
        logger.info("🎵 Playback loop started")
        chunk_interval = 0.02  # ~20ms between chunks for smooth streaming

        while self._running:
            try:
                # If streamer is not active, try to play next track
                if not self.streamer.is_active:
                    track = await self.queue.next()
                    if track:
                        self._current_metadata = f"StreamTitle='{track.title} - {track.channel}';"
                        success = await self.streamer.start(track.url)
                        if not success:
                            logger.warning(f"Failed to stream: {track.title}, skipping...")
                            await self.queue.finish_current()
                            continue
                    else:
                        # Queue is empty — send silence
                        self._current_metadata = f"StreamTitle='{RADIO_NAME} - Waiting for requests';"
                        silence = await self.silence.get_silence_chunk(4096)
                        await self._broadcast(silence)
                        await asyncio.sleep(0.1)
                        continue

                # Read audio chunk from active stream
                chunk = await self.streamer.read_chunk(4096)

                if chunk:
                    await self._broadcast(chunk)
                    await asyncio.sleep(chunk_interval)
                else:
                    # Track ended — stop streamer, loop will pick up next track
                    await self.streamer.stop()
                    await self.queue.finish_current()
                    logger.info("Track ended, advancing to next...")

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Playback loop error: {e}")
                await asyncio.sleep(1)

        logger.info("🛑 Playback loop stopped")

    async def _broadcast(self, data: bytes):
        """Broadcast audio data to all connected listeners."""
        if not self.listeners:
            return

        disconnected = []
        async with self._listeners_lock:
            for lid, listener in self.listeners.items():
                if not listener.connected:
                    disconnected.append(lid)
                    continue

                success = await listener.send_audio(data, self._current_metadata)
                if not success:
                    disconnected.append(lid)

            for lid in disconnected:
                if lid in self.listeners:
                    del self.listeners[lid]

        if disconnected:
            logger.debug(f"Removed {len(disconnected)} disconnected listeners")

    # ─── HTTP Handlers ────────────────────────────────────────────

    async def handle_stream(self, request: web.Request) -> web.StreamResponse:
        """
        GET /stream — ICY-compatible MP3 stream endpoint.
        This is the URL Highrise (or any player) connects to.
        """
        # Check if client supports ICY metadata
        icy_metadata = request.headers.get("Icy-MetaData", "0") == "1"

        response = web.StreamResponse(
            status=200,
            headers={
                "Content-Type": "audio/mpeg",
                "Cache-Control": "no-cache, no-store",
                "Connection": "close",
                "icy-name": RADIO_NAME,
                "icy-genre": "Various",
                "icy-pub": "1",
                "icy-br": "128",
                "icy-url": f"http://localhost:{PORT}",
                **({"icy-metaint": str(ICY_METAINT)} if icy_metadata else {}),
            },
        )
        await response.prepare(request)

        # Register listener
        listener = StreamListener(response, supports_metadata=icy_metadata)
        async with self._listeners_lock:
            self._listener_id_counter += 1
            lid = self._listener_id_counter
            self.listeners[lid] = listener

        logger.info(f"🎧 Listener connected (#{lid}, total: {self.listener_count})")

        # Keep connection alive until client disconnects
        try:
            while listener.connected and self._running:
                await asyncio.sleep(1)
        except asyncio.CancelledError:
            pass
        finally:
            async with self._listeners_lock:
                self.listeners.pop(lid, None)
            logger.info(f"👋 Listener disconnected (#{lid}, total: {self.listener_count})")

        return response

    async def handle_play(self, request: web.Request) -> web.Response:
        """POST /api/play — Search and queue a song."""
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"error": "Invalid JSON body"}, status=400)

        query = body.get("query", "").strip()
        requester = body.get("requester", "Unknown")

        if not query:
            return web.json_response({"error": "Missing 'query' field"}, status=400)

        # Check if it's a YouTube URL or a search query
        if ytdlp_utils.is_youtube_url(query):
            # Validate the URL
            validation = await ytdlp_utils.validate_video(query, MAX_SONG_DURATION)
            if not validation["valid"]:
                return web.json_response({"error": validation["message"]}, status=400)
            info = validation["info"]
        else:
            # Search YouTube
            info = await ytdlp_utils.search_and_pick_best(query)
            if not info:
                return web.json_response(
                    {"error": f"No results found for: {query}"},
                    status=404,
                )

            # Validate duration
            if info.duration > MAX_SONG_DURATION:
                limit_str = ytdlp_utils._format_duration(MAX_SONG_DURATION)
                return web.json_response(
                    {"error": f"Song is too long ({info.duration_str}). Max: {limit_str}"},
                    status=400,
                )

        # Create track and add to queue
        track = Track(
            title=info.title,
            url=info.url,
            video_id=info.video_id,
            duration=info.duration,
            duration_str=info.duration_str,
            channel=info.channel,
            requester=requester,
        )

        position = await self.queue.add(track)

        return web.json_response({
            "title": track.title,
            "duration": track.duration,
            "duration_str": track.duration_str,
            "channel": track.channel,
            "position": position,
            "url": track.url,
            "requester": requester,
        })

    async def handle_skip(self, request: web.Request) -> web.Response:
        """POST /api/skip — Skip the current track."""
        skipped = await self.queue.skip()
        await self.streamer.stop()
        self._current_metadata = f"StreamTitle='{RADIO_NAME} - Skipped';"

        if skipped:
            return web.json_response({
                "skipped": skipped.title,
                "next": self.queue.queue[0].title if self.queue.queue else None,
            })

        return web.json_response({"error": "Nothing is currently playing"}, status=400)

    async def handle_now_playing(self, request: web.Request) -> web.Response:
        """GET /api/now_playing — Get current track info."""
        if self.queue.current:
            return web.json_response(self.queue.current.to_now_playing_dict())
        return web.json_response({"title": None, "message": "Nothing is playing"})

    async def handle_queue(self, request: web.Request) -> web.Response:
        """GET /api/queue — Get the full queue."""
        queue_list = await self.queue.get_queue_list()
        return web.json_response({
            "queue": queue_list,
            "length": len(queue_list),
            "now_playing": self.queue.current.to_now_playing_dict() if self.queue.current else None,
        })

    async def handle_clear(self, request: web.Request) -> web.Response:
        """POST /api/clear — Clear the queue."""
        count = await self.queue.clear()
        return web.json_response({"cleared": count})

    async def handle_search(self, request: web.Request) -> web.Response:
        """GET /api/search — Search YouTube without queuing."""
        query = request.query.get("q", "").strip()
        limit = min(int(request.query.get("limit", "5")), 10)

        if not query:
            return web.json_response({"error": "Missing 'q' parameter"}, status=400)

        results = await ytdlp_utils.search_youtube(query, max_results=limit)
        return web.json_response({
            "results": [r.to_dict() for r in results],
            "query": query,
        })

    async def handle_status(self, request: web.Request) -> web.Response:
        """GET /api/status — Full server status."""
        uptime = int(time.time() - self._start_time)
        hours = uptime // 3600
        minutes = (uptime % 3600) // 60
        seconds = uptime % 60

        return web.json_response({
            "radio_name": RADIO_NAME,
            "now_playing": self.queue.current.to_now_playing_dict() if self.queue.current else None,
            "queue_length": self.queue.length,
            "listeners": self.listener_count,
            "uptime": f"{hours}h {minutes}m {seconds}s",
            "stream_url": f"/stream",
            "max_song_duration": MAX_SONG_DURATION,
        })

    async def handle_root(self, request: web.Request) -> web.Response:
        """GET / — Redirect to status or a simple info page."""
        return web.json_response({
            "name": RADIO_NAME,
            "status": "running",
            "stream": "/stream",
            "api": {
                "status": "GET /api/status",
                "play": "POST /api/play",
                "skip": "POST /api/skip",
                "queue": "GET /api/queue",
                "clear": "POST /api/clear",
                "search": "GET /api/search?q=...",
                "now_playing": "GET /api/now_playing",
            },
        })

    # ─── Server Lifecycle ─────────────────────────────────────────

    async def start(self):
        """Start the radio server."""
        self._running = True
        self._start_time = time.time()

        # Preload autoplaylist items into the queue.
        await self._queue_autoplaylist()

        # Start the playback loop
        self._playback_task = asyncio.create_task(self._playback_loop())

        # Create aiohttp app
        app = web.Application()
        app.router.add_get("/", self.handle_root)
        app.router.add_get("/stream", self.handle_stream)
        app.router.add_post("/api/play", self.handle_play)
        app.router.add_post("/api/skip", self.handle_skip)
        app.router.add_get("/api/now_playing", self.handle_now_playing)
        app.router.add_get("/api/queue", self.handle_queue)
        app.router.add_post("/api/clear", self.handle_clear)
        app.router.add_get("/api/search", self.handle_search)
        app.router.add_get("/api/status", self.handle_status)

        # Add CORS middleware for cross-origin requests
        app.middlewares.append(self._cors_middleware)

        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "0.0.0.0", PORT)

        logger.info("=" * 60)
        logger.info(f"🎵 {RADIO_NAME} Starting...")
        logger.info(f"📡 Stream: http://0.0.0.0:{PORT}/stream")
        logger.info(f"🔧 API:    http://0.0.0.0:{PORT}/api/status")
        logger.info(f"⏱️  Max song duration: {ytdlp_utils._format_duration(MAX_SONG_DURATION)}")
        logger.info("=" * 60)

        await site.start()

        # Keep running until interrupted
        try:
            while self._running:
                await asyncio.sleep(1)
        except asyncio.CancelledError:
            pass
        finally:
            await self.stop()
            await runner.cleanup()

    async def stop(self):
        """Stop the radio server."""
        logger.info("🛑 Shutting down radio server...")
        self._running = False

        if self._playback_task:
            self._playback_task.cancel()
            try:
                await self._playback_task
            except asyncio.CancelledError:
                pass

        await self.streamer.stop()
        logger.info("✅ Radio server stopped")

    @web.middleware
    async def _cors_middleware(self, request: web.Request, handler):
        """Add CORS headers to all responses."""
        response = await handler(request)
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        return response


# ─── Entry Point ──────────────────────────────────────────────────

def main():
    """Start the radio server."""
    server = RadioServer()

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    # Handle graceful shutdown
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, lambda: asyncio.ensure_future(server.stop()))
        except NotImplementedError:
            # Windows doesn't support add_signal_handler
            pass

    try:
        loop.run_until_complete(server.start())
    except KeyboardInterrupt:
        logger.info("\n⚠️  Shutdown requested...")
        loop.run_until_complete(server.stop())
    finally:
        loop.close()


if __name__ == "__main__":
    main()
