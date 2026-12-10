import argparse
import ctypes
import gzip
import hashlib
import json
import struct
import tempfile
import zlib
from pathlib import Path

from analyze_hand import DEFAULT_ROM, ROM_SHA256, ROM_SIZE
from hand_prototype import direct_detail_prototype, navigation_prototype, interface_prototype


BUTTONS = {"up": 4, "down": 5, "left": 6, "right": 7, "a": 0, "b": 8, "option": 3}


def decode_pixels(data, width, height, pitch, pixel_format):
    result = bytearray()
    for row in range(height):
        row_data = data[row * pitch:(row + 1) * pitch]
        if pixel_format == 1:
            for column in range(width):
                blue, green, red = row_data[column * 4:column * 4 + 3]
                result.extend((red, green, blue))
        else:
            green_bits = 6 if pixel_format == 2 else 5
            for (value,) in struct.iter_unpack("<H", row_data[:width * 2]):
                result.extend((
                    ((value >> (5 + green_bits)) & 31) * 255 // 31,
                    ((value >> 5) & ((1 << green_bits) - 1)) * 255
                    // ((1 << green_bits) - 1),
                    (value & 31) * 255 // 31,
                ))
    return bytes(result)


class GameInfo(ctypes.Structure):
    _fields_ = [
        ("path", ctypes.c_char_p),
        ("data", ctypes.c_void_p),
        ("size", ctypes.c_size_t),
        ("meta", ctypes.c_char_p),
    ]


def unwrap_state(data):
    if data.startswith(b"\x1f\x8b"):
        data = gzip.decompress(data)
    if data.startswith(b"#RZIPv\x01#"):
        if len(data) < 20:
            raise ValueError("Truncated RZIP header")
        chunk_size, total_size = struct.unpack_from("<IQ", data, 8)
        if not 0 < chunk_size <= 16777216 or not 0 < total_size <= 67108864:
            raise ValueError("Unsupported RZIP size")
        position = 20
        decoded = bytearray()
        while len(decoded) < total_size:
            if position + 4 > len(data):
                raise ValueError("Truncated RZIP chunk header")
            size = struct.unpack_from("<I", data, position)[0]
            position += 4
            if position + size > len(data):
                raise ValueError("Truncated RZIP chunk")
            chunk = zlib.decompress(data[position:position + size])
            if len(chunk) != min(chunk_size, total_size - len(decoded)):
                raise ValueError("Unexpected RZIP chunk length")
            decoded.extend(chunk)
            position += size
        if position != len(data):
            raise ValueError("Unexpected data after RZIP stream")
        data = bytes(decoded)
    if data.startswith(b"RASTATE\x01"):
        position = 8
        memory = None
        while position + 8 <= len(data):
            tag, size = struct.unpack_from("<4sI", data, position)
            position += 8
            if position + size > len(data):
                raise ValueError("Truncated RASTATE block")
            if tag == b"MEM ":
                if memory is not None:
                    raise ValueError("Duplicate RASTATE memory block")
                memory = data[position:position + size]
            elif tag == b"END ":
                if size != 0 or memory is None:
                    raise ValueError("Invalid RASTATE terminator")
                return memory
            position += (size + 7) & ~7
        raise ValueError("RASTATE terminator missing")
    return data


def state_fields(data):
    if data[:8] != b"MDFNSVST":
        raise ValueError("Not a supported Mednafen state")
    position = 32
    while position < len(data):
        if position + 36 > len(data):
            raise ValueError("Truncated state section")
        section = data[position:position + 32].rstrip(b"\0").decode("ascii")
        length = struct.unpack_from("<I", data, position + 32)[0]
        position += 36
        end = position + length
        if end > len(data):
            raise ValueError("Truncated state data")
        while position < end:
            name_length = data[position]
            position += 1
            if position + name_length + 4 > end:
                raise ValueError("Truncated state field")
            name = data[position:position + name_length].decode("ascii")
            position += name_length
            size = struct.unpack_from("<I", data, position)[0]
            position += 4
            if position + size > end:
                raise ValueError("State field exceeds section")
            yield section, name, data[position:position + size]
            position += size


