#!/usr/bin/env python3
"""
Radio Integration Module for Highrise Bot
==========================================
Import this into your existing bot to add radio commands.
Uses aiohttp for async HTTP requests to the radio server.

Usage in your bot:
    from radio_integration import RadioClient

    # In __init__:
    self.radio = RadioClient("https://your-radio.railway.app")

    # In on_chat:
    result = await self.radio.play("never gonna give you up")
    track = await self.radio.now_playing()
    queue = await self.radio.get_queue()
    await self.radio.skip()
"""

import aiohttp
import asyncio
import logging
from typing import Optional, List, Dict, Any

logger = logging.getLogger(__name__)


class RadioError(Exception):
    """Raised when the radio server returns an error."""
    pass


class RadioClient:
    """
    Async client for the Radio Server API.
    All methods are coroutines — use with `await`.
    """

    def __init__(self, base_url: str, timeout: int = 15):
        """
        Initialize the radio client.

        Args:
            base_url: The radio server URL (e.g., "https://your-radio.railway.app")
            timeout: Request timeout in seconds
        """
        self.base_url = base_url.rstrip("/")
        self.timeout = aiohttp.ClientTimeout(total=timeout)
        self._session: Optional[aiohttp.ClientSession] = None

    @property
    def stream_url(self) -> str:
        """The direct stream URL that can be shared in chat or used by Highrise."""
        return f"{self.base_url}/stream"

    async def _get_session(self) -> aiohttp.ClientSession:
        """Get or create an aiohttp session (lazy init, reusable)."""
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(timeout=self.timeout)
        return self._session

    async def close(self):
        """Close the HTTP session. Call this when the bot shuts down."""
        if self._session and not self._session.closed:
            await self._session.close()
            self._session = None

    async def _request(self, method: str, endpoint: str, **kwargs) -> dict:
        """
        Make an HTTP request to the radio server.

        Returns the JSON response as a dict.
        Raises RadioError on failure.
        """
        url = f"{self.base_url}{endpoint}"
        try:
            session = await self._get_session()
            async with session.request(method, url, **kwargs) as resp:
                data = await resp.json()
                if resp.status >= 400:
                    error_msg = data.get("error", f"HTTP {resp.status}")
                    raise RadioError(error_msg)
                return data
        except aiohttp.ClientError as e:
            logger.error(f"Radio server request failed: {e}")
            raise RadioError(f"Cannot reach radio server: {e}")
        except asyncio.TimeoutError:
            logger.error(f"Radio server request timed out: {endpoint}")
            raise RadioError("Radio server is not responding")

    # ─── Public API Methods ───────────────────────────────────────

    async def play(self, query: str, requester: str = "Unknown") -> dict:
        """
        Search YouTube and queue the best matching song.

        Args:
            query: Search query (song name) or YouTube URL
            requester: Username of who requested the song

        Returns:
            {"title": str, "duration": str, "position": int, "url": str}

        Raises:
            RadioError: If search fails or song can't be queued
        """
        data = await self._request("POST", "/api/play", json={
            "query": query,
            "requester": requester,
        })
        return data

    async def play_url(self, url: str, requester: str = "Unknown") -> dict:
        """
        Queue a song by direct YouTube URL.

        Args:
            url: YouTube video URL
            requester: Username of who requested the song

        Returns:
            {"title": str, "duration": str, "position": int}

        Raises:
            RadioError: If the URL is invalid or song can't be queued
        """
        data = await self._request("POST", "/api/play", json={
            "query": url,
            "requester": requester,
        })
        return data

    async def skip(self) -> dict:
        """
        Skip the currently playing track.

        Returns:
            {"skipped": str, "next": str or None}

        Raises:
            RadioError: If nothing is playing or skip fails
        """
        return await self._request("POST", "/api/skip")

    async def now_playing(self) -> dict:
        """
        Get info about the currently playing track.

        Returns:
            {
                "title": str,
                "duration": str,
                "elapsed": str,
                "requester": str,
                "url": str
            }
            Returns {"title": None} if nothing is playing.

        Raises:
            RadioError: If the server can't be reached
        """
        return await self._request("GET", "/api/now_playing")

    async def get_queue(self) -> List[dict]:
        """
        Get the full queue of upcoming tracks.

        Returns:
            [{"title": str, "duration": str, "requester": str}, ...]

        Raises:
            RadioError: If the server can't be reached
        """
        data = await self._request("GET", "/api/queue")
        return data.get("queue", [])

    async def clear(self) -> dict:
        """
        Clear the entire queue.

        Returns:
            {"cleared": int}  — number of tracks removed

        Raises:
            RadioError: If the clear fails
        """
        return await self._request("POST", "/api/clear")

    async def search(self, query: str, max_results: int = 5) -> List[dict]:
        """
        Search YouTube without queuing anything.

        Args:
            query: Search query
            max_results: Maximum number of results

        Returns:
            [{"title": str, "url": str, "duration": str, "channel": str}, ...]

        Raises:
            RadioError: If the search fails
        """
        data = await self._request("GET", "/api/search", params={
            "q": query,
            "limit": max_results,
        })
        return data.get("results", [])

    async def status(self) -> dict:
        """
        Get full server status.

        Returns:
            {
                "now_playing": {...} or None,
                "queue_length": int,
                "listeners": int,
                "uptime": str
            }

        Raises:
            RadioError: If the server can't be reached
        """
        return await self._request("GET", "/api/status")

    async def is_alive(self) -> bool:
        """Check if the radio server is reachable."""
        try:
            await self.status()
            return True
        except (RadioError, Exception):
            return False

    # ─── Helper Methods for Bot Integration ──────────────────────

    def format_now_playing(self, track: dict) -> str:
        """Format now-playing info into a chat-friendly string."""
        if not track or not track.get("title"):
            return "🔇 Nothing is currently playing."

        title = track.get("title", "Unknown")
        duration = track.get("duration_str", "??:??")
        elapsed = track.get("elapsed_str", "0:00")
        requester = track.get("requester", "AutoDJ")

        return (
            f"🎶 Now Playing: {title}\n"
            f"⏱️ {elapsed} / {duration}\n"
            f"👤 Requested by: {requester}"
        )

    def format_queue(self, queue: List[dict], max_show: int = 5) -> str:
        """Format queue into a chat-friendly string."""
        if not queue:
            return "📭 Queue is empty. Use -play <song> to add music!"

        lines = ["📋 Upcoming Tracks:"]
        for i, track in enumerate(queue[:max_show], 1):
            title = track.get("title", "Unknown")
            duration = track.get("duration_str", "??:??")
            requester = track.get("requester", "Unknown")
            lines.append(f"{i}. {title} [{duration}] — {requester}")

        remaining = len(queue) - max_show
        if remaining > 0:
            lines.append(f"   ...and {remaining} more")

        return "\n".join(lines)

    def format_search_results(self, results: List[dict], max_show: int = 5) -> str:
        """Format search results into a chat-friendly string."""
        if not results:
            return "❌ No results found."

        lines = ["🔍 Search Results:"]
        for i, r in enumerate(results[:max_show], 1):
            title = r.get("title", "Unknown")
            duration = r.get("duration_str", "??:??")
            channel = r.get("channel", "Unknown")
            lines.append(f"{i}. {title} [{duration}] — {channel}")

        lines.append("\nUse -play <number> to queue a result")
        return "\n".join(lines)
