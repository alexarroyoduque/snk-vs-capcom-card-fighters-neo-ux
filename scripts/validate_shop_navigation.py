import argparse
import hashlib
import tempfile
from pathlib import Path

from PIL import Image, ImageChops
from validation_helpers import relocated_backup_markers

import probe_state
from analyze_hand import DEFAULT_ROM
from hand_prototype import interface_prototype
from launch_retroarch import CORE, PROJECT
from probe_state import state_fields, unwrap_state


def active_tasks(ram, handler):
    return [offset for offset in range(0, 0x1000, 4)
            if int.from_bytes(ram[offset:offset + 4], "little") == handler
            and ram[offset + 9] != 255]


def main():
    states = Path.home() / "Documents/RetroArch/states/Beetle NeoPop"
    parser = argparse.ArgumentParser(description="Validate shop navigation against native card openings.")
    parser.add_argument("--detail-state", type=Path, default=states / "rom-original -1.0.0.state")
    parser.add_argument("--trade-state", type=Path, default=states / "rom-original -1.0.0.state1")
    parser.add_argument("--baseline-rom", type=Path, default=PROJECT / "build/rom-original -1.0.0.ngc")
    parser.add_argument("--album-state", type=Path)
    parser.add_argument("--rom", type=Path)
    args = parser.parse_args()
    protected = {path: hashlib.sha256(path.read_bytes()).digest()
                 for path in (DEFAULT_ROM, args.baseline_rom, args.detail_state, args.trade_state)}
    if args.album_state:
        protected[args.album_state] = hashlib.sha256(args.album_state.read_bytes()).digest()
    baseline = args.baseline_rom.read_bytes()
    candidate = args.rom.read_bytes() if args.rom else interface_prototype(DEFAULT_ROM.read_bytes())
    root = Path(tempfile.mkdtemp(prefix="shop-navigation-validation-", dir=PROJECT / "build"))
    print("Artifacts:", root, flush=True)

    def run(name, state, steps=(), enhanced=True):
        probe_state.interface_prototype = lambda original: candidate if enhanced else baseline
        output = root / name
        probe_state.probe(CORE, DEFAULT_ROM, state, steps=steps, capture_dir=output,
                          interface=True, settle_frames=180)
        return output

    def image(path):
        with Image.open(path) as frame:
            return frame.convert("RGB")

    def updated_colors(frame, video):
        frame = relocated_backup_markers(frame, video)
        for region, before, after in (
            ((128, 48, 152, 56), (255, 255, 0), (255, 238, 0)),):
            left, top, right, bottom = region
            for row in range(top, bottom):
                for column in range(left, right):
                    if frame.getpixel((column, row)) == before:
                        frame.putpixel((column, row), after)
        return frame

    def compare(actual, expected, arrows):
        expected_image = updated_colors(image(expected), expected.with_suffix(".video.bin").read_bytes())
        resource = DEFAULT_ROM.read_bytes()[0x0A99A7:0x0A99B7]
        for enabled, top, flipped in ((arrows[0], 0, True), (arrows[1], 88, False)):
            if not enabled:
                continue
            for row in range(8):
                source_row = 7 - row if flipped else row
                pattern = int.from_bytes(resource[source_row * 2:source_row * 2 + 2], "little")
                for column in range(8):
                    color = (pattern >> (14 - column * 2)) & 3
                    if color:
                        expected_image.putpixel((152 + column, top + row),
                                                (255, 255, 255) if color == 1 else (0, 0, 0))
        difference = ImageChops.difference(image(actual), expected_image)
        assert difference.getbbox() is None, (actual, expected, difference.getbbox())

    trade = run("trade-baseline", args.trade_state, enhanced=False)
    trade_candidate = run("trade-candidate", args.trade_state)
    assert ImageChops.difference(image(trade / "00-initial.png"),
                                image(trade_candidate / "00-initial.png")).getbbox() is None
    if args.album_state:
        album = run("album-baseline", args.album_state, enhanced=False)
        album_candidate = run("album-candidate", args.album_state)
        assert ImageChops.difference(updated_colors(image(album / "00-initial.png"),
                                (album / "00-initial.video.bin").read_bytes()),
                                    image(album_candidate / "00-initial.png")).getbbox() is None
        print("PASS: album unchanged except intended marker position and blue", flush=True)
    ram = (trade / "00-initial.ram.bin").read_bytes()
    controllers = active_tasks(ram, 0x20AE5B)
    assert len(controllers) == 1, controllers
    controller = controllers[0]
    selected, count = ram[controller + 49:controller + 51]
    pointer = int.from_bytes(ram[controller + 54:controller + 56], "little") - 0x4000
    offers = [int.from_bytes(ram[pointer + index * 2:pointer + index * 2 + 2], "little")
              for index in range(count)]
    assert offers and all(offers), offers

    references = {}
    for index in range(count):
        moves = ("up",) * (selected - index) if index < selected else ("down",) * (index - selected)
        native = run(f"native-{index}", args.trade_state, moves + ("option",), enhanced=False)
        references[index] = native / f"{len(moves) + 1:02d}-option.png"

    steps = ("option",) + ("up",) * (count + 1) + ("down",) * (count + 1) + ("up",) * (count + 1)
    cycle = run("cycle", args.trade_state, steps)
    expected_index = selected
    for number, button in enumerate(steps, 1):
        if button == "up":
            expected_index = max(0, expected_index - 1)
        elif button == "down":
            expected_index = min(count - 1, expected_index + 1)
        label = f"{number:02d}-{button}"
        data = (cycle / (label + ".ram.bin")).read_bytes()
        viewers = active_tasks(data, 0x23D499)
        assert len(viewers) == 1, (label, viewers)
        viewer = viewers[0]
        assert int.from_bytes(data[viewer + 80:viewer + 82], "little") == offers[expected_index]
        compare(cycle / (label + ".png"), references[expected_index],
                (expected_index > 0, expected_index < count - 1))
    print("PASS: repeated navigation, native white arrows, bounds and native card images match pixel-for-pixel", flush=True)

    for button in ("a", "b"):
        steps = ("down", button, "option")
        result = run(f"exit-{button}", args.detail_state, steps)
        initial = (result / "00-initial.ram.bin").read_bytes()
        detail = active_tasks(initial, 0x23D499)[0]
        parent = int.from_bytes(initial[detail + 12:detail + 14], "little") - 0x4000
        destination = min(count - 1, initial[parent + 49] + 1)
        closed = (result / f"02-{button}.ram.bin").read_bytes()
        assert not active_tasks(closed, 0x23D499), button
        assert len(active_tasks(closed, 0x20AE5B)) == 1, button
        compare(result / "03-option.png", references[destination],
            (destination > 0, destination < count - 1))
    print("PASS: A/B return to native TRADE and OPTION reopens the selected offer", flush=True)

    raw = unwrap_state(args.detail_state.read_bytes())
    saved = next(value for section, name, value in state_fields(raw)
                 if section == "MAIN" and name == "CPUExRAM")
    controller = active_tasks(saved, 0x20B033)[0]
    pointer = int.from_bytes(saved[controller + 54:controller + 56], "little") - 0x4000
    selected = saved[controller + 49]
    assert selected + 2 < count, "Fixture needs at least two offers below its selection"
    with tempfile.TemporaryDirectory() as temporary:
        for name, empty in (("skip-empty", (selected + 1,)),
                            ("empty-tail", tuple(range(selected + 1, count)))):
            modified = bytearray(saved)
            for index in empty:
                modified[pointer + index * 2:pointer + index * 2 + 2] = bytes(2)
            assert raw.count(saved) == 1
            fixture = Path(temporary) / (name + ".state")
            fixture.write_bytes(raw.replace(saved, bytes(modified)))
            result = run(name, fixture, ("down", "up"))
            destination = selected + 2 if name == "skip-empty" else selected
            for label, expected in (("01-down", destination), ("02-up", selected if name == "skip-empty" else selected - 1)):
                data = (result / (label + ".ram.bin")).read_bytes()
                viewers = active_tasks(data, 0x23D499)
                assert len(viewers) == 1, (name, label, viewers)
                viewer = viewers[0]
                assert int.from_bytes(data[viewer + 80:viewer + 82], "little") == offers[expected]
                compare(result / (label + ".png"), references[expected],
                    (any(index not in empty for index in range(expected)),
                     any(index not in empty for index in range(expected + 1, count))))
    print("PASS: empty offers skipped and exhausted directions leave selection unchanged", flush=True)

    for path, digest in protected.items():
        assert hashlib.sha256(path.read_bytes()).digest() == digest, path
    print("PASS: original ROM, baseline and user save states unchanged", flush=True)


if __name__ == "__main__":
    main()