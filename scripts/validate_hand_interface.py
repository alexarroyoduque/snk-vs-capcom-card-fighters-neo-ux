import argparse
import hashlib
import json
import struct
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageChops

from analyze_hand import DEFAULT_ROM, ROM_SHA256
import probe_state
from hand_prototype import backup_targets, interface_prototype
from launch_retroarch import CORE, PROJECT
from probe_state import probe, state_fields, unwrap_state
from validation_helpers import lowered_hand_counter, relocated_backup_markers


def validate_refresh(state, baseline_rom, candidate_rom):
    protected_paths = (DEFAULT_ROM, state, baseline_rom) + ((candidate_rom,) if candidate_rom else ())
    protected = {path: hashlib.sha256(path.read_bytes()).digest() for path in protected_paths}
    baseline = baseline_rom.read_bytes()
    candidate = candidate_rom.read_bytes() if candidate_rom else interface_prototype(DEFAULT_ROM.read_bytes())
    root = Path(tempfile.mkdtemp(prefix="hand-refresh-validation-", dir=PROJECT / "build"))
    print(f"Artifacts: {root}", flush=True)
    native_art_cache = {}
    source_raw = unwrap_state(state.read_bytes())
    source_ram = next(value for section, name, value in state_fields(source_raw)
                      if (section, name) == ("MAIN", "CPUExRAM"))
    assert source_raw.count(source_ram) == 1

    def run(name, source, steps=(), enhanced=True, capture_frames=False):
        directory = root / name
        frames = []

        def capture(frame, event, result):
            if (event == "return" and frame.f_code.co_name == "video"
                    and frame.f_globals.get("__name__") == "probe_state"):
                parent = frame.f_back
                latest = frame.f_locals.get("latest_frame")
                if latest and parent and parent.f_locals.get("step_index", 0):
                    frames.append((parent.f_locals["step_index"], latest))

        previous_generator = probe_state.interface_prototype
        previous_profile = sys.getprofile()
        probe_state.interface_prototype = lambda original: candidate if enhanced else baseline
        if capture_frames:
            sys.setprofile(capture)
        try:
            report = probe(CORE, DEFAULT_ROM, source, steps=steps, capture_dir=directory,
                           interface=True, settle_frames=60)
        finally:
            sys.setprofile(previous_profile)
            probe_state.interface_prototype = previous_generator
        arrow_regions = ((144, 0, 160, 8), (144, 88, 160, 96))
        references = []
        if capture_frames:
            for snapshot in report["snapshots"]:
                with Image.open(directory / (snapshot["label"] + ".png")) as image:
                    references.append(tuple(image.convert("RGB").crop(region).tobytes()
                                            for region in arrow_regions))
        completed = set()
        for index, (step, data) in enumerate(frames):
            pixels, width, height, pitch, pixel_format = data
            rgb = probe_state.decode_pixels(pixels, width, height, pitch, pixel_format)
            colors = set(zip(rgb[0::3], rgb[1::3], rgb[2::3]))
            assert len(colors) > 1, (name, "blank transition frame", index, len(colors))
            image = Image.frombytes("RGB", (width, height), rgb)
            for region_index, region in enumerate(arrow_regions):
                actual = image.crop(region).tobytes()
                before, after = references[step - 1][region_index], references[step][region_index]
                assert actual in (before, after), (name, "arrow flicker", index, step, region)
                key = (step, region_index)
                if key in completed:
                    assert actual == after, (name, "arrow reappeared", index, step, region)
                elif actual == after:
                    completed.add(key)
        return directory, report, len(frames)

    def native_art(data, viewer):
        card = struct.unpack_from("<H", data, viewer + 80)[0]
        if card not in native_art_cache:
            modified = bytearray(data)
            struct.pack_into("<I", modified, viewer, 0x23D2A8)
            fixtures = root / "native-art-states"
            fixtures.mkdir(exist_ok=True)
            fixture = fixtures / f"card-{card}.state"
            fixture.write_bytes(source_raw.replace(source_ram, bytes(modified)))
            directory = root / f"native-art-{card}"
            probe(CORE, DEFAULT_ROM, fixture, capture_dir=directory, settle_frames=60)
            with Image.open(directory / "00-initial.png") as frame:
                native_art_cache[card] = frame.convert("RGB").crop((0, 0, 72, 64))
        return native_art_cache[card]

    def same_images(first, second):
        for snapshot_index, snapshot in enumerate(first[1]["snapshots"]):
            filename = snapshot["label"] + ".png"
            with Image.open(first[0] / filename) as expected, Image.open(second[0] / filename) as actual:
                expected, actual = expected.convert("RGB"), actual.convert("RGB")
                data = (first[0] / (snapshot["label"] + ".ram.bin")).read_bytes()
                viewers = []
                for offset in range(0, 0x1000, 4):
                    handler = struct.unpack_from("<I", data, offset)[0]
                    record = struct.unpack_from("<I", data, offset + 94)[0] - 0x4000
                    card = struct.unpack_from("<H", data, offset + 80)[0]
                    if (data[offset + 9] != 255 and 1 <= card <= 300
                            and (0x23D2A8 <= handler <= 0x23D39A or 0x3F1000 <= handler < 0x400000)
                            and 0 <= record < len(data) - 8
                            and struct.unpack_from("<H", data, record)[0] == card):
                        viewers.append(offset)
                if snapshot_index and viewers:
                    assert len(viewers) == 1, (filename, viewers)
                    artwork = native_art(data, viewers[0])
                    difference = ImageChops.difference(actual.crop((0, 0, 72, 64)), artwork)
                    assert difference.getbbox() is None, (second[0].name, filename, "native artwork", difference.getbbox())
                    expected.paste(artwork, (0, 0))
                video = (first[0] / (snapshot["label"] + ".video.bin")).read_bytes()
                expected = relocated_backup_markers(expected, video)
                expected = lowered_hand_counter(expected, video)
                for row in range(48, 56):
                    for column in range(134, 160):
                        if (expected.getpixel((column, row)) == (0, 0, 0)
                                and actual.getpixel((column, row)) == (222, 170, 0)):
                            expected.putpixel((column, row), (222, 170, 0))
                difference = ImageChops.difference(expected, actual)
                assert difference.getbbox() is None, (second[0].name, filename, difference.getbbox())

    initial = run("initial", state)
    ram = (initial[0] / "00-initial.ram.bin").read_bytes()
    mains = [offset for offset in range(0, 0x1000, 4)
             if ram[offset + 64:offset + 68] == struct.pack("<I", 0x4D41494E)
             and ram[offset + 9] != 255]
    assert len(mains) == 1, mains
    main = mains[0]
    count = ram[main + 87]
    selected = ram[main + 86]
    assert 2 <= count <= 99 and selected < count, (selected, count)
    steps = ("up",) * count + ("down",) * (count + 1) + ("up",) * (count + 1)
    reference = run("cycle-baseline", state, steps, enhanced=False)
    current = run("cycle-candidate", state, steps, capture_frames=True)
    same_images(reference, current)
    for snapshot in current[1]["snapshots"]:
        data = (current[0] / (snapshot["label"] + ".ram.bin")).read_bytes()
        with Image.open(current[0] / (snapshot["label"] + ".png")) as image:
            colors = set(image.convert("RGB").crop((134, 48, 160, 56)).getdata())
            assert colors == {(222, 170, 0), (255, 255, 255)}, (snapshot["label"], colors)
            white_rows = [row for row in range(48, 56) for column in range(134, 160)
                          if image.getpixel((column, row)) == (255, 255, 255)]
            assert min(white_rows) == 49 and max(white_rows) < 56, (snapshot["label"], white_rows)
        viewers = [offset for offset in range(0, 0x1000, 4)
                   if data[offset:offset + 4] == bytes.fromhex("67d32300") and data[offset + 9] != 255]
        assert len(viewers) == 1, (snapshot["label"], viewers)
    print(f"PASS: full hand, bounds and identical cards; {current[2]} nonblank frames with stable arrows", flush=True)

    for name, commands in (
            ("cancel-b", ("down", "a", "down", "a", "b")),
            ("cancel-a", ("up", "a", "down", "a", "a", "down", "a")),
            ("use", ("down", "a", "a"))):
        reference = run(name + "-baseline", state, commands, enhanced=False)
        current = run(name + "-candidate", state, commands)
        same_images(reference, current)
        filename = current[1]["snapshots"][-1]["label"] + ".ram.bin"
        expected = (reference[0] / filename).read_bytes()
        actual = (current[0] / filename).read_bytes()
        assert expected[0xBB8:0xD00] == actual[0xBB8:0xD00], name
    print("PASS: USE/CANCEL, B and battle data match previous ROM", flush=True)

    raw = unwrap_state(state.read_bytes())
    saved_ram = next(value for section, name, value in state_fields(raw)
                     if (section, name) == ("MAIN", "CPUExRAM"))
    assert raw.count(saved_ram) == 1
    hand = struct.unpack_from("<H", ram, main + 90)[0] - 0x4000
    modified = bytearray(raw)
    for index in range(count):
        if index != selected:
            struct.pack_into("<H", modified, raw.index(saved_ram) + hand + index * 2,
                             (137, 241, 181, 249)[index % 4])
    derived = root / "derived-states"
    derived.mkdir()
    mixed = derived / "mixed-hand.state"
    mixed.write_bytes(modified)
    reference = run("mixed-baseline", mixed, steps, enhanced=False)
    current = run("mixed-candidate", mixed, steps, capture_frames=True)
    same_images(reference, current)
    print(f"PASS: mixed character/action hand; {current[2]} nonblank frames with stable arrows", flush=True)
    assert native_art_cache
    print(f"PASS: artwork of {len(native_art_cache)} cards matches the unpatched native renderer", flush=True)
    assert all(hashlib.sha256(path.read_bytes()).digest() == digest for path, digest in protected.items())
    print("PASS: original ROM, baseline and user state unchanged", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--state", type=Path)
    parser.add_argument("--baseline-rom", type=Path)
    parser.add_argument("--rom", type=Path)
    args = parser.parse_args()
    if args.state:
        if not args.baseline_rom:
            parser.error("--state requires --baseline-rom")
        validate_refresh(args.state, args.baseline_rom, args.rom)
        return
    if args.baseline_rom or args.rom:
        parser.error("--baseline-rom and --rom require --state")
    state = PROJECT / "build/retroarch/states/Beetle NeoPop/cfc-original.state"
    original_state = state.read_bytes()
    root = Path(tempfile.mkdtemp(prefix="hand-interface-validation-", dir=PROJECT / "build"))

    def run(name, steps=(), enhanced=False, source=state, settle=30):
        directory = root / name
        report = probe(
            CORE, DEFAULT_ROM, source, steps=steps, capture_dir=directory,
            interface=enhanced, settle_frames=settle,
        )
        (directory / "report.json").write_text(json.dumps(report, indent=2))
        return directory, report

    def snapshot_path(result, index, extension):
        directory, report = result
        return directory / (report["snapshots"][index]["label"] + extension)

    def ram(result, index=-1):
        return snapshot_path(result, index, ".ram.bin").read_bytes()

    def same_image(first, first_index, second, second_index, regions=None):
        with Image.open(snapshot_path(first, first_index, ".png")) as before:
            with Image.open(snapshot_path(second, second_index, ".png")) as after:
                for region in regions or ((0, 0, 160, 152),):
                    if ImageChops.difference(before.crop(region), after.crop(region)).getbbox():
                        raise AssertionError(f"Images differ: {first[0].name}, {second[0].name}, {region}")

    def message_pixels(result, index):
        with Image.open(snapshot_path(result, index, ".png")) as image:
            pixels = image.convert("RGB")
            points = set()
            for row in range(100, 146):
                white = {(column, row) for column in range(8, 150)
                         if min(pixels.getpixel((column, row))) > 245}
                black = sum(max(pixels.getpixel((column, row))) < 16 for column in range(8, 150))
                if black > 71 and len(white) < 120:
                    points.update(white)
        assert points
        left = min(column for column, row in points)
        top = min(row for column, row in points)
        return {(column - left, row - top) for column, row in points}

    details = []
    for selected in range(6):
        details.append(run(f"original-detail-{selected}", ("down",) * selected + ("a", "down", "a")))
    cycle = run("interface-cycle", ("up",) + ("down",) * 6 + ("up",) * 6, True)
    indices = (0, 0, 1, 2, 3, 4, 5, 5, 4, 3, 2, 1, 0, 0)
    unchanged_regions = (
        (0, 0, 72, 96), (80, 0, 151, 48), (151, 8, 160, 48), (80, 56, 160, 88),
        (80, 48, 112, 56), (80, 88, 128, 96), (0, 96, 160, 152),
    )
    for snapshot_index, selected in enumerate(indices):
        same_image(details[selected], -1, cycle, snapshot_index, unchanged_regions)
        data = ram(cycle, snapshot_index)
        assert data[0xB96] == selected
        assert data[0x22B6:0x22C0].split(b"\0")[0] == b"\x19" + f"{selected + 1}/6".encode()
        video = snapshot_path(cycle, snapshot_index, ".video.bin").read_bytes()
        assert struct.unpack_from("<H", video, 0x1024)[0] == (0x5368 if selected > 0 else 0x536D)
        assert struct.unpack_from("<H", video, 0x1026)[0] == (0x5369 if selected > 0 else 0x536D)
        assert struct.unpack_from("<H", video, 0x12E6)[0] == (0x1369 if selected < 5 else 0x136D)
        assert struct.unpack_from("<H", video, 0x1AE4)[0] == (0x1368 if selected < 5 else 0x0440)
        assert struct.unpack_from("<H", video, 0x119E)[0] == 0
        with Image.open(snapshot_path(cycle, snapshot_index, ".png")) as image:
            assert all(image.getpixel((column, row)) == (222, 170, 0)
                       for column in (134, 159) for row in range(48, 56))
            assert all(image.getpixel((column, row)) in ((222, 170, 0), (255, 255, 255))
                       for column in range(134, 160) for row in range(48, 56))
    print("PASS: six details, reverse traversal, position counter and arrow limits", flush=True)

    menu = run("interface-menu", ("a", "down", "a", "down", "a", "b", "up"), True)
    same_image(menu, 0, menu, 3)
    same_image(menu, 0, menu, 7)
    same_image(menu, 4, menu, 6)
    same_image(menu, 0, menu, 1, ((0, 0, 160, 96),))
    same_image(menu, 0, menu, 2, ((0, 0, 160, 96),))
    print("PASS: USE/CANCEL preserves card; CANCEL and B restore the same selection", flush=True)

    for selected in range(6):
        original_use = run(f"original-use-{selected}", ("down",) * selected + ("a", "a"), settle=120)
        interface_use = run(f"interface-use-{selected}", ("down",) * selected + ("a", "a"), True, settle=120)
        assert ram(original_use)[0xB40:0xB44] == ram(interface_use)[0xB40:0xB44]
        same_image(original_use, -1, interface_use, -1)
    print("PASS: USE for all six characters matches the original destination flow", flush=True)

    raw = unwrap_state(original_state)
    saved_ram = next(value for section, name, value in state_fields(raw) if (section, name) == ("MAIN", "CPUExRAM"))
    assert raw.count(saved_ram) == 1
    ram_start = raw.index(saved_ram)

    def derived_state(name, updates):
        modified = bytearray(raw)
        for offset, value in updates:
            struct.pack_into("<H", modified, ram_start + offset, value)
        directory = root / "derived-states"
        directory.mkdir(exist_ok=True)
        path = directory / f"{name}.state"
        path.write_bytes(modified)
        return path

    def assert_backup_points(result, index, card, hand, board):
        flags = tuple(
            ((1 if target in board else 0)
             | (2 if hand.count(target) > int(target == card) else 0))
            if target else 0
            for target in backup_targets(DEFAULT_ROM.read_bytes(), card)
        )
        video = snapshot_path(result, index, ".video.bin").read_bytes()
        tiles = tuple(struct.unpack_from("<H", video, 0x1216 + row * 64)[0] for row in range(3))
        assert tiles == tuple(0x561 + flag if flag else 0 for flag in flags), (result[0].name, flags, tiles)
        with Image.open(snapshot_path(result, index, ".png")) as image:
            for row, flag in enumerate(flags):
                colors = list(image.crop((88, 64 + row * 8, 96, 72 + row * 8)).getdata())
                assert colors.count((0, 170, 0)) == (10 if flag & 1 else 0)
                expected_green = {(92 + column, 66 + row * 8 + glyph_row)
                                  for glyph_row, pixels in enumerate(("RR.", "R.R", "RR.", "R.R", "R.R"))
                                  for column, pixel in enumerate(pixels) if pixel == "R"} if flag & 1 else set()
                actual_green = {(column, top) for top in range(64 + row * 8, 72 + row * 8)
                                for column in range(88, 96) if image.getpixel((column, top)) == (0, 170, 0)}
                assert actual_green == expected_green, (row, flag, actual_green)
                assert colors.count((0, 101, 205)) == (5 if flag & 2 else 0)
        return flags

    selected = 137
    partners = backup_targets(DEFAULT_ROM.read_bytes(), selected)
    empty_board = (65535, 65535, 65535)
    backup_cases = (
        ("hand-only", (selected, *partners, 241, 241), empty_board, empty_board, (2, 2, 2)),
        ("board-only", (selected, 241, 241, 241, 241, 241), partners, empty_board, (1, 1, 1)),
        ("both", (selected, *partners, 241, 241), partners, empty_board, (3, 3, 3)),
        ("mixed", (selected, partners[0], partners[2], 241, 241, 241),
         (partners[1], partners[2], 65535), empty_board, (2, 1, 3)),
        ("duplicates", (selected, partners[0], partners[0], 241, 241, 241),
         (partners[0], partners[0], 65535), empty_board, (3, 0, 0)),
        ("opponent-only", (selected, 241, 241, 241, 241, 241), empty_board, partners, (0, 0, 0)),
    )
    for name, hand, board, opponent, expected in backup_cases:
        updates = [(0xC50 + index * 2, card) for index, card in enumerate(hand)]
        updates.extend((0xBCC + index * 16, card) for index, card in enumerate(board))
        updates.extend((0xC10 + index * 16, card) for index, card in enumerate(opponent))
        source = derived_state(f"backup-{name}", updates)
        original_detail = run(f"original-backup-{name}", ("a", "down", "a"), source=source)
        result = run(f"interface-backup-{name}", ("down", "up"), True, source)
        assert assert_backup_points(result, 0, selected, hand, board) == expected
        assert_backup_points(result, 1, hand[1], hand, board)
        assert assert_backup_points(result, 2, selected, hand, board) == expected
        same_image(original_detail, -1, result, 0, unchanged_regions)
        same_image(result, 0, result, 2)

    self_card = 59
    assert self_card in backup_targets(DEFAULT_ROM.read_bytes(), self_card)
    for copies in (1, 2):
        hand = (self_card,) * copies + (241,) * (6 - copies)
        updates = [(0xC50 + index * 2, card) for index, card in enumerate(hand)]
        updates.extend((0xBCC + index * 16, 65535) for index in range(3))
        source = derived_state(f"self-backup-{copies}", updates)
        result = run(f"interface-self-backup-{copies}", enhanced=True, source=source)
        flags = assert_backup_points(result, 0, self_card, hand, empty_board)
        assert any(flag & 2 for flag in flags) == (copies == 2)
    print("PASS: green/blue backup markers, simultaneous matches, all rows, own-copy exclusion and opponent isolation", flush=True)

    original_rom = DEFAULT_ROM.read_bytes()
    for spirit in (0, 1, 7, 9, 10, 11, 44, 88, 99):
        source = derived_state(f"sp-{spirit}", ((0xBC8, spirit),))
        result = run(f"interface-sp-{spirit}", enhanced=True, source=source)
        text = b"SP\x1c" + str(spirit).encode()
        width = sum(original_rom[0x381B3 + glyph] for glyph in text)
        padding = bytes((0x18 + 24 - width,)) if width < 24 else b""
        assert ram(result)[0x22D0:0x22E0].split(b"\0")[0] == padding + text
        expected_white = set()
        position = 149 - width
        for glyph in text:
            glyph_width = original_rom[0x381B3 + glyph]
            for row in range(8):
                pattern = struct.unpack_from("<H", original_rom, 0x6C00C + glyph * 16 + row * 2)[0]
                expected_white.update((position + column, 88 + row)
                                      for column in range(glyph_width)
                                      if (pattern >> (14 - column * 2)) & 3 == 3)
            position += glyph_width
        with Image.open(snapshot_path(result, 0, ".png")) as image:
            background = image.getpixel((113, 92))
            assert set(image.crop((117, 88, 149, 96)).getdata()).issubset({background, (255, 255, 255)})
            actual_white = {(column, row) for column in range(117, 149) for row in range(88, 96)
                            if image.getpixel((column, row)) == (255, 255, 255)}
            assert actual_white == expected_white, spirit
    print("PASS: transparent right-aligned SP, both digits intact for values 0..99", flush=True)

    for total in (10, 44):
        source = derived_state(f"total-{total}", ((0xB96, total << 8),))
        result = run(f"interface-total-{total}", enhanced=True, source=source)
        assert ram(result)[0x22B6:0x22C0].split(b"\0")[0] == b"\x19" + f"1/{total}".encode()
        video = snapshot_path(result, 0, ".video.bin").read_bytes()
        assert struct.unpack_from("<H", video, 0x119E)[0] == 0
        assert tuple(struct.unpack_from("<H", video, offset)[0]
                 for offset in range(0x11A0, 0x11A8, 2)) == (0x150, 0x151, 0x152, 0x153)
        assert all(struct.unpack_from("<H", video, offset)[0] == 0 for offset in range(0x11A8, 0x11C0, 2))
    print("PASS: fixed-width counter stays anchored to the screen edge", flush=True)

    for card in (241, 250):
        source = derived_state(f"action-{card}", ((0xC50, card), (0xBC8, 0)))
        original_detail = run(f"original-action-detail-{card}", ("a", "down", "a"), source=source)
        original_use = run(f"original-action-{card}", ("a", "a"), source=source, settle=120)
        interface_use = run(f"interface-action-{card}", ("a", "a", "a"), True, source, 120)
        same_image(original_detail, -1, interface_use, 0, unchanged_regions)
        assert ram(original_use)[0xB40:0xB44] == ram(interface_use, 2)[0xB40:0xB44]
        assert ram(original_use)[0xBB8:0xBCE] == ram(interface_use, 2)[0xBB8:0xBCE]
        assert message_pixels(original_use, -1) == message_pixels(interface_use, 2)
        same_image(interface_use, 0, interface_use, 3)
    print("PASS: two action-card frames, native insufficient-SP messages and recovery", flush=True)

    original_play = run("original-deploy", ("a", "a", "a"), settle=180)
    interface_play = run("interface-deploy", ("a", "a", "a"), True, settle=180)
    same_image(original_play, -1, interface_play, -1)
    assert ram(original_play)[0xBB8:0xBCE] == ram(interface_play)[0xBB8:0xBCE]
    assert int.from_bytes(ram(interface_play)[0xBC8:0xBCA], "little") == 3
    print("PASS: playing Charlie preserves original board, hand data and SP gain", flush=True)

    assert state.read_bytes() == original_state
    assert hashlib.sha256(DEFAULT_ROM.read_bytes()).hexdigest() == ROM_SHA256
    print("PASS: original ROM and user state unchanged", flush=True)
    print(f"Artifacts: {root}", flush=True)


if __name__ == "__main__":
    main()