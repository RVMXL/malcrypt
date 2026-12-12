"""Malbolge virtual machine (strict Ben Olmstead 1998 specification).

Faithful Python port of the original reference interpreter semantics:
  * ternary memory of 59049 words (trits 0..2, word 0..59048),
  * registers A, C, D,
  * instruction dispatch via xlat1[(mem[C] - 33 + C) % 94],
  * post-execution encryption of the instruction word via xlat2,
  * the ternary "crazy" operation crz,
  * nonary-table implementation of crz exactly as in the reference code.

Reference: Ben Olmstead, "malbolge.c", 1998 (public domain).
"""

from __future__ import annotations

from typing import Callable, Optional

MEMORY_SIZE = 59049          # 3**10
MAX_WORD = 59048             # 3**10 - 1
EOF_WORD = 59048             # value stored into A on end-of-input

# The two translation tables (verbatim from the reference interpreter).
XLAT1 = (
    '+b(29e*j1VMEKLyC})8&m#~W>qxdRp0wkrUo[D7,XTcA"lI'
    '.v%{gJh4G\\-=O@5`_3i<?Z\';FNQuY]szf$!BS/|t:Pn6^Ha'
)
XLAT2 = (
    '5z]&gqtyfr$(we4{WP)H-Zn,[%\\3dL+Q;>U!pJS72FhOA1C'
    'B6v^=I_0/8|jsb9m<.TVac`uY*MK\'X~xDl}REokN:#?G"i@'
)

assert len(XLAT1) == 94 and len(XLAT2) == 94

OP_LETTERS = 'ji*p</vo'
OP_NAMES = {
    'j': 'mov',   # D = [D]
    'i': 'jmp',   # C = [D]
    '*': 'rotr',  # A = [D] = rotr([D])
    'p': 'crz',   # A = [D] = crz(A, [D])
    '<': 'out',   # print A % 256
    '/': 'in',    # A = input byte (EOF -> 59048)
    'v': 'hlt',   # halt
    'o': 'nop',
}

_XL1 = [ord(ch) for ch in XLAT1]           # index -> word value of op letter
_XL2 = [ord(ch) - 33 for ch in XLAT2]      # index -> word value (0..93)

# Nonary implementation of the crazy operation (verbatim table from the
# reference interpreter: o[y][x], x = A, y = [D]).
_O9 = (
    (4, 3, 3, 1, 0, 0, 1, 0, 0),
    (4, 3, 5, 1, 0, 2, 1, 0, 2),
    (5, 5, 4, 2, 2, 1, 2, 2, 1),
    (4, 3, 3, 1, 0, 0, 7, 6, 6),
    (4, 3, 5, 1, 0, 2, 7, 6, 8),
    (5, 5, 4, 2, 2, 1, 8, 8, 7),
    (7, 6, 6, 7, 6, 6, 4, 3, 3),
    (7, 6, 8, 7, 6, 8, 4, 3, 5),
    (8, 8, 7, 8, 8, 7, 5, 5, 4),
)
_P9 = (1, 9, 81, 729, 6561)

# Trit-level crazy table derived from _O9 (rows: A trit, cols: [D] trit).
CRZ_TRITS = (
    (1, 1, 2),
    (0, 0, 2),
    (0, 2, 1),
)


