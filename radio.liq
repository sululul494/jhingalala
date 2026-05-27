#!/usr/bin/liquidsoap

# Set log level
set("log.level", 3)
set("log.stdout", true)

# Define the music source with random mode and auto reload
music = playlist(mode="random", reload_mode="watch", "/app/music")

# Add some crossfade
radio = crossfade(start_next=2., fade_in=2., fade_out=2., music)

# Make it safe (fallback to a sine wave or blank if playlist is empty)
radio = mksafe(radio)

# Output to Icecast
output.icecast(
    %mp3(bitrate=128),
    host="127.0.0.1", port=8000,
    password="itachi",
    mount="/itachihits",
    name="Itachi Hits Radio",
    description="24/7 Internet Radio",
    genre="Various",
    url="http://localhost:8000/itachihits",
    radio
)
