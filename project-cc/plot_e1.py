#!/usr/bin/env python3
"""E1: cwnd(t) of a single flow for Reno, CUBIC and BBR, against the models.

Usage (from this directory):
    python3 plot_e1.py

Reads data/e1/e1_b1_<algo>_t<trial>{_ss.txt.gz,.json}, writes plots/e1_cwnd.png
and prints the five-trial summary table (Markdown) used in the README.
"""
import glob
import os

import numpy as np

from ccdata import read_iperf, read_ss
from plotstyle import ALGO_COLOR, ALGO_NAME, ALGOS, INK, INK_2, plt

# The E1 network: --bw 50 --delay 10ms --buf 1
RTT_MIN = 0.0202                 # s, measured with ping in Validation
# HTB counts the 14-byte Ethernet header, so a 1500 B packet costs 1514 B.
C_PPS = 50e6 / (8 * 1514)        # bottleneck capacity in packets/s
BDP = C_PPS * RTT_MIN            # packets
BUF = 83                         # packets, printed by dumbbell.py

CUBIC_C, CUBIC_BETA = 0.4, 0.7   # Linux CUBIC constants
STEADY_S = 5                     # skip slow start in the statistics
ZOOM = (20, 30)                  # s, window of the model-overlay panels
XLABEL = 'time since first sample (s)'


def find_losses(d, drop=0.85, settle_s=0.5):
    """Find multiplicative decreases in a loss-based trace d (from read_ss).

    A loss is declared when cwnd falls below `drop` x its running maximum.
    Linux lowers cwnd gradually during recovery, so samples within settle_s
    of a loss belong to that loss and are not searched for another one.

    Returns one (t_peak, w_peak, t_start, w_start) per loss: the cwnd peak
    just before it, and where growth restarts. w_start is the new ssthresh,
    the value the algorithm cut cwnd to. During recovery cwnd can dip below
    it, so t_start is the last sample at or below ssthresh.
    """
    t, cwnd, ssthresh = d['t'], d['cwnd'], d['ssthresh']
    losses = []
    i_peak, i, n = 0, 0, len(t)
    while i < n:
        if cwnd[i] > cwnd[i_peak]:
            i_peak = i
        elif cwnd[i] < drop * cwnd[i_peak]:
            j = min(np.searchsorted(t, t[i] + settle_s), n - 1)
            w_start = ssthresh[j]
            below = np.flatnonzero(cwnd[i:j + 1] <= w_start)
            i_start = i + (below[-1] if len(below) else 0)
            losses.append((t[i_peak], cwnd[i_peak], t[i_start], w_start))
            i = i_peak = j
        i += 1
    return losses


def reno_model(dt, w0):
    """Reno's additive increase, +1 packet per RTT, dt seconds after cwnd
    restarts at w0. Returns (textbook, queue_aware).

    textbook:    RTT is constant at RTT_min, so cwnd grows linearly.
    queue_aware: once cwnd > BDP the excess sits in the queue and
                 RTT = cwnd / C, so dW/dt = C / W and W = sqrt(W0^2 + 2Ct).
    """
    textbook = w0 + dt / RTT_MIN
    t_fill = max(0.0, (BDP - w0) * RTT_MIN)      # time to reach cwnd = BDP
    w_fill = max(w0, BDP)
    queue_aware = np.where(dt < t_fill, textbook,
                           np.sqrt(w_fill ** 2 + 2 * C_PPS * np.clip(dt - t_fill, 0, None)))
    return textbook, queue_aware


def cubic_model(dt, w_max):
    """W(t) = C_c (t - K)^3 + W_max, dt seconds after the loss."""
    k = np.cbrt(w_max * (1 - CUBIC_BETA) / CUBIC_C)
    return CUBIC_C * (dt - k) ** 3 + w_max


def trial_files(algo):
    return sorted(glob.glob(f'data/e1/e1_b1_{algo}_t*_ss.txt.gz'))


