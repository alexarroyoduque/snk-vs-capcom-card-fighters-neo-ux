import argparse
import hashlib
import json
from pathlib import Path


ROM_SIZE = 2097152
ROM_SHA256 = "e59e0ebf810200a634c6063fcbdf3489635d7d3521b43e569f7251236a4548f6"
ROM_BASE = 0x200000
DEFAULT_ROM = (
    Path(__file__).resolve().parents[1]
    / "assets"
    / "SNK vs. Capcom - Card Fighters' Clash - Capcom Version (USA, Europe).ngc"
)
ANCHORS = (b"CHOOSE", b"SORT", b"USE", b"DATA", b"HAND", b"BACK-UP", b"HEALING")


def occurrences(data, needle):
    if not needle:
        raise ValueError("An empty search pattern is not supported")
    start = 0
    while True:
        offset = data.find(needle, start)
        if offset < 0:
            return
        yield offset
        start = offset + 1


def literal_references(data, target):
    pattern = (ROM_BASE + target).to_bytes(3, "little")
    return [f"0x{offset:06X}" for offset in occurrences(data, pattern)]


def inspect_anchor(data, needle):
    results = []
    for offset in occurrences(data, needle):
        record_start = data.rfind(b"\0", 0, offset) + 1
        record_end = data.find(b"\0", offset)
        if record_end < 0:
            record_end = len(data)
        preview_start = max(record_start, offset - 64)
        preview_end = min(record_end, offset + 128)
        preview = data[preview_start:preview_end]
        results.append({
            "file_offset": f"0x{offset:06X}",
            "cpu_address": f"0x{ROM_BASE + offset:06X}",
            "record_start": f"0x{record_start:06X}",
            "record_length": record_end - record_start,
            "preview_offset": f"0x{preview_start:06X}",
            "preview_hex": preview.hex(" "),
            "preview_ascii": "".join(
                chr(value) if 32 <= value < 127 else f"\\x{value:02x}"
                for value in preview
            ),
            "literal_references_to_text": literal_references(data, offset),
            "literal_references_to_record": literal_references(data, record_start),
        })
    return results


def analyze(data):
    digest = hashlib.sha256(data).hexdigest()
    if len(data) != ROM_SIZE or digest != ROM_SHA256:
        raise ValueError(
            f"Unexpected ROM: size={len(data)}, sha256={digest}. "
            "Only the documented original is supported."
        )
    return {
        "size": len(data),
        "sha256": digest,
        "rom_base": f"0x{ROM_BASE:06X}",
        "warning": "Literal matches are candidates, not verified code references.",
        "anchors": {
            needle.decode("ascii"): inspect_anchor(data, needle)
            for needle in ANCHORS
        },
    }


def main():
    parser = argparse.ArgumentParser(description="Read-only analysis of hand-menu text.")
    parser.add_argument("rom", type=Path, nargs="?", default=DEFAULT_ROM)
    args = parser.parse_args()
    try:
        report = analyze(args.rom.read_bytes())
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()