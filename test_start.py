import asyncio
import hashlib
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('start', Path(__file__).with_name('start.py'))
start = importlib.util.module_from_spec(spec)
spec.loader.exec_module(start)

class DownloadTests(unittest.TestCase):
    def test_hash_and_reuse(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / 'source'; dst = Path(d) / 'model'
            src.write_bytes(b'correct')
            h = hashlib.sha256(b'correct').hexdigest()
            start.fetch(src.as_uri(), dst, h)
            self.assertEqual(dst.read_bytes(), b'correct')
            src.unlink()
            start.fetch(src.as_uri(), dst, h)
    def test_invalid_hash_preserves_old_file(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / 'source'; dst = Path(d) / 'model'
            src.write_bytes(b'bad'); dst.write_bytes(b'old')
            with self.assertRaises(ValueError):
                start.fetch(src.as_uri(), dst, '0' * 64)
            self.assertEqual(dst.read_bytes(), b'old')
            self.assertFalse(Path(str(dst) + '.partial').exists())
    def test_secret_required_before_download(self):
        with patch.dict(os.environ, {'API_KEY': ''}), patch.object(start, 'fetch') as fetch:
            with self.assertRaises(SystemExit): start.main()
            fetch.assert_not_called()
    def test_environment_and_entrypoint(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {'API_KEY':'x'*32}), \
             patch.object(start, 'fetch') as fetch, patch.object(start, 'serve', return_value=0) as serve, \
             patch.object(start, 'Path', return_value=Path(d)):
            start.main()
            self.assertEqual(fetch.call_count, 2)
            self.assertEqual(os.environ['MODEL'], 'UD-Q4_K_XL')
            self.assertEqual(os.environ['FAMILY'], 'qwen4-35b-a3b')
            self.assertEqual(os.environ['VISION'], 'off')
            self.assertEqual(os.environ['LOOP'], 'off')
            serve.assert_awaited_once_with(int(os.environ['PORT']))

class RelayTests(unittest.IsolatedAsyncioTestCase):
    async def test_forward_between_ip_families_on_same_port(self):
        async def upstream(reader, writer):
            writer.write((await reader.read()).upper())
            await writer.drain()
            writer.close()
            await writer.wait_closed()

        async with await asyncio.start_server(upstream, '127.0.0.1', 0) as backend:
            port = backend.sockets[0].getsockname()[1]
            async def accept(reader, writer):
                await start.relay(reader, writer, port)
            async with await asyncio.start_server(accept, '::', port):
                reader, writer = await asyncio.open_connection('::1', port)
                try:
                    writer.write(b'relay me')
                    await writer.drain()
                    writer.write_eof()
                    self.assertEqual(await asyncio.wait_for(reader.read(), 2), b'RELAY ME')
                finally:
                    writer.close()
                    await writer.wait_closed()

if __name__ == '__main__': unittest.main()