def crazy(a: int, d: int) -> int:
    """The ternary *crazy* operation crz(a, d), applied trit-wise."""
    i = 0
    for p in _P9:
        i += _O9[d // p % 9][a // p % 9] * p
    return i


def rotr(v: int) -> int:
    """Rotate the 10 trits of *v* one position to the right."""
    return v // 3 + v % 3 * 19683


class MalbolgeError(Exception):
    """Base class for Malbolge VM errors."""


class MalbolgeLoadError(MalbolgeError):
    """Invalid program source."""


class MalbolgeRuntimeError(MalbolgeError):
    """Execution fault (invalid instruction word)."""


class MalbolgeVM:
    """A Malbolge machine. One instance executes one program run."""

    def __init__(self, program: str | bytes, memory: Optional[list[int]] = None):
        if memory is None:
            self.mem = self.build_memory(program)
        else:
            if len(memory) != MEMORY_SIZE:
                raise MalbolgeLoadError('memory template has wrong size')
            self.mem = memory
        self.a = 0
        self.c = 0
        self.d = 0
        self.steps = 0
        self.halted = False
        self.last_op = 'nop'
        self.op_counts = {name: 0 for name in OP_NAMES.values()}

    # ------------------------------------------------------------------ load
    @staticmethod
    def build_memory(program: str | bytes) -> list[int]:
        """Load the program image and auto-fill the rest of memory."""
        if isinstance(program, str):
            program = program.encode('latin-1', errors='replace')
        mem = [0] * MEMORY_SIZE
        i = 0
        for byte in program:
            if byte in (9, 10, 11, 12, 13, 32):   # whitespace is skipped
                continue
            if i >= MEMORY_SIZE:
                raise MalbolgeLoadError('program longer than memory')
            if 33 <= byte <= 126:
                if XLAT1[(byte - 33 + i) % 94] not in OP_LETTERS:
                    raise MalbolgeLoadError(
                        f'invalid character {chr(byte)!r} at source position {i}'
                    )
            mem[i] = byte
            i += 1
        xl1 = _XL1
        while i < MEMORY_SIZE:
            mem[i] = crazy(mem[i - 1], mem[i - 2])
            i += 1
        return mem

    # ------------------------------------------------------------- execution
    def run(
        self,
        input_fn: Optional[Callable[[], Optional[int]]] = None,
        output_fn: Optional[Callable[[int], bool]] = None,
        max_steps: int = 0,
    ) -> None:
        """Execute until halt, max_steps, or output_fn returns False.

        input_fn  -> next input byte (0..255) or None for EOF.
        output_fn -> called with each output byte; return False to stop.
        """
        mem = self.mem
        xl1 = _XL1
        xl2 = _XL2
        o9 = _O9
        p1, p2, p3, p4, p5 = _P9
        a = self.a
        c = self.c
        d = self.d
        steps = self.steps
        size = MEMORY_SIZE
        last = size - 1
        cnt_nop = cnt_mov = cnt_jmp = 0
        cnt_rotr = cnt_crz = cnt_out = cnt_in = cnt_hlt = 0
        last_op = 'nop'
        try:
            while max_steps == 0 or steps < max_steps:
                steps += 1
                v = mem[c]
                if v < 33 or v > 126:
                    raise MalbolgeRuntimeError(
                        f'invalid instruction word {v} at position {c} '
                        f'(step {steps})'
                    )
                letter = xl1[(v - 33 + c) % 94]
                if letter == 111:                       # 'o' nop
                    cnt_nop += 1
                    last_op = 'nop'
                elif letter == 112:                     # 'p' crz
                    x = mem[d]
                    i = (o9[x // p1 % 9][a // p1 % 9]
                         + o9[x // p2 % 9][a // p2 % 9] * 9
                         + o9[x // p3 % 9][a // p3 % 9] * 81
                         + o9[x // p4 % 9][a // p4 % 9] * 729
                         + o9[x // p5 % 9][a // p5 % 9] * 6561)
                    a = mem[d] = i
                    cnt_crz += 1
                    last_op = 'crz'
                elif letter == 106:                     # 'j' mov
                    d = mem[d]
                    cnt_mov += 1
                    last_op = 'mov'
                elif letter == 105:                     # 'i' jmp
                    c = mem[d]
                    cnt_jmp += 1
                    last_op = 'jmp'
                elif letter == 42:                      # '*' rotr
                    x = mem[d]
                    a = mem[d] = x // 3 + x % 3 * 19683
                    cnt_rotr += 1
                    last_op = 'rotr'
                elif letter == 60:                      # '<' out
                    cnt_out += 1
                    last_op = 'out'
                    if output_fn is not None and output_fn(a & 255) is False:
                        return
                elif letter == 47:                      # '/' in
                    cnt_in += 1
                    last_op = 'in'
                    if input_fn is None:
                        a = EOF_WORD
                    else:
                        x = input_fn()
                        a = EOF_WORD if x is None else (x & 255)
                elif letter == 118:                     # 'v' hlt
                    cnt_hlt += 1
                    last_op = 'hlt'
                    self.halted = True
                    return
                else:                                   # any other letter: nop
                    cnt_nop += 1
                    last_op = 'nop'
                # encrypt the executed (or jumped-to) instruction, step pointers
                w = mem[c] - 33
                if 0 <= w <= 93:
                    mem[c] = xl2[w] + 33
                else:
                    raise MalbolgeRuntimeError(
                        f'cannot encrypt word {mem[c]} at position {c} '
                        f'(step {steps})'
                    )
                c = 0 if c == last else c + 1
                d = 0 if d == last else d + 1
        finally:
            self.a, self.c, self.d = a, c, d
            self.steps = steps
            self.last_op = last_op
            self.op_counts = {
                'nop': cnt_nop, 'mov': cnt_mov, 'jmp': cnt_jmp,
                'rotr': cnt_rotr, 'crz': cnt_crz, 'out': cnt_out,
                'in': cnt_in, 'hlt': cnt_hlt,
            }

    # ------------------------------------------------------------- reporting
    def snapshot(self) -> dict:
        return {
            'a': self.a,
            'c': self.c,
            'd': self.d,
            'steps': self.steps,
            'op_counts': dict(self.op_counts),
            'last_op': self.last_op,
            'halted': self.halted,
        }
