"""Shared E3/E4 readers, validation and statistics

Units: throughput Mbps, timestamps seconds, ss RTT milliseconds; sample standard deviation across trials uses ddof=1.
"""
import csv
import gzip
import json
from pathlib import Path
import re

import numpy as np

from ccdata import FIELDS, TIMESTAMP, pm

ROOT = Path(__file__).resolve().parent
INTERVAL_S = .5
WINDOW_N = 10
STEADY_S = 5
TIME_TOL = .10


def load_json(path):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError) as e:
        raise ValueError(f'{path}: cannot read one valid JSON object: {e}') from e


def read_intervals(path, algorithm=None, sender=None, duration=60):
    """Return the RECORDED interval starts/ends/rates; reject incomplete flows."""
    d = load_json(path)
    if 'error' in d:
        raise ValueError(f'{path}: iperf3 error: {d["error"]}')
    try:
        intervals = [x['sum'] for x in d['intervals']]
        arrays = {key: np.array([x[key] for x in intervals], dtype=float)
                  for key in ('start', 'end', 'bits_per_second')}
        retransmits = d['end']['sum_sent']['retransmits']
        actual_algo = d['end']['sender_tcp_congestion']
        remote = d['start']['connected'][0]['remote_host']
        test = d['start']['test_start']
    except (KeyError, IndexError, TypeError) as e:
        raise ValueError(f'{path}: incomplete/unsupported iperf3 sender JSON ({e})') from e
    if algorithm and actual_algo != algorithm:
        raise ValueError(f'{path}: expected {algorithm}, reported {actual_algo}')
    if sender is not None and remote != f'10.0.0.{101 + sender}':
        raise ValueError(f'{path}: wrong destination {remote} for snd{sender}')
    if test.get('num_streams') != 1 or test.get('reverse', 0) or test.get('omit', 0):
        raise ValueError(f'{path}: require one forward stream with no --omit')
    n = int(round(duration / INTERVAL_S))
    if len(intervals) != n or abs(test['duration'] - duration) > TIME_TOL:
        raise ValueError(f'{path}: expected {duration} s and {n} intervals, got {len(intervals)}')
    if not all(np.all(np.isfinite(v)) for v in arrays.values()):
        raise ValueError(f'{path}: non-finite interval data')
    start, end, rate = (arrays[k] for k in ('start', 'end', 'bits_per_second'))
    if (np.any(rate < 0) or np.any(abs((end - start) - INTERVAL_S) > TIME_TOL)
            or abs(start[0]) > TIME_TOL or abs(end[-1] - duration) > TIME_TOL
            or np.any(abs(start - np.arange(n)*INTERVAL_S) > TIME_TOL)
            or np.any(abs(end - np.arange(1, n+1)*INTERVAL_S) > TIME_TOL)
            or np.any(abs(start[1:] - end[:-1]) > .01)):
        raise ValueError(f'{path}: gaps, truncated duration, negative rates or irregular 0.5 s intervals')
    if any(x.get('omitted', False) for x in intervals):
        raise ValueError(f'{path}: omitted intervals are not part of this protocol')
    rates = rate / 1e6
    steady = start >= STEADY_S   # exact handout rule; no rounding to include startup
    if not np.any(steady):
        raise ValueError(f'{path}: no steady-state intervals')
    return dict(start=start, end=end, mbps=rates,
                x=float(np.mean(rates[steady])), retransmits=retransmits,
                synthetic=bool(d.get('_synthetic_test_fixture', False)))


