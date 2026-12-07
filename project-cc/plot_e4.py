#!/usr/bin/env python3
"""E4: BBR on snd0 vs CUBIC on snd1 at B/BDP = 0.1, 1 and 4.

Reads paired trials from data/e4 and writes plots/e4_competition.png.
"""
import sys

import numpy as np

from pairdata import (check_trial_ids, load_pair, mean_sd, notes_text, parser,
                      validate_analysis_args, validate_manifests)
from plotstyle import ALGO_COLOR, INK, plt

BUFS = (.1, 1, 4)


def collect(a):
    validate_manifests(a, 'e4', [f'b{b:g}' for b in BUFS])
    groups = {}
    for buf in BUFS:
        setting = f'b{buf:g}'
        check_trial_ids(a.data, 'e4', setting, ('bbr', 'cubic'), a.trials)
        groups[buf] = [load_pair(a.data, 'e4', setting, ('bbr', 'cubic'), t, a.duration)
                       for t in range(1, a.trials + 1)]
    return groups


def make_figure(a, groups):
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.3), constrained_layout=True)
    x = np.arange(len(BUFS))
    for panel, keys, ylabel, title in (
        (0, ('x0_mbps', 'x1_mbps'), 'steady-state throughput (Mbps)', 'Competing flow throughputs'),
        (1, ('share0', 'share1'), 'throughput share (fraction)', 'Share of combined payload throughput')):
        for offset, key, algo, host in zip((-.12, .12), keys, ('bbr', 'cubic'), ('snd0', 'snd1')):
            vals = [mean_sd(items, key) for items in groups.values()]
            axes[panel].errorbar(x + offset, [v[0] for v in vals], yerr=[v[1] for v in vals],
                                 fmt='o', color=ALGO_COLOR[algo], capsize=4,
                                 label=f'{algo.upper()} ({host})')
        axes[panel].set(title=title, ylabel=ylabel)
        axes[panel].legend(fontsize=8)
    axes[1].axhline(.5, color=INK, lw=.8, ls=':')
    lo, hi = axes[1].get_ylim()
    axes[1].set_ylim(min(lo, -.05), max(hi, 1.05))
    vals = [mean_sd(items, 'jain') for items in groups.values()]
    axes[2].errorbar(x, [v[0] for v in vals], yerr=[v[1] for v in vals], fmt='o', capsize=4, color=INK)
    axes[2].axhline(1, color=INK, lw=.8, ls=':')
    axes[2].set(title='Jain from each trial\'s steady rates', ylabel="Jain's index (dimensionless)")
    lo, hi = axes[2].get_ylim()
    axes[2].set_ylim(min(lo, .45), max(hi, 1.04))
    for ax in axes:
        ax.set(xlabel='bottleneck buffer B / BDP (dimensionless)',
               xticks=x, xticklabels=[f'{b:g}' for b in BUFS])
    fig.suptitle(f'E4: {a.trials} trials; error bars = sample SD across trials'
                 + (' | SYNTHETIC TEST DATA' if any(i['synthetic'] for v in groups.values() for i in v) else '')
                 + (' | DIAGNOSTIC' if (a.trials, a.duration) != (5, 60) else ''))
    target = a.plots / 'e4_competition.png'
    fig.savefig(target)
    plt.close(fig)
    return target


def main(argv=None):
    p = parser('e4')
    a = p.parse_args(argv)
    validate_analysis_args(p, a)
    groups = collect(a)
    target = make_figure(a, groups)
    print(notes_text(groups.values()))
    print(f'Wrote {target}')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError) as e:
        sys.exit(f'ERROR: {e}')
