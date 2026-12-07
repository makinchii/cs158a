#!/usr/bin/env python3
"""Small processes executed INSIDE each Mininet sender by run_pair.py.

The sampler records CLOCK_MONOTONIC seconds, then unmodified ss -tin output.
Actual timestamps are retained; no assumed sampling period or busy-counter
clock correction is used. Both senders share the VM's monotonic clock.
"""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import time


def save_json(path, value):
    """Publish a complete readiness/launch record, never a partial JSON file."""
    path = Path(path)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(value) + '\n')
    temp.replace(path)


def sample(ip, ready):
    running = True

    def stop(_signum, _frame):
        nonlocal running
        running = False

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    print('# clock=monotonic; timestamp precedes each ss invocation', flush=True)
    # Run ss once before signalling readiness, so a missing/broken ss cannot
    # be mistaken for a working sampler. This first sample also preserves t0.
    first = True
    while running:
        stamp = time.monotonic()
        result = subprocess.run(['ss', '-tin', 'dst', ip + ':5201'],
                                capture_output=True, text=True, timeout=3)
        if result.returncode or result.stderr.strip():
            raise RuntimeError(result.stderr or 'ss failed')
        print(f'{stamp:.9f}\n{result.stdout}', end='', flush=True)
        if first:
            save_json(ready, {'clock': 'monotonic', 'first_sample': stamp})
            first = False
        # As in the handout, sleep AFTER ss. Actual periods include ss cost.
        time.sleep(0.01)


def client(ip, algo, duration, start_at, launch_file, logfile):
    # Both workers wait for the same deadline. The parent records actual
    # launch skew; scheduling and TCP handshakes still take finite time.
    while (left := start_at - time.monotonic()) > 0:
        time.sleep(min(left, 0.01))
    save_json(launch_file, {'monotonic': time.monotonic(),
                            'wall_time': time.time(), 'algorithm': algo})
    os.execvp('iperf3', ['iperf3', '-c', ip, '-C', algo, '-t', str(duration),
                         '-i', '0.5', '-J', '--logfile', logfile])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='mode', required=True)
    s = sub.add_parser('sample')
    s.add_argument('ip')
    s.add_argument('ready')
    c = sub.add_parser('client')
    for name in ('ip', 'algo', 'launch_file', 'logfile'):
        c.add_argument(name)
    c.add_argument('duration', type=int)
    c.add_argument('start_at', type=float)
    a = p.parse_args()
    if a.mode == 'sample':
        sample(a.ip, a.ready)
    else:
        client(a.ip, a.algo, a.duration, a.start_at, a.launch_file, a.logfile)


if __name__ == '__main__':
    main()
