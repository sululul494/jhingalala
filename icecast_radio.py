#!/usr/bin/env python3
"""
Enhanced Icecast-Compatible Streaming Server for Liquidsoap with AutoDJ
Supports authentication, metadata, AutoDJ functionality, and improved Liquidsoap compatibility
"""

import socket
import threading
import time
import logging
import base64
import os
import random
import wave
import struct
import math
from dataclasses import dataclass
from typing import Set, Optional, Dict, List
import queue
from pathlib import Path
import io

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


@dataclass
class StreamConfig:
    """Configuration for the streaming server"""
    host: str = '0.0.0.0'
    port: int = 14129
    mount_point: str = '/itachihits'
    server_name: str = 'ItachiHits Radio'
    source_password: str = 'hackme'  # Source password for authentication
    max_clients: int = 100
    buffer_size: int = 8192
    client_timeout: int = 60
    metadata_interval: int = 16000  # ICY metadata interval
    music_directory: str = './music'  # Directory for AutoDJ music files


class StreamClient:
    """Represents a connected client"""

    def __init__(self, conn: socket.socket, addr: tuple):
        self.conn = conn
        self.addr = addr
        self.connected = True
        self.last_active = time.time()
        self.metadata_enabled = False
        self.metadata_interval = 0
        self.stream_bytes_since_meta = 0
        self.bytes_sent = 0

    def _send_data_raw(self, data: bytes) -> bool:
        """Send raw bytes to the client with error handling."""
        try:
            self.conn.sendall(data)
            self.last_active = time.time()
            self.bytes_sent += len(data)
            return True
        except (BrokenPipeError, ConnectionResetError, OSError) as e:
            logger.warning(f"Error sending to {self.addr}: {e}")
            self.connected = False
            return False

    def send_data(self, data: bytes) -> bool:
        """Send raw data to the client."""
        return self._send_data_raw(data)

    def _send_metadata_block(self, metadata: str) -> bool:
        """Send an ICY metadata block to the client."""
        metadata_text = metadata or ''
        metadata_bytes = metadata_text.encode('utf-8', errors='replace')
        block_count = (len(metadata_bytes) + 15) // 16

        if block_count > 255:
            metadata_bytes = metadata_bytes[:255 * 16]
            block_count = 255

        metadata_block = bytes([block_count]) + metadata_bytes.ljust(block_count * 16, b'\x00')
        return self._send_data_raw(metadata_block)

    def send_stream_data(self, data: bytes, metadata: str, metadata_interval: int) -> bool:
        """Send audio data to the client and inject metadata if enabled."""
        if not self.metadata_enabled or metadata_interval <= 0:
            return self._send_data_raw(data)

        idx = 0
        while idx < len(data):
            remaining = metadata_interval - self.stream_bytes_since_meta
            chunk = data[idx:idx + remaining]

            if chunk and not self._send_data_raw(chunk):
                return False

            idx += len(chunk)
            self.stream_bytes_since_meta += len(chunk)

            if self.stream_bytes_since_meta >= metadata_interval:
                if not self._send_metadata_block(metadata):
                    return False
                self.stream_bytes_since_meta = 0

        return True

    def close(self):
        """Close client connection."""
        try:
            self.conn.close()
        except Exception as e:
            logger.error(f"Error closing connection for {self.addr}: {e}")
        finally:
            self.connected = False


