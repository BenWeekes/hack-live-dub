"""Private native Agora subprocess and bounded timestamped media protocol."""
import asyncio
from contextlib import suppress
import json
import os
from pathlib import Path
import struct

HEADER = struct.Struct('<4sBBHqqIII')
MAX_PAYLOAD = 1280*720*3//2
MAGIC = b'LDM1'


def encode_packet(kind, data, capture_ms, present_ms, a, b):
    if kind not in (1, 2) or not 0 < len(data) <= MAX_PAYLOAD:
        raise ValueError('Invalid transport payload')
    return HEADER.pack(MAGIC, kind, 0, HEADER.size, capture_ms, present_ms, a, b, len(data))+data


async def read_packet(stream):
    header = await stream.readexactly(HEADER.size)
    magic, kind, flags, size, capture, present, a, b, length = HEADER.unpack(header)
    if magic != MAGIC or kind not in (1, 2) or flags or size != HEADER.size or not 0 < length <= MAX_PAYLOAD:
        raise ValueError('Invalid native media packet')
    return kind, capture, present, a, b, await stream.readexactly(length)


class AgoraTransport:
    def __init__(self, binary, directory, settings, library_dir):
        self.binary, self.directory = str(Path(binary).resolve()), Path(directory).resolve()
        self.settings = settings
        self.library_dir = str(Path(library_dir).resolve())
        self.process = self.media = self.pipe = self.log = None
        self._close_task = None
        self.failed = False
        self.issued_audio_samples = 0
        self.issued_video_frames = 0
        self.native_summary = None

    async def start(self):
        try:
            await self._start()
        except BaseException:
            await self.close()
            raise

    async def _start(self):
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(self.directory, 0o700)
        receive = self.settings['mode'] == 'subscribe'
        read_fd, write_fd = os.pipe()
        child_fd, parent_fd = (write_fd, read_fd) if receive else (read_fd, write_fd)
        config = dict(self.settings, media_fd=child_fd, directory=str(self.directory))
        path = self.directory/'private.json'
        fd = os.open(path, os.O_WRONLY|os.O_CREAT|os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w') as file:
            json.dump(config, file)
        self.log = (self.directory/'transport.log').open('wb')
        try:
            spawn = asyncio.create_task(asyncio.create_subprocess_exec(self.binary, '--config', str(path),
                pass_fds=(child_fd,), stdout=asyncio.subprocess.DEVNULL, stderr=self.log,
                cwd=self.directory,
                env=dict(os.environ, GOMAXPROCS='1',
                         LD_LIBRARY_PATH=self.library_dir+':'+os.environ.get('LD_LIBRARY_PATH', ''))))
            try:
                self.process = await asyncio.shield(spawn)
            except asyncio.CancelledError:
                self.process = await spawn
                raise
        except BaseException:
            os.close(parent_fd)
            self.log.close()
            raise
        finally:
            os.close(child_fd)
        loop = asyncio.get_running_loop()
        self.pipe = os.fdopen(parent_fd, 'rb' if receive else 'wb', buffering=0)
        if receive:
            reader = asyncio.StreamReader(limit=MAX_PAYLOAD+HEADER.size)
            protocol = asyncio.StreamReaderProtocol(reader)
            transport, _ = await loop.connect_read_pipe(lambda: protocol, self.pipe)
            self.media, self._io_transport = reader, transport
        else:
            protocol = asyncio.streams.FlowControlMixin(loop=loop)
            transport, _ = await loop.connect_write_pipe(lambda: protocol, self.pipe)
            self.media = asyncio.StreamWriter(transport, protocol, None, loop)
            self._io_transport = transport
        for _ in range(200):
            await asyncio.sleep(.1)
            if self.process.returncode is not None:
                raise RuntimeError('Native RTC process exited; inspect private transport log')
            if b'ready mode=' in (self.directory/'transport.log').read_bytes():
                path.unlink(missing_ok=True)
                return
        raise TimeoutError('Native RTC startup timeout')

    async def send(self, kind, data, capture_ms, present_ms, a, b):
        if self.failed or self._close_task is not None:
            raise RuntimeError('Transport is closed; ambiguous sends must not be retried')
        if capture_ms < 0 or present_ms < 0 or capture_ms != present_ms:
            raise ValueError('SDK handoff must use one presentation clock for audio/video')
        self.media.write(encode_packet(kind, data, capture_ms, present_ms, a, b))
        try:
            await asyncio.wait_for(self.media.drain(), 3)
        except BaseException:
            self.failed = True
            await self.close()
            raise
        if kind == 1:
            self.issued_audio_samples += len(data)//2
        else:
            self.issued_video_frames += 1

    async def receive(self):
        return await read_packet(self.media)

    async def close(self):
        if self._close_task is None:
            self._close_task = asyncio.create_task(self._close())
        try:
            await asyncio.shield(self._close_task)
        except asyncio.CancelledError:
            await self._close_task
            raise

    async def _close(self):
        try:
            if self.process and self.process.returncode is None:
                with suppress(ProcessLookupError):
                    self.process.terminate()
            if getattr(self, '_io_transport', None) is not None:
                self._io_transport.close()
            elif self.pipe is not None:
                self.pipe.close()
            if self.process and self.process.returncode is None:
                try:
                    await asyncio.wait_for(self.process.wait(), 8)
                except asyncio.TimeoutError:
                    self.process.kill()
                    await self.process.wait()
        finally:
            if self.process and self.process.returncode is None:
                with suppress(ProcessLookupError):
                    self.process.kill()
            if self.log:
                self.log.close()
            (self.directory/'private.json').unlink(missing_ok=True)
            self._summary()

    def _summary(self):
        path=self.directory/'transport.log'
        if path.is_file():
            for line in path.read_text(errors='replace').splitlines():
                if line.startswith('accepted '):
                    with suppress(json.JSONDecodeError):
                        self.native_summary=json.loads(line[len('accepted '):])
        return self.native_summary

    async def finish(self):
        """EOF + bounded SDK drain; require actual native handoff acknowledgements."""
        if self.settings['mode'] != 'publish' or self.failed:
            raise RuntimeError('Only a healthy publisher can finish')
        try:
            await asyncio.wait_for(self.media.drain(),3)
            self.media.write_eof()
            await asyncio.wait_for(self.process.wait(),8)
            summary=self._summary()
            if (self.process.returncode != 0 or not summary or not summary['clean'] or
                    summary['accepted_audio_samples'] != self.issued_audio_samples or
                    summary['video_frames'] != self.issued_video_frames):
                raise RuntimeError('Native SDK handoff acknowledgement mismatch')
            return summary
        except BaseException:
            self.failed=True
            await self.close()
            raise
