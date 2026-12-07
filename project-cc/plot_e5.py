#!/usr/bin/env python3
"""E5: throughput against random loss rate, compared with the Mathis model.

Usage (from this directory):
    python3 plot_e5.py

Reads data/e5/e5_l<loss>_<algo>_t<trial>{_ss.txt.gz,.json}, writes
plots/e5_loss.png and prints the five-trial summary table (Markdown).
"""
import glob
import os

import numpy as np

from ccdata import STEADY_S, pm, read_iperf, read_ss
from plotstyle import ALGO_COLOR, ALGO_NAME, ALGOS, INK, INK_2, plt

LOSSES = [0.01, 0.1, 0.5, 1, 2]   # --loss, in percent
C_MBPS = 50                       # --bw
MSS = 1448                        # bytes, the mss: field in the ss samples


def mathis_mbps(rtt_s, p):
    """Mathis model x = (MSS / RTT) * sqrt(3 / (2p)), capped at the link rate."""
    x = MSS * 8 / rtt_s * np.sqrt(1.5 / p) / 1e6
    return np.minimum(x, C_MBPS)


def trial_stats(ss_path):
    """Steady-state throughput (Mbps) and mean smoothed RTT (s) of one trial."""
    d = read_ss(ss_path)
    rtt_ms = d['rtt'][d['t'] >= STEADY_S]
    flow = read_iperf(ss_path.replace('_ss.txt.gz', '.json'))
    return {'mbps': flow['mbps'], 'rtt': np.mean(rtt_ms) / 1e3}


def collect():
    """stats[algo][loss][key] -> array over the trials."""
    stats = {}
    for algo in ALGOS:
        stats[algo] = {}
        for loss in LOSSES:
            files = sorted(glob.glob(f'data/e5/e5_l{loss:g}_{algo}_t*_ss.txt.gz'))
            trials = [trial_stats(f) for f in files]
            stats[algo][loss] = {k: np.array([t[k] for t in trials]) for k in trials[0]}
    return stats


def make_figure(stats):
    fig, ax = plt.subplots(figsize=(7, 5))
    p = np.array(LOSSES) / 100          # --loss is in percent
    for algo in ALGOS:
        s = [stats[algo][l] for l in LOSSES]
        ax.errorbar(p, [v['mbps'].mean() for v in s],
                    yerr=[v['mbps'].std(ddof=1) for v in s],
                    color=ALGO_COLOR[algo], marker='o', ms=5, lw=1.2,
                    capsize=3, label=ALGO_NAME[algo])
    # Mathis, using the mean RTT Reno actually saw at each loss rate.
    reno_rtt = np.array([stats['reno'][l]['rtt'].mean() for l in LOSSES])
    ax.plot(p, mathis_mbps(reno_rtt, p), color=INK, ls='--', lw=1.3,
            label='Mathis model (Reno RTT, capped at C)')
    ax.axhline(C_MBPS, color=INK_2, lw=0.8, ls=':')
    ax.set(xscale='log', yscale='log', ylim=(0.5, 80),
           xlabel='random loss rate p', ylabel='steady-state throughput (Mbps)',
           title='E5: throughput against random loss')
    ax.legend(loc='lower left')
    os.makedirs('plots', exist_ok=True)
    fig.savefig('plots/e5_loss.png')
    print('wrote plots/e5_loss.png')


def print_summary(stats):
    print('\n| Loss p | Algorithm | Throughput (Mbps) | Mean RTT (ms) | Mathis (Mbps) |')
    print('|---|---|---|---|---|')
    for loss in LOSSES:
        for algo in ALGOS:
            s = stats[algo][loss]
            # Mathis is only quoted for the loss-based algorithms.
            m = (f"{mathis_mbps(s['rtt'].mean(), loss / 100):.1f}"
                 if algo != 'bbr' else '-')
            print(f"| {loss / 100:g} | {ALGO_NAME[algo]} | {pm(s['mbps'])} | "
                  f"{pm(s['rtt'] * 1e3)} | {m} |")


if __name__ == '__main__':
    all_stats = collect()
    make_figure(all_stats)
    print_summary(all_stats)
