#!/usr/bin/env python3
"""Run single-flow trials (E1, E2) on the dumbbell without typing at the CLI.

Each trial is the handout's two commands on snd0: start the cwnd/RTT sampler
in the background, then run a 60 s iperf3 flow to rcv0.

Usage (as root, from this directory):
    sudo python3 run_single.py --exp e1 --buf 1
    sudo python3 run_single.py --exp e2 --buf 4 --algos cubic --trials 5
    sudo python3 run_single.py --exp e5 --buf 1 --loss 0.1

Takes every dumbbell.py option as well. Output, in --out (default data/<exp>):
    <exp>_<setting>_<algo>_t<trial>_ss.txt.gz   sampler output, gzipped
    <exp>_<setting>_<algo>_t<trial>.json        iperf3 report
where <setting> is l<loss> when --loss is given (E5) and b<buf> otherwise.
"""
import os
import time

from mininet.log import setLogLevel

from dumbbell import make_parser, start_network, stop_network

RCV0 = '10.0.0.101'
SAMPLER_EXTRA_S = 5    # the sampler outlives the flow, to catch its end


def sampler_cmd(flow_s):
    """Poll ss about every 10 ms; each sample is a timestamp line, then ss
    output. Stops itself a few seconds after the flow ends."""
    return (f"timeout {flow_s + SAMPLER_EXTRA_S} sh -c 'while :; do date +%s.%N; "
            f"ss -tin dst {RCV0}:5201; sleep 0.01; done'")


def setting_tag(a):
    """The <setting> part of the file names: the option the experiment varies."""
    return f'l{a.loss:g}' if a.loss else f'b{a.buf:g}'


def run_trial(snd, algo, base, flow_s):
    """One flow of algo from snd; writes base_ss.txt.gz and base.json."""
    # iperf3 appends to an existing log file, which would break the JSON.
    if os.path.exists(f'{base}.json'):
        os.remove(f'{base}.json')
    # Sampler first, or the trace misses slow start.
    snd.cmd(f'{sampler_cmd(flow_s)} > {base}_ss.txt &')
    snd.cmd(f'iperf3 -c {RCV0} -C {algo} -t {flow_s} -i 0.5 -J '
            f'--logfile {base}.json')
    # Let the sampler exit before the next trial starts.
    time.sleep(SAMPLER_EXTRA_S + 1)
    # A 60 s trace is about 7 MB of mostly padding; gzip takes it to 0.5 MB.
    snd.cmd(f'gzip -f {base}_ss.txt')


def main():
    p = make_parser()
    p.add_argument('--exp', required=True, help='experiment name, e.g. e1')
    p.add_argument('--algos', nargs='+', default=['reno', 'cubic', 'bbr'])
    p.add_argument('--trials', type=int, default=5)
    p.add_argument('--flow-s', type=int, default=60, help='iperf3 flow length in s (default 60)')
    p.add_argument('--out', default=None, help='output directory (default data/<exp>)')
    a = p.parse_args()
    out = a.out or os.path.join('data', a.exp)
    os.makedirs(out, exist_ok=True)

    net = start_network(a)
    snd0 = net.get('snd0')
    try:
        # Trials outermost, so slow drift in the VM hits every algorithm
        # equally instead of only the one that happened to run last.
        for trial in range(1, a.trials + 1):
            for algo in a.algos:
                base = os.path.join(out, f'{a.exp}_{setting_tag(a)}_{algo}_t{trial}')
                print(f'*** {base}', flush=True)
                run_trial(snd0, algo, base, a.flow_s)
    finally:
        stop_network(net)


if __name__ == '__main__':
    setLogLevel('warning')
    main()
