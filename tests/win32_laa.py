"""Check Win32 LAA unwinding in a built minidump_stackwalk or Carburetor.

Run with Python 3 and the path to one of the two executables. The sample
comes from the pinned Breakpad submodule. No external minidump is needed.
"""

import json
import struct
import subprocess
import sys
import tempfile
from pathlib import Path


def relocate_stack(original, mode):
    # This fixture uses x86 CONTEXT records and MINIDUMP_THREAD descriptors.
    dump = bytearray(original)
    def u32(offset):
        return struct.unpack_from("<I", dump, offset)[0]
    def u64(offset):
        return struct.unpack_from("<Q", dump, offset)[0]
    def overwrite(offset, width, value):
        struct.pack_into("<" + width, dump, offset, value)

    streams = {}
    for i in range(u32(8)):
        stream, length, offset = struct.unpack_from("<III", dump, u32(12) + 12 * i)
        streams[stream] = (length, offset)

    info = streams[7][1]
    assert struct.unpack_from("<H", dump, info)[0] == 0
    assert u32(info + 20) == 2

    stacks, contexts, ranges = [], set(), set()
    size, offset = streams[3]
    assert size == 4 + 48 * u32(offset)
    for i in range(u32(offset)):
        thread = offset + 4 + 48 * i
        base, length, content = struct.unpack_from("<QII", dump, thread + 24)
        if length and content:
            assert base + length < 0x80000000 and content + length <= len(dump), (hex(base), length, content, len(dump))
            ranges.add((base, length, content))
            stacks.append(thread + 24)
        ctxlen, ctx = struct.unpack_from("<II", dump, thread + 40)
        if ctx and ctxlen:
            assert ctxlen >= 204
            contexts.add(ctx)
    if 6 in streams:
        exception = streams[6][1]
        length, ctx = struct.unpack_from("<II", dump, exception + 160)
        if ctx and length:
            assert length >= 204
            contexts.add(ctx)
    bias = 0x870BF0DC - u64(stacks[0])
    def pointer(value):
        return value + bias if any(b <= value < b + length for b, length, _ in ranges) else value

    for ctx in contexts:
        for reg in (156, 160, 164, 168, 172, 176, 180, 196):
            value = u32(ctx + reg)
            if pointer(value) != value:
                overwrite(ctx + reg, "I", pointer(value))
    for base, length, content in ranges:
        for entry in range(content, content + length - 3, 4):
            value = u32(entry)
            if pointer(value) != value:
                overwrite(entry, "I", pointer(value))
    def descriptor(address):
        return address + bias + (0xFFFFFFFF00000000 if mode in ("sign", "fallback") else 0)

    size, offset = streams[5]
    assert size == 4 + 16 * u32(offset)
    copies = 0
    for i in range(u32(offset)):
        pos = offset + 4 + 16 * i
        address = u64(pos)
        if any(b <= address < b + length for b, length, _ in ranges):
            overwrite(pos, "Q", descriptor(address))
            copies += 1
    for pos in stacks:
        overwrite(pos, "Q", descriptor(u64(pos)))
        if mode == "fallback":
            overwrite(pos + 12, "I", 0)

    assert stacks and copies > 0, (len(stacks), copies, ranges)
    return dump


def frames(tool, dump_path):
    if tool.stem == "carburetor":
        raw = subprocess.check_output([tool, dump_path], stderr=subprocess.PIPE)
        report = json.loads(raw)
        assert report["crashed"] and report["requesting_thread"] == 0
        return [frame["instruction"] for frame in report["threads"][0]]

    raw = subprocess.check_output([tool, "-m", dump_path], stderr=subprocess.PIPE)
    return [line for line in raw.splitlines() if line.startswith(b"0|")]


def main(tool):
    root = Path(__file__).resolve().parents[1]
    sample = root / "third_party/breakpad/src/processor/testdata/minidump2.dmp"
    original = sample.read_bytes()
    expected = frames(tool, sample)
    assert len(expected) == 4, expected
    with tempfile.TemporaryDirectory() as folder:
        for mode in ("zero", "sign", "fallback"):
            path = Path(folder) / (mode + ".dmp")
            path.write_bytes(relocate_stack(original, mode))
            actual = frames(tool, path)
            assert actual == expected, (mode, actual, expected)
            print(mode, "matches all four original frames")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