# ---------------------------------------------------------------- figure

def plot_full(ax, algo, d):
    """Left column: the whole 60 s trace with the BDP and BDP+B levels."""
    ax.plot(d['t'], d['cwnd'], color=ALGO_COLOR[algo], lw=1.1)
    for level, label in ((BDP, 'BDP'), (BDP + BUF, 'BDP + B')):
        ax.axhline(level, color=INK_2, lw=0.7, ls=(0, (4, 3)))
        ax.annotate(label, (1, level), xycoords=('axes fraction', 'data'),
                    xytext=(4, 0), textcoords='offset points', va='center', color=INK_2)
    ax.set(title=f'{ALGO_NAME[algo]}: full trace (trial 1)', xlim=(0, 61),
           ylim=(0, 260), ylabel='cwnd (packets)', xlabel=XLABEL)


def plot_loss_zoom(ax, algo, d):
    """Right column for Reno and CUBIC: a few cycles with the model on top."""
    t, cwnd = d['t'], d['cwnd']
    ax.plot(t, cwnd, color=ALGO_COLOR[algo], lw=1.6, label='measured')
    losses = find_losses(d)
    first = True
    for (tp, wp, ts, ws), nxt in zip(losses, losses[1:]):
        if not ZOOM[0] <= ts <= ZOOM[1]:
            continue
        dt = np.linspace(0, nxt[0] - ts, 200)
        if algo == 'reno':
            textbook, queue_aware = reno_model(dt, ws)
            ax.plot(ts + dt, textbook, color=INK_2, lw=1, ls=':',
                    label='textbook: +1 per RTT_min' if first else None)
            ax.plot(ts + dt, queue_aware, color=INK, lw=1, ls='--',
                    label='queue-aware: +1 per RTT, RTT = cwnd / C' if first else None)
        else:
            ax.plot(ts + dt, cubic_model(dt, wp), color=INK, lw=1, ls='--',
                    label='model: C_c (t - K)^3 + W_max' if first else None)
        first = False
    ax.set(title=f'{ALGO_NAME[algo]}: measured vs. model', xlim=ZOOM, ylim=(0, 200),
           xlabel=XLABEL)
    ax.legend(loc='lower right', fontsize=8)


def probe_rtt_times(d):
    """Start time of each BBR ProbeRTT dip (cwnd falls to 4 packets)."""
    low = d['cwnd'] <= 4
    starts = np.flatnonzero(low & ~np.r_[False, low[:-1]])
    return d['t'][starts]


def plot_bbr_zoom(ax_cwnd, ax_gain, d):
    """BBR: cwnd for 2 s around one ProbeRTT dip, and the pacing gain for
    4 s around the same dip."""
    dips = probe_rtt_times(d)
    t0 = dips[dips > ZOOM[0]][0] - 1
    sel = (d['t'] >= t0) & (d['t'] <= t0 + 2)
    ax_cwnd.plot(d['t'][sel], d['cwnd'][sel], color=ALGO_COLOR['bbr'], lw=1.6)
    ax_cwnd.annotate('ProbeRTT: cwnd = 4 for 200 ms', (t0 + 0.95, 8), color=INK_2,
                     ha='right', va='bottom')
    ax_cwnd.set(title='BBR: one ProbeRTT dip', xlim=(t0, t0 + 2), ylim=(0, 260), xlabel=XLABEL)
    sel = (d['t'] >= t0 - 1) & (d['t'] <= t0 + 3)
    ax_gain.step(d['t'][sel], d['pacing_gain'][sel], where='post', color=ALGO_COLOR['bbr'], lw=1.2)
    ax_gain.set(title='BBR: ProbeBW pacing-gain cycle around the same dip', xlim=(t0 - 1, t0 + 3),
                ylim=(0.6, 1.4), yticks=[0.75, 1.0, 1.25], ylabel='pacing gain', xlabel=XLABEL)


