#!/usr/bin/env python3
"""E3: measured RTT/throughput ratios and sliding 5 s Jain convergence.

Reads paired trials from data/e3 and writes plots/e3_fairness.png.
Ratios and J are calculated for each trial before aggregation.
"""
import sys

import numpy as np

from pairdata import (check_trial_ids, load_pair, mean_sd, notes_text, parser,
                      validate_analysis_args, validate_manifests)
from run_pair import E3_ALGOS
from plotstyle import ALGO_COLOR, ALGO_NAME, INK, plt


def collect(a):
    setting = f'd{a.delay1_ms:g}'
    validate_manifests(a, 'e3', [setting])
    groups = {}
    for algo in a.algos:
        check_trial_ids(a.data, 'e3', setting, (algo, algo), a.trials)
        groups[algo] = [load_pair(a.data, 'e3', setting, (algo, algo), t, a.duration)
                        for t in range(1, a.trials + 1)]
    return groups


def make_figure(a, groups):
    fig, axes = plt.subplots(1, 3, figsize=(16, 4.5), constrained_layout=True)
    x = np.arange(len(groups))
    for offset, key, label, marker in ((-.13, 'x0_mbps', 'snd0: shorter RTT', 'o'),
                                      (.13, 'x1_mbps', 'snd1: longer RTT', 's')):
        vals = [mean_sd(v, key) for v in groups.values()]
        axes[0].errorbar(x + offset, [v[0] for v in vals], yerr=[v[1] for v in vals],
                         fmt=marker, capsize=4, label=label)
    axes[0].set(ylabel='steady-state throughput (Mbps)', xlabel='congestion control algorithm',
                title='Two flows with different RTTs', xticks=x,
                xticklabels=[ALGO_NAME[k] for k in groups])
    axes[0].legend(fontsize=8)
    for offset, key, label, marker in ((-.2, 'throughput_ratio', 'measured x0 / x1', 'o'),
                                      (0, 'rtt_ratio', 'measured RTT1 / RTT0', 's'),
                                      (.2, 'rtt_ratio_squared', '(RTT1 / RTT0) squared', '^')):
        vals = [mean_sd(v, key) for v in groups.values()]
        axes[1].errorbar(x + offset, [v[0] for v in vals], yerr=[v[1] for v in vals],
                         fmt=marker, capsize=4, label=label)
    axes[1].axhline(1, color=INK, lw=.8, ls=':')
    axes[1].set(ylabel='ratio (dimensionless)', xlabel='congestion control algorithm',
                title='Measured throughput vs RTT models', xticks=x,
                xticklabels=[ALGO_NAME[k] for k in groups])
    axes[1].legend(fontsize=8)
    # Recorded endpoints vary by milliseconds. Resample ONLY for the cross-trial
    # presentation, after calculating each trial's windows at recorded times.
    grid = np.arange(5, a.duration + .01, .5)
    for algo, items in groups.items():
        curves = np.array([np.interp(grid, i['t'], i['fairness']) for i in items])
        mu = curves.mean(axis=0)
        sd = curves.std(axis=0, ddof=1) if len(items) > 1 else np.zeros_like(mu)
        color = ALGO_COLOR[algo]
        axes[2].plot(grid, mu, color=color, label=ALGO_NAME[algo])
        axes[2].fill_between(grid, mu-sd, mu+sd, color=color, alpha=.12)
        axes[2].errorbar(grid[::10], mu[::10], yerr=sd[::10], fmt='none',
                         color=color, capsize=2, elinewidth=.8)
    axes[2].set(title='Jain of two sliding 5 s mean rates', xlabel='window end, relative to flow start (s)',
                ylabel="Jain's index (dimensionless)")
    lo, hi = axes[2].get_ylim()
    axes[2].set_ylim(min(lo, .45), max(hi, 1.04))
    axes[2].legend(fontsize=8)
    fig.suptitle(f'E3: {a.trials} trials; error bars and bands = sample SD across trials'
                 + (' | SYNTHETIC TEST DATA' if any(i['synthetic'] for v in groups.values() for i in v) else '')
                 + (' | DIAGNOSTIC' if (a.trials, a.duration) != (5, 60) else ''))
    target = a.plots / 'e3_fairness.png'
    fig.savefig(target)
    plt.close(fig)
    return target


def main(argv=None):
    p = parser('e3')
    p.add_argument('--delay1-ms', type=float, default=40)
    p.add_argument('--algos', nargs='+', choices=['reno', 'cubic', 'bbr'], default=list(E3_ALGOS))
    a = p.parse_args(argv)
    validate_analysis_args(p, a)
    if not np.isfinite(a.delay1_ms) or a.delay1_ms <= 0 or len(set(a.algos)) != len(a.algos):
        p.error('positive finite --delay1-ms and unique algorithms required')
    groups = collect(a)
    target = make_figure(a, groups)
    print(notes_text(groups.values()))
    print(f'Wrote {target}')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError) as e:
        sys.exit(f'ERROR: {e}')