def read_pair_ss(path):
    """Select ONE socket by its largest lifetime bytes_acked, never per-sample.

    Reuse ccdata's field definitions, but retain recorded timestamps without
    inferring clock jumps from busy. In contended flows busy can stop for real.
    This runner avoids wall-clock steps by recording monotonic timestamps.
    Handout-style epoch timestamps can also be read (gaps are exposed).
    """
    rows = {}
    stamp = first = local = None
    opener = gzip.open if str(path).endswith('.gz') else open
    with opener(path, 'rt') as f:
        for line in f:
            line = line.strip()
            if TIMESTAMP.fullmatch(line):
                stamp = float(line)
                if first is None:
                    first = stamp
                local = None
            elif 'cwnd:' in line and stamp is not None and local is not None:
                values = {key: float(m.group(1)) if (m := pattern.search(line)) else np.nan
                          for key, pattern in FIELDS.items()}
                rows.setdefault(local, []).append(dict(absolute_t=stamp, **values))
            else:
                parts = line.split()
                if len(parts) >= 5 and parts[0] in ('ESTAB', 'SYN-SENT', 'FIN-WAIT-1',
                                                    'FIN-WAIT-2', 'CLOSE-WAIT', 'LAST-ACK'):
                    local = parts[3]
    def largest_ack(items):
        return max((x['bytes_acked'] for x in items if np.isfinite(x['bytes_acked'])), default=-1)
    if not rows or max(map(largest_ack, rows.values())) <= 0:
        raise ValueError(f'{path}: no acknowledged TCP data socket')
    local, records = max(rows.items(), key=lambda kv: largest_ack(kv[1]))
    data = {k: np.array([r[k] for r in records]) for k in records[0]}
    data['t'] = data['absolute_t'] - first
    if len(data['t']) < 2 or np.any(np.diff(data['t']) <= 0):
        raise ValueError(f'{path}: insufficient or non-increasing sample timestamps')
    data['socket'] = local
    return data


def ss_file(base):
    matches = [p for suffix in ('_ss.txt.gz', '_ss.txt')
               if (p := Path(str(base) + suffix)).is_file()]
    if len(matches) != 1:
        raise ValueError(f'{base}: expected exactly one _ss.txt.gz or _ss.txt, found {len(matches)}')
    return matches[0]


def jain(x0, x1):
    """Undefined when both rates are zero; do not report false perfect fairness."""
    x0, x1 = np.asarray(x0, dtype=float), np.asarray(x1, dtype=float)
    if np.any(x0 < 0) or np.any(x1 < 0):
        raise ValueError('Jain rates must be nonnegative')
    denom = 2 * (x0 ** 2 + x1 ** 2)
    return np.divide((x0 + x1) ** 2, denom,
                     out=np.full(np.broadcast(x0, x1).shape, np.nan), where=denom > 0)


def sliding_jain(flow0, flow1):
    """Jain of the two 5 s MEAN rates, not the mean of interval Jain indices.

    Pair corresponding recorded 0.5 s intervals after checking boundaries.
    Starts are approximately simultaneous, as in the handout. A launch-time
    barrier reduces skew but cannot remove TCP handshake/setup differences.
    """
    if len(flow0['start']) != len(flow1['start']):
        raise ValueError('paired flows have different interval counts')
    for key in ('start', 'end'):
        if np.max(abs(flow0[key] - flow1[key])) > TIME_TOL:
            raise ValueError('paired interval boundaries differ by >0.1 s')
    kernel = np.ones(WINDOW_N) / WINDOW_N
    means = [np.convolve(f['mbps'], kernel, mode='valid') for f in (flow0, flow1)]
    times = (flow0['end'][WINDOW_N-1:] + flow1['end'][WINDOW_N-1:]) / 2
    return times, jain(*means)


def check_trial_ids(directory, exp, setting, algos, trials):
    """Fail on extra/missing JSON trials instead of silently pooling reruns."""
    directory = Path(directory)
    for sender, algo in enumerate(algos):
        stem = f'{exp}_{setting}_{algo}_t'
        regex = re.compile(re.escape(stem) + r'(\d+)' + f'_snd{sender}\\.json$')
        found = {int(m[1]) for p in directory.glob(stem + f'*_snd{sender}.json')
                 if (m := regex.fullmatch(p.name))}
        expected = set(range(1, trials + 1))
        if found != expected:
            raise ValueError(f'{exp}/{setting}/{algo}/snd{sender}: need trials {sorted(expected)}, '
                             f'found {sorted(found)} in {directory}')


