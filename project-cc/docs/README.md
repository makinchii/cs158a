# Start here

Read this first, then your own page:

- E3, E4, E5: [README-E3-E5.md](README-E3-E5.md)
- E6 and submission: [README-E6-submission.md](README-E6-submission.md)

The assignment handout is the source of truth. These pages only cover what the
handout doesn't: what already exists, how we run things, and the traps we hit.

Due **Sunday Dec 6, 11:59pm**. We submit the repo URL.

## Where things stand

| Part | Status |
|---|---|
| `dumbbell.py` (topology) | Done |
| Validation | Done, passes |
| E1 | Done: data, plot, write-up in the main [README](../README.md) |
| E2 | Done: data, plot, write-up in the main [README](../README.md) |
| E3, E4 | Done: two-flow runner (`run_pair.py`), data, plots, write-ups in the main [README](../README.md) |
| E5 | Done: data, plot, write-up in the main [README](../README.md) |
| E6 | Done: HyStart on/off experiment, data, plot, write-up in the main [README](../README.md) |
| Submission tidy-up | Not started |

Everything lives on the `project-cc` branch, in the `project-cc/` folder.

```sh
git fetch origin
git switch project-cc
```

## Set up your VM (about 10 minutes)

Mininet only runs on Linux. Use whichever VM you have.

- **Windows:** WSL2 with Ubuntu 24.04. This is what E1 and E2 ran on.
- **macOS:** Multipass, as in the handout. On Apple Silicon you also need the
  busy loops from the handout's Environment section, or every delay is wrong.

Inside the VM:

```sh
sudo apt update
sudo apt install mininet openvswitch-switch iperf3 ethtool python3-matplotlib python3-numpy
sudo modprobe tcp_bbr
sysctl net.ipv4.tcp_available_congestion_control   # must list: reno cubic bbr
```

`modprobe tcp_bbr` does not survive a VM restart. WSL shuts its VM down after
about a minute of nothing running, so run it again whenever you come back. If
Mininet then fails to start its switches, run
`sudo service openvswitch-switch start`.

## Validate before you measure anything

Do this once on your machine. If it fails, your data will be wrong, so don't
skip it.

```sh
sudo python3 dumbbell.py --bw 50 --delay 10ms --buf 1
```

```
mininet> sh tc qdisc show dev s1-eth1
mininet> snd0 ping -c 10 10.0.0.101
mininet> snd0 iperf3 -c 10.0.0.101 -C cubic -t 30
mininet> exit
```

| Check | You should see |
|---|---|
| `tc` | `htb` and `netem ... limit 83` |
| `ping`, after the first reply | all within about 0.2 ms of 20 ms |
| `iperf3`, receiver line | 47 to 48 Mbps |

If the script crashed last time, clean up first: `sudo mn -c; sudo pkill iperf3`.

Write down your `uname -r`, VM type and `nproc`. The report has to list the
environment for every machine that produced data.

## How a trial runs

Don't type trials at the `mininet>` prompt. `run_single.py` builds the same
network as `dumbbell.py` and runs the handout's two commands (the `ss` sampler,
then a 60 s `iperf3` flow) for 5 trials of each algorithm:

```sh
sudo python3 run_single.py --exp e2 --buf 4      # 15 flows, about 17 minutes
python3 plot_e2.py                               # figure + Markdown table
```

Each trial leaves two files in `data/<exp>/`:

- `<name>_ss.txt.gz`: the sampler output, gzipped (7 MB becomes 0.5 MB)
- `<name>.json`: the iperf3 report

| File | What it gives you |
|---|---|
| `dumbbell.py` | `make_parser()`, `start_network(args)`, `stop_network(net)` |
| `run_single.py` | The single-flow trial loop. Copy its structure for new runners |
| `ccdata.py` | `read_ss(path)`: arrays of `t`, `cwnd`, `rtt`, `ssthresh`, `pacing_gain`. `read_iperf(path)`: steady-state Mbps and retransmits. `pm(values)`: "mean ± std" |
| `plotstyle.py` | One colour per algorithm, shared axis styling. Import `plt` from here |
| `plot_e1.py`, `plot_e2.py` | Worked examples: read trials, draw the figure, print the table |

On WSL, run trials from a folder on the Linux side (e.g. `~/cc-run`) and copy
`data/` back afterwards. Writing a sample every 10 ms to `/mnt/c` is slow.

## Traps we already hit

1. **A busy host ruins the data, and the VM can't tell you.** With a stress
   test running on Windows, a 50 Mbps link carried 25.7 Mbps while `top` in the
   VM showed 95% idle. With a training job using half the cores, Reno and CUBIC
   were fine but BBR's queueing delay doubled. Close everything heavy, check
   the *host's* CPU (Task Manager or Activity Monitor) before and during a run,
   and note it in the write-up.
2. **Five trials that trend up or down are a warning.** That's how we caught
   trap 1 the second time: throughput fell trial after trial.
3. **The sampler's clock jumps on WSL.** WSL steps the wall clock forward by
   about 0.45 s every minute or two, which looks like a stall in cwnd(t).
   `read_ss` removes the steps already, so use it rather than parsing the
   files yourself.
4. **Each sample lists two sockets.** iperf3 opens a control connection next to
   the data connection. `read_ss` keeps the data one. In a two-flow experiment,
   run one sampler per sender and parse each file separately.
5. **Piping commands into the Mininet CLI loses characters.** While a host
   command runs, the CLI forwards stdin to that host. Use a runner script.
6. **iperf3 appends to an existing `--logfile`**, which breaks the JSON. Delete
   the old file first (`run_single.py` does).

## What every experiment hands in

- `data/eN/`: raw files for all 5 trials of every setting, named as the handout
  says
- `plot_eN.py`: reads `data/eN/`, writes `plots/eN_*.png`, prints the table
- A `## EN.` section in the main README: the plot, the table, and an
  explanation of every deviation from the model
- A row in the README's "How to run" table

The handout's grading rules that are easy to miss:

- Every number is mean ± standard deviation over the 5 trials (`ccdata.pm`).
- Every plot has axis labels with units, and error bars on multi-trial results.
- "The model is wrong" is not an explanation. Name the assumption that fails
  or the emulation artifact responsible. The E1 section of the main README
  shows the level of detail we're aiming for.