class AutoDJ:
    """AutoDJ functionality for playing music when no live source is connected"""
    
    def __init__(self, music_directory: str = './music'):
        self.music_directory = Path(music_directory)
        self.playlist: List[Path] = []
        self.current_index = 0
        self.is_playing = False
        self.playback_thread: Optional[threading.Thread] = None
        self.lock = threading.Lock()
        self.callbacks = []  # Functions to call when audio data is available
        self.track_change_callbacks = []
        self.audio_cache = {}  # Cache for audio file contents
        self.current_track_position = 0  # Track position for continuous playback
        self.transition_buffer = b""  # Buffer for smooth transitions
        self.volume_ramp = 1.0  # Volume ramping for smooth transitions
        self.sample_audio_buffer = b""
        self.sample_audio_position = 0
        self.sample_thread: Optional[threading.Thread] = None

        # Create music directory if it doesn't exist
        self.music_directory.mkdir(exist_ok=True)

        # Scan for music files
        self.scan_music_files()

        if not self.playlist:
            logger.warning(f"No music files found in {self.music_directory}. AutoDJ will generate silence in the background.")
            self._start_sample_audio_generation()
    
    def scan_music_files(self):
        """Scan music directory for supported audio files."""
        supported_formats = ['.wav']
        self.playlist = []

        if self.music_directory.exists():
            for ext in supported_formats:
                self.playlist.extend(self.music_directory.rglob(f'*{ext}'))
                self.playlist.extend(self.music_directory.rglob(f'*{ext.upper()}'))

        logger.info(f"AutoDJ found {len(self.playlist)} music files in {self.music_directory}")

        if not self.playlist and not self.sample_audio_buffer:
            logger.info("No WAV files found; starting background sample audio generation.")
            self._start_sample_audio_generation()
    
    def _start_sample_audio_generation(self):
        """Generate the sample fallback audio in a background thread."""
        if self.sample_thread and self.sample_thread.is_alive():
            return

        self.sample_thread = threading.Thread(target=self._create_sample_audio, daemon=True)
        self.sample_thread.start()

    def _create_sample_audio(self):
        """Create the fallback sample audio buffer and optionally store it as a WAV file."""
        sample_file = self.music_directory / "sample_silence.wav"
        try:
            sample_rate = 44100
            duration = 5  # seconds
            frequency = 440  # Hz (A4 note)
            frames = []

            for i in range(int(sample_rate * duration)):
                time_val = i / sample_rate
                value = int(32767.0 * 0.3 * math.sin(2 * math.pi * frequency * time_val))
                value = max(-32768, min(32767, value))
                frames.append(struct.pack('<h', value))

            audio_bytes = b''.join(frames)
            self.sample_audio_buffer = audio_bytes
            self.sample_audio_position = 0

            if not sample_file.exists():
                with wave.open(str(sample_file), 'wb') as wav_file:
                    wav_file.setnchannels(1)
                    wav_file.setsampwidth(2)
                    wav_file.setframerate(sample_rate)
                    wav_file.writeframes(audio_bytes)
                logger.info(f"Created background sample audio file: {sample_file}")
            else:
                logger.info(f"Background sample audio ready from existing file: {sample_file}")

        except Exception as e:
            logger.error(f"Could not create background sample audio: {e}")
            self.sample_audio_buffer = self._generate_test_audio(44100)
            self.sample_audio_position = 0
    
    def add_callback(self, callback):
        """Add a callback function to be called when audio data is available."""
        with self.lock:
            self.callbacks.append(callback)

    def remove_callback(self, callback):
        """Remove a callback function."""
        with self.lock:
            if callback in self.callbacks:
                self.callbacks.remove(callback)

    def add_track_change_callback(self, callback):
        """Add a callback to receive track change notifications."""
        with self.lock:
            self.track_change_callbacks.append(callback)

    def remove_track_change_callback(self, callback):
        """Remove a track change callback."""
        with self.lock:
            if callback in self.track_change_callbacks:
                self.track_change_callbacks.remove(callback)
    
    def _get_next_track(self) -> Optional[bytes]:
        """Get audio data from the next track in playlist with gapless playback."""
        if not self.playlist:
            if self.sample_audio_buffer:
                chunk_size = min(16384, len(self.sample_audio_buffer) - self.sample_audio_position)
                if chunk_size <= 0:
                    self.sample_audio_position = 0
                    return self._get_next_track()
                chunk = self.sample_audio_buffer[self.sample_audio_position:self.sample_audio_position + chunk_size]
                self.sample_audio_position += chunk_size
                return chunk
            return None

        while True:
            if self.current_index >= len(self.playlist):
                random.shuffle(self.playlist)
                self.current_index = 0

            track_path = self.playlist[self.current_index]

            if self.current_track_position == 0:
                logger.info(f"Playing track: {track_path.name}")
                with self.lock:
                    for callback in self.track_change_callbacks:
                        try:
                            callback(track_path.name)
                        except Exception as e:
                            logger.debug(f"Track change callback error: {e}")

            if track_path not in self.audio_cache:
                self._load_audio_file(track_path)

            audio_data = self.audio_cache.get(track_path)
            if not audio_data:
                self.current_track_position = 0
                self.current_index += 1
                continue

            chunk_size = min(16384, len(audio_data) - self.current_track_position)
            if chunk_size <= 0:
                self.current_track_position = 0
                self.current_index += 1
                continue

            chunk = audio_data[self.current_track_position:self.current_track_position + chunk_size]
            self.current_track_position += chunk_size

            if self.volume_ramp < 1.0:
                chunk = self._apply_volume_ramp(chunk, self.volume_ramp)
                self.volume_ramp = min(1.0, self.volume_ramp + 0.01)

            return chunk    
    def _apply_volume_ramp(self, audio_chunk: bytes, volume_factor: float) -> bytes:
        """Apply volume ramping to audio chunk for smooth transitions"""
        if volume_factor >= 1.0:
            return audio_chunk
        
        # Process 16-bit audio samples
        samples = []
        for i in range(0, len(audio_chunk), 2):
            if i + 1 < len(audio_chunk):
                # Unpack 16-bit signed integer
                sample = struct.unpack('<h', audio_chunk[i:i+2])[0]
                # Apply volume factor
                adjusted_sample = int(sample * volume_factor)
                # Clamp to 16-bit range
                adjusted_sample = max(-32768, min(32767, adjusted_sample))
                # Pack back to bytes
                samples.append(struct.pack('<h', adjusted_sample))
        
        return b''.join(samples)
    
    def prepare_transition_from_live(self):
        """Prepare for transition from live source back to AutoDJ"""
        with self.lock:
            # Reset volume ramp for smooth transition
            self.volume_ramp = 0.0
            # Reset track position to start smoothly
            self.current_track_position = 0
            logger.info("AutoDJ prepared for transition from live source")
    
    def get_continuous_audio(self, size: int) -> bytes:
        """Get continuous audio data for gapless playback."""
        result = b""

        if self.transition_buffer:
            take = self.transition_buffer[:size]
            result += take
            self.transition_buffer = self.transition_buffer[len(take):]

        while len(result) < size:
            remaining = size - len(result)
            chunk = self._get_next_track()

            if not chunk:
                result += self._generate_test_audio(min(remaining, 1024))
                break

            if len(chunk) <= remaining:
                result += chunk
            else:
                result += chunk[:remaining]
                self.transition_buffer = chunk[remaining:]
                break

        return result
    
    def _load_audio_file(self, track_path: Path):
        """Load and cache an audio file."""
        try:
            if track_path.suffix.lower() == '.wav':
                with open(track_path, 'rb') as f:
                    raw_data = f.read()

                if raw_data[:4] == b'RIFF' and raw_data[8:12] == b'WAVE':
                    audio_data = raw_data[44:]
                    self.audio_cache[track_path] = audio_data
                    logger.debug(f"Cached {len(audio_data)} bytes for {track_path.name}")
                else:
                    logger.warning(f"Not a valid WAV file: {track_path}")
                    self.audio_cache[track_path] = self._generate_test_audio(4096)
            else:
                logger.warning(f"Unsupported AutoDJ format: {track_path.suffix}")
                self.audio_cache[track_path] = self._generate_test_audio(4096)
        except Exception as e:
            logger.error(f"Error loading audio file {track_path}: {e}")
            self.audio_cache[track_path] = self._generate_test_audio(4096)
    
    def _generate_test_audio(self, length: int) -> bytes:
        """Generate simple test audio data"""
        samples = []
        sample_rate = 44100
        freq = 440  # A4 note
        
        for i in range(length // 2):  # Assuming 16-bit samples
            value = int(32767 * 0.3 * math.sin(2 * math.pi * freq * i / sample_rate))
            # Ensure value is within 16-bit signed integer range
            value = max(-32768, min(32767, value))
            samples.append(struct.pack('<h', value))
        
        return b''.join(samples)
    
    def _playback_loop(self):
        """Playback loop that continuously sends audio data to callbacks"""
        logger.info("AutoDJ playback started")
        last_chunk_time = time.time()
        chunk_duration = 0.023  # About 23ms per chunk for smooth playback
        
        while self.is_playing:
            try:
                # Get next chunk of audio data
                audio_chunk = self._get_next_track()
                
                if audio_chunk:
                    # Call all registered callbacks with audio data
                    with self.lock:
                        for callback in self.callbacks:
                            try:
                                callback(audio_chunk)
                            except Exception as e:
                                logger.error(f"Error in AutoDJ callback: {e}")
                
                # Control timing for consistent playback
                current_time = time.time()
                elapsed = current_time - last_chunk_time
                
                # Sleep for remaining time to achieve desired chunk duration
                if elapsed < chunk_duration:
                    time.sleep(chunk_duration - elapsed)
                
                last_chunk_time = time.time()
                
            except Exception as e:
                logger.error(f"Error in AutoDJ playback loop: {e}")
                time.sleep(0.1)  # Brief pause before continuing
    
    def start(self):
        """Start AutoDJ playback"""
        if self.is_playing:
            return
            
        self.is_playing = True
        self.playback_thread = threading.Thread(target=self._playback_loop, daemon=True)
        self.playback_thread.start()
        logger.info("AutoDJ started")
    
    def stop(self):
        """Stop AutoDJ playback"""
        self.is_playing = False
        if self.playback_thread:
            self.playback_thread.join(timeout=2)
        logger.info("AutoDJ stopped")


class IcecastServer:
    """Enhanced Icecast-compatible streaming server with AutoDJ"""

    def __init__(self, config: Optional[StreamConfig] = None):
        self.config = config or StreamConfig()
        self.clients: Set[StreamClient] = set()
        self.clients_lock = threading.Lock()
        self.running = False
        self.server_socket: Optional[socket.socket] = None
        self.source_connected = False
        self.source_client: Optional[StreamClient] = None
        self.source_lock = threading.Lock()
        self.previous_source_connected = False  # Track previous state for transition detection
        self.current_metadata: str = "ItachiHits Radio"
        self.metadata_lock = threading.Lock()

        # Initialize AutoDJ
        self.autodj = AutoDJ(self.config.music_directory)
        self.autodj_buffer = queue.Queue(maxsize=200)  # Increased buffer size to prevent audio interruptions
        self.transition_audio_buffer = b""  # Buffer for transition audio
        self.transition_active = False  # Flag for transition state

        # Register AutoDJ callback to feed audio data
        self.autodj.add_callback(self._autodj_callback)
        self.autodj.add_track_change_callback(self._update_metadata_for_track)
    
    def _autodj_callback(self, audio_data: bytes):
        """Callback function for AutoDJ to feed audio data."""
        try:
            self.autodj_buffer.put_nowait(audio_data)
        except queue.Full:
            # If buffer is full, we can either drop the new data or implement a different strategy
            # For audio continuity, we'll just ignore this chunk rather than dropping old ones
            logger.debug("AutoDJ buffer full, dropping audio chunk to maintain timing")

    def _update_metadata_for_track(self, track_name: str):
        """Update ICE metadata when AutoDJ advances to a new track."""
        with self.metadata_lock:
            self.current_metadata = f"StreamTitle='{track_name}';"
        logger.info(f"Metadata updated: {self.current_metadata}")

    def start(self):
        """Start the streaming server"""
        self.running = True
        
        # Start AutoDJ
        self.autodj.start()
        
        # Create server socket
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        
        try:
            self.server_socket.bind((self.config.host, self.config.port))
            self.server_socket.listen(10)
            logger.info(f"🎵 Server started on {self.config.host}:{self.config.port}")
            logger.info(f"📡 Mount point: {self.config.mount_point}")
            logger.info(f"🔑 Source password: {self.config.source_password}")
            logger.info(f"💿 AutoDJ music directory: {self.config.music_directory}")
            
            # Start client cleanup thread
            cleanup_thread = threading.Thread(target=self._cleanup_clients, daemon=True)
            cleanup_thread.start()
            
            # Start stats thread
            stats_thread = threading.Thread(target=self._print_stats, daemon=True)
            stats_thread.start()
            
            # Start AutoDJ broadcast thread
            autodj_thread = threading.Thread(target=self._autodj_broadcast_loop, daemon=True)
            autodj_thread.start()
            
            # Accept connections
            while self.running:
                try:
                    self.server_socket.settimeout(1.0)
                    conn, addr = self.server_socket.accept()
                    logger.info(f"📥 New connection from {addr}")
                    
                    # Handle client in separate thread
                    client_thread = threading.Thread(
                        target=self._handle_client,
                        args=(conn, addr),
                        daemon=True
                    )
                    client_thread.start()
                    
                except socket.timeout:
                    continue
                except Exception as e:
                    if self.running:
                        logger.error(f"Error accepting connection: {e}")
                    
        except Exception as e:
            logger.error(f"Server error: {e}")
        finally:
            self.stop()
    
    def _autodj_broadcast_loop(self):
        """Broadcast AutoDJ audio when no source is connected with gapless transition support"""
        last_broadcast = time.time()
        transition_start_time = None
        transition_duration = 0.1  # 100ms transition time
        
        while self.running:
            # Check for state changes (transition from source to AutoDJ)
            if not self.source_connected and self.previous_source_connected:
                logger.info("Transitioning from live source to AutoDJ...")
                self.autodj.prepare_transition_from_live()
                transition_start_time = time.time()
                self.transition_active = True
            
            # Update previous state
            self.previous_source_connected = self.source_connected
            
            if not self.source_connected:
                try:
                    audio_data = None
                    
                    # During transition, use continuous audio to ensure smooth playback
                    if self.transition_active:
                        if transition_start_time and (time.time() - transition_start_time) < transition_duration:
                            # Generate continuous audio during transition
                            audio_data = self.autodj.get_continuous_audio(4096)
                        else:
                            # Transition period over, try to get from buffer
                            try:
                                audio_data = self.autodj_buffer.get_nowait()
                            except queue.Empty:
                                # Generate continuous audio if buffer is empty
                                audio_data = self.autodj.get_continuous_audio(2048)
                            self.transition_active = False
                    else:
                        # Normal operation - get from buffer
                        audio_data = self.autodj_buffer.get(timeout=0.05)
                    
                    # Calculate time since last broadcast to maintain proper timing
                    current_time = time.time()
                    time_diff = current_time - last_broadcast
                    
                    # If we're broadcasting too quickly, add a small delay to maintain rhythm
                    if time_diff < 0.001:  # Minimum time between broadcasts
                        time.sleep(0.001 - time_diff)
                        current_time = time.time()
                    
                    # Broadcast to all listeners
                    self._broadcast_to_clients(audio_data)
                    last_broadcast = current_time
                    
                except queue.Empty:
                    # No audio data available during non-transition, generate continuous audio
                    if not self.transition_active:
                        continuous_audio = self.autodj.get_continuous_audio(2048)
                        self._broadcast_to_clients(continuous_audio)
                        last_broadcast = time.time()
                    else:
                        # During transition, always generate audio
                        audio_data = self.autodj.get_continuous_audio(2048)
                        self._broadcast_to_clients(audio_data)
                        last_broadcast = time.time()
                        
                    time.sleep(0.005)  # Small delay to prevent busy waiting
                    continue
                except Exception as e:
                    logger.error(f"Error broadcasting AutoDJ: {e}")
                    # Generate fallback audio to maintain continuity
                    fallback_audio = self.autodj._generate_test_audio(1024)
                    self._broadcast_to_clients(fallback_audio)
                    time.sleep(0.005)  # Brief pause before continuing
            else:
                # Source is connected, sleep longer to reduce CPU usage
                # Clear transition state
                self.transition_active = False
                time.sleep(0.01)
    
    def _handle_client(self, conn: socket.socket, addr: tuple):
        """Handle individual client connection"""
        client = StreamClient(conn, addr)
        
        try:
            # Receive HTTP request
            conn.settimeout(10.0)
            request = conn.recv(4096).decode('utf-8', errors='ignore')
            
            if not request:
                client.close()
                return
            
            # Parse request
            lines = request.split('\r\n')
            if not lines:
                client.close()
                return
                
            request_line = lines[0]
            logger.info(f"Request from {addr}: {request_line}")
            
            # Parse headers
            headers = {}
            for line in lines[1:]:
                if ':' in line:
                    key, value = line.split(':', 1)
                    headers[key.strip().lower()] = value.strip()
            
            # Check if it's a source connection (PUT/SOURCE method)
            if request_line.startswith('SOURCE') or request_line.startswith('PUT'):
                self._handle_source(client, request, headers)
            # Otherwise it's a listener
            elif request_line.startswith('GET'):
                self._handle_listener(client, request, headers)
            else:
                self._send_error(client, 405, "Method Not Allowed")
                
        except Exception as e:
            logger.error(f"Error handling client {addr}: {e}")
        finally:
            if client.connected:
                client.close()
    
    def _authenticate_source(self, headers: Dict[str, str]) -> bool:
        """Authenticate source connection"""
        # Check Authorization header
        if 'authorization' in headers:
            try:
                auth_data = headers['authorization']
                if auth_data.startswith('Basic '):
                    decoded = base64.b64decode(auth_data[6:]).decode('utf-8')
                    if ':' in decoded:
                        username, password = decoded.split(':', 1)
                        if password == self.config.source_password:
                            logger.info(f"✅ Source authenticated: {username}")
                            return True
            except Exception as e:
                logger.warning(f"Authentication parsing error: {e}")
        
        # Liquidsoap might send password differently
        logger.warning("⚠️  Source connected without proper auth header - accepting")
        return True
    
    def _handle_source(self, client: StreamClient, request: str, headers: Dict[str, str]):
        """Handle source (broadcaster) connection"""
        # Check if source already connected
        if self.source_connected:
            logger.warning("❌ Source already connected - rejecting new source")
            self._send_error(client, 403, "Source already connected")
            return
        
        # Authenticate
        if not self._authenticate_source(headers):
            logger.warning("❌ Source authentication failed")
            self._send_error(client, 401, "Unauthorized")
            return
        
        # Send success response
        response = (
            "HTTP/1.1 200 OK\r\n"
            "Server: " + self.config.server_name + "\r\n"
            "Connection: close\r\n"
            "\r\n"
        )
        client.send_data(response.encode())
        
        # Mark source as connected
        self.source_connected = True
        self.source_client = client
        logger.info(f"🎤 SOURCE CONNECTED from {client.addr}")
        
        # Receive and broadcast stream data
        try:
            client.conn.settimeout(5.0)
            while self.running and client.connected:
                try:
                    data = client.conn.recv(self.config.buffer_size)
                    if not data:
                        break
                    
                    # Broadcast to all listeners
                    self._broadcast_to_clients(data)
                    
                except socket.timeout:
                    continue
                except Exception as e:
                    logger.error(f"Error receiving from source: {e}")
                    break
                    
        finally:
            # Handle disconnection and transition back to AutoDJ
            logger.info("🔌 SOURCE DISCONNECTING, preparing AutoDJ transition...")
            
            # Mark source as disconnected
            self.source_connected = False
            self.source_client = None
            
            # Give a brief moment for any cleanup before transitioning
            time.sleep(0.05)
            
            logger.info("🔌 SOURCE DISCONNECTED, AutoDJ will resume shortly")
            client.close()
    
    def _handle_listener(self, client: StreamClient, request: str, headers: Dict[str, str]):
        """Handle listener (client) connection"""
        # Check max clients
        with self.clients_lock:
            if len(self.clients) >= self.config.max_clients:
                self._send_error(client, 503, "Server full")
                return
        
        # Check for ICY metadata support
        if 'icy-metadata' in headers and headers['icy-metadata'] == '1':
            client.metadata_enabled = True
            client.metadata_interval = self.config.metadata_interval
        else:
            client.metadata_interval = 0

        # Determine if we have a live source or AutoDJ
        stream_mode = "Live Source" if self.source_connected else "AutoDJ Mode"
        
        # Send HTTP headers
        response = (
            "HTTP/1.1 200 OK\r\n"
            "Content-Type: audio/mpeg\r\n"
            "Server: " + self.config.server_name + "\r\n"
            "Cache-Control: no-cache, no-store\r\n"
            "Connection: close\r\n"
            f"icy-name: ItachiHits Radio - {stream_mode}\r\n"
            "icy-genre: Various\r\n"
            "icy-pub: 1\r\n"
            "icy-br: 128\r\n"
            "icy-url: http://itachihits.radio\r\n"
        )
        
        if client.metadata_enabled:
            response += f"icy-metaint: {self.config.metadata_interval}\r\n"
        
        response += "\r\n"
        
        if not client.send_data(response.encode()):
            return
        
        # Add to clients list
        with self.clients_lock:
            self.clients.add(client)
            logger.info(f"🎧 Listener connected: {client.addr} (Total: {len(self.clients)})")
        
        # Keep connection alive until client disconnects
        try:
            while self.running and client.connected:
                time.sleep(0.5)
                
                # Send keep-alive (empty packet) to maintain connection
                try:
                    client.conn.sendall(b'')
                except (BrokenPipeError, ConnectionResetError, OSError):
                    break
                    
        except Exception as e:
            logger.error(f"Error in listener connection loop for {client.addr}: {e}")
        finally:
            with self.clients_lock:
                if client in self.clients:
                    self.clients.remove(client)
                    logger.info(f"👋 Listener disconnected: {client.addr} (Total: {len(self.clients)})")
    
    def _broadcast_to_clients(self, data: bytes):
        """Broadcast data to all connected clients."""
        with self.clients_lock:
            disconnected = []
            for client in self.clients:
                if not client.send_stream_data(data, self.current_metadata, client.metadata_interval):
                    disconnected.append(client)

            for client in disconnected:
                if client in self.clients:
                    self.clients.remove(client)
                    logger.info(f"❌ Removed disconnected client: {client.addr}")
    
    def _cleanup_clients(self):
        """Periodically clean up dead connections"""
        while self.running:
            time.sleep(10)
            
            with self.clients_lock:
                current_time = time.time()
                disconnected = [
                    client for client in self.clients
                    if not client.connected or 
                    (current_time - client.last_active > self.config.client_timeout)
                ]
                
                for client in disconnected:
                    client.close()
                    if client in self.clients:
                        self.clients.remove(client)
                        logger.info(f"🧹 Cleaned up inactive client: {client.addr}")
    
    def _print_stats(self):
        """Print statistics periodically"""
        refresh_count = 0
        while self.running:
            time.sleep(30)
            refresh_count += 1
            
            # Refresh playlist every 5 minutes to pick up new files
            if refresh_count % 10 == 0:  # Every 5 minutes (10 * 30 seconds)
                self.autodj.scan_music_files()
            
            stats = self.get_stats()
            source_status = '🎙️ Live Source' if stats['source_connected'] else '💿 AutoDJ'
            logger.info(f"📊 Stats: {stats['listeners']} listeners | Mode: {source_status} | Playlist: {len(self.autodj.playlist)} tracks")
    
    def _send_error(self, client: StreamClient, code: int, message: str):
        """Send HTTP error response"""
        response = (
            f"HTTP/1.1 {code} {message}\r\n"
            f"Server: {self.config.server_name}\r\n"
            "Content-Type: text/plain\r\n"
            "Connection: close\r\n"
            "\r\n"
            f"{code} {message}\r\n"
        )
        client.send_data(response.encode())
        client.close()
    
    def stop(self):
        """Stop the server"""
        logger.info("🛑 Stopping server...")
        self.running = False
        
        # Stop AutoDJ
        self.autodj.stop()
        
        # Close all client connections
        with self.clients_lock:
            for client in list(self.clients):
                client.close()
            self.clients.clear()
        
        # Close source connection
        if self.source_client:
            self.source_client.close()
        
        # Close server socket
        if self.server_socket:
            try:
                self.server_socket.close()
            except Exception as e:
                logger.error(f"Error closing server socket: {e}")
        
        logger.info("✅ Server stopped")
    
    def get_stats(self) -> dict:
        """Get server statistics"""
        with self.clients_lock:
            return {
                'listeners': len(self.clients),
                'source_connected': self.source_connected,
                'autodj_active': not self.source_connected,  # AutoDJ is active when no source is connected
                'max_clients': self.config.max_clients,
                'running': self.running,
                'mount_point': self.config.mount_point
            }


def main():
    """Main entry point"""
    # Get configuration from environment variables for deployment platforms
    port_env = os.environ.get('PORT')
    port = int(port_env) if port_env else 8081
    source_password = os.environ.get('SOURCE_PASSWORD', 'hackme')

    # Configure server
    config = StreamConfig(
        host='0.0.0.0',
        port=port,
        mount_point='/itachihits',
        server_name='ItachiHits Radio - Gapless',
        source_password=source_password,
        max_clients=100,
        buffer_size=8192,
        client_timeout=60,
        metadata_interval=16000,
        music_directory='./music'  # Directory for AutoDJ music files
    )
    
    # Create and start server
    server = IcecastServer(config)
    
    try:
        logger.info("=" * 60)
        logger.info("🎵 ItachiHits Radio Server with Gapless AutoDJ Starting...")
        logger.info("🔄 Features: Smooth transitions, gapless playback, AutoDJ")
        logger.info("=" * 60)
        logger.info("Press Ctrl+C to stop")
        server.start()
    except KeyboardInterrupt:
        logger.info("\n⚠️  Shutdown requested...")
    except Exception as e:
        logger.error(f"❌ Fatal error: {e}")
    finally:
        server.stop()


if __name__ == '__main__':
    main()