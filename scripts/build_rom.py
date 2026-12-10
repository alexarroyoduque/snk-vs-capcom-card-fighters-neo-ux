import argparse
import hashlib
import os
import re
import tempfile
from pathlib import Path

from analyze_hand import DEFAULT_ROM, ROM_SHA256, ROM_SIZE
from hand_prototype import interface_prototype


PROJECT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT_DIR = PROJECT / "build"
VERSION_FILE = PROJECT / "VERSION"


def read_version():
    version = VERSION_FILE.read_text(encoding="ascii").strip()
    if not re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", version):
        raise ValueError("VERSION must contain only a version such as 1.0.0")
    return version


def build_rom(source, output_dir=DEFAULT_OUTPUT_DIR, force=False):
    source = Path(source).resolve()
    version = read_version()
    destination = Path(output_dir) / f"{source.stem}-neo-ux-{version}{source.suffix}"
    if destination.is_symlink():
        raise ValueError("The output cannot be a symbolic link")
    destination = destination.resolve()
    assets = DEFAULT_ROM.parent.resolve()
    if destination == source or destination == assets or assets in destination.parents:
        raise ValueError("The output cannot replace the original ROM or be inside assets")
    if destination.exists() and destination.samefile(source):
        raise ValueError("The output refers to the original ROM")
    original = source.read_bytes()
    if len(original) != ROM_SIZE or hashlib.sha256(original).hexdigest() != ROM_SHA256:
        raise ValueError("The input ROM does not match the documented original SHA-256")
    modified = interface_prototype(original)
    if len(modified) != ROM_SIZE or modified == original:
        raise ValueError("The generated ROM has an unexpected size or contains no changes")
    digest = hashlib.sha256(modified).hexdigest()
    if destination.exists():
        if not destination.is_file():
            raise ValueError("The output must be a regular file")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(prefix=".cfc-neo-", suffix=".tmp", dir=destination.parent, delete=False) as output:
            temporary = Path(output.name)
            output.write(modified)
        temporary.chmod(0o444)
        if force:
            temporary.replace(destination)
            temporary = None
        else:
            base = destination
            number = 1
            while True:
                try:
                    os.link(temporary, destination)
                    break
                except FileExistsError:
                    number += 1
                    destination = base.with_name(f"{base.stem} ({number}){base.suffix}")
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    if source.read_bytes() != original:
        raise ValueError("The input ROM changed during generation")
    return destination, digest


def main():
    parser = argparse.ArgumentParser(description="Generate the current modified ROM without starting an emulator.")
    parser.add_argument("rom", type=Path, help="Path to the original Capcom USA/Europe ROM")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR, help="Output directory; default: project build directory")
    parser.add_argument("--force", action="store_true", help="Replace the main output instead of creating a numbered copy; never the original or assets")
    args = parser.parse_args()
    try:
        destination, digest = build_rom(args.rom, args.output_dir, args.force)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(f"ROM: {destination}")
    print(f"SHA-256: {digest}")
    print("Original ROM unchanged. No emulator or save state required.")


if __name__ == "__main__":
    main()