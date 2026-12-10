NAVIGATION_OFFSET = 0x1F0000
ROM_BASE = 0x200000


def backup_targets(rom, card):
    if not 1 <= card <= 240:
        return (0, 0, 0)
    offset = int.from_bytes(rom[0x50000 + card * 4:0x50004 + card * 4], "little") - ROM_BASE
    if not 0 <= offset <= len(rom) - 48:
        raise ValueError(f"Invalid card record: {card}")
    targets = tuple(int.from_bytes(rom[offset + field:offset + field + 2], "little")
                    for field in (42, 44, 46))
    if any(target > 240 for target in targets):
        raise ValueError(f"Invalid backup target for card {card}: {targets}")
    return targets


def backup_marker_tile(album, deck):
    pixels = [[0] * 8 + [1] * 8 for _ in range(8)]
    letter_a = (0b010, 0b101, 0b111, 0b101, 0b101)
    letter_d = (0b110, 0b101, 0b101, 0b101, 0b110)
    if album:
        offset = 8
        for row, mask in enumerate(letter_a, 3):
            for column in range(3):
                if mask & (1 << (2 - column)):
                    pixels[row][offset + column] = 3
    if deck:
        offset = 12
        for row, mask in enumerate(letter_d, 3):
            for column in range(3):
                if mask & (1 << (2 - column)):
                    pixels[row][offset + column] = 2
    data = bytearray()
    for tile in range(2):
        for row in pixels:
            for start in (tile * 8 + 4, tile * 8):
                value = 0
                for column, pixel in enumerate(row[start:start + 4]):
                    value |= pixel << (6 - column * 2)
                data.append(value)
    return bytes(data)


def replace_checked(image, offset, expected, replacement):
    if len(expected) != len(replacement) or image[offset:offset + len(expected)] != expected:
        raise ValueError(f"Prototype instruction mismatch at ROM offset 0x{offset:06X}")
    image[offset:offset + len(expected)] = replacement


def direct_detail_prototype(rom):
    patched = bytearray(rom)
    for offset, expected, replacement in (
        (0x010678, "be56341d7d3b21", "1b050e21000000"),
        (0x010E26, "f21a062134", "f2fafc2034"),
    ):
        replace_checked(patched, offset, bytes.fromhex(expected), bytes.fromhex(replacement))
    return bytes(patched)


def navigation_prototype(rom, horizontal=False):
    patched = bytearray(direct_detail_prototype(rom))
    code = bytearray()
    labels = {}
    references = []

    def emit(encoded):
        code.extend(bytes.fromhex(encoded))

    def label(name):
        labels[name] = ROM_BASE + NAVIGATION_OFFSET + len(code)

    def jump(target, condition=None):
        emit("1b" if condition is None else "f2")
        references.append((len(code), target))
        code.extend(bytes(3))
        if condition is not None:
            code.append(condition)

    def restore():
        emit("5d 5c 5b 5a 59 58")

    emit("38 39 3a 3b 3c 3d")
    emit("ee 8b 40 4e 49 41 4d 22 0a")
    label("find-main")
    emit("ab 40 f8")
    jump("main-found", 0xD6)
    emit("9b 0c 23 d7 ee a8 ca 1c ef")
    jump("original-input")
    label("main-found")
    emit("40 26 0e 21 00 ab 38 f8")
    jump("original-input", 0xDE)
    emit("c1 95 4f 23 cb cc 0c" if horizontal else "c1 95 4f 23 cb cc 03")
    jump("original-input", 0xD6)
    emit("cb dc" if horizontal else "cb d9")
    jump("previous", 0xD6)
    emit("cb cf 08" if horizontal else "cb da")
    jump("original-input", 0xDE)
    emit("d8 a8 8b 56 21 d9 a8 8b 57 23 d8 61 d9 f0")
    jump("no-change", 0xDF)
    jump("change")
    label("previous")
    emit("d8 a8 8b 56 21 d8 d8")
    jump("no-change", 0xD6)
    emit("d8 69")
    label("change")
    emit("bb 56 41 bb 56 34 1d 6a 3b 21 ae 5e 24 b4 50 bc 06 50 be 50 50")
    emit("3c 1d 3a 2e 21 eb 8d 5c bc 10 34 31 40 00 85 11")
    emit("ed a8 9e 32 25 bd 36 00 ff 9e 34 25 bd 36 00 ff")
    emit("9e 50 20 d8 cf f0 00")
    jump("reload-ready", 0xD3)
    emit("da a8 30 01 07 31 12 04 26 00 1d f2 08 20")
    label("reload-ready")
    restore()
    jump(0x23D2E7)
    label("no-change")
    restore()
    emit("0e")
    label("original-input")
    restore()
    emit("c1 95 4f 23 cb cc 30")
    jump(0x23D36E)
    for offset, target in references:
        address = labels[target] if isinstance(target, str) else target
        code[offset:offset + 3] = address.to_bytes(3, "little")
    replace_checked(patched, NAVIGATION_OFFSET, b"\xff" * len(code), code)
    hook = b"\x1b" + (ROM_BASE + NAVIGATION_OFFSET).to_bytes(3, "little") + bytes(3)
    replace_checked(patched, 0x03D367, bytes.fromhex("c1954f23cbcc30"), hook)
    return bytes(patched)


