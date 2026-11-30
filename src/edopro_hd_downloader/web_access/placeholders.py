from codecs import BOM_UTF8
from io import BytesIO

from PIL import Image

from edopro_hd_downloader.web_access.image_colors import to_rgb

# Coarse color signatures derived from the three YGOPRODeck card-back variants.
# These recognize resized or recompressed copies without relying on byte hashes.
CARD_BACKS = tuple(bytes.fromhex(value) for value in (
    "6b42335b34265229194321164723186638283f201735170f230d0a220c0a240e0b4422193e1f1724100b150a08170c091809084a251a4c281c1409070302020101011b0b09502a1e4e261a1309060101000000001709074f271d5a2a1b170a07040101020101210e0a451f165227191808061106051207051c09084c251b52281a210b08210d081a0806612b24733424502d203b1a113f1c124b261b6f4442774a40",
    "6c3b21592a135c2c134921114f2211723e22522b1c3d1b0e290d08270d0a2d100b5127184c271a2b120c190b081b0d081b0907572c1759311c190a060502020101011d0b0759311c5b2f1b190b070201010000001909065b2f1c6833181b0b0704020204020227100a512615602f191e0907140806110705210b095a301e65341f2b0e09270e081f090647200f723a1d532c1b38150d3c170e411b0e3d190d643722",
    "724d2d5f3c226a4425744b2b5037225e412b422d1c462c162c1a1028170d432b1750361f65452536221342383341352e24160f674424593821302118908e8ddbdad93d322c50331f5136212d2018585454acaaaa37281f5639235334202a1e16716d6c4b464636251b5e3c25623f232f1e13423730392e273a24166647284d351f3f271528170d27170f4429154a321e5f412a47301d6641256e45265e3d236b482d",
))


def is_card_back(data):
    try:
        with Image.open(BytesIO(data)) as image:
            if image.height <= image.width or not 0.62 < image.width / image.height < 0.78:
                return False
            image.draft("RGB", (48, 72))
            thumbnail = to_rgb(image).resize((6, 9), Image.Resampling.BOX).tobytes()
    except (OSError, ValueError, Image.DecompressionBombError):
        return False
    return any(
        sum(abs(a - b) for a, b in zip(thumbnail, reference)) <= 6 * len(reference)
        for reference in CARD_BACKS
    )


def is_html_response(data):
    prefix = data[:256].removeprefix(BOM_UTF8).lstrip().lower()
    return prefix.startswith((b"<!doctype html", b"<html"))
