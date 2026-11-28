def strip_exif(data):
    """Remove EXIF APP1 segments from a validated JPEG without re-encoding it."""
    position = 2
    start = 0
    chunks = []
    while position < len(data) and data[position] == 0xFF:
        marker_start = position
        while position < len(data) and data[position] == 0xFF:
            position += 1
        if position == len(data):
            break
        marker = data[position]
        if marker in (0xDA, 0xD9):  # Start of scan or end of image.
            break
        if marker == 0x01 or 0xD0 <= marker <= 0xD7:
            position += 1
            continue
        size = int.from_bytes(data[position + 1:position + 3], "big")
        end = position + 1 + size
        if size < 2 or end > len(data):
            break
        if marker == 0xE1 and data[position + 3:end].startswith(b"Exif\x00\x00"):
            chunks.append(data[start:marker_start])
            start = end
        position = end
    if not chunks:
        return data
    chunks.append(data[start:])
    return b"".join(chunks)
