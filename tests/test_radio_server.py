import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from radio_server import RadioServer, SilenceGenerator, Track, TrackQueue


def test_missing_ffmpeg_uses_fallback_without_error_logging():
    generator = SilenceGenerator()

    with patch("radio_server.shutil.which", return_value=None), patch(
        "radio_server.asyncio.create_subprocess_exec",
        side_effect=FileNotFoundError("ffmpeg missing"),
    ) as mock_exec, patch("radio_server.logger.error") as mock_error:
        chunk = asyncio.run(generator._generate_silence())

    assert chunk.startswith(b"\xff\xfb\x90\x00")
    mock_exec.assert_not_called()
    mock_error.assert_not_called()


def test_queue_autoplaylist_from_file(tmp_path):
    playlist_file = tmp_path / "autoplaylist.txt"
    playlist_file.write_text(
        "https://www.youtube.com/watch?v=abc123\n"
        "Best song ever\n"
        "# comment line\n"
        "\n"
    )

    video_info = SimpleNamespace(
        title="Test Song",
        url="https://www.youtube.com/watch?v=abc123",
        video_id="abc123",
        duration=120,
        duration_str="2:00",
        channel="Test Channel",
    )

    with patch("radio_server.AUTOPLAYLIST_FILE", str(playlist_file)), patch(
        "radio_server.ytdlp_utils.validate_video",
        new_callable=AsyncMock,
    ) as mock_validate, patch(
        "radio_server.ytdlp_utils.search_and_pick_best",
        new_callable=AsyncMock,
    ) as mock_search:
        mock_validate.return_value = {"valid": True, "info": video_info}
        mock_search.return_value = video_info

        server = RadioServer()
        queued = asyncio.run(server._queue_autoplaylist())

    assert queued == 2
    assert len(server.queue.queue) == 2
    assert server.queue.queue[0].title == "Test Song"
    assert server.queue.queue[1].title == "Test Song"


def test_finish_current_clears_now_playing_and_preserves_history():
    queue = TrackQueue()
    first = Track(
        title="First Song",
        url="https://www.youtube.com/watch?v=firstsongid",
        video_id="firstsongid",
        duration=120,
        duration_str="2:00",
        channel="Test Channel",
    )
    second = Track(
        title="Second Song",
        url="https://www.youtube.com/watch?v=secondsong",
        video_id="secondsong",
        duration=180,
        duration_str="3:00",
        channel="Test Channel",
    )

    asyncio.run(queue.add(first))
    asyncio.run(queue.add(second))

    current = asyncio.run(queue.next())
    assert current.title == "First Song"

    finished = asyncio.run(queue.finish_current())
    assert finished.title == "First Song"
    assert queue.current is None
    assert queue.history[0].title == "First Song"

    current = asyncio.run(queue.next())
    assert current.title == "Second Song"
