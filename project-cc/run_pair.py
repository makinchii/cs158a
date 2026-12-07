#!/usr/bin/env python3
"""E3/E4 paired trials using the dumbbell.py network API.

Examples: sudo python3 run_pair.py --exp e3 --delay1 40ms
          sudo python3 run_pair.py --exp e4 --buf 0.1
"""
import argparse
from contextlib import ExitStack
from datetime import datetime, timezone
import gzip
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import signal
import subprocess
import sys
import threading
import time

IPS = ('10.0.0.101', '10.0.0.102')
E3_ALGOS = ('reno', 'cubic')
ROOT = Path(__file__).resolve().parent
WORKER = ROOT / 'cc_pair_worker.py'


def delay_ms(text):
    for unit, factor in (('us', .001), ('ms', 1), ('s', 1000)):
        if text.endswith(unit):
            value = float(text[:-len(unit)]) * factor
            if math.isfinite(value) and value > 0:
                return value
            break
    raise ValueError('delay must be positive and have a unit: us, ms or s')


def parse_args(argv=None):
    # Mirror the public network options so --plan/--help also work on Windows.
    # start_network receives the same Namespace as the original parser.
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--exp', choices=['e3', 'e4'], required=True)
    p.add_argument('--bw', type=float, default=50)
    p.add_argument('--delay', default='10ms')
    p.add_argument('--delay1')
    p.add_argument('--buf', type=float, default=1)
    p.add_argument('--loss', type=float, default=0)
    p.add_argument('--algos', nargs='+', choices=['reno', 'cubic', 'bbr'],
                   default=list(E3_ALGOS), help='E3 algorithms (default: reno cubic)')
    p.add_argument('--trials', type=int, default=5)
    p.add_argument('--duration', type=int, default=60,
                   help='seconds per flow (>=30); use 60 for submission')
    p.add_argument('--out', type=Path)
    p.add_argument('--vm', default='unspecified; describe VM in the README')
    p.add_argument('--host-note', default='host CPU/load not recorded by user')
    p.add_argument('--plan', action='store_true')
    a = p.parse_args(argv)
    try:
        d0 = delay_ms(a.delay)
        if a.exp == 'e3' and a.delay1 is None:
            a.delay1 = '40ms'
        d1 = delay_ms(a.delay1 or a.delay)
        if not math.isfinite(a.bw) or not 10 <= a.bw <= 100:
            raise ValueError('--bw must be between 10 and 100 Mbps')
        if a.trials < 1 or a.duration < 30:
            raise ValueError('--trials must be positive; --duration must be >=30')
        if a.loss != 0:
            raise ValueError('E3/E4 require --loss 0')
        if a.exp == 'e3' and (a.buf != 1 or d1 <= d0):
            raise ValueError('E3 requires --buf 1 and --delay1 greater than --delay')
        if a.exp == 'e4' and (a.buf not in (.1, 1, 4) or d1 != d0):
            raise ValueError('E4 requires --buf 0.1, 1 or 4 and equal sender delays')
        if len(set(a.algos)) != len(a.algos):
            raise ValueError('duplicate algorithms')
    except ValueError as e:
        p.error(str(e))
    a.out = (a.out or ROOT / 'data' / a.exp).resolve()
    return a


def trial_plan(a):
    """Names and algorithm assignments are independently testable offline."""
    setting = f'd{delay_ms(a.delay1):g}' if a.exp == 'e3' else f'b{a.buf:g}'
    pairs = [(x, x) for x in a.algos] if a.exp == 'e3' else [('bbr', 'cubic')]
    return [dict(trial=t, algos=pair, bases=[
        str(a.out / f'{a.exp}_{setting}_{algo}_t{t}_snd{i}')
        for i, algo in enumerate(pair)])
        for t in range(1, a.trials + 1) for pair in pairs]


def sender_process(host, command, **streams):
    # Host.popen defaults to mnexec -da. Its -d may fork when Python has
    # already created a session. Attach only: Popen must track the worker PID.
    return host.popen(command, mncmd=['mnexec', '-a', str(host.pid)],
                      start_new_session=True, **streams)


def terminate(proc):
    if proc.poll() is None:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
            proc.wait(timeout=4)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait(timeout=4)
        except ProcessLookupError:
            proc.wait(timeout=4)


