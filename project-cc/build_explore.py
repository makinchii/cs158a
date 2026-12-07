#!/usr/bin/env python3
"""Build explore.html, the interactive results page, from the raw data.

Usage (from this directory):
    python3 build_explore.py

Reads data/e1, e2, e4, e5 and e6 with the same functions the plot scripts
use, so the numbers on the page are the numbers in the README. Writes
explore.html: the page in explore_src.html with the data embedded, so the one
file opens offline in any browser. Takes a minute or two (it parses every
sampler file of E1, E2, E5 and E6).
"""
import glob
import json

import numpy as np

import plot_e1
import plot_e2
import plot_e5
from ccdata import RTT_MIN, STEADY_S, read_iperf, read_ss
from plot_e6 import CASES, START_S, trial_stats
from plotstyle import ALGOS

MARKER = '/*DATA*/'
C_PPS = 50e6 / (8 * 1514)          # link rate in full-size packets per second


def per_trial(values, digits=6):
    """One number per trial, rounded for embedding."""
    return [round(float(v), digits) for v in values]


def thin(d, key, lo, hi, step=1, digits=1):
    """Samples of d[key] with lo <= t <= hi, every step-th one, as two lists."""
    idx = np.flatnonzero((d['t'] >= lo) & (d['t'] <= hi) & ~np.isnan(d[key]))[::step]
    return np.round(d['t'][idx], 3).tolist(), np.round(d[key][idx], digits).tolist()


# ------------------------------------------------------------------ E6

TRACE_S = 3.2          # start-up traces keep every sample up to here
WHOLE_S = 30           # whole-flow traces stop here (E6 flows are 30 s)
E6_KEYS = {'CUBIC, HyStart on': 'on', 'CUBIC, HyStart off': 'off', 'Reno (from E1)': 'reno'}


def first_exit(d):
    """cwnd at which the flow left slow start: the first ssthresh the socket
    reports. HyStart and the first loss both set it."""
    seen = np.flatnonzero(~np.isnan(d['ssthresh']))
    return {'t': round(float(d['t'][seen[0]]), 3), 'cwnd': int(d['ssthresh'][seen[0]])}


def e6_trial(ss_path):
    d = read_ss(ss_path)
    stats = trial_stats(ss_path)
    start = d['t'] <= TRACE_S
    whole_t, whole_cwnd = thin(d, 'cwnd', 0, WHOLE_S, step=3, digits=0)
    return {
        't': np.round(d['t'][start], 3).tolist(),
        'cwnd': d['cwnd'][start].astype(int).tolist(),
        'rtt': np.round(d['rtt'][start], 1).tolist(),
        'whole_t': whole_t, 'whole_cwnd': whole_cwnd,
        'peak': int(stats['peak_cwnd']),
        'retransmits': int(stats['retransmits']),
        'mbps': round(float(stats['mbps']), 2),
        'exit': first_exit(d),
    }


def e6():
    cases = {}
    for label, (pattern, _) in CASES.items():
        cases[E6_KEYS[label]] = {'label': label,
                                 'trials': [e6_trial(f) for f in sorted(glob.glob(pattern))]}
    return {'cases': cases, 'start_s': START_S, 'bdp': round(C_PPS * RTT_MIN, 1),
            'buffer': 83, 'rtt_min_ms': RTT_MIN * 1e3}


# ------------------------------------------------------------------ E1

def e1():
    """Trial 1 of each algorithm as a trace, and the five-trial statistics."""
    out = {}
    for algo in ALGOS:
        files = plot_e1.trial_files(algo)
        d = read_ss(files[0])
        t, cwnd = thin(d, 'cwnd', 0, 60, step=3, digits=0)
        zoom_t, zoom_cwnd = thin(d, 'cwnd', *plot_e1.ZOOM, digits=0)
        stats = [plot_e1.trial_stats(algo, f) for f in files]
        rtt = [np.mean((lambda x: x['rtt'][x['t'] >= STEADY_S])(read_ss(f))) for f in files]
        # whole_*: BBR's trial statistics have their own 'cwnd' (median per trial)
        out[algo] = {'whole_t': t, 'whole_cwnd': cwnd, 'zoom_t': zoom_t, 'zoom_cwnd': zoom_cwnd,
                     'rtt': per_trial(rtt),
                     **{k: per_trial([s[k] for s in stats]) for k in stats[0]}}
    return {'algos': out, 'zoom': plot_e1.ZOOM}


# ------------------------------------------------------------------ E2, E4

def e2():
    stats = plot_e2.collect()
    out = {}
    for buf in plot_e2.BUFS:
        lo, hi = plot_e2.WINDOW[buf]
        traces = {}
        for algo in ALGOS:
            d = read_ss(plot_e2.trial_files(algo, buf)[0])
            d['delay'] = plot_e2.queue_delay_ms(d)
            traces[algo] = dict(zip('td', thin(d, 'delay', lo, hi, step=3 if buf == 4 else 1, digits=2)))
        out[f'{buf:g}'] = {
            'window': [lo, hi], 'predicted': round(buf * RTT_MIN * 1e3, 1), 'traces': traces,
            'stats': {a: {k: per_trial(stats[a][buf][k]) for k in ('util', 'delay_mean', 'delay_peak')}
                      for a in ALGOS}}
    return out


def e4():
    """Steady-state throughput of each flow in the BBR (snd0) vs CUBIC (snd1) trials."""
    out = {}
    for buf in ('0.1', '1', '4'):
        out[buf] = {algo: per_trial(read_iperf(f)['mbps'] for f in
                                    sorted(glob.glob(f'data/e4/e4_b{buf}_{algo}_t*_{snd}.json')))
                    for algo, snd in (('bbr', 'snd0'), ('cubic', 'snd1'))}
    return out


# ------------------------------------------------------------------ E5

def e5():
    stats = plot_e5.collect()
    out = {'losses': plot_e5.LOSSES, 'algos': {}, 'mathis': []}
    for algo in ALGOS:
        out['algos'][algo] = [{'mbps': per_trial(stats[algo][l]['mbps']),
                               'rtt_ms': per_trial(stats[algo][l]['rtt'] * 1e3)}
                              for l in plot_e5.LOSSES]
    for loss in plot_e5.LOSSES:      # as plot_e5: Reno's own mean RTT at each rate
        rtt = stats['reno'][loss]['rtt'].mean()
        out['mathis'].append(round(float(plot_e5.mathis_mbps(rtt, loss / 100)), 2))
    return out


def main():
    data = {'e6': e6(), 'e1': e1(), 'e2': e2(), 'e4': e4(), 'e5': e5()}
    with open('explore_src.html', encoding='utf-8') as f:
        page = f.read()
    assert MARKER in page, 'explore_src.html has no data marker'
    with open('explore.html', 'w', encoding='utf-8') as f:
        f.write(page.replace(MARKER, json.dumps(data, separators=(',', ':'))))
    print('wrote explore.html')


if __name__ == '__main__':
    main()