def validate_manifests(a, exp, settings):
    """Catch mixed capacities/durations and mislabeled settings when evidence exists."""
    from run_pair import delay_ms
    controls = []
    for setting in settings:
        path = a.data / f'{exp}_{setting}_environment.json'
        if not path.exists():
            continue   # handout-style manual data is allowed, with report warnings
        m = load_json(path)
        o = m['options']
        d0, d1 = delay_ms(o['delay']), delay_ms(o['delay1'] or o['delay'])
        if o['duration'] != a.duration or o['trials'] != a.trials or o['loss'] != 0:
            raise ValueError(f'{path}: duration/trials/loss differs from analysis protocol')
        if exp == 'e3':
            if o['buf'] != 1 or d1 <= d0 or not np.isclose(d1, float(setting[1:])):
                raise ValueError(f'{path}: E3 buffer/RTT options disagree with file names')
            if not set(a.algos).issubset(o['algos']):
                raise ValueError(f'{path}: algorithm set disagrees with requested analysis')
        elif o['buf'] != float(setting[1:]) or d0 != d1:
            raise ValueError(f'{path}: E4 buffer/equal-RTT options disagree with file names')
        controls.append((o['bw'], d0, o['duration'], m['kernel'], m['cpu_cores'], m['vm']))
    if controls and any(x != controls[0] for x in controls):
        raise ValueError('mixed capacity, base delay or VM environment across settings; '
                         'rerun under one controlled environment')


def load_pair(directory, exp, setting, algos, trial, duration=60):
    bases = [Path(directory) / f'{exp}_{setting}_{a}_t{trial}_snd{i}'
             for i, a in enumerate(algos)]
    flows = [read_intervals(str(b) + '.json', a, i, duration)
             for i, (b, a) in enumerate(zip(bases, algos))]
    traces = [read_pair_ss(ss_file(b)) for b in bases]
    meta_path = Path(str(bases[0]) + '_pair_meta.json')
    meta = load_json(meta_path) if meta_path.exists() else None
    notes = []
    if meta:
        if (meta.get('status') != 'complete' or meta.get('algorithms') != list(algos)
                or meta.get('launch_skew_s', 1) > TIME_TOL
                or meta.get('duration') != duration or meta.get('trial') != trial):
            raise ValueError(f'{meta_path}: failed/inconsistent trial metadata')
    else:
        notes.append('No launch metadata: independently verify concurrent starts; RTT cutoff uses first sample.')
        # Older/manual reports still have coarse epoch start times. These can
        # reject grossly different starts, but cannot prove fine synchronization.
        starts = [load_json(str(b) + '.json').get('start', {}).get('timestamp', {}).get('timesecs')
                  for b in bases]
        if all(isinstance(t, (int, float)) for t in starts) and abs(starts[0] - starts[1]) > 1:
            raise ValueError(f'{bases[0]}: manual paired reports started more than 1 s apart')
    rtts = []
    diagnostics = {}
    for i, trace in enumerate(traces):
        if meta and meta.get('clock') == 'monotonic':
            t = trace['absolute_t'] - meta['launches'][i]['monotonic']
        else:
            t = trace['t']
        good = (t >= STEADY_S) & (t <= duration) & np.isfinite(trace['rtt']) & (trace['rtt'] > 0)
        if (np.count_nonzero(good) < 100 or t[good][0] > STEADY_S + 1
                or t[good][-1] < duration - 1):
            raise ValueError(f'{bases[i]}: inadequate steady-state RTT samples or truncated trace')
        rtts.append(float(np.mean(trace['rtt'][good])))
        gaps = np.diff(t[good])
        diagnostics[f'ss{i}_samples'] = int(np.count_nonzero(good))
        diagnostics[f'ss{i}_median_period_ms'] = float(np.median(gaps) * 1000)
        diagnostics[f'ss{i}_max_gap_ms'] = float(np.max(gaps) * 1000)
        if np.max(gaps) > .1:
            notes.append(f'snd{i}: sampler gap >100 ms; inspect VM scheduling/clock and rerun if affected.')
    x0, x1 = (f['x'] for f in flows)
    if x0 + x1 == 0:
        raise ValueError(f'{bases[0]}: both steady-state rates are zero; Jain is undefined')
    if exp == 'e3' and (x0 == 0 or x1 == 0):
        raise ValueError(f'{bases[0]}: zero steady throughput; investigate stalled E3 flow')
    times, fairness = (None, None)
    if exp == 'e3':
        times, fairness = sliding_jain(*flows)
        if np.any(~np.isfinite(fairness)):
            raise ValueError(f'{bases[0]}: both flows idle in a 5 s window (J undefined)')
    elif x0 == 0 or x1 == 0:
        notes.append(f'Trial {trial}: one flow had zero steady throughput; check for starvation.')
    row = dict(trial=trial, setting=setting, algo0=algos[0], algo1=algos[1],
               x0_mbps=x0, x1_mbps=x1, rtt0_ms=rtts[0], rtt1_ms=rtts[1],
               throughput_ratio=x0/x1 if x1 else None, rtt_ratio=rtts[1]/rtts[0],
               rtt_ratio_squared=(rtts[1]/rtts[0])**2,
               share0=x0/(x0+x1), share1=x1/(x0+x1), jain=float(jain(x0, x1)),
               retransmits0=flows[0]['retransmits'], retransmits1=flows[1]['retransmits'],
               **diagnostics)
    return dict(row=row, t=times, fairness=fairness, notes=notes,
                synthetic=any(f['synthetic'] for f in flows))


