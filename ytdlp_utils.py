#!/usr/bin/env python3
"""
yt-dlp Utility Module for Radio Server
Handles YouTube search, audio URL extraction, video info, and validation.
Uses subprocess calls to yt-dlp — no Python yt-dlp library needed.
"""

import asyncio
import json
import logging
import re
from dataclasses import dataclass, field
from typing import List, Optional

logger = logging.getLogger(__name__)


@dataclass
class VideoResult:
    """Represents a YouTube search result."""
    title: str
    url: str
    video_id: str
    duration: int  # seconds
    duration_str: str
    channel: str
    thumbnail: str = ""

    def to_dict(self) -> dict:
        return {
            "title": self.title,
            "url": self.url,
            "video_id": self.video_id,
            "duration": self.duration,
            "duration_str": self.duration_str,
            "channel": self.channel,
            "thumbnail": self.thumbnail,
        }


def _parse_duration(duration_val) -> int:
    """Parse duration from yt-dlp output (can be int, float, or string)."""
    if duration_val is None:
        return 0
    if isinstance(duration_val, (int, float)):
        return int(duration_val)
    # Try parsing string like "3:45" or "1:02:30"
    if isinstance(duration_val, str):
        parts = duration_val.split(":")
        try:
            if len(parts) == 3:
                return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
            elif len(parts) == 2:
                return int(parts[0]) * 60 + int(parts[1])
            else:
                return int(float(duration_val))
        except (ValueError, TypeError):
            return 0
    return 0


def _format_duration(seconds: int) -> str:
    """Format seconds into MM:SS or HH:MM:SS string."""
    if seconds <= 0:
        return "0:00"
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    secs = seconds % 60
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def _extract_video_id(url: str) -> str:
    """Extract video ID from various YouTube URL formats."""
    patterns = [
        r'(?:v=|/v/|youtu\.be/)([a-zA-Z0-9_-]{11})',
        r'(?:embed/)([a-zA-Z0-9_-]{11})',
        r'^([a-zA-Z0-9_-]{11})$',
    ]
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)
    return ""


def is_youtube_url(text: str) -> bool:
    """Check if the given text is a YouTube URL."""
    youtube_patterns = [
        r'https?://(?:www\.)?youtube\.com/watch',
        r'https?://youtu\.be/',
        r'https?://(?:www\.)?youtube\.com/embed/',
        r'https?://music\.youtube\.com/watch',
    ]
    return any(re.match(p, text) for p in youtube_patterns)


async def search_youtube(query: str, max_results: int = 5) -> List[VideoResult]:
    """
    Search YouTube for videos matching the query.
    Uses yt-dlp's search functionality.
    """
    try:
        cmd = [
            "yt-dlp",
            f"ytsearch{max_results}:{query}",
            "--dump-json",
            "--no-download",
            "--no-warnings",
            "--no-call-home",
            "--no-check-certificates",
            "--flat-playlist",
            "--ignore-errors",
        ]

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=30)

        if stderr:
            logger.debug(f"yt-dlp search stderr: {stderr.decode(errors='replace')[:200]}")

        results = []
        for line in stdout.decode(errors="replace").strip().split("\n"):
            line = line.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
                duration = _parse_duration(data.get("duration"))
                video_id = data.get("id", "")
                url = data.get("webpage_url") or data.get("url") or f"https://www.youtube.com/watch?v={video_id}"

                results.append(VideoResult(
                    title=data.get("title", "Unknown"),
                    url=url,
                    video_id=video_id,
                    duration=duration,
                    duration_str=_format_duration(duration),
                    channel=data.get("channel", data.get("uploader", "Unknown")),
                    thumbnail=data.get("thumbnail", ""),
                ))
            except json.JSONDecodeError:
                continue

        logger.info(f"YouTube search for '{query}' returned {len(results)} results")
        return results

    except asyncio.TimeoutError:
        logger.error(f"YouTube search timed out for query: {query}")
        return []
    except Exception as e:
        logger.error(f"YouTube search error: {e}")
        return []


async def get_video_info(url: str) -> Optional[VideoResult]:
    """
    Get detailed info about a specific YouTube video.
    """
    try:
        cmd = [
            "yt-dlp",
            url,
            "--dump-json",
            "--no-download",
            "--no-warnings",
            "--no-call-home",
            "--no-check-certificates",
        ]

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=30)

        if proc.returncode != 0:
            err_msg = stderr.decode(errors="replace")[:300]
            logger.error(f"yt-dlp info failed: {err_msg}")
            return None

        data = json.loads(stdout.decode(errors="replace"))
        duration = _parse_duration(data.get("duration"))
        video_id = data.get("id", _extract_video_id(url))

        return VideoResult(
            title=data.get("title", "Unknown"),
            url=data.get("webpage_url", url),
            video_id=video_id,
            duration=duration,
            duration_str=_format_duration(duration),
            channel=data.get("channel", data.get("uploader", "Unknown")),
            thumbnail=data.get("thumbnail", ""),
        )

    except asyncio.TimeoutError:
        logger.error(f"Video info timed out for: {url}")
        return None
    except Exception as e:
        logger.error(f"Video info error for {url}: {e}")
        return None


async def get_audio_stream_url(url: str) -> Optional[str]:
    """
    Extract the direct audio stream URL from a YouTube video.
    This URL can be passed to ffmpeg for transcoding.
    """
    try:
        cmd = [
            "yt-dlp",
            url,
            "-f", "bestaudio[ext=m4a]/bestaudio/best",
            "--get-url",
            "--no-warnings",
            "--no-call-home",
            "--no-check-certificates",
        ]

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=30)

        if proc.returncode != 0:
            err_msg = stderr.decode(errors="replace")[:300]
            logger.error(f"Failed to get audio URL: {err_msg}")
            return None

        audio_url = stdout.decode(errors="replace").strip().split("\n")[0]
        if audio_url and audio_url.startswith("http"):
            logger.info(f"Got audio stream URL for: {url}")
            return audio_url

        logger.error(f"Invalid audio URL returned for: {url}")
        return None

    except asyncio.TimeoutError:
        logger.error(f"Audio URL extraction timed out for: {url}")
        return None
    except Exception as e:
        logger.error(f"Audio URL extraction error for {url}: {e}")
        return None


async def validate_video(url: str, max_duration: int = 600) -> dict:
    """
    Validate a YouTube video for radio playback.
    Checks: exists, accessible, within duration limit.

    Returns:
        {"valid": bool, "message": str, "info": VideoResult or None}
    """
    info = await get_video_info(url)

    if info is None:
        return {
            "valid": False,
            "message": "Could not fetch video info. It may be private, unavailable, or region-locked.",
            "info": None,
        }

    if info.duration <= 0:
        return {
            "valid": False,
            "message": "Could not determine video duration.",
            "info": info,
        }

    if info.duration > max_duration:
        limit_str = _format_duration(max_duration)
        return {
            "valid": False,
            "message": f"Video is too long ({info.duration_str}). Maximum allowed: {limit_str}.",
            "info": info,
        }

    return {
        "valid": True,
        "message": "Video is valid for playback.",
        "info": info,
    }


async def search_and_pick_best(query: str) -> Optional[VideoResult]:
    """
    Search YouTube and return the best matching result.
    Filters out very long videos automatically.
    """
    results = await search_youtube(query, max_results=5)

    # Filter to reasonable duration (under 10 minutes)
    valid = [r for r in results if 0 < r.duration <= 600]

    if valid:
        return valid[0]

    # If no valid results with duration filter, return first result anyway
    if results:
        return results[0]

    return None
