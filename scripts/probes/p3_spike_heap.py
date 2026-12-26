"""Probe 3's reference: Rust std's BinaryHeap sift algorithm, transcribed (the heap proposal's model,
cyrius/docs/development/proposals/archived/2026-12-02-stdlib-binary-heap.md), on mastishk 1.3.0's SpikeEvent order, driven by
the same generator as scripts/probes/p3_spike_heap.cyr. It prints the same trace. Nothing here runs Rust (ADR 001).

    python3 -I -B scripts/probes/p3_spike_heap.py <mode> <seed> <K> <M> > build/probes/p3.ref

Rust's SpikeEvent order (1.3.0's spiking.rs): a max-heap of
    other.arrival_ms.total_cmp(&self.arrival_ms).then_with(|| other.synapse.cmp(&self.synapse))
pops the earliest arrival (total_cmp), then the lower synapse. Here that is the plain ascending order under cmp, with
the sift functions written min-first.
"""
import struct
import sys

MASK = (1 << 64) - 1


def sift_up(d, pos, cmp):
    x = d[pos]
    while pos > 0:
        parent = (pos - 1) // 2
        if cmp(x, d[parent]) >= 0:
            break
        d[pos] = d[parent]
        pos = parent
    d[pos] = x
    return pos


def push(d, x, cmp):
    d.append(x)
    sift_up(d, len(d) - 1, cmp)


def pop(d, cmp):
    item = d.pop()
    if not d:
        return item
    item, d[0] = d[0], item
    end = len(d)
    x = d[0]
    pos = 0
    child = 1
    while child < end - 1:   # sift_down_to_bottom(0)
        if cmp(d[child + 1], d[child]) <= 0:
            child += 1
        d[pos] = d[child]
        pos = child
        child = 2 * pos + 1
    if child == end - 1:
        d[pos] = d[child]
        pos = child
    d[pos] = x
    sift_up(d, pos, cmp)
    return item


class Lcg:
    def __init__(self, seed):
        self.x = seed & MASK

    def __call__(self):
        self.x = (self.x * 6364136223846793005 + 1442695040888963407) & MASK
        return self.x >> 33


def sgn(a, b):
    return (a > b) - (a < b)


def total_key(b):
    """f64::total_cmp as a signed integer key."""
    k = b ^ (((-(b >> 63)) & MASK) >> 1)
    return k - (1 << 64) if k >> 63 else k


def cmp(a, b):
    c = sgn(total_key(a[0]), total_key(b[0]))
    return c if c else sgn(a[1], b[1])


def quarter_bits(k):
    return struct.unpack("<Q", struct.pack("<d", k * 0.25))[0]


def trace(mode, seed, K, M):
    rnd = Lcg(seed)
    out = []

    def make(k, i):
        if mode == 98:
            j = k - K // 2
            if k == 1:
                return (0x7FF8000000000000, i % 7)
            if k == 2:
                return (0xFFF8000000000000, i % 7)
            if j == 0:
                return (0x8000000000000000 if i & 1 else 0, i % 7)
            b = quarter_bits(abs(j)) | (0x8000000000000000 if j < 0 else 0)
            return (b, i % 7)
        if k > 0:
            return (quarter_bits(k), i % 7)
        return (0x8000000000000000 if i & 1 else 0, i % 7)

    def checkpoint(d):
        h = 0xcbf29ce484222325
        for e in d:
            for v in e:
                h = ((h ^ (v & MASK)) * 0x100000001b3) & MASK
        out.append("c %d %016x" % (len(d), h))

    d = []
    ident = 0
    checkpoint(d)
    for op in range(M):
        r = rnd() % 10
        if r < 6:
            push(d, make(rnd() % K, ident), cmp)
            ident += 1
        elif d:
            out.append("p %016x %d" % pop(d, cmp))
        if op % 1000 == 999:
            checkpoint(d)
    checkpoint(d)
    while d:
        out.append("d %016x %d" % pop(d, cmp))
    sys.stdout.write("\n".join(out) + "\n")


if __name__ == "__main__":
    trace(*map(int, sys.argv[1:5]))