def run_trial(hosts, item, duration):
    """Start samplers first; barrier-start clients; wait for BOTH; save evidence."""
    bases = [Path(x) for x in item['bases']]
    meta_path = Path(str(bases[0]) + '_pair_meta.json')
    meta = dict(status='running', clock='monotonic', duration=duration,
                trial=item['trial'], algorithms=list(item['algos']),
                started_utc=datetime.now(timezone.utc).isoformat())
    procs, samplers, clients = [], [], []
    ready = [Path(str(b) + '_ready.json') for b in bases]
    launched = [Path(str(b) + '_launch.json') for b in bases]
    meta_path.write_text(json.dumps(meta, indent=2) + '\n')
    try:
        with ExitStack() as stack:
            for host, ip, b, r in zip(hosts, IPS, bases, ready):
                out = stack.enter_context(open(str(b) + '_ss.txt', 'w'))
                err = stack.enter_context(open(str(b) + '_sampler.log', 'w'))
                proc = sender_process(host, [sys.executable, '-u', str(WORKER), 'sample', ip, str(r)],
                                  stdout=out, stderr=err)
                procs.append(proc)
                samplers.append(proc)
            deadline = time.monotonic() + 8
            while not all(r.exists() for r in ready):
                if any(p.poll() is not None for p in samplers):
                    raise RuntimeError('sampler exited: inspect *_sampler.log')
                if time.monotonic() > deadline:
                    raise RuntimeError('samplers did not become ready within 8 s')
                time.sleep(.02)
            start_at = time.monotonic() + .5
            for host, ip, algo, b, launch in zip(hosts, IPS, item['algos'], bases, launched):
                log = stack.enter_context(open(str(b) + '_client.log', 'w'))
                proc = sender_process(host, [sys.executable, str(WORKER), 'client', ip, algo,
                                  str(launch), str(b) + '.json', str(duration), str(start_at)],
                                  stdout=log, stderr=subprocess.STDOUT)
                procs.append(proc)
                clients.append(proc)
            deadline = time.monotonic() + duration + 20
            while any(p.poll() is None for p in clients):
                if any(p.poll() not in (None, 0) for p in clients):
                    raise RuntimeError('iperf3 failed: inspect *_client.log and JSON error')
                if any(p.poll() is not None for p in samplers):
                    raise RuntimeError('sampler stopped during a flow')
                if time.monotonic() > deadline:
                    raise RuntimeError('iperf3 exceeded its duration + 20 s timeout')
                time.sleep(.1)
            if any(p.returncode != 0 for p in clients):
                raise RuntimeError('iperf3 returned a nonzero exit status')
            meta['launches'] = [json.loads(p.read_text()) for p in launched]
            meta['launch_skew_s'] = abs(meta['launches'][0]['monotonic'] -
                                        meta['launches'][1]['monotonic'])
            if meta['launch_skew_s'] > .1:
                raise RuntimeError('client launch skew exceeded 0.1 s; rerun on a quiet host')
            # Retain the trailing five seconds and finish samplers before compression.
            time.sleep(5)
            for proc in samplers:
                if proc.poll() is not None:
                    raise RuntimeError('sampler exited unexpectedly')
                # Let ss finish its current sample before closing the file.
                proc.terminate()
                if proc.wait(timeout=5) != 0:
                    raise RuntimeError('sampler failed to stop cleanly; inspect *_sampler.log')
        for b in bases:
            raw = Path(str(b) + '_ss.txt')
            with raw.open('rb') as src, gzip.open(str(raw) + '.gz', 'wb') as dst:
                shutil.copyfileobj(src, dst)
            raw.unlink()
            report = json.loads(Path(str(b) + '.json').read_text())
            if 'error' in report or not report.get('intervals'):
                raise RuntimeError(f'invalid iperf3 report: {b}')
        meta['status'] = 'complete'
    except BaseException as e:
        meta.update(status='failed', error=str(e))
        raise
    finally:
        for proc in procs:
            terminate(proc)
        meta_path.write_text(json.dumps(meta, indent=2) + '\n')
        for p in ready + launched:
            p.unlink(missing_ok=True)


def check_bottleneck(description, expected_packets, interface):
    """TCLink shapes egress with HTB and a netem queue on both switch ports."""
    has_htb = re.search(r'^qdisc htb .*?\broot\b', description, re.MULTILINE)
    limit = re.search(r'^qdisc netem [^\n]*?\blimit (\d+)\b', description, re.MULTILINE)
    if not has_htb or not limit or int(limit[1]) != expected_packets:
        raise RuntimeError(f'{interface}: expected HTB and netem limit {expected_packets}; '
                           'inspect the saved validation log before collecting trials')


def cpu_counts():
    rows = {}
    for line in Path('/proc/stat').read_text().splitlines():
        fields = line.split()
        if fields and fields[0].startswith('cpu'):
            values = list(map(int, fields[1:9]))  # exclude guest (already in user)
            rows[fields[0]] = (sum(values), values[3] + values[4])
    return rows


