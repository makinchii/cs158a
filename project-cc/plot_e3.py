#!/usr/bin/env python3
"""E3: measured RTT/throughput ratios and sliding 5 s Jain convergence.

Reads data/e3; writes plots/e3_fairness.png, results/e3_*.csv and
E3_RESULTS.md. Ratios and J are calculated for each trial before aggregation.
"""
import sys

import numpy as np

from pairdata import (check_trial_ids, evidence, formatted, load_pair, mean_sd,
                      notes_text, parser, plot_reference, save_csv, validate_analysis_args)
from pairdata import validate_manifests
from ccdata import pm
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
    window_rows = []
    # Recorded endpoints vary by milliseconds. Resample ONLY for the cross-trial
    # presentation, after calculating each trial's windows at recorded times.
    grid = np.arange(5, a.duration + .01, .5)
    for algo, items in groups.items():
        for item in items:
            window_rows.extend(dict(algorithm=algo, trial=item['row']['trial'],
                                    window_end_s=float(t), jain=float(j))
                               for t, j in zip(item['t'], item['fairness']))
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
    save_csv(a.results / 'e3_windows.csv', window_rows)
    return target


def trial_summary(values):
    """Format across-trial dispersion, also supporting one-run diagnostics."""
    return pm(values, '.3f') if len(values) > 1 else f'{values[0]:.3f} (one trial)'


