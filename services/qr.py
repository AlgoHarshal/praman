"""QR images for document rendering."""

import tempfile

import qrcode


def qr_png(url):
    with tempfile.NamedTemporaryFile(suffix=".png", prefix="praman-qr-", delete=False) as file:
        path = file.name
    qrcode.make(url).convert("RGB").save(path)
    return path
