# TCP Congestion Control Study: Reno vs CUBIC vs BBR

Measurements of three TCP congestion control algorithms on an emulated
dumbbell network, compared with the models from lecture.

| | Question | What we found |
|---|---|---|
| [Validation](#validation) | Does the emulated link behave? | Yes, on an idle host. On a busy host the 50 Mbps link carried 25.7 Mbps and nothing inside the VM showed why |
| [E1](#e1-single-flow-cwndt) | What does cwnd(t) look like? | Reno and CUBIC peak at BDP + B = 166 packets and cut to 0.50 and 0.70 of the peak, as the models say. Reno's climb is curved because RTT grows with the queue. BBR holds cwnd flat near 2 × BDP |
| [E2](#e2-buffer-size-queueing-delay-and-utilization) | What does buffer size cost? | Reno's and CUBIC's peak queueing delay is B / C within 1 ms at every size; BBR's stays under 8 ms. With B = 0.1 × BDP Reno uses 75% of the link |
| [E3](#e3-two-flows-same-algorithm-different-rtts) | Is the short-RTT flow favored? | Yes. Reno's throughput ratio (2.6) follows the RTT ratio (2.9), far from its square (8.6). CUBIC is fairer (1.6) |
| [E4](#e4-bbr-vs-cubic) | Who wins, BBR or CUBIC? | BBR takes 97% and 89% of the throughput with a 0.1 and 1 × BDP buffer. With 4 × BDP CUBIC takes 60% |
| [E5](#e5-random-non-congestion-loss) | What does random loss do? | Reno follows the Mathis model within about 7% from p = 0.1% up. BBR stays at 46-47 Mbps up to 2% loss |
| [E6](#e6-is-hystart-why-cubic-loses-so-few-packets-at-start-up) | Is HyStart why CUBIC starts cleanly? | Yes. With HyStart off, CUBIC's start-up retransmits go from 9 to 237 |

[`explore.html`](explore.html) is an interactive version of the main results,
built from the same raw data. Download it and open it in a browser; it needs
no network.

## Environment

Each of us ran our experiments on our own machine. All three are Ubuntu VMs
on WSL2:

| Machine | Experiments | Kernel | Virtual CPUs |
|---|---|---|---|
| 1 | Validation, E1, E2 | 6.6.87.2-microsoft-standard-WSL2 | 32 |
| 2 | E3, E4 | 6.18.58.1-microsoft-standard-WSL2 | 20 |
| 3 | E5, E6 | 6.6.87.2-microsoft-standard-WSL2 | 8 |

Machine 1 ran Ubuntu 24.04 with Mininet 2.3.0, Open vSwitch 3.3.9, iperf 3.16,
Python 3.12 and matplotlib 3.6.3. BBR is BBRv1 in these kernels. Hostnames in
the raw data files are replaced by `machine-1`, `machine-2` and `machine-3`.

We used WSL2 in place of the handout's Multipass VM; both are Linux VMs on
Hyper-V. The Windows side has to be idle while trials run, and
[Validation](#validation) shows what happens when it is not.

## How to run

All commands run inside the VM from this directory.

```sh
sudo apt install mininet openvswitch-switch iperf3 ethtool python3-matplotlib python3-numpy
sudo modprobe tcp_bbr      # again after every VM restart
```

| Step | Command | Output |
|---|---|---|
| Open the network by hand | `sudo python3 dumbbell.py --bw 50 --delay 10ms --buf 1` | `mininet>` prompt |
| E1 trials (15 flows, 17 min) | `sudo python3 run_single.py --exp e1 --buf 1` | `data/e1/` |
| E1 plot and table | `python3 plot_e1.py` | `plots/e1_cwnd.png`, table on stdout |
| E2 trials (45 flows, 51 min) | `for buf in 0.1 1 4; do sudo python3 run_single.py --exp e2 --buf $buf; done` | `data/e2/` |
| E2 plot and table | `python3 plot_e2.py` | `plots/e2_buffer.png`, table on stdout |
| E3 trials (10 pairs) | `sudo python3 run_pair.py --exp e3 --delay1 40ms --algos reno cubic --vm "your VM"` | `data/e3/` |
| E3 plot | `python3 plot_e3.py --delay1-ms 40 --algos reno cubic` | `plots/e3_fairness.png` |
| E4 trials (15 pairs) | `for buf in 0.1 1 4; do sudo python3 run_pair.py --exp e4 --buf $buf --vm "your VM"; done` | `data/e4/` |
| E4 plot | `python3 plot_e4.py` | `plots/e4_competition.png` |
| E5 trials (75 flows) | `for l in 0.01 0.1 0.5 1 2; do sudo python3 run_single.py --exp e5 --buf 1 --loss $l --flow-s 30; done` | `data/e5/` |
| E5 plot and table | `python3 plot_e5.py` | `plots/e5_loss.png`, table on stdout |
| E6 trials (10 flows) | see [E6](#e6-is-hystart-why-cubic-loses-so-few-packets-at-start-up) | `data/e6/hystart_on/`, `data/e6/hystart_off/` |
| E6 plot and table | `python3 plot_e6.py` | `plots/e6_hystart.png`, table on stdout |
| Interactive page | `python3 build_explore.py` | `explore.html` |

`run_single.py` builds the same network as `dumbbell.py` and runs the
handout's two commands for each trial (the `ss` sampler in the background,
then a 60 s `iperf3` flow), for 5 trials of each algorithm. `run_pair.py`
starts two flows together, one from each sender, each with its own sampler.

| File | Purpose |
|---|---|
| `dumbbell.py` | Topology and network setup; opens the Mininet CLI |
| `run_single.py` | Runs single-flow trials without typing at the CLI |
| `ccdata.py` | Parsers for the sampler files and the iperf3 JSON reports |
| `plotstyle.py` | Colours and axis styling shared by the plot scripts |
| `plot_e1.py` | E1 figure and summary table |
| `plot_e2.py` | E2 figure and summary table |
| `run_pair.py` | Runs two-flow trials (E3, E4) |
| `cc_pair_worker.py` | Sampler and timed flow start that `run_pair.py` runs inside each sender |
| `pairdata.py` | Readers, checks and statistics for the two-flow experiments |
| `plot_e3.py`, `plot_e4.py` | E3 and E4 figures |
| `plot_e5.py`, `plot_e6.py` | E5 and E6 figures and summary tables |
| `build_explore.py`, `explore_src.html` | Build `explore.html`, the interactive page, from the raw data |
| `data/<experiment>/` | Raw output per flow: `<name>_ss.txt.gz` (sampler, gzipped) and `<name>.json` (iperf3). Two-flow trials add `_snd0` / `_snd1` and keep the runner's logs beside them |

## Validation

Network: `--bw 50 --delay 10ms --buf 1`. Raw output:
[`data/validation/validation.txt`](data/validation/validation.txt).

| Check | Expected | Measured |
|---|---|---|
| `tc qdisc show dev s1-eth1` | htb and `netem limit 83` | htb and `netem limit 83` |
| `ping`, after the first reply | all near 20 ms | 20.1-20.2 ms (first reply 41.1 ms: ARP) |
| 30 s CUBIC flow, receiver | 47-48 Mbps | 47.7 Mbps |

**Why 47.7 and not 50 Mbps.** iperf3 counts TCP payload, 1448 bytes per
packet. The rate limiter counts the whole frame it sends, 1514 bytes: the
payload plus 12 bytes of TCP timestamps, 20 of TCP header, 20 of IP header and
14 of Ethernet header. So the payload rate is 50 x 1448 / 1514 = 47.8 Mbps.
The remaining 0.1 Mbps is slow start and the 35 retransmitted packets.

**An emulation artifact: a busy host.** The first Validation run measured
25.7 Mbps with the same code
([`validation_host_cpu_100pct.txt`](data/validation/validation_host_cpu_100pct.txt)).
A memory stress test was running on the Windows host at 100% CPU. Inside the
VM `top` showed 95% idle, but a busy loop in the VM was stalled 67-72% of the
time in chunks of about 10 ms: the host was taking the VM's CPUs away. The
rate limiter and the delay emulation both release packets from kernel timers,
and a descheduled CPU fires them late, so the link carried less than its
configured rate. With the stress test stopped the same run gave 47.7 Mbps. The
handout's CPU check (`top` in the VM) cannot see this, because the VM does not
know its CPUs were descheduled.

## E1. Single flow, cwnd(t)

Network: `--bw 50 --delay 10ms --buf 1`, so BDP = 83.4 packets and the
bottleneck queue holds B = 83 packets. One 60 s flow per trial, 5 trials per
algorithm. The left column shows the whole of trial 1; the right column zooms
in and overlays the model.

![cwnd over time for Reno, CUBIC and BBR](plots/e1_cwnd.png)

Every number below is the mean ± standard deviation over the 5 trials.

| Quantity | Model | Measured |
|---|---|---|
| Reno: cwnd peak before a loss | BDP + B = 166.4 packets | 166.4 ± 0.3 |
| Reno: cwnd after a loss / peak | 0.5 | 0.50 ± 0.00 |
| Reno: time between losses | 1.68 s textbook, 2.51 s queue-aware | 2.60 ± 0.01 s |
| CUBIC: cwnd peak before a loss | BDP + B = 166.4 packets | 165.5 ± 0.9 |
| CUBIC: cwnd after a loss / peak | β = 0.7 | 0.70 ± 0.00 |
| CUBIC: time between losses | K = 5.00 s | 3.38 ± 0.03 s |
| BBR: median cwnd | 2 × BDP = 166.8 packets | 183.6 ± 0.9 |
| BBR: time between ProbeRTT dips | 10 s + 0.2 s in ProbeRTT | 10.25 ± 0.02 s |

| | Reno | CUBIC | BBR |
|---|---|---|---|
| Throughput after 5 s (Mbps) | 47.8 ± 0.1 | 47.8 ± 0.0 | 46.9 ± 0.1 |
| Retransmits, first 2 s | 173 ± 3 | 9 ± 1 | 218 ± 2 |
| Retransmits, rest of the flow | 44 ± 4 | 26 ± 4 | 0 ± 1 |
| Mean RTT after 5 s (ms) | 31.0 ± 0.1 | 35.3 ± 0.1 | 24.1 ± 0.6 |

### Reno

The trace is the AIMD sawtooth. cwnd climbs until it reaches BDP + B, where
the pipe and the queue are both full and the next packet is dropped; then it
halves. The peak (166.4) and the halving (0.50) match the model exactly.

The shape of the climb does not match the textbook. The textbook sawtooth is a
straight line, because it adds one packet per RTT and treats RTT as constant.
Here RTT is not constant. With B = BDP, cwnd never falls below BDP, so there
is always a queue, and RTT = cwnd / C. It runs from 20 ms just after a loss to
40 ms just before the next one (measured mean 31.0 ms). One packet per RTT
then means dW/dt = C / W, which gives W(t) = sqrt(W0² + 2Ct): fast at first,
slower as the queue fills. That curve (dashed) stays within 1 packet of the
measured trace in all 103 cycles of the 5 trials. The
textbook line (dotted) predicts a loss every 1.68 s; the queue-aware model
predicts 2.51 s; the measurement is 2.60 s. The remaining 0.09 s is not in
either model. Fast recovery, about one RTT in which cwnd is held at ssthresh,
accounts for roughly half of it. We did not track down the rest.

### CUBIC

After a loss cwnd drops to 0.70 of the peak, which is β, and then follows the
concave half of the cubic: steep at first, flattening as it nears W_max. The
model curve (dashed), started at each loss with that loss's own W_max, stays
within 2 packets of the trace in a typical cycle (median of the largest error
per cycle: 1.8 packets, over 78 cycles).

Two things differ from the model.

- **The cycle is 3.38 s, not K = 5.00 s.** K is when the cubic gets back to
  W_max. But W_max here is the overflow point itself, BDP + B, and the curve is
  nearly flat there: it is already within 2 packets of W_max at 3.3 s. The
  queue overflows as soon as cwnd comes within about a packet of 166, so the
  flow never sees the plateau or the convex probing half of the curve.
- **15 of the 78 cycles are nearly straight** and miss the cubic by more than
  4 packets. Each followed a loss that came at or just below the previous
  peak, e.g. at cwnd 160 at 29 s in trial 1. Linux CUBIC reads a loss below
  the previous W_max as a new flow arriving (fast convergence) and sets W_max
  to 0.85 of the current cwnd, here 136. A cubic aimed at 136 would flatten
  out there, well short of the link's capacity. CUBIC also tracks what Reno
  would do, about 0.53 packets per RTT with β = 0.7, and uses whichever window
  is larger. In that cycle the trace follows the Reno-style line within 1
  packet all the way back to 167, and the cubic aimed at 136 not at all. So
  the straight cycles are CUBIC's TCP-friendly mode, which the lecture formula
  leaves out. We did not find out why the loss at 29 s came 6 packets early.

### BBR

BBR's cwnd does not show the ProbeBW cycle, and that is expected. BBR controls
its sending rate by pacing; cwnd is only a cap, set to cwnd_gain × BtlBw ×
RTprop with cwnd_gain = 2. So cwnd sits flat near 2 × BDP while the pacing gain
does the probing. The bottom panel shows the cycle: 1.25 for one phase to
probe for more bandwidth, 0.75 to drain the queue that created, then 1.0 for
six phases. A phase lasts about one RTprop (20 ms), and the cycle repeats
every 164 ms (median over 355 cycles in trial 1).

Every 10.25 s cwnd drops to 4 packets for 200 ms. This is ProbeRTT: BBR empties
the queue to re-measure RTprop once its estimate is 10 s old. The interval is
the 10 s filter window plus the 200 ms spent in ProbeRTT.

Two things differ from the model.

- **cwnd is 183.6, not 2 × BDP = 166.8.** BBR's own estimates are right: the
  sampler shows bw = 47.9 Mbps and mrtt = 20.1 ms, which is 83 packets. The
  extra 17 packets are headroom that Linux BBR adds on purpose: three send
  quanta so that pacing is not blocked by cwnd, and an allowance for ACKs that
  arrive in bursts.
- **Throughput is 46.9 Mbps, 0.9 below Reno and CUBIC.** During each ProbeRTT
  the flow sends almost nothing for 200 ms out of every 10.25 s, which is 2%
  of 47.8 Mbps.

BBR also keeps the queue shorter. Its mean RTT is 24.1 ms, against 31.0 ms for
Reno, whose queue swings from empty to full, and 35.3 ms for CUBIC, whose
queue swings from 40% full to full.

### Start-up losses

Most retransmissions happen in the first 2 s. Reno's slow start doubles cwnd
every RTT and reached 318 packets in trial 1, almost twice what the path
holds, before
the first loss was detected: 173 retransmits. BBR's Startup also overshoots
(218), and then loses nothing for the rest of the flow. CUBIC loses only 9,
because Linux CUBIC leaves slow start early when it sees RTT rising (HyStart).
[E6](#e6-is-hystart-why-cubic-loses-so-few-packets-at-start-up) tests that
explanation.

### Measurement notes

- **Sampling.** The sampler's `sleep 0.01` loop produced a sample every 12.8 ms
  (median), fine enough for a sawtooth that lasts seconds.
- **Wall-clock steps.** WSL stepped the VM's wall clock forward by 0.41-0.52 s
  ten times during the 15 trials. The sampler timestamps come from `date`, so
  each step looked like a half-second gap in the trace. The flows did not
  stall: across each gap the socket's `busy` counter (kernel clock) advanced
  12-16 ms and about 13 ms worth of data was acknowledged. `ccdata.read_ss`
  detects these steps with the `busy` counter and removes them.

## E2. Buffer size, queueing delay and utilization

Network: `--bw 50 --delay 10ms` with `--buf 0.1`, `1` and `4`, so the
bottleneck queue holds B = 8, 83 and 333 packets. One 60 s flow per trial, 5
trials per algorithm and buffer size.

- **Queueing delay** is the socket's smoothed RTT minus RTT_min (20.2 ms, from
  the Validation ping), over the samples after 5 s.
- **Peak** is the 99th percentile of those samples, so one odd sample does not
  set it. The prediction is a full buffer draining at the link rate:
  B / C = `--buf` × RTT_min.
- **Utilization** is U = x / C, with x the iperf3 throughput after 5 s and
  C = 50 Mbps. iperf3 counts payload only, so U cannot pass 1448 / 1514 = 0.956
  (see [Validation](#validation)).

![Queueing delay and utilization against buffer size](plots/e2_buffer.png)

Every number is the mean ± standard deviation over the 5 trials.

| B / BDP | Algorithm | Utilization U | Mean queueing delay (ms) | Peak queueing delay (ms) | Predicted peak B / C (ms) | Retransmits, whole flow |
|---|---|---|---|---|---|---|
| 0.1 | Reno | 0.748 ± 0.009 | 0.3 ± 0.0 | 1.9 ± 0.0 | 2.0 | 142 ± 37 |
| 0.1 | CUBIC | 0.835 ± 0.015 | 0.3 ± 0.0 | 1.9 ± 0.1 | 2.0 | 123 ± 40 |
| 0.1 | BBR | 0.925 ± 0.001 | 0.5 ± 0.0 | 2.0 ± 0.0 | 2.0 | 9020 ± 72 |
| 1 | Reno | 0.957 ± 0.001 | 10.8 ± 0.0 | 20.3 ± 0.0 | 20.2 | 214 ± 5 |
| 1 | CUBIC | 0.956 ± 0.000 | 15.0 ± 0.3 | 20.0 ± 0.0 | 20.2 | 39 ± 18 |
| 1 | BBR | 0.936 ± 0.000 | 3.4 ± 0.1 | 7.8 ± 0.0 | 20.2 | 219 ± 1 |
| 4 | Reno | 0.956 ± 0.003 | 57.6 ± 0.8 | 80.0 ± 0.0 | 80.8 | 429 ± 6 |
| 4 | CUBIC | 0.956 ± 0.002 | 66.0 ± 0.0 | 80.8 ± 0.0 | 80.8 | 39 ± 1 |
| 4 | BBR | 0.936 ± 0.000 | 3.3 ± 0.0 | 7.8 ± 0.0 | 80.8 | 0 ± 0 |

### Reno and CUBIC: the buffer sets the delay

Both treat loss as the only sign of congestion, so both keep growing cwnd
until the buffer overflows. Their peak queueing delay is the full buffer,
B / C, within 1 ms at every size. Making the buffer 4 times deeper makes the
delay 4 times longer and buys nothing: utilization is already at the 0.956
ceiling with `--buf 1`. With `--buf 4` CUBIC holds 66 ms of queue on average
on a path whose RTT is 20 ms, which is bufferbloat.

The mean sits below the peak because of the sawtooth. With `--buf 4` Reno's
queue swings between 30 and 80 ms as cwnd goes from half of BDP + B back up to
it. The queue-aware model from E1, W(t) = sqrt(W0² + 2Ct), gives a mean of
58.3 ms there and 11.1 ms with `--buf 1`; the measurements are 57.6 and 10.8.
CUBIC's mean is higher (66.0 and 15.0 ms) because it only cuts to 0.7 and
climbs back fast, so it spends more of each cycle near the top.

### A shallow buffer leaves the link idle

After a loss Reno's cwnd is (BDP + B) / 2. That is at least BDP, enough to
keep the link busy, only when B ≥ BDP, which is the lecture's buffer-sizing
rule. `--buf 1` and `--buf 4` meet it and reach the ceiling. `--buf 0.1` does
not: cwnd peaks at 91 packets and halves to 46, which is 55% of BDP, and the
link runs below capacity until cwnd climbs back to 83. cwnd is below BDP in
84% of the samples of trial 1.

- **Reno, U = 0.748.** An ideal sawtooth between 46 and 91 packets gives 0.78.
  The measured cwnd trace gives 0.762: 12 of the 270 losses cut the window
  more than once, and 18 came before cwnd reached 88. We did not track down the last 0.014.
- **CUBIC, U = 0.835.** It cuts to 0.68 of the peak in place of 0.5, and the
  concave climb gets it back near the peak quickly, so it spends less time
  below BDP.
- **BBR, U = 0.925.** It does not back off when packets are lost, so the
  buffer size barely changes its rate (0.936 with the deeper buffers).

Mean queueing delay is 0.3 ms for Reno and CUBIC with `--buf 0.1`: the queue
is empty most of the time, which is the other side of the idle link.

### BBR: delay does not depend on the buffer

The B / C prediction assumes the sender fills the buffer. BBR does not. It
paces at its estimate of the bottleneck rate, and the queue it builds comes
from its own probing: one phase at 1.25 times the rate for about one RTT_min
adds 0.25 × BDP = 21 packets, or 5 ms, and the 0.75 phase drains it. So the
mean is 3.4 ms with `--buf 1` and 3.3 ms with `--buf 4`, and the peak is
7.8 ms in both, against 20 and 80 ms for Reno and CUBIC. After start-up it
loses nothing. With `--buf 4` it loses nothing at all, because the start-up
overshoot fits in the buffer. The price is the 2% of throughput that ProbeRTT
costs (E1).

With `--buf 0.1` the same probing becomes a problem. BBR retransmits 8035 ± 71
packets after the first 5 s: 146 per second, 3.5% of what it sends, where Reno
and CUBIC lose about 2 per second. That is 24 packets per 164 ms gain cycle.
The probe phase lasted 28 ms on average here (17% of the samples have gain
1.25), which is 29 packets more than the link carries. The buffer holds 8, so
about 21 must be dropped; 24 were. BBRv1 does not treat those losses as a
signal, so it repeats this every cycle. It keeps the link at 0.925 by paying
for it in retransmissions, while a loss-based flow in the same buffer backs
off to 0.75. E4 tests what that does when the two share a link.

### CUBIC's whole curve shows up with the deep buffer

In E1 the flow never reached the plateau or the convex half of the cubic.
With `--buf 4` it does (top right panel). The cycles alternate, 4.6 s then
11.2 s in trial 1:

- **Short cycle.** W_max is 420, the previous peak. cwnd climbs the concave
  half and the buffer overflows at 416 = BDP + B, before the curve flattens.
  The cubic predicts 4.65 s for that climb.
- **Long cycle.** That loss came at 416, below the W_max of 420. Linux CUBIC
  reads that as a new flow taking capacity (fast convergence) and sets W_max
  to 0.85 × 416 = 354. cwnd flattens there: 354 − 83 = 271 packets of queue,
  65.5 ms, the plateau in the plot. Then the convex half probes upward until
  the buffer overflows again, this time overshooting to 420. The cubic
  predicts 10.9 s.

This is the fast-convergence mechanism that E1 inferred from its straight
cycles. There the Reno-style line was faster than a cubic aimed at the lowered
W_max. Here the window is 2.5 times larger, the Reno-style line would need
about 20 s for the same climb, and the cubic wins.

### Emulation artifact: host load inflates BBR's delay

An earlier run of these trials had a training job on the Windows host at about
55-60% CPU. BBR's mean queueing delay was 6.6 ± 1.8 ms with `--buf 1` (9
trials) and 7.4 ± 2.6 ms with `--buf 4` (7 trials), about twice the 3.4 ± 0.1
and 3.3 ± 0.0 ms above. Reno's and CUBIC's peak delay and utilization at those
buffer sizes did not change. Reno and CUBIC keep the
buffer full whether or not timers fire late. BBR's small queue depends on
packets leaving on time, and the VM cannot see that its CPUs were taken away
(see [Validation](#validation)). That explanation is our reading: we measured
the effect and did not test the mechanism.

The trials reported here ran with the host CPU logged every 5 s: 6-13% during
the `--buf 0.1` trials and 10% on average (short peaks to 37%) during the
`--buf 1` and `--buf 4` trials, which were rerun as whole sets. The loaded
trials are not in the repository.

E1's BBR flows probably carry some of the same inflation: their mean RTT of
24.1 ± 0.6 ms is 3.9 ms of queueing on the same network, with trials between
3.2 and 4.7 ms. The host CPU was not logged during E1. E1's Reno and CUBIC
trials agree with E2's to 0.1 ms.

## E3. Two flows, same algorithm, different RTTs

Network: `--bw 50 --delay 10ms --delay1 40ms --buf 1`. snd0 sends to rcv0 over
the short path and snd1 to rcv1 over the long one, both with the same
algorithm, for 60 s. Each sender has its own sampler, started before the two
iperf3 clients, which are launched together. Reno and CUBIC, 5 trials each.

```sh
sudo python3 run_pair.py --exp e3 --delay1 40ms --algos reno cubic --vm "YOUR VM description"
python3 plot_e3.py --delay1-ms 40 --algos reno cubic
```

![E3 throughput, measured RTT ratios, and sliding fairness](plots/e3_fairness.png)

Every entry is the mean ± standard deviation over the 5 trials. Throughput is
the mean of the 0.5 s iperf3 intervals that start at or after 5 s. RTT is the
mean smoothed RTT in that sender's `ss` samples over the same period. The
ratios and Jain's index are computed for each trial and then averaged. The
two-flow sampler stamps its samples with the monotonic clock.

| Algorithm | x0 (Mbps) | x1 (Mbps) | RTT0 (ms) | RTT1 (ms) | x0/x1 | RTT1/RTT0 | (RTT1/RTT0)^2 | Jain |
|---|---|---|---|---|---|---|---|---|
| Reno | 34.351 ± 1.590 | 13.539 ± 1.712 | 30.973 ± 0.195 | 91.063 ± 0.163 | 2.587 ± 0.490 | 2.940 ± 0.013 | 8.645 ± 0.079 | 0.840 ± 0.044 |
| CUBIC | 29.162 ± 2.644 | 18.835 ± 2.442 | 34.393 ± 0.087 | 94.448 ± 0.065 | 1.586 ± 0.360 | 2.746 ± 0.006 | 7.541 ± 0.032 | 0.949 ± 0.043 |

### What we see

- **Reno favors the short path by about the RTT ratio.** The short-RTT flow
  gets 2.59 times the throughput of the long one. The measured RTT ratio is
  2.94 and its square is 8.65. Per trial, the ratio misses the linear model by
  0.516 ± 0.227 and the squared model by 6.058 ± 0.416.
- **CUBIC shares more evenly.** Its throughput ratio is 1.59 and its Jain index
  0.949, against 2.59 and 0.840 for Reno.
- **Both get fairer during the flow.** Jain's index over a sliding 5 s window
  is 0.720 ± 0.071 in the first 5 s and 0.852 ± 0.121 in the last 5 s for Reno,
  and 0.851 ± 0.189 and 0.985 ± 0.017 for CUBIC.

### Why

Reno adds about one packet per RTT, so the flow with the shorter RTT grows its
window faster. What ratio that produces depends on how the two flows lose
packets. If they lose independently and with the same probability, the simple
model gives x0/x1 ≈ RTT1/RTT0. If the drop-tail queue overflows for both at
the same moments, the two share one loss-cycle length T, the average window
scales as T/RTT and the throughput as T/RTT², which is the squared ratio. Our
Reno result is close to the linear case. We did not compare the two cwnd
traces to see whether the losses were synchronized, so we cannot say more than
that.

CUBIC's growth depends mostly on the time since the last loss, not on the
RTT, which is why it is less biased. It is not unbiased: a window still becomes
a rate by dividing by the RTT, and at windows this small its Reno-friendly mode
and fast convergence also play a part.

The measured RTT ratio is 2.9 and not the 4 that `--delay1 40ms` against
`--delay 10ms` would give alone (80 ms against 20 ms). Both flows wait in the
same queue, and a shared queueing delay q turns the ratio into
(RTT1,min + q) / (RTT0,min + q). That is why the comparison above uses the
measured RTTs.

### Environment and data quality

E3 ran on kernel `6.18.58.1-microsoft-standard-WSL2` (Ubuntu on WSL2, 20
logical CPUs). The runner logged the VM's CPU use about once a second
(`data/e3/e3_d40_cpu.jsonl`): the busiest logical CPU peaked at 43.88% across
673 samples. That log covers the VM only, so it cannot rule out a busy host
(see [Validation](#validation)). The analysis script reported no parser or
sampling warnings.

## E4. BBR vs CUBIC

Network: `--bw 50 --delay 10ms` with `--buf 0.1`, `1` and `4` (8, 83 and 333
packets), restarted for each buffer size. BBR runs from snd0 to rcv0 and CUBIC
from snd1 to rcv1 at the same time for 60 s, over paths with the same delay.
5 trials per buffer size.

```sh
for buf in 0.1 1 4; do
  sudo python3 run_pair.py --exp e4 --buf "$buf" --vm "YOUR VM description" || break
done
python3 plot_e4.py
```

![E4 paired throughputs, throughput shares and fairness](plots/e4_competition.png)

Every entry is the mean ± standard deviation over the 5 trials. Each flow's
throughput x_i is the mean of its 0.5 s iperf3 intervals that start at or
after 5 s. The shares x_i / (x0 + x1) and Jain's index
J = (x0 + x1)² / [2(x0² + x1²)] are computed for each trial and then averaged.

| B / BDP | BBR x0 (Mbps) | CUBIC x1 (Mbps) | BBR share | CUBIC share | Jain |
|---|---|---|---|---|---|
| 0.1 | 44.844 ± 0.064 | 1.519 ± 0.027 | 0.967 ± 0.001 | 0.033 ± 0.001 | 0.534 ± 0.001 |
| 1 | 41.976 ± 0.284 | 5.104 ± 0.282 | 0.892 ± 0.006 | 0.108 ± 0.006 | 0.620 ± 0.007 |
| 4 | 19.139 ± 2.531 | 29.074 ± 2.608 | 0.397 ± 0.053 | 0.603 ± 0.053 | 0.952 ± 0.027 |

### What we see

BBR takes 97% of the throughput with the shallow buffer and 89% with
B = BDP, and it has the larger share in all 5 trials of both. With the deep
buffer the result reverses: CUBIC takes 60%, and BBR is below half in all 5
trials. Jain's index goes from 0.53 to 0.95 (0.5 means one flow has
everything, 1 means equal shares).

The two flows together carry 46.4, 47.1 and 48.2 Mbps. Throughput counts
payload only, so the link's ceiling is 47.8 Mbps (see
[Validation](#validation)); sender-side intervals can exceed it briefly
because of socket buffering.

### Why

This is the pattern the handout predicts: BBR dominates with shallow buffers
and CUBIC can win with deep ones. The mechanism we think is at work:

- **Shallow buffer.** A small queue overflows whenever either flow probes for
  more. CUBIC cuts its window at every loss. Linux BBRv1 sets its rate from its
  bandwidth and minimum-RTT estimates and mostly ignores loss: alone at this
  buffer size it retransmits about 8,000 packets in 60 s and keeps sending
  ([E2](#e2-buffer-size-queueing-delay-and-utilization)). BBR is still subject
  to loss recovery and its in-flight limit, so loss is not free for it.
- **Deep buffer.** CUBIC can keep much more data queued, and BBR, which paces
  and limits its own data in flight, ends up with the smaller share. BBR also
  does not get the short queue it keeps when alone, because CUBIC fills it.

We did not run a test that isolates either mechanism, and the split of
throughput alone does not prove one.

### Environment and data quality

E4 ran on the same machine as E3 (kernel `6.18.58.1-microsoft-standard-WSL2`,
Ubuntu on WSL2, 20 logical CPUs). The VM's CPU logs are
`e4_b0.1_cpu.jsonl`, `e4_b1_cpu.jsonl` and `e4_b4_cpu.jsonl` in `data/e4/`.
In the `--buf 0.1` runs at least one one-second sample shows a single logical
CPU at 90% or more; the other two logs stay below that. We did not rerun those
trials. Their five results agree closely (BBR share 0.967 ± 0.001). The
analysis script reported no parser or sampling warnings.

## E5. Random (non-congestion) loss

`--loss` puts random loss on the bottleneck's data direction (s1 to s2). We
used the five rates from the handout with `--buf 1`, `--bw 50` and
`--delay 10ms`, and ran one flow of each algorithm, 5 trials each. The
network is restarted for each loss rate (`run_single.py` takes `--loss`).

**Run length.** The 0.01% runs are 60 s flows. We ran short of time, so the
other four rates are 30 s flows (`--flow-s 30`, the handout's minimum).
Throughput is the mean of the 0.5 s intervals after the first 5 s either
way, so the numbers are comparable, but the 30 s runs average over fewer loss
cycles.

**Environment for E5 and E6:** WSL2 Ubuntu, kernel 6.6.87.2-microsoft-standard-WSL2,
8 virtual CPUs (machine 3 in [Environment](#environment)).

![E5 throughput against loss rate](plots/e5_loss.png)

Mean ± standard deviation over 5 trials. RTT is the mean smoothed `rtt` from
the sampler (after 5 s). Mathis is x = (MSS / RTT) · sqrt(3 / (2p)) with
MSS = 1448 B, using each algorithm's own mean RTT, capped at C = 50 Mbps.

| Loss p | Algorithm | Throughput (Mbps) | Mean RTT (ms) | Mathis (Mbps) |
|---|---|---|---|---|
| 0.0001 | Reno | 45.2 ± 0.9 | 27.4 ± 0.9 | 50.0 |
| 0.0001 | CUBIC | 46.4 ± 0.7 | 28.4 ± 0.7 | 49.9 |
| 0.0001 | BBR | 46.8 ± 0.2 | 24.3 ± 0.4 | - |
| 0.001 | Reno | 22.3 ± 1.9 | 20.5 ± 0.1 | 21.9 |
| 0.001 | CUBIC | 21.6 ± 1.3 | 20.3 ± 0.0 | 22.1 |
| 0.001 | BBR | 47.0 ± 0.2 | 23.8 ± 0.1 | - |
| 0.005 | Reno | 9.4 ± 0.5 | 21.0 ± 0.1 | 9.5 |
| 0.005 | CUBIC | 8.7 ± 0.4 | 20.8 ± 0.0 | 9.6 |
| 0.005 | BBR | 47.0 ± 0.1 | 23.2 ± 0.1 | - |
| 0.01 | Reno | 6.2 ± 0.2 | 21.5 ± 0.1 | 6.6 |
| 0.01 | CUBIC | 5.9 ± 0.5 | 21.3 ± 0.1 | 6.7 |
| 0.01 | BBR | 46.8 ± 0.3 | 22.6 ± 0.1 | - |
| 0.02 | Reno | 4.4 ± 0.2 | 22.0 ± 0.1 | 4.6 |
| 0.02 | CUBIC | 4.0 ± 0.2 | 21.9 ± 0.1 | 4.6 |
| 0.02 | BBR | 46.3 ± 0.2 | 22.1 ± 0.1 | - |

### What we see

- **Reno follows Mathis.** From p = 0.001 up, Reno is within about 7% of the
  model (22.3 vs 21.9 at p = 0.001, 4.4 vs 4.6 at p = 0.02). On the log-log
  plot both fall with slope -1/2, as sqrt(1/p) predicts. Random loss is the
  case Mathis is built for: every loss is an independent halving of cwnd, so
  the window settles near sqrt(3 / 2p) packets.
- **p = 0.0001 is limited by the link, not by loss.** Mathis predicts more
  than 50 Mbps, so it is capped at C. Reno measures 45.2, a bit under the
  47-48 Mbps the link can carry. At this loss rate the window has to reach
  about 120 packets between losses, and the BDP is only 83, so the flow
  spends time in a full queue (mean RTT is 27 ms, not 20 ms) and each loss
  still costs a halving. Mathis ignores that.
- **Mathis is slightly high at large p** (6.2 vs 6.6, 4.4 vs 4.6). The model
  assumes every loss is repaired by fast retransmit. At p = 1-2% the windows
  are only 10-15 packets, and some losses hit a small window with too few
  duplicate ACKs, so the flow waits for a timeout. Those stalls cost throughput
  and are not in the formula.
- **CUBIC tracks Reno, a little below it** (e.g. 8.7 vs 9.4 at p = 0.005).
  We expected CUBIC to differ. We think the reason is that CUBIC's cubic curve
  is slow to grow at windows this small and RTTs this short (20 ms), so its
  TCP-friendly mode, which grows like Reno, is the one in control. We did not
  test this directly. CUBIC also backs off by 0.7 instead of 0.5, which would
  raise it, so the small gap below Reno is not explained by the back-off
  factor. The gap is within about 1 to 2 standard deviations in most rows.
- **BBR barely changes: 47.0 Mbps at p = 0.001, 46.3 at p = 0.02.** BBR
  sets its sending rate from its bandwidth and minimum-RTT estimates and does
  not treat a loss as a congestion signal, so random loss does not shrink its
  window. It is 2.4 times Reno's rate at p = 0.001 and 10 times at p = 0.02.
  The small drop at 2% is the retransmitted packets taking some of the link.
  BBR's RTT is 2 to 4 ms above the 20 ms minimum because it keeps a small
  queue (its in-flight cap is 2 x BDP).
- **Receiver-side ceiling.** No flow exceeds about 47 Mbps even when loss is
  not the limit. As in the Validation section, 50 Mbps includes headers and
  iperf3 counts payload only.

## E6. Is HyStart why CUBIC loses so few packets at start-up?

**Claim we are testing.** In E1, CUBIC retransmitted only 9 packets in the
first 2 s while Reno retransmitted 173. We said that was HyStart, which makes
Linux CUBIC leave slow start early when it sees the RTT rising. We never
tested that, so E6 does.

**Hypothesis.** With HyStart turned off, CUBIC's slow start overshoots the
path the way Reno's does: cwnd goes well past BDP + B = 166 packets, and the
retransmits in the first 2 s rise to Reno's level. If the retransmits stay near
9, our E1 explanation is wrong.

**Setup.** The same network as E1 (`--bw 50 --delay 10ms --buf 1`), CUBIC
only, 5 trials with HyStart on and 5 with it off. HyStart is a module
parameter of the kernel's CUBIC, so we switch it between the two sets:

```sh
sudo python3 run_single.py --exp e6 --buf 1 --algos cubic --flow-s 30 --out data/e6/hystart_on
echo 0 | sudo tee /sys/module/tcp_cubic/parameters/hystart
sudo python3 run_single.py --exp e6 --buf 1 --algos cubic --flow-s 30 --out data/e6/hystart_off
echo 1 | sudo tee /sys/module/tcp_cubic/parameters/hystart    # put it back
python3 plot_e6.py
```

Flows are 30 s (we ran short of time; E1 used 60 s). We measure the peak cwnd
in the first 2 s, the retransmits in the first 2 s (the iperf3 intervals that
start before 2 s), and the steady-state throughput after 5 s, to check that
the rest of the flow is unchanged. Environment: same as E5. The Reno row is
the E1 data (60 s flows, same network), shown for comparison.

![E6 CUBIC start-up with and without HyStart](plots/e6_hystart.png)

Mean ± standard deviation over 5 trials.

| Case | Peak cwnd, first 2 s (packets) | Retransmits, first 2 s | Steady-state throughput (Mbps) |
|---|---|---|---|
| CUBIC, HyStart on | 172.0 ± 1.0 | 9.0 ± 0.0 | 47.8 ± 0.1 |
| CUBIC, HyStart off | 314.8 ± 11.2 | 237.0 ± 3.9 | 47.9 ± 0.1 |
| Reno (from E1) | 318.8 ± 6.4 | 173.4 ± 2.8 | 47.8 ± 0.1 |

**Result.** The hypothesis holds. With HyStart on, CUBIC leaves slow start
at 125 packets (119 in one trial), keeps growing more slowly to a peak of about
172, which is just past BDP + B = 166 (the path holds 83 in flight plus 83 in
the queue), and loses 9 packets. With HyStart off, its cwnd
keeps doubling to about 315 packets, the same peak as Reno's (319), and it
retransmits 237 packets in the first 2 s. So HyStart is what keeps CUBIC's
start-up clean. The steady-state throughput is the same in all three cases
(47.8 to 47.9 Mbps), so HyStart changes how the flow starts and leaves the long-run rate alone.

**Deviation: CUBIC without HyStart loses more than Reno** (237 vs 173), though
the peak cwnd is the same. Our guess is that after the
first loss CUBIC cuts cwnd to 70% where Reno cuts to 50%, so CUBIC keeps
sending a larger window into a queue that is already full and loses more
packets while it recovers. We did not test this. The Reno row also comes
from 60 s flows while the CUBIC rows are 30 s, but both numbers only cover the
first 2 s, so the flow length should not matter for them.

## Team and contributions

Each member ran their own experiments and wrote that part of the report.

- **An Ngo**: the emulated network and the single-flow tooling
  (`dumbbell.py`, `run_single.py`, `ccdata.py`, `plotstyle.py`), Validation,
  E1 and E2 (`plot_e1.py`, `plot_e2.py`), the interactive page
  (`build_explore.py`, `explore.html`), and the final edit of this report.
- **Kevin Chau**: the two-flow experiments, E3 and E4. The paired runner and
  its per-sender worker (`run_pair.py`, `cc_pair_worker.py`), the analysis
  (`pairdata.py`), and `plot_e3.py` and `plot_e4.py`.
- **Marl Jonson**: E5 and E6. Loss-rate file naming and the `--flow-s` option
  in `run_single.py`, `plot_e5.py`, `plot_e6.py`, and the HyStart experiment.
