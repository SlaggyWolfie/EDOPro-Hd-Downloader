def to_rgb(image):
    """Expand palette transparency before converting to opaque RGB."""
    if image.mode == "P" and isinstance(image.info.get("transparency"), bytes):
        image = image.convert("RGBA")
    return image.convert("RGB")
