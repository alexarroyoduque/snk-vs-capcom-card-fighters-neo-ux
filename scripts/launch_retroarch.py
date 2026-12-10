import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

from analyze_hand import DEFAULT_ROM, ROM_SHA256, ROM_SIZE


PROJECT = Path(__file__).resolve().parents[1]
RETROARCH = Path("/Users/o013961/Applications/RetroArch.app/Contents/MacOS/RetroArch")
CORE = Path.home() / "Library/Application Support/RetroArch/cores/mednafen_ngp_libretro.dylib"


def prepare(retroarch, core, direct_detail=False, navigation=False, interface=False):
    for dependency in (retroarch, core):
        if not dependency.is_file():
            raise ValueError(f"Not found: {dependency}")
    original = DEFAULT_ROM.read_bytes()
    if len(original) != ROM_SIZE or hashlib.sha256(original).hexdigest() != ROM_SHA256:
        raise ValueError("The original ROM does not match the documented SHA-256")
    rom_image = original
    name = "cfc-original"
    if sum((direct_detail, navigation, interface)) > 1:
        raise ValueError("Select only one prototype")
    demo = direct_detail or navigation or interface
    if interface:
        from hand_prototype import interface_prototype

        rom_image = interface_prototype(original)
        name = "cfc-hand-interface-horizontal-v8"
    elif navigation:
        from hand_prototype import navigation_prototype

        rom_image = navigation_prototype(original)
        name = "cfc-hand-navigation-prototype"
    elif direct_detail:
        from hand_prototype import direct_detail_prototype

        rom_image = direct_detail_prototype(original)
        name = "cfc-direct-detail-prototype"
    expected_digest = hashlib.sha256(rom_image).hexdigest()
    workspace_name = "retroarch"
    if interface:
        workspace_name = "retroarch-hand-interface-horizontal-v8"
    elif navigation:
        workspace_name = "retroarch-hand-navigation"
    elif direct_detail:
        workspace_name = "retroarch-direct-detail"
    workspace = PROJECT / "build" / workspace_name
    directories = {
        name: workspace / name
        for name in ("rom", "saves", "states", "screenshots", "system", "logs", "remaps", "playlists", "config")
    }
    for directory in directories.values():
        directory.mkdir(parents=True, exist_ok=True)
    rom_copy = directories["rom"] / f"{name}.ngc"
    if rom_copy.exists():
        if hashlib.sha256(rom_copy.read_bytes()).hexdigest() != expected_digest:
            raise ValueError(f"Refusing to overwrite an unexpected ROM copy: {rom_copy}")
    else:
        rom_copy.write_bytes(rom_image)
        rom_copy.chmod(0o444)
    if demo:
        source_state = PROJECT / "build/retroarch/states/Beetle NeoPop/cfc-original.state"
        if not source_state.is_file():
            raise ValueError(f"The hand demo requires the original test state: {source_state}")
        state_directory = directories["states"] / "Beetle NeoPop"
        state_directory.mkdir(parents=True, exist_ok=True)
        for suffix in ("state", "state.auto"):
            demo_state = state_directory / f"{name}.{suffix}"
            if not demo_state.exists():
                shutil.copyfile(source_state, demo_state)
    settings = {
        "config_save_on_exit": False,
        "video_driver": "metal",
        "video_fullscreen": False,
        "video_windowed_fullscreen": False,
        "video_windowed_scale": 4,
        "video_scale_integer": True,
        "video_smooth": False,
        "video_shader_enable": False,
        "video_font_enable": False,
        "menu_enable_widgets": False,
        "audio_driver": "coreaudio",
        "input_driver": "cocoa",
        "input_joypad_driver": "sdl2",
        "input_player1_up": "up",
        "input_player1_down": "down",
        "input_player1_left": "left",
        "input_player1_right": "right",
        "input_player1_b": "z",
        "input_player1_a": "x",
        "input_player1_start": "enter",
        "input_enable_hotkey": "nul",
        "input_menu_toggle": "f1",
        "input_save_state": "f2",
        "input_load_state": "f4",
        "input_screenshot": "f8",
        "input_exit_emulator": "escape",
        "pause_nonactive": False,
        "savestate_auto_save": False,
        "savestate_auto_load": demo,
        "game_specific_options": False,
        "global_core_options": False,
        "auto_overrides_enable": False,
        "auto_remaps_enable": False,
        "auto_shaders_enable": False,
        "content_runtime_log": False,
        "content_runtime_log_aggregate": False,
        "history_list_enable": False,
        "stdin_cmd_enable": True,
        "network_cmd_enable": False,
        "savefile_directory": str(directories["saves"]),
        "savestate_directory": str(directories["states"]),
        "screenshot_directory": str(directories["screenshots"]),
        "system_directory": str(directories["system"]),
        "input_remapping_directory": str(directories["remaps"]),
        "playlist_directory": str(directories["playlists"]),
        "runtime_log_directory": str(directories["logs"]),
        "core_options_path": str(workspace / "core-options.cfg"),
        "rgui_config_directory": str(directories["config"]),
    }
    config = workspace / "generated.cfg"
    config.write_text(
        "".join(
            f"{key} = {json.dumps(str(value).lower() if isinstance(value, bool) else str(value))}\n"
            for key, value in settings.items()
        ),
        encoding="ascii",
    )
    command = [
        str(retroarch), "--config", str(config), "--libretro", str(core),
        "--no-patch", "--verbose", "--log-file",
        str(directories["logs"] / "retroarch.log"), str(rom_copy),
    ]
    if demo:
        command[1:1] = ["--entryslot=0"]
    return command, directories


