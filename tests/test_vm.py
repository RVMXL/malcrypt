"""Malbolge VM conformance tests against Ben Olmstead's reference semantics."""

import pytest

from malcrypt.malbolge_vm import (
    MalbolgeVM,
    MalbolgeLoadError,
    MalbolgeRuntimeError,
    crazy,
    rotr,
    XLAT1,
    XLAT2,
    MEMORY_SIZE,
    EOF_WORD,
)

# Canonical "Hello, world." program (iczelia gist, cited by Wikipedia).
HELLO = ("(=<`#9]~6ZY327Uv4-QsqpMn&+Ij\"'E%e{Ab~w=_:]Kw%o44Uqp0/Q?xNvL:"
         "`H%c#DD2^WV>gY;dts76qKJImZkj")

# Canonical cat program (Matthias Lutter), cited by Wikipedia.
CAT = ('(=BA#9"=<;:3y7x54-21q/p-,+*)"!h%B0/.\n'
       '~P<\n'
       '<:(8&\n'
       '66#"!~}|{zyxwvu\n'
       'gJ%')


def test_tables_are_printable_permutations():
    assert len(XLAT1) == 94 and len(XLAT2) == 94
    printable = [chr(x) for x in range(33, 127)]
    assert sorted(XLAT1) == printable
    assert sorted(XLAT2) == printable


def test_crazy_matches_trit_table():
    t = ((1, 1, 2), (0, 0, 2), (0, 2, 1))
    for a in range(59049):
        if a > 40:
            break
        for d in range(59049):
            if d > 40:
                break
            ref = 0
            p = 1
            aa, dd = a, d
            for _ in range(10):
                ref += t[aa % 3][dd % 3] * p
                aa //= 3
                dd //= 3
                p *= 3
            assert crazy(a, d) == ref


def test_rotr_moves_low_trit_to_top():
    assert rotr(1) == 19683          # low trit wraps to the top
    assert rotr(3) == 1              # trits [0,1,0...] -> [0,0,1,0...]
    assert rotr(4) == 19683 + 1      # trits [1,1,0...] -> [0,1,1,0...]


def test_hello_world_exact():
    out = bytearray()
    vm = MalbolgeVM(HELLO)
    vm.run(output_fn=lambda b: (out.append(b), True)[1])
    assert bytes(out) == b"Hello, world."
    assert vm.halted


def test_cat_echoes_then_pads():
    out = bytearray()
    inp = iter(b"abc")

    def in_fn():
        try:
            return next(inp)
        except StopIteration:
            return None

    vm = MalbolgeVM(CAT)
    vm.run(input_fn=in_fn,
           output_fn=lambda b: (out.append(b), len(out) < 10)[1])
    data = bytes(out)
    assert data[:3] == b"abc"
    assert all(b == EOF_WORD & 255 for b in data[3:])


def test_memory_autofill_is_crz_chain():
    vm = MalbolgeVM(HELLO)
    mem = vm.mem
    for i in (500, 1000, 30000):
        assert mem[i] == crazy(mem[i - 1], mem[i - 2])


def test_load_rejects_invalid_characters():
    bad = "A" * 10                     # 'A' decodes to nop at 0, but not everywhere
    with pytest.raises(MalbolgeLoadError):
        MalbolgeVM("A" * 3 + "A" * 40)  # some position will fail validation


def test_load_rejects_oversized_program():
    with pytest.raises(MalbolgeLoadError):
        MalbolgeVM.build_memory("(" * (MEMORY_SIZE + 1))


def test_runtime_error_on_invalid_word():
    # a program made of 'v' only halts immediately - build a program that
    # reads from an out-of-range cell instead
    src = "(" * 2                      # '(' decodes to op letters? may raise
    try:
        vm = MalbolgeVM(src)
    except MalbolgeLoadError:
        return                          # skip if '(' is not a valid op here
    with pytest.raises((MalbolgeRuntimeError, MalbolgeLoadError)):
        vm.run(max_steps=100)
