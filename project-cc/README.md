# TCP Congestion Control Study: Reno vs CUBIC vs BBR

Measurements of three TCP congestion control algorithms on an emulated
dumbbell network, compared with the models from lecture.

## Environment

| | |
|---|---|
| Host | Windows 11 Pro |
| VM | WSL2, Ubuntu 24.04.4 LTS, 32 virtual CPUs, 30 GB RAM |
| Kernel | 6.6.87.2-microsoft-standard-WSL2 (BBR is BBRv1) |
| Tools | Mininet 2.3.0, Open vSwitch 3.3.9, iperf 3.16, Python 3.12, matplotlib 3.6.3 |

WSL2 is used in place of the Multipass VM from the handout. Both are Linux
VMs on Hyper-V. The host must be idle while trials run: see
[Validation](#validation) for what happens when it is not.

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

`run_single.py` builds the same network as `dumbbell.py` and runs the
handout's two commands for each trial (the `ss` sampler in the background,
then a 60 s `iperf3` flow), for 5 trials of each algorithm.

| File | Purpose |
|---|---|
| `dumbbell.py` | Topology and network setup; opens the Mininet CLI |
| `run_single.py` | Runs single-flow trials without typing at the CLI |
| `ccdata.py` | Parsers for the sampler files and the iperf3 JSON reports |
| `plotstyle.py` | Colours and axis styling shared by the plot scripts |
| `plot_e1.py` | E1 figure and summary table |
| `data/<experiment>/` | Raw output, two files per trial: `<name>_ss.txt.gz` (sampler, gzipped) and `<name>.json` (iperf3) |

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

**An emulation artifact worth knowing.** The first Validation run measured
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
accounts for roughly half of it. I did not track down the rest.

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
  leaves out. Why the loss at 29 s came 6 packets early I did not find.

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

### Measurement notes

- **Sampling.** The sampler's `sleep 0.01` loop produced a sample every 12.8 ms
  (median), fine enough for a sawtooth that lasts seconds.
- **Wall-clock steps.** WSL stepped the VM's wall clock forward by 0.41-0.52 s
  ten times during the 15 trials. The sampler timestamps come from `date`, so
  each step looked like a half-second gap in the trace. The flows did not
  stall: across each gap the socket's `busy` counter (kernel clock) advanced
  12-16 ms and about 13 ms worth of data was acknowledged. `ccdata.read_ss`
  detects these steps with the `busy` counter and removes them.
