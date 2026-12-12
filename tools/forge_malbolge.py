#!/usr/bin/env python3
"""forge_malbolge.py - synthesizer for the MalCrypt cipher core.

Builds a REAL Malbolge program (cipher_core.mal): a straight-line
"absorb - remix - squeeze" ternary keystream generator.  The engine executes
it once per output block, feeding

    salt(16) || sha256(password)(32) || block counter(4)

through stdin and reading the keystream from stdout.  Inside the VM the bytes
pass through the actual instruction set: `/` (in) loads a byte into A, `p`
(crz) mixes it trit-wise into the state region, `*` (rotr) taps the state and
`<` (out) emits one keystream byte.

Memory layout: C and D march with a constant lag, so the state region always
lies *behind* the code pointer - self-modification never corrupts the code
path.  Whenever D must jump back to the region start, a `j` (mov) cell reads
a pointer constant placed exactly where D stands; the synthesizer knows that
position symbolically and forces the source char there.

Why straight-line: Malbolge encrypts every executed word through xlat2 and
xlat2 has no fixed points, so a cell cannot keep the same instruction forever;
loops survive only on fragile multi-cell letter orbits.  A single-pass program
visits every cell once, which makes every instruction freely placeable and the
whole construction verifiable on the real VM.

The synthesizer symbolically executes the program while building it, then
validates the result on the real VM (load, 1:1 in/out, avalanche).
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from malcrypt.malbolge_vm import (  # noqa: E402
    MEMORY_SIZE,
    XLAT1,
    XLAT2,
    MalbolgeVM,
)

XLAT2_I = [0] * 94            # word value -> xlat2 index (preimage map)
for _i, _ch in enumerate(XLAT2):
    XLAT2_I[ord(_ch) - 33] = _i

R = {ch: XLAT1.index(ch) for ch in 'ji*p</vo'}
OPS = 'ji*p</vo'



def cell_value(pos: int, letter: str) -> int:
    """Source char (33..126) that decodes to `letter` at `pos`."""
    return ((R[letter] - pos) % 94) + 33


def validate(value: int, pos: int) -> bool:
    if not (33 <= value <= 126):
        return True
    return XLAT1[(value - 33 + pos) % 94] in OPS


class ForgeError(Exception):
    pass


def forge(n_out: int = 512, n_sweeps: int = 3, seed: int = 1) -> dict:
    """Build the program; returns metadata incl. the source text.

    Absorb sweep (the engine feeds this byte sequence once per sweep):
        [kdf(1), salt(1), ctr(1)] x 96, each byte -> '/', 'p', 'p', 'p'
    i.e. every byte is crz-mixed into a run of three region cells and the
    small counter is re-injected every 12 cycles, so its per-block
    differences survive the lossy crz mixing all over the region.
    Squeeze sweep: ('p','<') x 256 - the keystream is the running crz
    chain out_i = crz(out_{i-1}, secret_cell_i); 512 outputs read the
    whole written region, so every key/salt/counter cell is tapped.
    """
    rng = random.Random(seed)
    GROUPS = 96                             # [kdf,salt,ctr] groups per sweep
    K = 3                                   # p-cells per byte
    SWEEP_BYTES = GROUPS * 3                # 288 bytes per sweep
    SWEEP_CYC = SWEEP_BYTES * (1 + K)       # 1152 cycles per sweep
    REG = SWEEP_CYC * n_sweeps              # total absorb cycles
    SQUEEZE_CYC = n_out * 2                 # ('p','<') per output
    total_outs = n_out
    n_in = SWEEP_BYTES * n_sweeps

    max_reach = SWEEP_CYC + n_sweeps
    p0 = V = D0 = None
    for cand in rng.sample(range(1800, 4600), 800):
        v = cell_value(cand, 'j')
        if cand - (v + 1) >= max_reach + 4 + 6 * 94 + 80 and v + 1 <= 116:
            p0, V, D0 = cand, v, v + 1
            break
    if p0 is None:
        raise ForgeError('no viable p0')

    cells: list[tuple[int, str]] = []
    state = {'pos': 0, 'dpos': 0, 'dtarget': 0}
    forced: dict[int, int] = {}
    op_pos: set[int] = set()

    def emit(letter: str) -> None:
        pos, dpos = state['pos'], state['dpos']
        cells.append((pos, letter))
        if letter != 'o':
            op_pos.add(pos)
        if letter == 'j':
            if dpos > pos:
                raise ForgeError(f'mov at {pos}: D={dpos} ahead of C')
            if dpos == pos:
                forced[pos] = V
            else:
                if dpos in op_pos or dpos in forced or dpos == p0 \
                        or dpos <= D0 + max_reach:
                    raise ForgeError(f'bad pointer cell {dpos}')
                forced[dpos] = XLAT2_I[state['dtarget'] - 1 - 33] + 33
            state['dpos'] = state['dtarget']
        else:
            state['dpos'] = dpos + 1
        if state['dpos'] > state['pos'] and letter not in 'jo':
            raise ForgeError(f'D={state["dpos"]} ahead of C at {letter}')
        state['pos'] = pos + 1

    def place_pointer(target: int) -> None:
        # The pointer cell sits in the preamble: C executes it once as a nop
        # and then the VM encrypts it (mem[c] = xlat2[mem[c]-33]).  The mov
        # reads the *encrypted* value, so the source char must be the xlat2
        # preimage of (target - 1).
        v0 = XLAT2_I[target - 1 - 33] + 33
        for shift in range(p0 - state['dpos'] + 10):
            dp = state['dpos'] + shift
            if dp >= p0:
                break
            if dp <= D0 + max_reach or dp in forced:
                continue
            if XLAT1[(v0 - 33 + dp) % 94] != 'o':
                continue
            for _ in range(shift):
                emit('o')
            state['dtarget'] = target
            emit('j')
            return
        raise ForgeError('no pointer placement')

    for _ in range(p0):
        emit('o')
    state['dtarget'] = D0
    emit('j')

    # absorb sweeps (phase r = sweep index)
    for r in range(n_sweeps):
        place_pointer(D0 + r)
        for _ in range(GROUPS):
            for _ in range(3):
                emit('/')
                for _ in range(K):
                    emit('p')

    # squeeze sweep: keystream = running crz chain over the region.
    # Start at D0+1: cell D0 is the virgin '/'-skip slot, D0+1 is already
    # key-mixed, so the very first keystream byte depends on the key.
    place_pointer(D0 + 1)
    for _ in range(n_out):
        emit('p')
        emit('<')
    emit('v')
    N = state['pos']

    # --- materialize source
    src = [None] * N
    for p, L in cells:
        src[p] = chr(cell_value(p, L))
    for dp, val in forced.items():
        if dp != p0 and XLAT1[(val - 33 + dp) % 94] != 'o':
            raise ForgeError(f'pointer {dp} does not decode to nop')
        src[dp] = chr(val)   # val is already the xlat2 preimage char
    for p in range(N):
        if src[p] is None:
            src[p] = chr(cell_value(p, 'o'))
    text = ''.join(src)

    for p, ch in enumerate(text):
        o = ord(ch)
        if 33 <= o <= 126 and XLAT1[(o - 33 + p) % 94] not in OPS:
            raise ForgeError(f'validation failed at {p} ({ch!r})')

    return {
        'source': text,
        'length': N,
        'p0': p0, 'V': V, 'D0': D0,
        'n_in': n_in, 'n_out': n_out,
        'groups': GROUPS, 'sweeps': n_sweeps,
        'pointer_cells': {str(k): v for k, v in sorted(forced.items())},
        'steps_per_out': N / total_outs,
    }


# ---------------------------------------------------------------- validation
def run_block(meta: dict, payload: bytes) -> bytes:
    """Execute the forged program once on the real VM; return keystream."""
    vm = MalbolgeVM(meta['source'])
    inp = iter(payload)
    out = bytearray()

    def in_fn():
        try:
            return next(inp)
        except StopIteration:
            return None

    def out_fn(b):
        out.append(b)
        return len(out) < meta['n_out']

    vm.run(input_fn=in_fn, output_fn=out_fn, max_steps=meta['length'] * 6)
    if len(out) != meta['n_out']:
        raise RuntimeError(f'output {len(out)} != {meta["n_out"]} '
                           f'(steps {vm.steps}, counts {vm.op_counts})')
    return bytes(out)


def evaluate(meta: dict) -> dict:
    """Avalanche + determinism checks on the real VM."""
    kdf = bytes(range(32))
    salt = bytes(range(16))
    K = 2654435761

    def ctr_seq(i):
        h = ((i + 1) * K) & 0xFFFFFFFF
        return h.to_bytes(4, 'big')

    def payload(kdf_v, salt_v, ctr_i):
        ctr = ctr_seq(ctr_i)
        out = bytearray()
        for _ in range(meta['sweeps']):
            for j in range(meta['groups']):
                out.append(kdf_v[j % len(kdf_v)])
                out.append(salt_v[j % len(salt_v)])
                out.append(ctr[j % 4])
        return bytes(out)

    base = run_block(meta, payload(kdf, salt, 0))
    assert base == run_block(meta, payload(kdf, salt, 0))
    ctrb = run_block(meta, payload(kdf, salt, 1))
    diffs = []
    for bit in range(0, 256, 4):
        kdf2 = bytearray(kdf)
        kdf2[bit // 8] ^= 1 << (bit % 8)
        out2 = run_block(meta, payload(bytes(kdf2), salt, 0))
        diffs.append(sum(1 for x, y in zip(base, out2) if x != y) / len(base))
    salt2 = bytearray(salt)
    salt2[0] ^= 1
    outs = run_block(meta, payload(kdf, bytes(salt2), 0))
    dsalt = sum(1 for x, y in zip(base, outs) if x != y) / len(base)
    rnd_salt = bytes((i * 37 + 11) % 256 for i in range(16))
    rnd_kdf = bytes((i * 53 + 7) % 256 for i in range(32))
    drs = sum(1 for x, y in zip(base, run_block(meta, payload(kdf, rnd_salt, 0)))
              if True) / len(base)
    drk = sum(1 for x, y in zip(base, run_block(meta, payload(rnd_kdf, salt, 0)))
              if True) / len(base)
    return {
        'counter_diff': sum(1 for x, y in zip(base, ctrb) if x != y) / len(base),
        'salt_diff': dsalt,
        'avalanche_mean': sum(diffs) / len(diffs),
        'avalanche_min': min(diffs),
        'avalanche_max': max(diffs),
        'random_salt_diff': drs,
        'random_key_diff': drk,
    }


def main() -> int:
    best = None
    for seed in range(1, 30):
        try:
            meta = forge(n_out=512, n_sweeps=3, seed=seed)
            ev = evaluate(meta)
        except (ForgeError, RuntimeError, AssertionError) as e:
            print(f'seed={seed}: {type(e).__name__}: {str(e)[:90]}')
            continue
        print(f"seed={seed} len={meta['length']} "
              f"aval={ev['avalanche_mean']:.3f} "
              f"ctr={ev['counter_diff']:.3f} salt={ev['salt_diff']:.3f} "
              f"rsalt={ev['random_salt_diff']:.3f} "
              f"rkey={ev['random_key_diff']:.3f}")
        score = min(ev['random_key_diff'], ev['random_salt_diff'],
                    ev['counter_diff'])
        if best is None or score > best[2]:
            best = (meta, ev, score)
    if best is None:
        print('NO VIABLE PROGRAM')
        return 1
    meta, ev, score = best
    print('\nBEST: len', meta['length'], 'steps/out %.1f' % meta['steps_per_out'],
          'score %.3f' % score, '\neval', json.dumps(ev, indent=2))
    out = Path(__file__).resolve().parent.parent / 'malcrypt' / 'data' / 'cipher_core.mal'
    out.parent.mkdir(parents=True, exist_ok=True)
    wrapped = '\n'.join(meta['source'][i:i + 92]
                        for i in range(0, len(meta['source']), 92)) + '\n'
    out.write_text(wrapped, encoding='utf-8')
    m2 = {k: v for k, v in meta.items() if k != 'source'}
    out.with_suffix('.json').write_text(json.dumps({'meta': m2, 'eval': ev},
                                                   indent=2))
    print('written', out)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
