
#!/usr/bin/env python3
"""Build a diagnostic NRO that logs progress and remains alive."""

import hashlib
import struct
import sys
from pathlib import Path

TEXT_SIZE = 0x1000
RO_SIZE = 0x1000
DATA_SIZE = 0x1000
CODE_START = 0x80


def enc_adr(rd, pc, target):
    delta = target - pc

    if delta & 3 or not -(1 << 20) <= delta < (1 << 20):
        raise ValueError("ADR target out of range or unaligned")

    imm = delta & 0x1FFFFF

    return (
        0x10000000
        | ((imm & 3) << 29)
        | (((imm >> 2) & 0x7FFFF) << 5)
        | rd
    )


def enc_b(pc, target):
    delta = target - pc

    if delta & 3 or not -(1 << 27) <= delta < (1 << 27):
        raise ValueError("B target out of range or unaligned")

    return 0x14000000 | ((delta >> 2) & 0x03FFFFFF)


def enc_bcond(pc, target, cond=1):
    delta = target - pc

    if delta & 3 or not -(1 << 20) <= delta < (1 << 20):
        raise ValueError("B.cond target out of range or unaligned")

    return (
        0x54000000
        | (((delta >> 2) & 0x7FFFF) << 5)
        | cond
    )


def build():
    ops = [
        ("log", "start"),

        ("word", 0xD2800502),       # movz x2, #40
        ("word", 0x91000842),       # add x2, x2, #2
        ("word", 0xF100A85F),       # cmp x2, #42
        ("bne", "integer_fail"),

        ("log", "integer_pass"),

        ("word", 0x6F00E400),       # movi v0.2d, #0
        ("word", 0x4E20D401),       # fadd v1.4s, v0.4s, v0.4s

        ("log", "simd_executed"),

        ("label", "heartbeat_loop"),

        ("log", "heartbeat"),

        ("word", 0xD2994000),       # movz x0, #0xCA00
        ("word", 0xF2A77340),       # movk x0, #0x3B9A, lsl #16
        ("word", 0xD4000161),       # svc #0x0B (SleepThread)

        ("b", "heartbeat_loop"),

        ("label", "integer_fail"),

        ("log", "integer_fail"),

        ("b", "heartbeat_loop"),
    ]

    messages = {
        "start": b"SWR_DIAG: START\n",
        "integer_pass": b"SWR_DIAG: INTEGER_PASS\n",
        "simd_executed": b"SWR_DIAG: SIMD_INSTRUCTIONS_EXECUTED\n",
        "heartbeat": b"SWR_DIAG: HEARTBEAT\n",
        "integer_fail": b"SWR_DIAG: INTEGER_FAIL\n",
    }

    offsets = []
    labels = {}

    pc = CODE_START

    for kind, value in ops:
        offsets.append(pc)

        if kind == "label":
            labels[value] = pc

        elif kind == "log":
            pc += 12

        else:
            pc += 4

    code_end = pc

    string_offsets = {}
    cursor = (code_end + 3) & ~3

    for name, message in messages.items():
        string_offsets[name] = cursor
        cursor += len(message)
        cursor = (cursor + 3) & ~3

    if cursor > TEXT_SIZE:
        raise ValueError("Diagnostic exceeds NRO text segment")

    img = bytearray(TEXT_SIZE + RO_SIZE + DATA_SIZE)

    # NRO header
    struct.pack_into("<I", img, 0x00, 0x14000020)
    img[0x10:0x14] = b"NRO0"

    struct.pack_into("<I", img, 0x18, len(img))

    struct.pack_into(
        "<IIIIII",
        img,
        0x20,
        0,
        TEXT_SIZE,
        TEXT_SIZE,
        RO_SIZE,
        TEXT_SIZE + RO_SIZE,
        DATA_SIZE,
    )

    struct.pack_into("<I", img, 0x38, 0)

    img[0x40:0x60] = hashlib.sha256(
        b"swr android diagnostic nro v1"
    ).digest()

    # Generate instructions
    for (kind, value), op_pc in zip(ops, offsets):

        if kind == "label":
            continue

        if kind == "word":
            struct.pack_into("<I", img, op_pc, value)

        elif kind == "log":
            message = messages[value]

            words = (
                enc_adr(
                    0,
                    op_pc,
                    string_offsets[value],
                ),
                0xD2800001 | (len(message) << 5),
                0xD4000001 | (0x27 << 5),
            )

            struct.pack_into(
                "<III",
                img,
                op_pc,
                *words,
            )

        elif kind == "b":
            struct.pack_into(
                "<I",
                img,
                op_pc,
                enc_b(op_pc, labels[value]),
            )

        elif kind == "bne":
            struct.pack_into(
                "<I",
                img,
                op_pc,
                enc_bcond(op_pc, labels[value], 1),
            )

        else:
            raise ValueError("Unknown operation: " + kind)

    # Write diagnostic strings
    for name, message in messages.items():
        start = string_offsets[name]
        img[start:start + len(message)] = message

    return img


def main():
    if len(sys.argv) != 2:
        raise SystemExit(
            "usage: make_diagnostic_nro.py OUT.nro"
        )

    output = Path(sys.argv[1])

    output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    output.write_bytes(build())

    print(
        f"Created diagnostic NRO: {output} "
        f"({output.stat().st_size} bytes)"
    )


if __name__ == "__main__":
    main()
