"""Low-cost host admission/watchdog checks for the limited live trial."""
import asyncio
import logging
import os
from pathlib import Path
import shutil
import subprocess

GIB = 1024**3


def snapshot():
    memory = {}
    for line in Path('/proc/meminfo').read_text().splitlines():
        name, value, *_ = line.split()
        memory[name.rstrip(':')] = int(value)*1024
    io = 0.0
    for line in Path('/proc/pressure/io').read_text().splitlines():
        if line.startswith('full '):
            io = float(dict(item.split('=') for item in line.split()[1:])['avg10'])
    return {'available': memory['MemAvailable'], 'disk_free': shutil.disk_usage('/').free,
            'load': os.getloadavg()[0], 'io_full': io}


def busy_reason(state, admission=False):
    if state['available'] < (4 if admission else 3)*GIB:
        return 'Host memory headroom is low'
    if state['disk_free'] < 5*GIB:
        return 'Host disk headroom is low'
    if state['load'] > (6 if admission else 8):
        return 'Host CPU load is high'
    if state['io_full'] > (10 if admission else 25):
        return 'Host disk I/O pressure is high'
    return None


def gpu_available():
    try:
        result = subprocess.run(['nvidia-smi', '--query-gpu=memory.free',
                                 '--format=csv,noheader,nounits'],
                                capture_output=True, text=True, timeout=3)
        return result.returncode == 0 and int(result.stdout.splitlines()[0]) >= 2048
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
        return False


async def watchdog(on_pressure):
    """Stop expensive session work under pressure, preserving the lightweight HTTP UI."""
    consecutive=0;last_reason=None
    while True:
        await asyncio.sleep(5)
        try:
            state=snapshot();reason=busy_reason(state)
            consecutive=consecutive+1 if reason else 0
            urgent=state['available']<3*GIB or state['disk_free']<5*GIB
            actionable=reason if reason and (urgent or consecutive>=2) else None
        except (OSError,ValueError,KeyError):
            actionable='Host pressure monitor unavailable'
        if actionable:
            if actionable!=last_reason:
                logging.getLogger(__name__).warning('Media paused: %s',actionable)
            await on_pressure(actionable)
        last_reason=actionable