def make_figure(traces):
    fig = plt.figure(figsize=(12, 10.5))
    grid = fig.add_gridspec(4, 2, height_ratios=[1, 1, 1, 0.55], hspace=0.55, wspace=0.2)
    for row, algo in enumerate(ALGOS):
        plot_full(fig.add_subplot(grid[row, 0]), algo, traces[algo])
    plot_loss_zoom(fig.add_subplot(grid[0, 1]), 'reno', traces['reno'])
    plot_loss_zoom(fig.add_subplot(grid[1, 1]), 'cubic', traces['cubic'])
    plot_bbr_zoom(fig.add_subplot(grid[2, 1]), fig.add_subplot(grid[3, :]), traces['bbr'])
    fig.suptitle('E1: congestion window of a single flow  (C = 50 Mbps, RTT_min = 20 ms, B = 1 x BDP = 83 packets)',
                 x=0.125, y=0.92, ha='left', fontsize=11, fontweight='bold')
    os.makedirs('plots', exist_ok=True)
    fig.savefig('plots/e1_cwnd.png')
    print('wrote plots/e1_cwnd.png')


# --------------------------------------------------------------- summary

def trial_stats(algo, ss_path):
    """Steady-state numbers of one trial, as a dict of floats."""
    d = read_ss(ss_path)
    stats = dict(read_iperf(ss_path.replace('_ss.txt.gz', '.json')))
    steady = d['t'] >= STEADY_S
    if algo == 'bbr':
        dips = probe_rtt_times(d)
        stats['cwnd'] = np.median(d['cwnd'][steady])
        stats['period'] = np.mean(np.diff(dips))
    else:
        tp, wp, ts, ws = np.array([l for l in find_losses(d)
                                   if l[0] >= STEADY_S]).T
        stats['w_max'] = np.mean(wp)
        stats['beta'] = np.mean(ws / wp)
        stats['period'] = np.mean(np.diff(tp))
    return stats


def pm(values, fmt='.1f'):
    """mean +- sample standard deviation over the trials."""
    return f'{np.mean(values):{fmt}} ± {np.std(values, ddof=1):{fmt}}'


def print_summary():
    rows = [('Trials', lambda s: str(len(s))),
            ('Throughput after 5 s (Mbps)', lambda s: pm([x['mbps'] for x in s])),
            ('Retransmits per 60 s flow', lambda s: pm([x['retransmits'] for x in s], '.0f')),
            ('cwnd peak before a loss, W_max (packets)', lambda s: pm([x['w_max'] for x in s]) if 'w_max' in s[0] else ''),
            ('cwnd after loss / W_max', lambda s: pm([x['beta'] for x in s], '.2f') if 'beta' in s[0] else ''),
            ('Median cwnd (packets)', lambda s: pm([x['cwnd'] for x in s]) if 'cwnd' in s[0] else ''),
            ('Time between losses / ProbeRTT dips (s)', lambda s: pm([x['period'] for x in s], '.2f'))]
    stats = {a: [trial_stats(a, f) for f in trial_files(a)] for a in ALGOS}
    print('\n| | ' + ' | '.join(ALGO_NAME[a] for a in ALGOS) + ' |')
    print('|---|' + '---|' * len(ALGOS))
    for name, cell in rows:
        print(f'| {name} | ' + ' | '.join(cell(stats[a]) for a in ALGOS) + ' |')
    k = np.cbrt((BDP + BUF) * (1 - CUBIC_BETA) / CUBIC_C)
    print(f'\nModel: BDP = {BDP:.1f} pkts, BDP + B = {BDP + BUF:.1f} pkts, '
          f'Reno period = {((BDP + BUF) ** 2 - ((BDP + BUF) / 2) ** 2) / (2 * C_PPS):.2f} s, '
          f'CUBIC K = {k:.2f} s')


if __name__ == '__main__':
    make_figure({a: read_ss(trial_files(a)[0]) for a in ALGOS})
    print_summary()
