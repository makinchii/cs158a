"""Readers for the two files every trial produces.

    <name>_ss.txt   sampler output: a timestamp line, then `ss -tin` output
                    (stored gzipped as <name>_ss.txt.gz; both are read)
    <name>.json     iperf3 report
"""
import gzip
import json
import re

import numpy as np

TIMESTAMP = re.compile(r'^\d+\.\d+$')
# Fields of the per-socket info line. `rtt:` is smoothed RTT / variance in ms.
FIELDS = {
    'cwnd': re.compile(r'\bcwnd:(\d+)'),
    'rtt': re.compile(r'\brtt:([\d.]+)/'),
    'ssthresh': re.compile(r'\bssthresh:(\d+)'),
    'bytes_acked': re.compile(r'\bbytes_acked:(\d+)'),
    'pacing_gain': re.compile(r'\bpacing_gain:([\d.]+)'),   # BBR only
    'busy': re.compile(r'\bbusy:(\d+)ms'),   # time spent sending, kernel clock
}
CLOCK_STEP_S = 0.1     # a wall-clock jump larger than this is a clock step

RTT_MIN = 0.0202       # s, measured with ping in Validation (--delay 10ms)
STEADY_S = 5           # statistics skip the first 5 s (slow start)


def read_ss(path):
    """Parse a sampler file into arrays keyed 't' (seconds since the first
    timestamp in the file) plus every name in FIELDS. A field the socket did
    not report (e.g. pacing_gain for Reno) is NaN.

    Each sample lists two sockets: iperf3's control connection and its data
    connection. Only the data connection is kept: the socket (identified by
    its local port) that reaches the largest bytes_acked in the file.

    The sampler stamps each sample with `date`, the wall clock. WSL steps
    that clock forward by about 0.45 s every minute or two to resync it with
    the host. A step is recognised by the socket's own `busy` timer, which
    the kernel keeps on its monotonic clock: the wall clock jumps while busy
    barely moves. Each step is subtracted from all later timestamps, and the
    number removed is returned as 'clock_steps'.
    """
    rows = {}              # local address:port -> [[t, field values...], ...]
    t0 = t = local = None
    opener = gzip.open if path.endswith('.gz') else open
    with opener(path, 'rt') as f:
        for line in f:
            line = line.strip()
            if TIMESTAMP.match(line):
                t = float(line)
                if t0 is None:
                    t0 = t
            elif 'cwnd:' in line:          # info line of the socket above it
                values = [float(m.group(1)) if (m := p.search(line)) else np.nan
                          for p in FIELDS.values()]
                rows.setdefault(local, []).append([t - t0] + values)
            elif len(parts := line.split()) > 3:   # "ESTAB 0 0 <local> <peer>"
                local = parts[3]

    acked = 1 + list(FIELDS).index('bytes_acked')
    data_rows = max(rows.values(), key=lambda r: np.nanmax([x[acked] for x in r]))
    data = dict(zip(['t'] + list(FIELDS), np.array(data_rows).T))

    dt, dbusy = np.diff(data['t']), np.diff(data['busy']) / 1e3
    step = np.where((dt > CLOCK_STEP_S) & (dt - dbusy > CLOCK_STEP_S), dt - dbusy, 0)
    data['t'][1:] -= np.cumsum(step)
    data['clock_steps'] = int(np.count_nonzero(step))
    return data


def read_iperf(path, skip_s=STEADY_S):
    """Summarise an iperf3 JSON report.

    Returns the steady-state throughput in Mbps (mean of the per-interval
    throughput, skipping intervals that start before skip_s: slow start) and
    the retransmission count for the whole flow.
    """
    with open(path) as f:
        report = json.load(f)
    rates = [i['sum']['bits_per_second'] for i in report['intervals']
             if i['sum']['start'] >= skip_s]
    return {'mbps': np.mean(rates) / 1e6,
            'retransmits': report['end']['sum_sent']['retransmits']}


def pm(values, fmt='.1f'):
    """Format mean ± sample standard deviation over the trials."""
    return f'{np.mean(values):{fmt}} ± {np.std(values, ddof=1):{fmt}}'
