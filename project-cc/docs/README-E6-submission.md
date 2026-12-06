# E6 and submission

Read [README.md](README.md) first and get Validation passing on your machine.

## E6: our own experiment

The handout asks for one experiment that tests a claim about congestion
control, with the hypothesis, the setup and the result stated.

Three candidates, cheapest first. All three reuse `run_single.py`, `ccdata.py`
and the plot scripts, so most of the work is the write-up. Pick one; option 1
is my suggestion.

### Option 1: HyStart is why CUBIC barely loses packets at start-up

- **Where it comes from.** Our E1 write-up says Reno retransmits 173 packets in
  the first 2 s and CUBIC only 9, and puts that down to HyStart, which makes
  Linux CUBIC leave slow start early. We never tested that. It's a claim we
  made, so it's a good one to check.
- **Hypothesis.** With HyStart off, CUBIC's slow start overshoots like Reno's:
  cwnd passes 300 packets and first-2-s retransmits rise to Reno's level.
- **Setup.** `--bw 50 --delay 10ms --buf 1`, CUBIC only, 5 trials with HyStart
  on and 5 with it off (about 12 minutes).

  ```sh
  sudo python3 run_single.py --exp e6 --buf 1 --algos cubic --out data/e6/hystart_on
  echo 0 | sudo tee /sys/module/tcp_cubic/parameters/hystart
  sudo python3 run_single.py --exp e6 --buf 1 --algos cubic --out data/e6/hystart_off
  echo 1 | sudo tee /sys/module/tcp_cubic/parameters/hystart    # put it back
  ```

- **Measure.** Peak cwnd in the first 2 s (`read_ss`), retransmits in the first
  2 s (`intervals[*].sum.retransmits` in the JSON), and steady-state throughput
  to show the rest of the flow is unchanged.
- **Could fail.** If the off trials still lose about 9 packets, our E1
  explanation is wrong and something else ends slow start early.

### Option 2: the straight CUBIC cycles are its TCP-friendly mode

- **Where it comes from.** E1 found 15 of 78 CUBIC cycles nearly straight and
  attributed them to fast convergence plus the TCP-friendly window.
- **Hypothesis.** With `tcp_friendliness` off, those cycles flatten at the
  lowered W_max instead of climbing in a straight line. With `fast_convergence`
  off as well, they disappear and every cycle follows the cubic.
- **Setup.** Same network, CUBIC, 5 trials for each switch setting. The
  switches are next to `hystart` in `/sys/module/tcp_cubic/parameters/`.
- **Measure.** Reuse `find_losses` and `cubic_model` from `plot_e1.py`: count
  the cycles that miss the cubic by more than 4 packets in each setting.
- **Cost.** More analysis than option 1, and the E1 section explains what to
  look for.

### Option 3: an AQM removes bufferbloat without costing throughput

- **Hypothesis.** E2 shows CUBIC holding an 81 ms queue with `--buf 4`.
  Replacing the drop-tail queue with CoDel keeps the queueing delay near
  CoDel's 5 ms target at the same utilization.
- **Setup.** After the network starts, swap the bottleneck's inner queue, then
  run the E2 trials again for `--buf 4`:
  `tc qdisc replace dev s1-eth1 parent 5:1 handle 10: codel limit 333`
  (I have not run this command; the HyStart switch in option 1 I have checked
  exists on our kernel.)
- **Cost.** Needs a small change to the runner to issue that command after
  `start_network`, and you must check with `tc -s qdisc show dev s1-eth1` that
  the rate limit still holds. The most new ground of the three.

Whichever you pick, write it up as `## E6.` in the main README: hypothesis,
setup (exact commands), result (plot with error bars and a table), and what the
result means for the claim.

## Submission tidy-up

Work through this once E3 to E6 are merged. The left column is what the
handout requires; the right is where we stand.

| Requirement | Status / what to do |
|---|---|
| Directory `project-cc` under the `cs158a` repo | Exists on branch `project-cc`. Merge to `main` and push before submitting |
| `dumbbell.py` and analysis scripts | Present. Check each has a docstring and comments that say why |
| Raw data, one folder per experiment under `data/` | `data/validation`, `data/e1`, `data/e2` exist. Add `e3` to `e6` |
| Consistent file naming | `<exp>_<setting>_<algo>_t<trial>`, plus `_snd0` / `_snd1` for two flows. Spot-check every folder |
| README: how to run each experiment and regenerate each plot | "How to run" table has E1 and E2. One row per experiment |
| README: environment (kernel, VM, CPU cores) | Lists An's machine. Add every machine that produced data, and which experiments ran on it |
| README: `##` heading for each experiment | `## Validation`, `## E1.` and `## E2.` exist. Need `## E3.` to `## E6.` |
| Every plot: axis labels with units | Check each PNG by eye |
| Every multi-trial result: error bars | Tables use mean ± std; plots need visible error bars |
| Explanations name the failed assumption or artifact | Read each section for "the model is wrong" style hand-waving |
| Code commented, modular, readable | Shared code belongs in `ccdata.py` / `plotstyle.py`, not copied between plot scripts |

### Final checks, in order

1. **Fresh clone test.** Clone the repo into a new folder, then run every
   `python3 plot_eN.py`. Each must finish and reproduce its PNG. This catches
   data files that were never committed.
2. **Numbers match.** Each plot script prints its table. Compare it with the
   table in the README; the README was filled in by hand.
3. **Links and images.** Open the README on GitHub and check every image
   renders and every link resolves.
4. **No leftovers.** No `__pycache__`, no uncompressed `_ss.txt` files, no
   scratch folders. Add a `.gitignore` for `__pycache__/`.
5. **These `docs/` pages.** They are for us, not the grader. Delete
   `project-cc/docs/` before submitting, or keep it if the team wants; it is
   not part of what the handout asks for. Leave the repo-root
   `docs/DECISIONS.md` alone, that's An's.
6. **Repo size.** `git count-objects -vH` should stay in the tens of MB. If it
   jumps, someone committed sampler files without gzip.
7. **Merge and push.** Merge `project-cc` into `main`, push, and confirm the
   URL we submit shows `project-cc/README.md`.

One thing to settle with An before merging: the wording in the README's E1
section is a first draft that An plans to rewrite, so don't polish it.
