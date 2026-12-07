#!/usr/bin/env python3
"""E6: is HyStart why CUBIC loses so few packets at start-up?

Usage (from this directory):
    python3 plot_e6.py

Reads data/e6/hystart_on and data/e6/hystart_off (CUBIC, --buf 1) and
data/e1 (Reno, the reference), writes plots/e6_hystart.png and prints the
five-trial summary table (Markdown).
"""
import glob
import json
import os

import numpy as np

from ccdata import pm, read_iperf, read_ss
from plotstyle import ALGO_COLOR, INK, INK_2, plt

START_S = 2                       # "start-up" = the first 2 s of the flow
# label -> (file pattern, colour); Reno is the overshoot we expect HyStart
# off to look like.
CASES = {
    'CUBIC, HyStart on': ('data/e6/hystart_on/e6_b1_cubic_t*_ss.txt.gz', ALGO_COLOR['cubic']),
    'CUBIC, HyStart off': ('data/e6/hystart_off/e6_b1_cubic_t*_ss.txt.gz', '#8e44ad'),
    'Reno (from E1)': ('data/e1/e1_b1_reno_t*_ss.txt.gz', ALGO_COLOR['reno']),
}


def startup_retransmits(json_path):
    """Retransmits in the intervals that start in the first START_S seconds."""
    with open(json_path) as f:
        report = json.load(f)
    return sum(i['sum']['retransmits'] for i in report['intervals']
               if i['sum']['start'] < START_S)


def trial_stats(ss_path):
    d = read_ss(ss_path)
    js = ss_path.replace('_ss.txt.gz', '.json')
    return {'peak_cwnd': d['cwnd'][d['t'] < START_S].max(),
            'retransmits': startup_retransmits(js),
            'mbps': read_iperf(js)['mbps']}


def collect():
    """stats[case][key] -> array over the trials."""
    stats = {}
    for name, (pattern, _) in CASES.items():
        trials = [trial_stats(f) for f in sorted(glob.glob(pattern))]
        stats[name] = {k: np.array([t[k] for t in trials]) for k in trials[0]}
    return stats


def make_figure(stats):
    fig, (ax_t, ax_c, ax_r) = plt.subplots(1, 3, figsize=(13, 4))

    # cwnd over the first seconds of trial 1.
    for name, (pattern, color) in CASES.items():
        d = read_ss(sorted(glob.glob(pattern))[0])
        sel = d['t'] < 3
        ax_t.plot(d['t'][sel], d['cwnd'][sel], color=color, lw=1.2, label=name)
    ax_t.axhline(83 * 2, color=INK, ls='--', lw=0.9)    # BDP + B = 166 packets
    ax_t.annotate('BDP + B = 166 packets', (0.05, 166), xytext=(0, 4),
                  textcoords='offset points', color=INK)
    ax_t.set(title='cwnd in the first 3 s (trial 1)', xlabel='time since first sample (s)',
             ylabel='cwnd (packets)')
    ax_t.legend()

    # Mean and std over the 5 trials.
    names = list(CASES)
    for ax, key, title, ylabel in (
            (ax_c, 'peak_cwnd', f'Peak cwnd in the first {START_S} s', 'cwnd (packets)'),
            (ax_r, 'retransmits', f'Retransmits in the first {START_S} s', 'retransmitted packets')):
        vals = [stats[n][key] for n in names]
        ax.bar(range(len(names)), [v.mean() for v in vals],
               yerr=[v.std(ddof=1) for v in vals], capsize=4,
               color=[CASES[n][1] for n in names])
        ax.set(title=title, ylabel=ylabel, xticks=range(len(names)),
               xticklabels=[n.replace(', ', '\n') for n in names])
        ax.grid(axis='x', visible=False)
    fig.suptitle('E6: CUBIC start-up with and without HyStart (C = 50 Mbps, B = 1 x BDP). '
                 'Bars are means of 5 trials, error bars one standard deviation.',
                 x=0.125, y=1.02, ha='left', fontsize=10, color=INK_2)
    os.makedirs('plots', exist_ok=True)
    fig.savefig('plots/e6_hystart.png')
    print('wrote plots/e6_hystart.png')


def print_summary(stats):
    print('\n| Case | Peak cwnd, first 2 s (packets) | Retransmits, first 2 s | '
          'Steady-state throughput (Mbps) |')
    print('|---|---|---|---|')
    for name, s in stats.items():
        print(f"| {name} | {pm(s['peak_cwnd'])} | {pm(s['retransmits'])} | {pm(s['mbps'])} |")


if __name__ == '__main__':
    all_stats = collect()
    make_figure(all_stats)
    print_summary(all_stats)
