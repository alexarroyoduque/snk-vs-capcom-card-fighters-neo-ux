def lowered_hand_counter(frame, video):
    result = frame.copy()
    if video[0x11A0:0x11A8] != bytes.fromhex("5001510152015301"):
        return result
    marks = [(column, row) for row in range(48, 56) for column in range(134, 160)
             if frame.getpixel((column, row)) == (255, 255, 255)]
    if marks and min(row for column, row in marks) == 48:
        assert max(row for column, row in marks) < 55
        for point in marks:
            result.putpixel(point, (222, 170, 0))
        for column, row in marks:
            result.putpixel((column, row + 1), (255, 255, 255))
    return result


def relocated_backup_markers(frame, video):
    result = frame.copy()
    colors = {(0, 0, 255), (0, 101, 205), (0, 255, 0), (0, 170, 0)}
    for row in range(3):
        hand_tile = int.from_bytes(video[0x1212 + row * 64:0x1214 + row * 64], "little")
        aligned_hand_tile = int.from_bytes(video[0x1216 + row * 64:0x1218 + row * 64], "little")
        album_tile = int.from_bytes(video[0x1210 + row * 64:0x1212 + row * 64], "little")
        aligned_album_tile = int.from_bytes(video[0x1A16 + row * 64:0x1A18 + row * 64], "little")
        if hand_tile in (0x562, 0x563, 0x564):
            left, right, shift, hand = 72, 80, 16, True
        elif aligned_hand_tile in (0x562, 0x563, 0x564):
            left, right, shift, hand = 88, 96, 0, True
        elif album_tile in (0x347, 0x349, 0x34B, 0x34D):
            left, right, shift, hand = 64, 80, 19, False
        elif aligned_album_tile in (0x348, 0x34A, 0x34C, 0x34E):
            left, right, shift, hand = 88, 96, 0, False
        else:
            continue
        marks = []
        for top in range(64 + row * 8, 72 + row * 8):
            for column in range(left, right):
                color = frame.getpixel((column, top))
                if color in colors:
                    marks.append((column, top, color))
                    result.putpixel((column, top), (222, 170, 0))
        for column, top, color in marks:
            if color == (0, 0, 255):
                color = (0, 101, 205)
            elif color == (0, 255, 0):
                color = (0, 170, 0)
            result.putpixel((column + shift, top), color)
        green_marks = [(column + shift, top) for column, top, color in marks
                   if color in ((0, 255, 0), (0, 170, 0))]
        if hand and len(green_marks) in (5, 10):
            for point in green_marks:
                result.putpixel(point, (222, 170, 0))
            for glyph_row, pixels in enumerate(("RR.", "R.R", "RR.", "R.R", "R.R")):
                for column, pixel in enumerate(pixels):
                    if pixel == "R":
                        result.putpixel((92 + column, 66 + row * 8 + glyph_row), (0, 170, 0))
    return result