# E3, E4, E5

Read [README.md](README.md) first and get Validation passing on your machine.

| Experiment | Trials | Run time | New code needed |
|---|---|---|---|
| E5: random loss, single flow | 75 | about 85 min | 1 line in `run_single.py`, `plot_e5.py` |
| E3: two flows, different RTTs | 10 | about 12 min | `run_pair.py`, `plot_e3.py` |
| E4: BBR vs CUBIC | 15 | about 17 min | `plot_e4.py` (reuses `run_pair.py`) |

**Suggested order:** make the E5 change and start E5 first, since it runs for
85 minutes on its own. Write `run_pair.py` while it runs. Don't run two
experiments at once: they share the VM and would disturb each other.

Keep the host quiet for all of it. E4 and E5 both involve BBR, and BBR is the
algorithm whose numbers moved when our host was busy (trap 1 in the start page).

## E5: random loss

Single flow, `--buf 1`, one network per loss rate, all three algorithms.

**Code change.** The handout names E5 files by loss rate (`e5_l0.1_reno_t1`),
but `run_single.py` always uses the buffer (`b<buf>`). In `main()`, replace the
`base = ...` line with:

```python
setting = f'l{a.loss:g}' if a.loss else f'b{a.buf:g}'
base = os.path.join(out, f'{a.exp}_{setting}_{algo}_t{trial}')
```

**Run.**

```sh
for loss in 0.01 0.1 0.5 1 2; do
  sudo python3 run_single.py --exp e5 --buf 1 --loss $loss
done
```

Check the first network before walking away: `tc qdisc show dev s1-eth1` should
show the loss on the netem line. Loss is only on the data direction
(s1 → s2); `dumbbell.py` already does that.

**Analysis (`plot_e5.py`).**

- Throughput per trial: `read_iperf(path)['mbps']`.
- Mathis prediction per trial: `x = (MSS / RTT) * sqrt(3 / (2p))`, with
  MSS = 1448 bytes, `p = loss / 100`, and RTT = the mean `rtt` of that trial's
  sampler file (`read_ss`, samples with `t >= 5`). Convert to bits per second.
- Cap the prediction at the link rate. Note that iperf3 can never report more
  than 47.8 Mbps on this link (payload is 1448 of every 1514 bytes sent), so
  say which cap you used.
- Plot throughput against p on log-log axes, one series per algorithm with
  error bars, and the Mathis curve on top.

**What to explain.** Mathis is a model of Reno, so compare Reno most closely
and say where and why it departs. Expected: BBR degrades far less than Reno and
CUBIC. Say why in terms of what each algorithm treats as a congestion signal.

## E3: two flows, same algorithm, different RTTs

```sh
sudo python3 dumbbell.py --bw 50 --delay 10ms --delay1 40ms --buf 1
```

`snd0` sends to `rcv0` (10.0.0.101), `snd1` to `rcv1` (10.0.0.102). Run Reno
and CUBIC, 5 trials each.

**New runner (`run_pair.py`).** Copy `run_single.py` and change `run_trial` to
start a sampler on each sender and both flows together. The shape:

```python
def sampler(rcv_ip):
    return (f"timeout {SAMPLER_S} sh -c 'while :; do date +%s.%N; "
            f"ss -tin dst {rcv_ip}:5201; sleep 0.01; done'")

def run_trial(snd0, snd1, algo0, algo1, base0, base1):
    for snd, ip, base in ((snd0, '10.0.0.101', base0), (snd1, '10.0.0.102', base1)):
        snd.cmd(f'{sampler(ip)} > {base}_ss.txt &')
    iperf = 'iperf3 -c {} -C {} -t 60 -i 0.5 -J --logfile {}.json'
    snd1.sendCmd(iperf.format('10.0.0.102', algo1, base1))   # returns at once
    snd0.cmd(iperf.format('10.0.0.101', algo0, base0))       # blocks for 60 s
    snd1.waitOutput()
    time.sleep(SAMPLER_S - FLOW_S + 1)
    for base in (base0, base1):
        snd0.cmd(f'gzip -f {base}_ss.txt')
```

Remember to delete an existing `.json` before each flow, as `run_single.py`
does. Take the two algorithms as separate options so E4 can reuse the script.

**File names** (handout): `e3_d40_reno_t1_snd0.json`,
`e3_d40_reno_t1_snd1.json`, and the matching `_ss.txt.gz`. `d40` is `--delay1`
in ms.

**Analysis (`plot_e3.py`).**

- `x_0`, `x_1`: `read_iperf` on each flow's JSON.
- `RTT_0`, `RTT_1`: the mean `rtt` from each sender's sampler file. Use the
  measured values, not `--delay`: both flows share the queue, so both RTTs
  include queueing delay and the real ratio is smaller than 80 / 20.
- Compare `x_0 / x_1` with `RTT_1 / RTT_0` and with `(RTT_1 / RTT_0)²`.
- Jain's index over a sliding 5 s window: 10 of the 0.5 s intervals from both
  JSON files, `J = (x_0 + x_1)² / (2 (x_0² + x_1²))`. Plot J against time.
  `read_iperf` only returns the mean, so add a small function to `ccdata.py`
  that returns the per-interval throughput (`intervals[*].sum.bits_per_second`).

**What to explain.** Whether Reno's ratio is closer to the RTT ratio or its
square, and why (the handout says the square is common with a drop-tail queue;
find the reason). Whether CUBIC is less RTT-dependent, and why its growth
function would make it so.

## E4: BBR vs CUBIC

BBR on `snd0`, CUBIC on `snd1`, same `--delay` for both, at `--buf 0.1`, `1`
and `4`. Restart the network for each buffer size. 5 trials each.

**File names:** `e4_b1_bbr_t1_snd0.json`, `e4_b1_cubic_t1_snd1.json`, and the
matching `_ss.txt.gz`.

**Analysis (`plot_e4.py`).** For each buffer size: each flow's share
`x_i / (x_0 + x_1)` and Jain's index, as mean ± std over the 5 trials.

**What to explain.** Expected: BBR dominates with the shallow buffer and CUBIC
can win with the deep one. E2 already shows the two halves of the reason for a
single flow: with `--buf 0.1` BBR keeps sending through about 9,000 losses per
minute while CUBIC backs off, and with `--buf 4` CUBIC fills an 81 ms queue
that BBR won't. Connect your result to that.

## Before you call an experiment done

- [ ] 5 trials of every setting in `data/eN/`, named as above
- [ ] No trend across the 5 trials of any setting (see trap 2)
- [ ] `python3 plot_eN.py` runs from a clean checkout and writes `plots/eN_*.png`
- [ ] Axis labels with units, error bars on every multi-trial point
- [ ] `## EN.` section in the main README with the plot, the table and the
      explanations
- [ ] A row for the experiment in the README's "How to run" table
- [ ] Your environment added to the README's Environment section if it differs
