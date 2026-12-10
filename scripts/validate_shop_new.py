import argparse
import hashlib
import json
import tempfile
from collections import Counter
from pathlib import Path

from PIL import Image, ImageChops

import probe_state
from analyze_hand import DEFAULT_ROM, ROM_SHA256
from hand_prototype import interface_prototype
from launch_retroarch import CORE, PROJECT
from probe_state import state_fields, unwrap_state
from validation_helpers import lowered_hand_counter, relocated_backup_markers


BADGE = (128, 48, 152, 56)
REWARD_BADGE = (112, 88, 136, 96)


def main():
    states = Path.home() / "Documents/RetroArch/states/Beetle NeoPop"
    parser = argparse.ArgumentParser()
    parser.add_argument("--shop-state", type=Path, default=states / "rom-original -1.0.0 (11).state")
    parser.add_argument("--album-state", type=Path, default=states / "rom-original -1.0.0 (10).state")
    parser.add_argument("--reward-state", type=Path, default=states / "rom-original -1.0.0 (12).state")
    parser.add_argument("--hand-state", type=Path, default=states / "SNK vs. Capcom - Card Fighters' Clash - Capcom Version (USA, Europe).state3")
    parser.add_argument("--baseline-rom", type=Path, default=PROJECT / "build/rom-original -1.0.0 (11).ngc")
    parser.add_argument("--rom", type=Path)
    args = parser.parse_args()
    originals = {path: path.read_bytes() for path in (args.shop_state, args.album_state, args.reward_state, args.hand_state, DEFAULT_ROM)}
    candidate = args.rom.read_bytes() if args.rom else interface_prototype(originals[DEFAULT_ROM])
    baseline = args.baseline_rom.read_bytes()
    root = Path(tempfile.mkdtemp(prefix="shop-new-validation-", dir=PROJECT / "build"))

    def run(name, state, steps=(), enhanced=True, settle=30):
        probe_state.interface_prototype = lambda original: candidate if enhanced else baseline
        directory = root / name
        report = probe_state.probe(CORE, DEFAULT_ROM, state, steps=steps, capture_dir=directory, interface=True, settle_frames=settle)
        (directory / "report.json").write_text(json.dumps(report, indent=2))
        return directory

    def image(directory, label="00-initial"):
        with Image.open(directory / (label + ".png")) as frame:
            video = (directory / (label + ".video.bin")).read_bytes()
            result = relocated_backup_markers(frame.convert("RGB"), video)
            return lowered_hand_counter(result, video)

    def detail(ram, controller=0x23D499):
        matches = [offset for offset in range(0, 0x2000, 4) if ram[offset:offset + 4] == controller.to_bytes(4, "little") and ram[offset + 9] != 255]
        assert len(matches) == 1, matches
        return matches[0]

    def compare(first, second, badge=False, region=BADGE):
        second = second.copy()
        for row in range(64, 88):
            for column in range(64, 80):
                if (second.getpixel((column, row)) == (0, 0, 255)
                    and first.getpixel((column, row)) == (0, 101, 205)):
                    second.putpixel((column, row), (0, 101, 205))
        for badge_region in (BADGE, REWARD_BADGE):
            if Counter(second.crop(badge_region).getdata()) == {(255, 0, 0): 151, (255, 255, 0): 41}:
                left, top, right, bottom = badge_region
                for row in range(top, bottom):
                    for column in range(left, right):
                        if second.getpixel((column, row)) == (255, 255, 0):
                            second.putpixel((column, row), (255, 238, 0))
        if badge:
            assert Counter(first.crop(region).getdata()) == {(255, 0, 0): 151, (255, 238, 0): 41}
            second.paste(first.crop(region), region)
        difference = ImageChops.difference(first, second)
        assert difference.getbbox() is None, difference.getbbox()

    shop = run("shop-new", args.shop_state)
    shop_baseline = run("shop-baseline", args.shop_state, enhanced=False)
    colors = Counter(image(shop).crop(BADGE).getdata())
    assert colors == {(255, 0, 0): 151, (255, 238, 0): 41}, colors
    compare(image(shop), image(shop_baseline), badge=True)

    raw = unwrap_state(originals[args.shop_state])
    fields = {(section, name): value for section, name, value in state_fields(raw)}
    saved_ram = fields["MAIN", "CPUExRAM"]
    ram = bytearray(saved_ram)
    offset = detail(ram)
    card = int.from_bytes(ram[offset + 80:offset + 82], "little")
    assert ram[0x14CA + card] & 128 == 0
    ram[0x14CA + card] |= 128
    assert raw.count(saved_ram) == 1
    owned = raw.replace(saved_ram, bytes(ram))
    video = (shop / "00-initial.video.bin").read_bytes()
    for name, start, end in (("ScrollVRAM", 0x1000, 0x2000), ("CharacterRAM", 0x2000, 0x4000), ("ColorPaletteRAM", 0x200, 0x400)):
        saved = fields["GFX", name]
        assert len(saved) == end - start and owned.count(saved) == 1
        owned = owned.replace(saved, video[start:end])
    with tempfile.TemporaryDirectory() as temporary:
        fixture = Path(temporary) / "owned-with-cached-new.state"
        fixture.write_bytes(owned)
        owned_shop = run("shop-owned-clears-new", fixture)
        owned_baseline = run("shop-owned-baseline", fixture, enhanced=False)
    compare(image(owned_shop), image(owned_baseline))

    album = run("album", args.album_state)
    album_baseline = run("album-baseline", args.album_state, enhanced=False)
    compare(image(album), image(album_baseline))

    steps = ("b", "down", "option", "b", "up", "option")
    navigation = run("shop-navigation", args.shop_state, steps)
    navigation_baseline = run("shop-navigation-baseline", args.shop_state, steps, enhanced=False)
    details = 0
    for frame in sorted(navigation.glob("*.png")):
        ram = frame.with_suffix(".ram.bin").read_bytes()
        controllers = [offset for offset in range(0, 0x2000, 4) if ram[offset:offset + 4] == bytes.fromhex("99d42300")]
        visible = False
        if controllers:
            assert len(controllers) == 1
            offset = controllers[0]
            card = int.from_bytes(ram[offset + 80:offset + 82], "little")
            visible = ram[0x14CA + card] & 128 == 0
            details += 1
        compare(image(navigation, frame.stem), image(navigation_baseline, frame.stem), badge=visible)
    assert details == 3, details

    reward = run("reward", args.reward_state, ("a", "a"), settle=120)
    reward_baseline = run("reward-baseline", args.reward_state, ("a", "a"), enhanced=False, settle=120)
    compare(image(reward), image(reward_baseline), badge=True, region=REWARD_BADGE)
    assert Counter(image(reward).crop(REWARD_BADGE).getdata()) == {(255, 0, 0): 151, (255, 238, 0): 41}
    for frame in ("01-a", "02-a"):
        compare(image(reward, frame), image(reward_baseline, frame))

    reward_raw = unwrap_state(originals[args.reward_state])
    reward_fields = {(section, name): value for section, name, value in state_fields(reward_raw)}
    reward_ram = reward_fields["MAIN", "CPUExRAM"]
    offset = detail(reward_ram, 0x20C514)
    card = int.from_bytes(reward_ram[offset + 64:offset + 66], "little")
    assert reward_raw.count(reward_ram) == 1
    with tempfile.TemporaryDirectory() as temporary:
        for name, quantity, status, visible in (("new", 0x81, 0x40, True), ("owned-zero", 0x81, 0xC0, False), ("duplicate", 0x82, 0xC0, False), ("old-duplicate", 0x82, 0, False)):
            ram = bytearray(reward_ram)
            ram[0x14CA + card] = quantity
            ram[offset + 66] = status
            fixture = Path(temporary) / (name + ".state")
            fixture.write_bytes(reward_raw.replace(reward_ram, bytes(ram)))
            result = run("reward-" + name, fixture)
            reference = run("reward-baseline-" + name, fixture, enhanced=False)
            compare(image(result), image(reference), badge=visible, region=REWARD_BADGE)

        ram = bytearray(reward_ram)
        ram[offset + 66] = 0xC0
        cached = reward_raw.replace(reward_ram, bytes(ram))
        video = (reward / "00-initial.video.bin").read_bytes()
        for name, start, end in (("ScrollVRAM", 0x1000, 0x2000), ("CharacterRAM", 0x2000, 0x4000), ("ColorPaletteRAM", 0x200, 0x400)):
            saved = reward_fields["GFX", name]
            assert cached.count(saved) == 1
            cached = cached.replace(saved, video[start:end])
        fixture = Path(temporary) / "reward-cached.state"
        fixture.write_bytes(cached)
        result = run("reward-clears-cached-new", fixture)
        reference = run("reward-baseline-clears-cached-new", fixture, enhanced=False)
        compare(image(result), image(reference))

        parent = int.from_bytes(reward_ram[offset + 12:offset + 14], "little") - 0x4000
        assert reward_ram[parent + 0x75] == 2
        assert int.from_bytes(reward_ram[0x190:0x192], "little") == card
        for name, previous, status, acquired in (("new", 0, 0x40, 0x81), ("owned-zero", 0x80, 0xC0, 0x81), ("duplicate", 0x81, 0xC0, 0x82)):
            ram = bytearray(reward_ram)
            ram[parent:parent + 4] = (0x205871).to_bytes(4, "little")
            ram[offset + 9] = 255
            ram[0x14CA + card] = previous
            fixture = Path(temporary) / ("grant-" + name + ".state")
            fixture.write_bytes(reward_raw.replace(reward_ram, bytes(ram)))
            result = run("reward-grant-" + name, fixture, settle=240)
            original_grant = run("reward-baseline-grant-" + name, fixture, enhanced=False, settle=240)
            ram = (result / "00-initial.ram.bin").read_bytes()
            original_ram = (original_grant / "00-initial.ram.bin").read_bytes()
            assert ram[0x14CA:0x15F7] == original_ram[0x14CA:0x15F7]
            assert ram[0x14CA + card] == acquired
            assert ram[detail(ram, 0x20C514) + 66] == status
            compare(image(result), image(original_grant), badge=status == 0x40, region=REWARD_BADGE)

    for name, steps in (("play", ("a", "right", "a", "a")), ("cancel", ("a", "down", "b", "a", "b"))):
        hand = run("hand-" + name, args.hand_state, steps)
        hand_baseline = run("hand-baseline-" + name, args.hand_state, steps, enhanced=False)
        for frame in hand.glob("*.png"):
            compare(image(hand, frame.stem), image(hand_baseline, frame.stem))

    assert all(path.read_bytes() == data for path, data in originals.items())
    assert hashlib.sha256(originals[DEFAULT_ROM]).hexdigest() == ROM_SHA256
    print("PASS: shop/reward NEW; exact pre-acquisition status; duplicates and cached badges cleared; album unchanged; shop reentries; hand use/cancel unchanged; acquisition, source and states intact")
    print("Captures:", root)


if __name__ == "__main__":
    main()