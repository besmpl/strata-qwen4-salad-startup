#!/usr/bin/env python3
"""Rehydrate the pinned abliterated GGUF and launch the official Strata image."""
import asyncio
import hashlib
import os
from pathlib import Path
import signal
import socket
import urllib.request

REVISION = '5e585e106cf876e81129fb6cd7c66e44bda141e9'
BASE = 'https://huggingface.co/SC117/Qwen4-35B-A3B-abliterated-UD-GGUF/resolve/' + REVISION + '/UD-Q4_K_XL/'
SHARDS = (
    ('00001', 'aeb7f031efa5863aca942640c14a20c7d4f3402970ab72c33ddb4b94426cf511'),
    ('00002', '419b93856e79a6f2338160d98d3b6b75042c57786af92c3010405b7b808dc4b4'),
)
CHUNK = 4 * 1024 * 1024
ENTRYPOINT = '/opt/strata/entrypoint.sh'

def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(CHUNK), b''):
            h.update(block)
    return h.hexdigest()

def fetch(url, target, expected):
    if target.is_file() and digest(target) == expected:
        print('Verified existing', target.name, flush=True)
        return
    temp = target.with_name(target.name + '.partial')
    h = hashlib.sha256()
    try:
        with urllib.request.urlopen(url, timeout=120) as response, temp.open('wb') as out:
            for block in iter(lambda: response.read(CHUNK), b''):
                h.update(block)
                out.write(block)
        if h.hexdigest() != expected:
            raise ValueError('SHA-256 mismatch for ' + target.name)
        os.replace(temp, target)
    finally:
        temp.unlink(missing_ok=True)
    print('Downloaded and verified', target.name, flush=True)

async def copy_stream(reader, writer):
    while block := await reader.read(65536):
        writer.write(block)
        await writer.drain()
    writer.write_eof()

async def relay(reader, writer, port):
    upstream = None
    try:
        incoming, upstream = await asyncio.open_connection('127.0.0.1', port)
        async with asyncio.TaskGroup() as transfers:
            transfers.create_task(copy_stream(reader, upstream))
            transfers.create_task(copy_stream(incoming, writer))
    except* OSError:
        # A readiness probe before model startup, or a peer disconnected.
        pass
    finally:
        writer.close()
        if upstream is not None:
            upstream.close()

async def serve(port):
    async def accept(reader, writer):
        await relay(reader, writer, port)

    # asyncio's AF_INET6 listener is IPv6-only. The official entrypoint
    # can keep the same port for its IPv4 server and internal health checks.
    async with await asyncio.start_server(accept, '::', port, family=socket.AF_INET6):
        process = await asyncio.create_subprocess_exec(ENTRYPOINT, 'run')
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, lambda: process.returncode is None and process.terminate())
        print(f'Salad IPv6 relay listening on port {port}', flush=True)
        return await process.wait()

def main():
    key = os.environ.get('API_KEY', '')
    if len(key) < 16:
        raise SystemExit('Set a stable, secret API_KEY of at least 16 characters before starting.')
    root = Path('/data/custom-qwen4')
    root.mkdir(parents=True, exist_ok=True)
    for number, sha in SHARDS:
        suffix = number + '-of-00002.gguf'
        source = 'Qwen4-35B-A3B-abliterated-UD-Q4_K_XL-' + suffix
        target = root / ('Qwen4-35B-A3B-UD-Q4_K_XL-' + suffix)
        print('Preparing', source, flush=True)
        fetch(BASE + source, target, sha)
    port = int(os.environ.get('PORT', '8080'))
    os.environ.update(MODEL_PATH=str(root), FAMILY='qwen4-35b-a3b', MODEL='UD-Q4_K_XL',
                      CONTEXT='32768', PARALLEL='1', KV='int8', VISION='off',
                      DRAFTING='off', LOOP='off', PORT=str(port))
    return asyncio.run(serve(port))

if __name__ == '__main__':
    raise SystemExit(main())
