#!/usr/bin/env python3
"""E2: queueing delay and link utilization against buffer size B / BDP.

Usage (from this directory):
    python3 plot_e2.py

Reads data/e2/e2_b<buf>_<algo>_t<trial>{_ss.txt.gz,.json}, writes
plots/e2_buffer.png and prints the five-trial summary table (Markdown).
"""
import glob
import os

import numpy as np

from ccdata import RTT_MIN, STEADY_S, pm, read_iperf, read_ss
from plotstyle import ALGO_COLOR, ALGO_NAME, ALGOS, INK, INK_2, plt

BUFS = [0.1, 1, 4]               # --buf, B in units of BDP
C_MBPS = 50                      # --bw
PAYLOAD_SHARE = 1448 / 1514      # TCP payload bytes per frame byte on the link
# s, window of each delay-over-time panel: long enough for two or three
# loss cycles, which last longer the deeper the buffer
WINDOW = {0.1: (20, 23), 1: (20, 30), 4: (15, 55)}
PEAK_PERCENTILE = 99             # "peak" delay: robust to a single odd sample


def trial_files(algo, buf):
    return sorted(glob.glob(f'data/e2/e2_b{buf:g}_{algo}_t*_ss.txt.gz'))


def queue_delay_ms(d):
    """Queueing delay of every sample: smoothed RTT minus RTT_min."""
    return d['rtt'] - RTT_MIN * 1e3


def trial_stats(ss_path):
    """Steady-state numbers of one trial."""
    d = read_ss(ss_path)
    delay = queue_delay_ms(d)[d['t'] >= STEADY_S]
    flow = read_iperf(ss_path.replace('_ss.txt.gz', '.json'))
    return {'util': flow['mbps'] / C_MBPS,
            'retransmits': flow['retransmits'],
            'delay_mean': np.mean(delay),
            'delay_peak': np.percentile(delay, PEAK_PERCENTILE)}


def collect():
    """stats[algo][buf][key] -> array over the trials."""
    stats = {}
    for algo in ALGOS:
        stats[algo] = {}
        for buf in BUFS:
            trials = [trial_stats(f) for f in trial_files(algo, buf)]
            stats[algo][buf] = {k: np.array([t[k] for t in trials]) for k in trials[0]}
    return stats


# ---------------------------------------------------------------- figure

def plot_delay_trace(ax, buf):
    """Queueing delay over a few seconds of trial 1, all three algorithms."""
    window = WINDOW[buf]
    for algo in ALGOS:
        d = read_ss(trial_files(algo, buf)[0])
        sel = (d['t'] >= window[0]) & (d['t'] <= window[1])
        ax.plot(d['t'][sel], queue_delay_ms(d)[sel], color=ALGO_COLOR[algo], lw=1.2)
    predicted = buf * RTT_MIN * 1e3
    ax.axhline(predicted, color=INK, lw=0.9, ls='--')
    ax.set(title=f'B = {buf:g} x BDP: delay over time (trial 1)', xlim=window,
           ylim=(-0.08 * predicted, 1.45 * predicted), xlabel='time since first sample (s)')
    ax.annotate(f'B / C = {predicted:.1f} ms', (window[0], predicted), xytext=(4, 4),
                textcoords='offset points', color=INK)


def plot_vs_buffer(ax, stats, key, title, ylabel):
    """Mean over the trials of stats[..][key] for each buffer size, one dodged
    marker per algorithm, error bars = standard deviation over the trials."""
    x = np.arange(len(BUFS))
    for offset, algo in zip((-0.18, 0, 0.18), ALGOS):
        values = [stats[algo][b][key] for b in BUFS]
        ax.errorbar(x + offset, [v.mean() for v in values],
                    yerr=[v.std(ddof=1) for v in values], color=ALGO_COLOR[algo],
                    marker='o', ms=6, lw=0, elinewidth=1.4, capsize=4, label=ALGO_NAME[algo])
    ax.set(title=title, ylabel=ylabel, xlabel='buffer size B (x BDP)',
           xticks=x, xticklabels=[f'{b:g}' for b in BUFS], xlim=(-0.5, len(BUFS) - 0.5))
    ax.grid(axis='x', visible=False)
    return x


def make_figure(stats):
    fig = plt.figure(figsize=(13, 7.6))
    grid = fig.add_gridspec(2, 3, hspace=0.5, wspace=0.24)

    for col, buf in enumerate(BUFS):
        ax = fig.add_subplot(grid[0, col])
        plot_delay_trace(ax, buf)
        if col == 0:
            ax.set_ylabel('queueing delay (ms)')

    # Peak and mean delay share a log axis: the prediction spans 2 to 81 ms.
    for col, (key, name) in enumerate((('delay_peak', f'Peak queueing delay ({PEAK_PERCENTILE}th percentile)'),
                                       ('delay_mean', 'Mean queueing delay'))):
        ax = fig.add_subplot(grid[1, col])
        x = plot_vs_buffer(ax, stats, key, name, 'queueing delay (ms)')
        predicted = [b * RTT_MIN * 1e3 for b in BUFS]
        ax.hlines(predicted, x - 0.32, x + 0.32, color=INK, lw=1.3, ls='--',
                  label='predicted peak, B / C')
        ax.set_yscale('log')
        ax.set_ylim(0.2, 200)
        ax.set_yticks([0.3, 1, 3, 10, 30, 100], ['0.3', '1', '3', '10', '30', '100'])
        if col == 0:
            ax_peak = ax

    ax = fig.add_subplot(grid[1, 2])
    plot_vs_buffer(ax, stats, 'util', 'Link utilization U = x / C', 'utilization')
    ax.axhline(PAYLOAD_SHARE, color=INK, lw=0.9, ls='--')
    ax.annotate(f'payload ceiling {PAYLOAD_SHARE:.3f}', (-0.45, PAYLOAD_SHARE), xytext=(0, 4),
                textcoords='offset points', color=INK)
    ax.set_ylim(0.6, 1.0)

    # One legend for the whole figure: colours mean the same in every panel.
    handles, labels = ax_peak.get_legend_handles_labels()
    fig.legend(handles, labels, loc='upper right', bbox_to_anchor=(0.9, 1.01), ncols=4, fontsize=9)
    fig.suptitle('E2: buffer size against queueing delay and utilization', x=0.125, y=0.985,
                 ha='left', fontsize=11, fontweight='bold')
    fig.text(0.125, 0.935, 'C = 50 Mbps, RTT_min = 20 ms. Points are means of 5 trials; '
             'error bars are one standard deviation.', color=INK_2)
    os.makedirs('plots', exist_ok=True)
    fig.savefig('plots/e2_buffer.png')
    print('wrote plots/e2_buffer.png')


# --------------------------------------------------------------- summary

def print_summary(stats):
    print('\n| B / BDP | Algorithm | Utilization U | Mean queueing delay (ms) | '
          'Peak queueing delay (ms) | Predicted peak B / C (ms) | Retransmits, whole flow |')
    print('|---|---|---|---|---|---|---|')
    for buf in BUFS:
        for algo in ALGOS:
            s = stats[algo][buf]
            print(f"| {buf:g} | {ALGO_NAME[algo]} | {pm(s['util'], '.3f')} | {pm(s['delay_mean'])} | "
                  f"{pm(s['delay_peak'])} | {buf * RTT_MIN * 1e3:.1f} | {pm(s['retransmits'], '.0f')} |")


if __name__ == '__main__':
    all_stats = collect()
    make_figure(all_stats)
    print_summary(all_stats)