def main():
    parser = argparse.ArgumentParser(description="Launch RetroArch with an isolated ROM copy.")
    parser.add_argument("--retroarch", type=Path, default=RETROARCH)
    parser.add_argument("--core", type=Path, default=CORE)
    parser.add_argument("--smoke-test", action="store_true")
    demos = parser.add_mutually_exclusive_group()
    demos.add_argument(
        "--direct-detail-demo", action="store_true",
        help="Generate a separate experimental ROM and open it from the hand state",
    )
    demos.add_argument(
        "--hand-navigation-demo", action="store_true",
        help="Open the experimental ROM with up/down hand navigation inside detail",
    )
    demos.add_argument(
        "--hand-interface-demo", action="store_true",
        help="Open the left/right hand interface with position, player SP and USE/CANCEL",
    )
    args = parser.parse_args()
    try:
        command, directories = prepare(
            args.retroarch, args.core, args.direct_detail_demo, args.hand_navigation_demo,
            args.hand_interface_demo,
        )
        if args.smoke_test:
            command[1:1] = [
                "--max-frames=180", "--max-frames-ss",
                f"--max-frames-ss-path={directories['screenshots'] / 'smoke-test.png'}",
            ]
        print("ROM: separate, SHA-256 verified copy", flush=True)
        print(f"ROM file: {command[-1]}", flush=True)
        if args.hand_interface_demo:
            print("INTERFACE: left/right; Z=USE/CANCEL; X=cancel; backup dots green=board, blue=hand", flush=True)
        elif args.hand_navigation_demo:
            print("PROTOTYPE: up/down changes cards; confirmation and SP overlay pending", flush=True)
        elif args.direct_detail_demo:
            print("LIMITED PROTOTYPE: direct detail only; no hand navigation or USE", flush=True)
        print(f"States: {directories['states']}", flush=True)
        print("Controls: arrows, Z=A, X=B, Enter=Option; F2=save, F4=load, Esc=exit", flush=True)
        try:
            subprocess.run(command, check=True)
        finally:
            if hashlib.sha256(DEFAULT_ROM.read_bytes()).hexdigest() != ROM_SHA256:
                raise ValueError("Original ROM verification failed after RetroArch exited")
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()