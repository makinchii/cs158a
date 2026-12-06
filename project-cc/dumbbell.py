#!/usr/bin/env python3
"""Dumbbell topology for the TCP congestion control project.

    snd0 --[delay d ]--+                                         +-- rcv0
                       |-- s1 ==[bottleneck: C, buffer B]== s2 --|
    snd1 --[delay d1]--+                                         +-- rcv1

Usage:
    sudo python3 dumbbell.py [--bw 50] [--delay 10ms] [--delay1 40ms]
                             [--buf 1] [--loss 0]

Addresses: snd<i> = 10.0.0.<1+i>, rcv<i> = 10.0.0.<101+i>
Bottleneck queue: s1-eth1 (s1 -> s2 direction)

Complete every TODO. Keep the command-line options, host names, and
addresses unchanged: the commands in the handout depend on them.
"""
import argparse
import os

from mininet.cli import CLI
from mininet.link import TCLink
from mininet.log import setLogLevel
from mininet.net import Mininet
from mininet.node import OVSBridge
from mininet.topo import Topo

MTU = 1500  # bytes


class Dumbbell(Topo):
    def build(self, n=2, bw=50, delay='10ms', delay1=None, q=83, loss=0):
        """n:      number of sender/receiver pairs
           bw:     bottleneck capacity C in Mbps
           delay:  one-way delay d on each sender link (e.g. '10ms')
           delay1: one-way delay d1 for snd1 only (E3); None = same as delay
           q:      bottleneck buffer B in packets
           loss:   random loss on the bottleneck in percent (E5)"""
        s1, s2 = self.addSwitch('s1'), self.addSwitch('s2')

        # Bottleneck. Added first so its ends are named s1-eth1 / s2-eth1.
        # Each side shapes the packets it sends: params1 is s1 -> s2 (data),
        # params2 is s2 -> s1 (ACKs). Both are limited to bw with a q-packet
        # queue; random loss is on the data direction only.
        # No delay here: netem counts packets sitting in its delay line
        # against max_queue_size, so delay would silently shrink the buffer.
        self.addLink(s1, s2,
                     params1=dict(bw=bw, max_queue_size=q, loss=loss),
                     params2=dict(bw=bw, max_queue_size=q))

        for i in range(n):
            snd = self.addHost(f'snd{i}', ip=f'10.0.0.{1 + i}/24')
            rcv = self.addHost(f'rcv{i}', ip=f'10.0.0.{101 + i}/24')

            # Propagation delay lives on the sender's access link. TCLink
            # delays each direction, so RTT_min = 2 * d. The queue is large
            # so that only the bottleneck ever drops packets.
            d = delay1 if (i == 1 and delay1) else delay
            self.addLink(snd, s1, delay=d, max_queue_size=10000)
            self.addLink(rcv, s2)


def delay_seconds(delay):
    """Convert a tc-style delay string such as '10ms' to seconds."""
    for unit, scale in (('us', 1e-6), ('ms', 1e-3), ('s', 1)):
        if delay.endswith(unit):
            return float(delay[:-len(unit)]) * scale
    raise ValueError(f'delay needs a unit (us, ms or s): {delay!r}')


def make_parser():
    """The network options. Trial runners add their own options to this."""
    p = argparse.ArgumentParser()
    p.add_argument('--bw', type=float, default=50,
                   help='bottleneck capacity C in Mbps (default 50)')
    p.add_argument('--delay', default='10ms',
                   help='one-way delay d on each sender link; RTT_min = 2d (default 10ms)')
    p.add_argument('--delay1', default=None,
                   help='one-way delay d1 for snd1 only, for E3 (default: same as --delay)')
    p.add_argument('--buf', type=float, default=1,
                   help='bottleneck buffer B in units of BDP (default 1)')
    p.add_argument('--loss', type=float, default=0,
                   help='random loss on the bottleneck in percent, for E5 (default 0)')
    return p


def start_network(a):
    """Build and start the dumbbell for the parsed options a, with offload
    off and an iperf3 server on each receiver. Returns the Mininet object."""
    # BDP = C x RTT_min is in bits; max_queue_size is in packets, so divide
    # by the bits in one MTU-sized packet. Uses snd0's delay (--delay).
    rtt = 2 * delay_seconds(a.delay)
    bdp_pkts = a.bw * 1e6 * rtt / (8 * MTU)
    q = max(1, round(a.buf * bdp_pkts))
    print(f'*** RTT_min = {rtt * 1000:.0f} ms, BDP = {bdp_pkts:.0f} pkts, '
          f'B = {a.buf} x BDP = {q} pkts')

    topo = Dumbbell(bw=a.bw, delay=a.delay, delay1=a.delay1, q=q, loss=a.loss)
    # Standalone learning switches: no OpenFlow controller needed
    net = Mininet(topo=topo, link=TCLink, switch=OVSBridge, controller=None)
    net.start()

    # Clean cwnd traces: no TCP/Generic Segmentation Offload (TSO/GSO) or
    # Generic Receive Offload (GRO) anywhere, so the queue
    # limit counts real 1500 B packets rather than 64 KB super-packets
    for node in net.hosts + net.switches:
        for intf in node.intfNames():
            if intf != 'lo':
                node.cmd(f'ethtool -K {intf} tso off gso off gro off')

    for h in net.hosts:
        # Don't reuse cached ssthresh from the previous trial
        h.cmd('sysctl -w net.ipv4.tcp_no_metrics_save=1')
        if h.name.startswith('rcv'):
            h.cmd('iperf3 -s -D')
    return net


def stop_network(net):
    os.system('pkill -f "iperf3 -s"')
    net.stop()


def main():
    net = start_network(make_parser().parse_args())
    CLI(net)
    stop_network(net)


if __name__ == '__main__':
    setLogLevel('info')
    main()