def probe(core_path, rom_path, state_path, steps=(), capture_dir=None, direct_detail=False, navigation=False, interface=False, settle_frames=30):
    if not 1 <= settle_frames <= 600:
        raise ValueError("Settle frames must be between 1 and 600")
    rom = rom_path.read_bytes()
    if len(rom) != ROM_SIZE or hashlib.sha256(rom).hexdigest() != ROM_SHA256:
        raise ValueError("Only the documented original ROM is supported")
    if sum((direct_detail, navigation, interface)) > 1:
        raise ValueError("Select only one prototype")
    if interface:
        rom = interface_prototype(rom)
    elif navigation:
        rom = navigation_prototype(rom)
    elif direct_detail:
        rom = direct_detail_prototype(rom)
    state = unwrap_state(state_path.read_bytes())
    fields = list(state_fields(state))
    ram_candidates = [
        (section, name, value) for section, name, value in fields
        if len(value) == 16384 and "ram" in name.lower()
    ]
    if len(ram_candidates) != 1:
        raise ValueError(f"Expected one 16 KiB RAM field, found {len(ram_candidates)}")
    section, name, expected_ram = ram_candidates[0]
    if capture_dir is not None:
        capture_dir = capture_dir.resolve()
        protected = (DEFAULT_ROM.parent.resolve(), rom_path.parent.resolve(), state_path.parent.resolve())
        if any(capture_dir == folder or folder in capture_dir.parents for folder in protected):
            raise ValueError("Captures cannot be written into ROM or save-state directories")
        capture_dir.mkdir(parents=True, exist_ok=False)
    core = ctypes.CDLL(str(core_path.resolve()))
    environment_type = ctypes.CFUNCTYPE(ctypes.c_bool, ctypes.c_uint, ctypes.c_void_p)
    video_type = ctypes.CFUNCTYPE(
        None, ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint, ctypes.c_size_t
    )
    audio_type = ctypes.CFUNCTYPE(None, ctypes.c_int16, ctypes.c_int16)
    batch_type = ctypes.CFUNCTYPE(ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t)
    poll_type = ctypes.CFUNCTYPE(None)
    input_type = ctypes.CFUNCTYPE(
        ctypes.c_int16, ctypes.c_uint, ctypes.c_uint, ctypes.c_uint, ctypes.c_uint
    )
    with tempfile.TemporaryDirectory(prefix="cfc-probe-") as temporary:
        directory = ctypes.c_char_p(temporary.encode())
        latest_frame = None
        pixel_format = 0
        active_button = None

        @environment_type
        def environment(command, payload):
            nonlocal pixel_format
            if command in (9, 31):
                ctypes.cast(payload, ctypes.POINTER(ctypes.c_char_p))[0] = directory
                return True
            if command == 10:
                requested = ctypes.cast(payload, ctypes.POINTER(ctypes.c_uint))[0]
                if requested in (0, 1, 2):
                    pixel_format = requested
                    return True
            return False

        @video_type
        def video(data, width, height, pitch):
            nonlocal latest_frame
            if data and data != ctypes.c_void_p(-1).value:
                pixels = ctypes.string_at(data, pitch * height)
                latest_frame = (pixels, width, height, pitch, pixel_format)

        callbacks = {
            "environment": environment,
            "video_refresh": video,
            "audio_sample": audio_type(lambda left, right: None),
            "audio_sample_batch": batch_type(lambda data, count: count),
            "input_poll": poll_type(lambda: None),
            "input_state": input_type(
                lambda port, device, index, button: int(button == active_button)
            ),
        }
        for callback_name, callback in callbacks.items():
            setter = getattr(core, f"retro_set_{callback_name}")
            setter.argtypes = [type(callback)]
            setter.restype = None
            setter(callback)
        core.retro_init.restype = None
        core.retro_deinit.restype = None
        core.retro_unload_game.restype = None
        core.retro_run.restype = None
        core.retro_load_game.argtypes = [ctypes.POINTER(GameInfo)]
        core.retro_load_game.restype = ctypes.c_bool
        core.retro_unserialize.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
        core.retro_unserialize.restype = ctypes.c_bool
        core.retro_get_memory_data.argtypes = [ctypes.c_uint]
        core.retro_get_memory_data.restype = ctypes.c_void_p
        core.retro_get_memory_size.argtypes = [ctypes.c_uint]
        core.retro_get_memory_size.restype = ctypes.c_size_t
        core.loadB.argtypes = [ctypes.c_uint32]
        core.loadB.restype = ctypes.c_uint8
        rom_buffer = ctypes.create_string_buffer(rom)
        state_buffer = ctypes.create_string_buffer(state)
        info = GameInfo(b"cfc-probe.ngc", ctypes.addressof(rom_buffer), len(rom), None)
        core.retro_init()
        loaded = False
        try:
            loaded = core.retro_load_game(ctypes.byref(info))
            if not loaded:
                raise ValueError("Core could not load the original ROM")
            if not core.retro_unserialize(state_buffer, len(state)):
                raise ValueError("Core rejected the state")
            ram_size = core.retro_get_memory_size(2)
            ram_pointer = core.retro_get_memory_data(2)
            if ram_size != 16384 or not ram_pointer:
                raise ValueError("Core does not expose the expected 16 KiB RAM")
            restored_ram = ctypes.string_at(ram_pointer, ram_size)
            if restored_ram != expected_ram:
                raise ValueError("State load did not restore the expected RAM; stopping")
            program_counter = ctypes.c_uint32.in_dll(core, "pc").value
            saved_pc = [value for section, name, value in fields if (section, name) == ("TLCS", "PC")]
            if len(saved_pc) != 1 or saved_pc[0] != struct.pack("<I", program_counter):
                raise ValueError("State load did not restore the expected program counter")
            for frame in range(settle_frames):
                core.retro_run()
            snapshots = []
            previous_ram = None

            def snapshot(label):
                nonlocal previous_ram
                if latest_frame is None:
                    raise ValueError("Core did not render a frame")
                ram = ctypes.string_at(ram_pointer, ram_size)
                pixels, width, height, pitch, pixel_format = latest_frame
                rgb = decode_pixels(pixels, width, height, pitch, pixel_format)
                changes = []
                if previous_ram is not None:
                    changes = [
                        {"address": f"0x{0x4000 + offset:04X}", "before": before, "after": after}
                        for offset, (before, after) in enumerate(zip(previous_ram, ram))
                        if before != after
                    ]
                if capture_dir is not None:
                    from PIL import Image

                    Image.frombytes("RGB", (width, height), rgb).save(capture_dir / f"{label}.png")
                    (capture_dir / f"{label}.ram.bin").write_bytes(ram)
                    video_memory = bytes(core.loadB(address) for address in range(0x8000, 0xC000))
                    (capture_dir / f"{label}.video.bin").write_bytes(video_memory)
                snapshots.append({
                    "label": label,
                    "width": width,
                    "height": height,
                    "image_sha256": hashlib.sha256(rgb).hexdigest(),
                    "ram_sha256": hashlib.sha256(ram).hexdigest(),
                    "changed_bytes": len(changes),
                    "changes": changes[:160],
                    "changes_truncated": len(changes) > 160,
                })
                previous_ram = ram

            snapshot("00-initial")
            for step_index, button_name in enumerate(steps, 1):
                active_button = BUTTONS[button_name]
                for frame in range(2):
                    core.retro_run()
                active_button = None
                for frame in range(settle_frames):
                    core.retro_run()
                snapshot(f"{step_index:02d}-{button_name}")
            return {
                "rom_sha256": ROM_SHA256,
                "loaded_rom_sha256": hashlib.sha256(rom).hexdigest(),
                "prototype": "hand-interface" if interface else (
                    "hand-navigation" if navigation else (
                        "direct-detail-entry-only" if direct_detail else None
                    )
                ),
                "state_ram_field": f"{section}/{name}",
                "restored_ram_matches": True,
                "restored_pc_matches": True,
                "initial_pc": f"0x{program_counter:06X}",
                "snapshots": snapshots,
                "capture_dir": str(capture_dir) if capture_dir is not None else None,
                "original_unchanged": hashlib.sha256(rom_path.read_bytes()).hexdigest()
                == ROM_SHA256,
            }
        finally:
            if loaded:
                core.retro_unload_game()
            core.retro_deinit()


def main():
    parser = argparse.ArgumentParser(description="Isolated, read-only-source state probe.")
    parser.add_argument("--core", type=Path, required=True)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--rom", type=Path, default=DEFAULT_ROM)
    parser.add_argument("--steps", nargs="*", choices=tuple(BUTTONS), default=())
    parser.add_argument("--capture-dir", type=Path)
    parser.add_argument("--settle-frames", type=int, default=30)
    prototypes = parser.add_mutually_exclusive_group()
    prototypes.add_argument(
        "--direct-detail-prototype", action="store_true",
        help="Experimental in-memory direct detail entry, without hand navigation or USE",
    )
    prototypes.add_argument(
        "--navigation-prototype", action="store_true",
        help="Experimental hand navigation inside the detail viewer",
    )
    prototypes.add_argument(
        "--interface-prototype", action="store_true",
        help="Experimental hand interface with position, player SP and native arrows",
    )
    args = parser.parse_args()
    try:
        print(json.dumps(probe(
            args.core, args.rom, args.state, args.steps, args.capture_dir,
            args.direct_detail_prototype, args.navigation_prototype, args.interface_prototype,
            args.settle_frames,
        ), indent=2))
    except (OSError, ValueError, struct.error, zlib.error) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()