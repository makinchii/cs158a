#!/usr/bin/env python3
"""E4: BBR on snd0 vs CUBIC on snd1 at B/BDP = 0.1, 1 and 4.

Writes plots/e4_competition.png, results/e4_trials.csv and E4_RESULTS.md.
"""
import sys

import numpy as np

from pairdata import (check_trial_ids, evidence, formatted, load_pair, mean_sd, notes_text,
                      parser, plot_reference, save_csv, validate_analysis_args)
from pairdata import validate_manifests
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


def report(a, groups, plot):
    lines = ['## E4. BBR vs CUBIC', '']
    if any(i['synthetic'] for v in groups.values() for i in v):
        lines += ['**SYNTHETIC TEST FIXTURES: not experimental results.**', '']
    if (a.trials, a.duration) != (5, 60):
        lines += ['**DIAGNOSTIC: not the required five 60-second trials.**', '']
    lines += [f'BBR runs on snd0 → rcv0; CUBIC runs on snd1 → rcv1. Each paired flow lasts '
              f'{a.duration} s, with {a.trials} trials per buffer. Both sender propagation delays '
              'are equal. The default is C=50 Mbps and 10 ms one-way delay. The network is '
              'restarted for each buffer size. The default bottleneck limits are 8, 83 and 333 packets.', '',
              'Reproduce the default experiment from project-cc:', '', '```sh',
              'for buf in 0.1 1 4; do',
              '  sudo python3 run_pair.py --exp e4 --buf "$buf" --vm "YOUR VM description" || break',
              'done', 'python3 plot_e4.py', '```', '',
              f'![E4 paired throughputs, throughput shares and fairness]({plot_reference(plot, a.report)})', '',
              f'All measurements below are mean ± sample SD over {a.trials} trials. '
              'x_i is the arithmetic mean of intervals whose recorded start is >=5 s. '
              'Shares and Jain are calculated per trial before averaging. '
              'A share is x_i/(x0+x1); it is not utilization x_i/C.', '',
              '| B / BDP | BBR x0 (Mbps) | CUBIC x1 (Mbps) | BBR share | CUBIC share | Jain |',
              '|---|---|---|---|---|---|']
    for buf, items in groups.items():
        lines.append(f'| {buf:g} | ' + ' | '.join(formatted(items, k) for k in
                     ('x0_mbps', 'x1_mbps', 'share0', 'share1', 'jain')) + ' |')
    lines += ['', 'Observed allocation:', '']
    for buf, items in groups.items():
        share, _ = mean_sd(items, 'share0')
        winner = 'BBR' if share > .5 else ('CUBIC' if share < .5 else 'neither flow')
        lines.append(f'- B/BDP={buf:g}: {winner} has the larger mean share. '
                     f'BBR exceeds 50% in {sum(i["row"]["share0"] > .5 for i in items)} '
                     f'of {len(items)} trials. Use the SD and individual trials to assess variability.')
    lines += ['', 'Interpretation and deviations:', '',
              'The hypothesis is that BBR dominates with shallow buffers and CUBIC can win with deep '
              'buffers. Shallow queues overflow during bursts/probing; CUBIC responds by reducing its '
              'window, while Linux BBRv1 primarily regulates its rate using bandwidth and minimum-RTT '
              'estimates. Deep queues let CUBIC retain more queued in-flight data, changing the competition '
              'against a paced flow. BBR still experiences recovery and in-flight limits, so it is inaccurate '
              'to say losses can never affect it. See the [Linux BBRv1 source]'
              '(https://github.com/torvalds/linux/blob/v6.6/net/ipv4/tcp_bbr.c).', '',
              'These are mechanisms to compare with the measurements, not guaranteed outcomes. '
              'BBR does not keep the shared queue empty when CUBIC also uses it. If the predicted winner '
              'does not appear, compare measured data-socket RTTs, retransmissions and sampler periods '
              'in `results/e4_trials.csv`, then inspect qdisc/ping evidence, start skew, CPU load and '
              'whether the window/share is still drifting at the end of a trial. Kernel/BBR version, '
              'pacing/ACK behavior, queue synchronization and a finite 60-second observation can alter '
              'the allocation. Additional runs are needed to identify a cause; the winner alone cannot '
              'establish one.', '',
              'Jain is 0.5 when one flow gets all the throughput and 1 at equal shares. '
              'Shares sum to 1 per trial. Equal sharing can still underutilize the link: check the '
              'throughput panel as well. Sender payload intervals can briefly exceed C because of '
              'socket buffering; C includes packet headers while iperf counts payload.', '',
              'Environment and data-quality evidence:', '',
              evidence(a.data, 'e4', [f'b{b:g}' for b in BUFS]), '', notes_text(groups.values()), '',
              'Confirm Windows host load in addition to VM per-core load; compare all five trials for '
              'drift and repeat an affected set on a quiet host. Error bars quantify repeatability '
              'across these trials, not systematic timer or shaping errors.', '']
    return '\n'.join(lines)


def main(argv=None):
    p = parser('e4')
    a = p.parse_args(argv)
    validate_analysis_args(p, a)
    groups = collect(a)
    target = make_figure(a, groups)
    save_csv(a.results / 'e4_trials.csv', [i['row'] for group in groups.values() for i in group])
    text = report(a, groups, target)
    a.report.write_text(text, encoding='utf-8')
    print(text)
    print(f'Wrote {target} and {a.report}')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError) as e:
        sys.exit(f'ERROR: {e}')