def record_cpu(path, stop):
    """Per-core VM load evidence. Windows host load must ALSO be checked."""
    previous = cpu_counts()
    with path.open('w') as f:
        while not stop.wait(1):
            current = cpu_counts()
            busy = {}
            for key in current.keys() & previous.keys():
                total = current[key][0] - previous[key][0]
                idle = current[key][1] - previous[key][1]
                busy[key] = 100 * (1 - idle / total) if total else 0
            f.write(json.dumps({'monotonic': time.monotonic(), 'busy_percent': busy}) + '\n')
            f.flush()
            previous = current


def main(argv=None):
    a = parse_args(argv)
    plan = trial_plan(a)
    if a.plan:
        print(json.dumps(plan, indent=2))
        return
    if not hasattr(os, 'geteuid') or os.geteuid() != 0:
        raise RuntimeError('Run inside Linux: sudo python3 run_pair.py ...')
    for tool in ('iperf3', 'ss', 'tc', 'ethtool', 'ovs-vsctl'):
        if not shutil.which(tool):
            raise RuntimeError(f'missing {tool}; see E3_E4_GUIDE.md setup')
    available = Path('/proc/sys/net/ipv4/tcp_available_congestion_control').read_text().split()
    needed = {x for item in plan for x in item['algos']}
    if not needed.issubset(available):
        raise RuntimeError(f'need algorithms {needed}; available {available}; sudo modprobe tcp_bbr')
    # Refuse existing outputs: no silent appending, deletion or mixed reruns.
    for item in plan:
        for base in item['bases']:
            if list(a.out.glob(Path(base).name + '*')):
                raise RuntimeError(f'output already exists for {base}; use a fresh --out directory')
    setting = f'd{delay_ms(a.delay1):g}' if a.exp == 'e3' else f'b{a.buf:g}'
    prefix = a.out / f'{a.exp}_{setting}'
    if Path(str(prefix) + '_environment.json').exists():
        raise RuntimeError('this setting already has an environment record; use a fresh --out '
                           'directory to avoid mixing configurations or partial reruns')
    from mininet.log import setLogLevel
    from dumbbell import MTU, start_network, stop_network
    setLogLevel('warning')
    a.out.mkdir(parents=True, exist_ok=True)
    manifest = {'created_utc': datetime.now(timezone.utc).isoformat(),
                'kernel': platform.release(), 'platform': platform.platform(),
                'cpu_cores': os.cpu_count(), 'python': sys.version,
                'vm': a.vm, 'host_note': a.host_note,
                'iperf_version': subprocess.check_output(['iperf3', '--version'], text=True),
                'options': {k: str(v) if isinstance(v, Path) else v for k, v in vars(a).items()},
                'plan': plan, 'clock': 'CLOCK_MONOTONIC seconds'}
    Path(str(prefix) + '_environment.json').write_text(json.dumps(manifest, indent=2) + '\n')
    net = None
    stop = threading.Event()
    monitor = None
    try:
        net = start_network(a)
        hosts = [net.get('snd0'), net.get('snd1')]
        # This is evidence of the actual qdisc and unloaded RTTs on THIS VM.
        with Path(str(prefix) + '_validation.txt').open('w') as f:
            base_rtt_s = 2 * delay_ms(a.delay) / 1000
            packets = max(1, round(a.buf * (a.bw * 1e6 * base_rtt_s / (8 * MTU))))
            for interface in ('s1-eth1', 's2-eth1'):
                result = subprocess.run(['tc', '-s', 'qdisc', 'show', 'dev', interface],
                                        capture_output=True, text=True, check=True)
                f.write(f'=== {interface} ===\n{result.stdout}\n')
                check_bottleneck(result.stdout, packets, interface)
            for host, ip in zip(hosts, IPS):
                f.write(f'=== {host.name} unloaded ping ===\n')
                f.write(host.cmd(f'ping -c 11 -i 0.1 {ip}'))
        monitor = threading.Thread(target=record_cpu,
                                   args=(Path(str(prefix) + '_cpu.jsonl'), stop), daemon=True)
        monitor.start()
        for item in plan:
            print(f"*** Trial {item['trial']}: {' / '.join(item['algos'])}", flush=True)
            run_trial(hosts, item, a.duration)
    finally:
        stop.set()
        if monitor is not None:
            monitor.join(timeout=3)
        if net is not None:
            stop_network(net)
    print(f'Finished {len(plan)} paired trials in {a.out}')


if __name__ == '__main__':
    try:
        main()
    except (RuntimeError, OSError, ValueError, ImportError) as error:
        sys.exit(f'ERROR: {error}')