def report(a, groups, plot):
    lines = ['## E3. Two flows, same algorithm, different RTTs', '']
    algos = ' '.join(groups)
    delay1 = f'{a.delay1_ms:g}'
    if any(i['synthetic'] for v in groups.values() for i in v):
        lines += ['**SYNTHETIC TEST FIXTURES: not experimental results.**', '']
    if (a.trials, a.duration) != (5, 60):
        lines += ['**DIAGNOSTIC: not the required five 60-second trials.**', '']
    lines += [f'Each pair runs for {a.duration} s; {a.trials} trials per algorithm. '
              'snd0 sends to 10.0.0.101 and snd1 to 10.0.0.102. '
              'The default setup is C=50 Mbps, --delay 10ms, --delay1 40ms, --buf 1. '
              'Actual settings and environment records are listed below.', '',
              'Reproduce the default experiment from project-cc:', '',
              '```sh',
              f'sudo python3 run_pair.py --exp e3 --delay1 {delay1}ms --algos {algos} --vm "YOUR VM description"',
              f'python3 plot_e3.py --delay1-ms {delay1} --algos {algos}', '```', '',
              'If analyzing another delay setting, pass `--delay1-ms <ms>`; '
              'if collecting only selected algorithms, pass the same `--algos` to both scripts.', '',
              f'![E3 throughput, measured RTT ratios, and sliding fairness]({plot_reference(plot, a.report)})', '',
              f'All table entries are mean ± sample SD across {a.trials} trials. '
              'Throughput averages intervals whose recorded start is >=5 s. '
              'RTTs are means of the data socket\'s ss samples from 5 s through the flow duration. '
              'The sampler uses recorded monotonic times; it does not infer times from sample counts.', '',
              '| Algorithm | x0 (Mbps) | x1 (Mbps) | RTT0 (ms) | RTT1 (ms) | x0/x1 | RTT1/RTT0 | (RTT1/RTT0)^2 | Jain |',
              '|---|---|---|---|---|---|---|---|---|']
    for algo, items in groups.items():
        keys = ['x0_mbps', 'x1_mbps', 'rtt0_ms', 'rtt1_ms', 'throughput_ratio',
                'rtt_ratio', 'rtt_ratio_squared', 'jain']
        lines.append('| ' + ALGO_NAME[algo] + ' | ' + ' | '.join(formatted(items, k) for k in keys) + ' |')
    lines += ['', 'Ratios and Jain are computed separately for each paired trial and then summarized; '
              'the table does not divide pooled means or apply Jain to pooled throughputs.', '',
              'Observed comparisons (descriptive, not significance tests):', '']
    for algo, items in groups.items():
        first = [float(item['fairness'][0]) for item in items]
        last = [float(item['fairness'][-1]) for item in items]
        lines.append(f'- {ALGO_NAME[algo]}: first 5 s Jain {trial_summary(first)}; '
                     f'final 5 s Jain {trial_summary(last)}.')
    if 'reno' in groups:
        items = groups['reno']
        errors = {k: [abs(i['row']['throughput_ratio'] - i['row'][k]) for i in items]
                  for k in ('rtt_ratio', 'rtt_ratio_squared')}
        linear, squared = errors['rtt_ratio'], errors['rtt_ratio_squared']
        label = 'linear' if np.mean(linear) <= np.mean(squared) else 'squared'
        lines.append(f'- Reno has a smaller mean absolute error under the {label} model. '
                     f'Absolute ratio errors per trial: linear {trial_summary(linear)}, '
                     f'squared {trial_summary(squared)}.')
    if 'reno' in groups and 'cubic' in groups:
        bias = {k: np.mean([abs(np.log(i['row']['throughput_ratio'])) for i in groups[k]])
                for k in ('reno', 'cubic')}
        lines.append('- CUBIC shows ' + ('less' if bias['cubic'] < bias['reno'] else 'at least as much')
                     + ' observed throughput asymmetry as Reno in these trials. '
                     'This describes these runs, rather than establishing a universal RTT law.')
    lines += ['', 'Interpretation and assumptions:', '',
              'Reno adds about one packet per RTT. With independent losses and similar loss probability, '
              'the simple model gives x0/x1 ≈ RTT1/RTT0. Drop-tail overflow can synchronize losses: '
              'both flows reduce windows at about the same times, but Reno\'s growth per second '
              'is proportional to 1/RTT. For a common loss-cycle length T, its average window '
              'therefore scales approximately as T/RTT and throughput as T/RTT². '
              'This explains why the squared ratio can fit better. A ratio alone does not prove synchronized '
              'losses; inspect both cwnd traces and retransmission intervals before claiming that mechanism. '
              '[RFC 9438 §3.3](https://www.rfc-editor.org/rfc/rfc9438.html#section-3.3) discusses these loss models.', '',
              'CUBIC grows mainly with elapsed time outside its Reno-friendly region, which can reduce RTT '
              'bias relative to synchronized Reno. It still divides a window by RTT to obtain a rate; equal '
              'throughputs are not guaranteed. At small windows, Reno-friendly behavior, fast convergence, '
              'loss synchronization and finite run length can weaken the expected improvement.', '',
              'Both RTTs include the shared queue. Adding a common queue delay q changes the ratio to '
              '(RTT1,min+q)/(RTT0,min+q), reducing it relative to the configured propagation ratio. '
              'The two senders sample at different instants, so their observed mean queue contributions '
              'need not match exactly. Always compare against the measured RTT ratios in the table.', '',
              'The convergence plot calculates Jain from the two mean rates in each ten-interval window. '
              'The first point ends near 5 s and includes startup. Each trial is computed independently, '
              'then interpolated to a 0.5 s plotting grid for the mean/SD only; the CSV keeps actual window '
              'endpoints. Stable fairness below 1 can mean a stable unequal allocation. Curves still moving '
              'at 60 s indicate that longer runs may be needed before calling the allocation converged.', '']
    if 'bbr' in groups:
        lines += ['BBR is included because this is a three-algorithm study. Its bandwidth model, pacing and '
                  'periodic probing need not follow either Reno ratio model. Different RTprop values change '
                  'probe timing and in-flight targets, so RTT independence must be assessed from the measured '
                  'shares/ratios rather than assumed.', '']
    lines += ['Environment and data-quality evidence:', '', evidence(a.data, 'e3', [f'd{a.delay1_ms:g}']), '',
              notes_text(groups.values()), '',
              'Client processes are released at one monotonic deadline; launch skew must be <=0.1 s. '
              'TCP connection setup still differs with RTT, so corresponding iperf intervals are approximately '
              'concurrent, as in the handout. RTT startup cutoffs use recorded client launch times when available. '
              'Check host load, measured ping baselines, and `results/e3_trials.csv` for sampling gaps or trial drift. '
              'A quiet VM CPU log cannot rule out a busy Windows host.', '']
    return '\n'.join(lines)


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
    save_csv(a.results / 'e3_trials.csv', [i['row'] for group in groups.values() for i in group])
    text = report(a, groups, target)
    a.report.write_text(text, encoding='utf-8')
    print(text)
    print(f'Wrote {target} and {a.report}')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError) as e:
        sys.exit(f'ERROR: {e}')