def interface_prototype(rom):
    patched = bytearray(navigation_prototype(rom))
    origin = 0x3F1000
    code = bytearray()
    labels = {}
    references = []

    def emit(encoded):
        code.extend(bytes.fromhex(encoded))

    def label(name):
        labels[name] = origin + len(code)

    def address(target):
        references.append((len(code), target))
        code.extend(bytes(3))

    def jump(target, condition=None):
        emit("1b" if condition is None else "f2")
        address(target)
        if condition is not None:
            code.append(condition)

    def call(target):
        emit("1d")
        address(target)

    def repeat_b(target):
        displacement = labels[target] - (origin + len(code) + 3)
        if not -128 <= displacement <= 127:
            raise ValueError(f"Backup scan branch is out of range: {target}")
        emit("ca 1c")
        code.append(displacement & 255)

    def store_word(destination, value):
        emit("f1")
        code.extend(destination.to_bytes(2, "little"))
        emit("02")
        code.extend(value.to_bytes(2, "little"))

    def store_byte(destination, value):
        emit("f1")
        code.extend(destination.to_bytes(2, "little"))
        emit("00")
        code.append(value)

    def copy_bytes(source, destination, length):
        emit("f2")
        address(source)
        emit("35 44")
        code.extend(destination.to_bytes(4, "little"))
        emit("31")
        code.extend(length.to_bytes(2, "little"))
        emit("85 11")

    def save():
        emit("38 39 3a 3b 3c 3d")

    def restore():
        emit("5d 5c 5b 5a 59 58")

    def find_main(prefix, failed):
        emit("ee 8b 40 4e 49 41 4d 22 0a")
        label(prefix + "-scan")
        emit("ab 40 f8")
        jump(prefix + "-found", 0xD6)
        emit("9b 0c 23 d7 ee a8 ca 1c ef")
        jump(failed)
        label(prefix + "-found")
        emit("40 26 0e 21 00 ab 38 f8")
        jump(failed, 0xDE)

    def set_continuation(target):
        emit("f2")
        address(target)
        emit("34 bb 38 64")

    def render_text(source, tile, width):
        copy_bytes("blank-tiles", 0xA000 + tile * 16, width * 16)
        emit("f2")
        address(source)
        emit("32 d7 e2 03 03 01 31")
        code.extend(tile.to_bytes(2, "little"))
        emit("33")
        code.extend(bytes((width, width)))
        call(0x204284)

    save()
    find_main("viewer", "resume")
    emit("3b")
    call("draw-status")
    emit("5b")
    emit("3b")
    call("draw-backups")
    emit("5b")
    emit("c1 95 4f 23 cb cc 10")
    jump("open-confirmation", 0xDE)
    label("resume")
    restore()
    jump(0x3F0000)

    label("prepare-hand-arrow-palettes")
    for palette in (0x50AC, 0x512C, 0x82C8, 0x8348):
        copy_bytes("arrow-palette", palette, 8)
        store_word(palette + 4, 0x00AD)
    emit("0e")

    label("publish-hand-arrow-palettes")
    save()
    emit("43 40 40 00 00 22 1e 40 4e 49 41 4d")
    label("publish-arrow-palettes-scan")
    emit("8b 09 3f ff")
    jump("publish-arrow-palettes-next", 0xD6)
    emit("ab 40 f8")
    jump("publish-arrow-palettes-found", 0xD6)
    label("publish-arrow-palettes-next")
    emit("eb c8 80 00 00 00")
    repeat_b("publish-arrow-palettes-scan")
    jump("publish-arrow-palettes-done")
    label("publish-arrow-palettes-found")
    emit("40 26 0e 21 00 ab 38 f8")
    jump("publish-arrow-palettes-done", 0xDE)
    call("prepare-hand-arrow-palettes")
    label("publish-arrow-palettes-done")
    restore()
    emit("f1 00 82 34 0e")

    label("release-hand-arrow-palettes")
    save()
    emit("d1 24 90 20 d8 cf 68 53")
    jump("release-arrow-palettes-found", 0xD6)
    emit("d8 cf 6d 53")
    jump("release-arrow-palettes-done", 0xDE)
    label("release-arrow-palettes-found")
    for destination in (0x9024, 0x9026, 0x92E6):
        emit("d1")
        code.extend(destination.to_bytes(2, "little"))
        emit("20 d8 cc ff ef f1")
        code.extend(destination.to_bytes(2, "little"))
        emit("50")
    emit("d1 e4 9a 20 d8 cf 68 13")
    jump("release-arrow-palettes-done", 0xDE)
    store_word(0x9AE4, 0x1F68)
    label("release-arrow-palettes-done")
    restore()
    emit("0e")

    label("draw-album-backup-markers")
    save()
    for tile in range(4):
        copy_bytes(
            f"album-marker-tile-{tile}",
            0xA000 + (0x147 + tile * 2) * 16,
            32,
        )
    for row in range(3):
        prefix = f"album-row-{row}"
        store_word(0x9210 + row * 64, 0)
        store_word(0x9A12 + row * 64, 0x0440)
        emit("26 00")
        emit("9e 50 20 d8 89 d8 80 d9 80 d8 80 e8 12 f2")
        address("backup-targets")
        emit("35 e8 85 9d")
        code.append(row * 2)
        emit("20 d8 d8")
        jump(prefix + "-select", 0xD6)
        emit("c9 8b cb 89 d8 12 f1 ca 54 32 c3 07 e8 e0 22 ca cc 80 ca d8")
        jump(prefix + "-select", 0xD6)
        emit("26 01")
        label(prefix + "-deck")
        emit("22 00")
        for entry in range(50):
            emit("d1")
            code.extend((0x5610 + entry * 2).to_bytes(2, "little"))
            emit("20 d8 cc ff 0f d8 f1")
            jump(prefix + "-deck-found", 0xD6)
        jump(prefix + "-select")
        label(prefix + "-deck-found")
        emit("ce ce 02")
        label(prefix + "-select")
        emit("ce cf 03")
        jump(prefix + "-both", 0xD6)
        emit("ce cf 01")
        jump(prefix + "-album", 0xD6)
        emit("ce cf 02")
        jump(prefix + "-deck-only", 0xD6)
        emit("30 47 03")
        jump(prefix + "-write")
        label(prefix + "-album")
        emit("30 49 03")
        jump(prefix + "-write")
        label(prefix + "-deck-only")
        emit("30 4b 03")
        jump(prefix + "-write")
        label(prefix + "-both")
        emit("30 4d 03")
        label(prefix + "-write")
        emit("d8 c8 01 00")
        emit("f1")
        code.extend((0x9A16 + row * 64).to_bytes(2, "little"))
        emit("50")
    store_word(0x9AD2, 0x0440)
    restore()
    emit("0e")

    label("album-frame-final")
    save()
    emit("9e 50 20 d8 cf f0 00")
    jump("album-markers-done", 0xDB)
    call("draw-album-backup-markers")
    label("album-markers-done")
    store_word(0x828E, 0x0C60)
    store_word(0x830A, 0x00AD)
    store_word(0x830C, 0x00A0)
    store_word(0x830E, 0x0C60)
    call("draw-shop-new")
    call("draw-shop-arrows")
    restore()
    emit("c1 95 4f 23")
    emit("0e")

    label("draw-shop-new")
    save()
    emit("ed a8 9e 0c 25 a5 20 e8 cf 33 b0 20 00")
    jump("shop-new-return", 0xDE)
    for column in range(3):
        store_word(0x91A0 + column * 2, 0)
    emit("9e 50 20 d8 12 f1 ca 54 32 c3 07 e8 e0 22 ca cc 80 ca d8")
    jump("shop-new-return", 0xDE)
    call("prepare-new-badge")
    for column in range(3):
        store_word(0x91A0 + column * 2, 0x034F + column)
    label("shop-new-return")
    restore()
    emit("0e")

    label("draw-shop-arrows")
    save()
    emit("ed a8 9e 0c 25 a5 20 e8 cf 33 b0 20 00")
    jump("shop-arrows-return", 0xDE)
    copy_bytes("shop-arrow-tile", 0xB6A0, 16)
    copy_bytes("shop-arrow-palette", 0x82B8, 8)
    store_word(0x9026, 0)
    store_word(0x92E6, 0)
    emit("ed a8 9e 0c 25 ea a8 9d 36 22 d8 a8 8d 31 21")
    label("shop-arrows-previous")
    emit("d8 d8")
    jump("shop-arrows-next-start", 0xD6)
    emit("d8 69")
    call("shop-arrows-has-card")
    jump("shop-arrows-previous", 0xD6)
    store_word(0x9026, 0x4F6A)
    label("shop-arrows-next-start")
    emit("d8 a8 8d 31 21 d9 a8 8d 32 23")
    label("shop-arrows-next")
    emit("d8 61 d9 f0")
    jump("shop-arrows-return", 0xDF)
    call("shop-arrows-has-card")
    jump("shop-arrows-next", 0xD6)
    store_word(0x92E6, 0x0F6A)
    label("shop-arrows-return")
    restore()
    emit("0e")

    label("shop-arrows-has-card")
    emit("28 d8 80 d3 07 e8 e0 20 d8 d8 48 0e")

    label("reward-frame")
    save()
    for column in range(3):
        store_word(0x92DC + column * 2, 0)
    emit("8e 42 22 ca cf 40")
    jump("reward-new-draw", 0xD6)
    emit("ca cf c0")
    jump("reward-new-return", 0xD6)
    emit("9e 40 20 d8 12 f1 ca 54 32 c3 07 e8 e0 22 ca d8")
    jump("reward-new-draw", 0xD6)
    emit("ca cf 81")
    jump("reward-new-return", 0xDE)
    label("reward-new-draw")
    copy_bytes("shop-new-tiles", 0xA000 + 0x1E0 * 16, 48)
    store_word(0x828A, 0x000F)
    store_word(0x828C, 0x00EF)
    for column in range(3):
        store_word(0x92DC + column * 2, 0x03E0 + column)
    label("reward-new-return")
    restore()
    emit("c1 95 4f 21 0e")

    label("grant-reward-with-new-status")
    save()
    emit("d1 90 41 20 f1 ca 54 32 c3 07 e8 e0 22 ca cc 80 ca ce 40 29")
    emit("d1 90 41 20 23 01")
    call(0x206199)
    emit("d1 90 41 20 f1 2b 42 32")
    call(0x20C860)
    emit("49 bd 42 42")
    restore()
    emit("0e")

    label("prepare-new-badge")
    copy_bytes("shop-new-tiles", 0xA000 + 0x14F * 16, 48)
    store_word(0x828A, 0x000F)
    store_word(0x828C, 0x00EF)
    emit("0e")

    label("open-confirmation")
    emit("bb 51 00 00 f2")
    address("confirmation")
    emit("34 b6 64")
    call("draw-confirmation")
    restore()
    emit("0e")

    label("confirmation")
    save()
    find_main("menu", "menu-return")
    emit("c1 95 4f 23 cb cc 20")
    jump("cancel-confirmation", 0xDE)
    emit("c1 95 4f 23 cb cc 03")
    jump("toggle-confirmation", 0xDE)
    emit("c1 95 4f 23 cb cc 10")
    jump("menu-return", 0xD6)
    emit("8b 51 21 c9 d8")
    jump("cancel-confirmation", 0xDE)
    call("clear-panel")
    set_continuation("execute-use")
    restore()
    jump(0x23D39A)
    label("toggle-confirmation")
    emit("8b 51 21 c9 cd 01 bb 51 41")
    call("draw-confirmation")
    jump("menu-return")
    label("cancel-confirmation")
    set_continuation("reopen-detail")
    restore()
    jump(0x23D370)
    label("menu-return")
    restore()
    emit("0e")

    label("execute-use")
    emit("be 51 00 ff f2 59 07 21 34 b6 64 0e")
    label("reopen-detail")
    jump(0x210E05)
    label("dispatch-use")
    emit("be 56 34")
    call(0x213B6A)
    emit("d8 cf f1 00")
    jump("action-use", 0xDF)
    emit("f2 6a 08 21 34 b6 64 0e")
    label("action-use")
    emit("f2 2e 0e 21 34 b6 64 0e")

    label("exit-cleanup")
    call("release-hand-arrow-palettes")
    emit("38 ae 38 20 e8 cf")
    address("execute-use")
    emit("00 58")
    jump(0x2155DB, 0xD6)
    emit("28 29 32 40 02")
    jump(0x2155BB)

    label("draw-confirmation")
    emit("3b")
    call("clear-panel")
    render_text("use-label", 0x15A, 4)
    render_text("back-label", 0x15E, 4)
    for row, tile in ((14, 0x15A), (16, 0x15E)):
        for column in range(4):
            store_word(0x9000 + row * 64 + (column + 3) * 2, tile + column)
    copy_bytes("cursor", 0xB6F0, 16)
    emit("5b 8b 51 21 c9 d8")
    jump("cursor-back", 0xDE)
    store_word(0x9384, 0x036F)
    emit("0e")
    label("cursor-back")
    store_word(0x9404, 0x036F)
    emit("0e")

    label("clear-panel")
    for row in range(13, 18):
        for column in range(1, 19):
            store_word(0x9000 + row * 64 + column * 2, 0)
            store_word(0x9800 + row * 64 + column * 2, 4)
    emit("0e")

    label("draw-status")
    copy_bytes("blank-tiles", 0xB500, 128)
    copy_bytes("selector-arrow", 0xB680, 32)
    copy_bytes("selector-edge", 0xB6D0, 16)
    copy_bytes("arrow-palette", 0x8288, 8)
    store_word(0x828C, 0x00AD)
    call("prepare-hand-arrow-palettes")
    for position in range(6):
        store_word(0x919C + position * 2, 0)
    emit("42 b6 62 00 00 21 19 f5 e8 41 d8 a8 8b 56 21 d8 61")
    call("append-two")
    emit("21 2f f5 e8 41 d8 a8 8b 57 21")
    call("append-two")
    emit("b2 00 00")
    emit("bb 78 32 8b 44 3f 00")
    jump("player-found", 0xD6)
    emit("ea c8 44 00 00 00")
    label("player-found")
    emit("9a 10 20 28 d8 cf 63 00")
    jump("sp-no-padding", 0xDB)
    emit("e8 12 f2")
    address("sp-padding")
    emit("35 e8 85 8d 00 21")
    jump("sp-padding-found")
    label("sp-no-padding")
    emit("21 18")
    label("sp-padding-found")
    emit("42 d0 62 00 00 c9 cf 18")
    jump("sp-prefix", 0xD6)
    emit("f5 e8 41")
    label("sp-prefix")
    for value in (ord("S"), ord("P"), 0x1C):
        emit("21")
        code.append(value)
        emit("f5 e8 41")
    emit("48")
    call("append-sp")
    emit("b2 00 00 3b 42 b6 62 00 00 d7 e2 03 03 00 31 50 01 33 04 04")
    call(0x204284)
    for row in range(8):
        for tile in range(3, -1, -1):
            emit("d1")
            code.extend((0xB500 + tile * 16 + row * 2).to_bytes(2, "little"))
            emit("20 d8 ef 0e")
            if tile > 0:
                emit("d1")
                code.extend((0xB500 + (tile - 1) * 16 + row * 2).to_bytes(2, "little"))
                emit("21 d9 ee 02 d9 80")
            emit("f1")
            code.extend((0xB500 + tile * 16 + row * 2).to_bytes(2, "little"))
            emit("50")
    for tile in range(4):
        for row in range(7, 0, -1):
            emit("d1")
            code.extend((0xB500 + tile * 16 + (row - 1) * 2).to_bytes(2, "little"))
            emit("20 f1")
            code.extend((0xB500 + tile * 16 + row * 2).to_bytes(2, "little"))
            emit("50")
        store_word(0xB500 + tile * 16, 0)
    emit("42 d0 62 00 00 d7 e2 03 03 00 31 54 01 33 03 03")
    call(0x204284)
    for row in range(8):
        for tile in range(3, -1, -1):
            if tile < 3:
                emit("d1")
                code.extend((0xB540 + tile * 16 + row * 2).to_bytes(2, "little"))
                emit("20 d8 ef 0a")
            else:
                emit("d8 a8")
            if tile > 0:
                emit("d1")
                code.extend((0xB540 + (tile - 1) * 16 + row * 2).to_bytes(2, "little"))
                emit("21 d9 ee 06 d9 80")
            emit("f1")
            code.extend((0xB540 + tile * 16 + row * 2).to_bytes(2, "little"))
            emit("50")
    emit("5b")
    store_word(0x92DC, 0)
    store_word(0x92E6, 0)
    for position in range(4):
        store_word(0x92DE + position * 2, 0x154 + position)
    emit("d9 a8 8b 57 23")
    for layout, left, text, tiles in (
        ("fixed-counter", 0x919E, 0x91A0, 4),
    ):
        label(layout)
        for position in range(tiles):
            store_word(text + position * 2, 0x150 + position)
        for column in range(2):
            store_word(0x9024 + column * 2, 0x536D)
        store_word(0x92E6, 0x136D)
        store_word(0x9AE4, 0x0440)
        emit("d8 a8 8b 56 21 d8 d8")
        jump(layout + "-hide-left", 0xD6)
        for column in range(2):
            store_word(0x9024 + column * 2, 0x5368 + column)
        label(layout + "-hide-left")
        emit("d8 61 d9 f0")
        jump("selector-done", 0xDF)
        store_word(0x9AE4, 0x1368)
        store_word(0x92E6, 0x1369)
        jump("selector-done")
    label("selector-done")
    emit("0e")

    label("draw-backups")
    copy_bytes("backup-dots", 0xB620, 48)
    copy_bytes("backup-palette", 0x8290, 8)
    for row in range(3):
        store_word(0x9212 + row * 64, 0)
        store_word(0x9216 + row * 64, 0)
    emit("9e 50 20 d8 cf f0 00")
    jump("backups-done", 0xDB)
    emit("d8 d8")
    jump("backups-done", 0xD6)
    emit("d8 89 d8 80 d9 80 d8 80 e8 12 f2")
    address("backup-targets")
    emit("35 e8 85 bb 78 34 8b 44 3f 00")
    jump("backup-player-found", 0xD6)
    emit("ec c8 44 00 00 00")
    label("backup-player-found")
    for row in range(3):
        prefix = f"backup-{row}"
        emit("9d")
        code.append(row * 2)
        emit("20 d8 d8")
        jump(prefix + "-done", 0xD6)
        emit("23 00 8c 06 22 ca d8")
        jump(prefix + "-hand-scanned", 0xD6)
        emit("ea a8 9c 00 22")
        label(prefix + "-hand-loop")
        emit("9a 00 f8")
        jump(prefix + "-hand-next", 0xDE)
        emit("cb 61")
        label(prefix + "-hand-next")
        emit("ba 02 32")
        repeat_b(prefix + "-hand-loop")
        label(prefix + "-hand-scanned")
        emit("9e 50 22 da f0")
        jump(prefix + "-other-card", 0xDE)
        emit("cb d9")
        jump(prefix + "-no-blue", 0xD3)
        jump(prefix + "-blue")
        label(prefix + "-other-card")
        emit("cb d8")
        jump(prefix + "-no-blue", 0xD6)
        label(prefix + "-blue")
        emit("23 02")
        jump(prefix + "-board-start")
        label(prefix + "-no-blue")
        emit("23 00")
        label(prefix + "-board-start")
        emit("22 03 bc 14 32")
        label(prefix + "-board-loop")
        emit("9a 00 f8")
        jump(prefix + "-board-next", 0xDE)
        emit("cb ce 01")
        jump(prefix + "-board-scanned")
        label(prefix + "-board-next")
        emit("ba 10 32")
        repeat_b(prefix + "-board-loop")
        label(prefix + "-board-scanned")
        emit("cb d8")
        jump(prefix + "-done", 0xD6)
        emit("d8 a8 cb 89 d8 c8 61 05 f1")
        code.extend((0x9216 + row * 64).to_bytes(2, "little"))
        emit("50")
        label(prefix + "-done")
    label("backups-done")
    emit("0e")

    label("shop-navigation")
    save()
    emit("c1 95 4f 23 cb cc 03")
    jump("shop-navigation-return", 0xD6)
    emit("ed a8 9e 06 25 a5 20 e8 cf 99 d4 23 00")
    jump("shop-navigation-return", 0xDE)
    emit("cb d9")
    jump("shop-navigation-previous", 0xD6)
    emit("cb da")
    jump("shop-navigation-return", 0xDE)
    emit("d8 a8 8e 31 21 d9 a8 8e 32 23")
    label("shop-navigation-next-candidate")
    emit("d8 61 d9 f0")
    jump("shop-navigation-return", 0xDF)
    call("shop-navigation-has-card")
    jump("shop-navigation-next-candidate", 0xD6)
    jump("shop-navigation-select")
    label("shop-navigation-previous")
    emit("d8 a8 8e 31 21")
    label("shop-navigation-previous-candidate")
    emit("d8 d8")
    jump("shop-navigation-return", 0xD6)
    emit("d8 69")
    call("shop-navigation-has-card")
    jump("shop-navigation-previous-candidate", 0xD6)
    label("shop-navigation-select")
    emit("be 31 41 f2 ac d4 23 34 b5 64 f2")
    address("shop-navigation-wait-close")
    emit("34 b6 64")
    label("shop-navigation-return")
    restore()
    emit("8e 60 3f 00 0e")

    label("shop-navigation-wait-close")
    emit("8e 60 3f ff b0 fe f2 14 b0 20 34 b6 64 0e")

    label("shop-navigation-has-card")
    emit("28 d8 80 ea a8 9e 36 22 d3 07 e8 e0 20 d8 d8 48 0e")

    label("append-sp")
    emit("c9 0a 64 c9 d8")
    jump("sp-below-hundred", 0xD6)
    emit("c9 c8 30 f5 e8 41 c8 89 d8 12 c9 0a 0a")
    jump("append-two-fixed")
    label("sp-below-hundred")
    emit("c8 89 d8 12")
    label("append-two")
    emit("c9 0a 0a c9 d8")
    jump("append-units", 0xD6)
    label("append-two-fixed")
    emit("c9 c8 30 f5 e8 41")
    label("append-units")
    emit("c8 89 c9 c8 30 f5 e8 41")
    emit("0e")

    label("blank-tiles")
    code.extend(bytes(160))
    label("arrow")
    arrow = bytes.fromhex("00000000ffff57d557d55c35700dc003")
    if rom[0x0A99C7:0x0A99D7] != arrow:
        raise ValueError("Native arrow resource does not match")
    code.extend(arrow)
    label("arrow-palette")
    code.extend(bytes.fromhex("ff0f0f0000000000"))
    label("cursor")
    pixels = [
        [(int.from_bytes(arrow[row * 2:row * 2 + 2], "little") >> (14 - column * 2)) & 3
         for column in range(8)]
        for row in range(8)
    ]
    cursor = [
        [pixels[column][7 - row] for column in range(8)]
        for row in range(8)
    ]
    for row in cursor:
        code.extend(sum(value << (14 - column * 2) for column, value in enumerate(row)).to_bytes(2, "little"))
    label("selector-arrow")
    shifted_arrow = [[0] * 16 for _ in range(8)]
    for row in range(7):
        shifted_arrow[row][7:15] = pixels[row + 1]
    for tile in range(2):
        for row in shifted_arrow:
            code.extend(sum((value or (2 if tile == 0 else 0)) << (14 - column * 2)
                            for column, value in enumerate(row[tile * 8:tile * 8 + 8])).to_bytes(2, "little"))
    label("selector-edge")
    code.extend(bytes(16))
    label("sp-padding")
    for spirit in range(100):
        width = 12 + sum(rom[0x381B3 + ord(digit)] for digit in str(spirit))
        padding = 24 - width
        if not 0 <= padding <= 8:
            raise ValueError(f"Player SP does not fit its reserved width: {spirit}")
        code.append(0x18 + padding)
    label("backup-dots")
    ring_marker = (0b110, 0b101, 0b110, 0b101, 0b101)
    for flags in (1, 2, 3):
        for row in range(8):
            pattern = 0
            for column in range(8):
                value = 0
                if (flags & 1 and 2 <= row < 7 and 4 <= column < 7
                    and ring_marker[row - 2] & (1 << (6 - column))):
                    value = 1
                if flags & 2 and (column, row) in ((1, 3), (0, 4), (1, 4), (2, 4), (1, 5)):
                    value = 2
                pattern |= value << (14 - column * 2)
            code.extend(pattern.to_bytes(2, "little"))
    label("backup-palette")
    code.extend(bytes.fromhex("0000a000600c0000"))
    label("backup-targets")
    for card in range(241):
        for target in backup_targets(rom, card):
            code.extend(target.to_bytes(2, "little"))
    label("use-label")
    code.extend(b"USE\0")
    label("back-label")
    code.extend(b"CANCEL\0")
    for tile, flags in enumerate(((False, False), (True, False), (False, True), (True, True))):
        label(f"album-marker-tile-{tile}")
        code.extend(backup_marker_tile(*flags))
    label("shop-new-tiles")
    pixels = [[1] * 24 for _ in range(8)]
    letters = (
        (0b10001, 0b11001, 0b10101, 0b10011, 0b10001),
        (0b11111, 0b10000, 0b11110, 0b10000, 0b11111),
        (0b10001, 0b10001, 0b10101, 0b10101, 0b01010),
    )
    for letter, glyph in enumerate(letters):
        for row, mask in enumerate(glyph, 1):
            for column in range(5):
                if mask & (1 << (4 - column)):
                    pixels[row][3 + letter * 6 + column] = 2
    for tile in range(3):
        for row in pixels:
            pattern = 0
            for column, pixel in enumerate(row[tile * 8:tile * 8 + 8]):
                pattern |= pixel << (14 - column * 2)
            code.extend(pattern.to_bytes(2, "little"))
    label("shop-arrow-tile")
    shop_arrow = bytes.fromhex("0000fcff5cd55cd57035c00d00030000")
    if rom[0x0A99A7:0x0A99B7] != shop_arrow:
        raise ValueError("Native white arrow resource does not match")
    code.extend(shop_arrow)
    label("shop-arrow-palette")
    code.extend(bytes.fromhex("ff0fff0f00000000"))
    for offset, target in references:
        value = labels[target] if isinstance(target, str) else target
        code[offset:offset + 3] = value.to_bytes(3, "little")
    replace_checked(patched, origin - ROM_BASE, b"\xff" * len(code), code)
    replace_checked(
        patched, 0x03D367, bytes.fromhex("1b00003f000000"),
        b"\x1b" + origin.to_bytes(3, "little") + bytes(3),
    )
    replace_checked(
        patched, 0x002277, bytes.fromhex("f1008234"),
        b"\x1d" + labels["publish-hand-arrow-palettes"].to_bytes(3, "little"),
    )
    replace_checked(
        patched, 0x0107C0, bytes.fromhex("be510000"),
        b"\x1b" + labels["dispatch-use"].to_bytes(3, "little"),
    )
    replace_checked(
        patched, 0x0155B6, bytes.fromhex("2829324002"),
        b"\x1b" + labels["exit-cleanup"].to_bytes(3, "little") + b"\0",
    )
    replace_checked(
        patched, 0x03D499, bytes.fromhex("c1954f23"),
        b"\x1d" + labels["album-frame-final"].to_bytes(3, "little"),
    )
    replace_checked(
        patched, 0x00C514, bytes.fromhex("c1954f21"),
        b"\x1d" + labels["reward-frame"].to_bytes(3, "little"),
    )
    replace_checked(
        patched, 0x0058CB, bytes.fromhex("d1904120"),
        b"\x1b" + labels["grant-reward-with-new-status"].to_bytes(3, "little"),
    )
    replace_checked(
        patched, 0x00B033, bytes.fromhex("8e603f00"),
        b"\x1d" + labels["shop-navigation"].to_bytes(3, "little"),
    )
    return bytes(patched)