def mean_sd(items, key):
    values = np.array([x['row'][key] for x in items])
    return float(values.mean()), float(values.std(ddof=1)) if len(values) > 1 else 0.


def formatted(items, key, fmt='.3f'):
    values = [x['row'][key] for x in items]
    return pm(values, fmt) if len(values) > 1 else f'{values[0]:{fmt}} (one trial; no SD)'


def save_csv(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def evidence(directory, exp, settings):
    """Report real environment records and CPU evidence without inventing host facts."""
    lines = []
    for setting in settings:
        prefix = Path(directory) / f'{exp}_{setting}'
        manifest = Path(str(prefix) + '_environment.json')
        if manifest.exists():
            m = load_json(manifest)
            opts = m['options']
            lines.append(f"- `{setting}`: kernel `{m['kernel']}`, VM: {m['vm']}; "
                         f"{m['cpu_cores']} logical CPUs. C={opts['bw']:g} Mbps, "
                         f"delay={opts['delay']}, delay1={opts['delay1'] or opts['delay']}, "
                         f"loss={opts['loss']:g}%. Host note: {m['host_note']}.")
        else:
            lines.append(f'- `{setting}`: environment record absent; add the actual kernel, VM, CPU cores and capacity before submission.')
        cpu_path = Path(str(prefix) + '_cpu.jsonl')
        if cpu_path.exists():
            rows = [json.loads(line) for line in cpu_path.read_text().splitlines() if line.strip()]
            peak = max((v for r in rows for k, v in r['busy_percent'].items() if k != 'cpu'), default=0)
            lines.append(f'  VM CPU log: `{cpu_path.name}`. Inspect per-core load and Windows Task Manager; '
                         + ('a core reached 90% or more in at least one one-second sample.' if peak >= 90
                            else 'no core reached 90% in the recorded one-second samples.')
                         + ' Short spikes and Windows host descheduling can still escape this check.')
    return '\n'.join(lines)


def parser(exp):
    import argparse
    p = argparse.ArgumentParser(description=f'Validate/analyze {exp.upper()} paired measurements')
    p.add_argument('--data', type=Path, default=ROOT / 'data' / exp)
    p.add_argument('--plots', type=Path, default=ROOT / 'plots')
    p.add_argument('--results', type=Path, default=ROOT / 'results')
    p.add_argument('--report', type=Path, default=ROOT / f'{exp.upper()}_RESULTS.md')
    p.add_argument('--trials', type=int, default=5)
    p.add_argument('--duration', type=int, default=60)
    return p


def validate_analysis_args(p, a):
    if a.trials < 1 or a.duration < 30:
        p.error('--trials must be positive and --duration >=30')
    a.plots.mkdir(parents=True, exist_ok=True)
    a.results.mkdir(parents=True, exist_ok=True)
    a.report.parent.mkdir(parents=True, exist_ok=True)


def plot_reference(target, report):
    import os
    return Path(os.path.relpath(target, Path(report).parent)).as_posix()


def notes_text(groups):
    notes = sorted({note for group in groups for item in group for note in item['notes']})
    return '\n'.join('- ' + n for n in notes) if notes else 'No parser/sampling warnings detected. Review the raw validation and CPU logs as well.'
