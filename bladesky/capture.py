import ctypes
import os
import struct
import zlib
from ctypes import wintypes


class ScreenCaptureError(RuntimeError):
    pass


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class RGBQUAD(ctypes.Structure):
    _fields_ = [
        ("rgbBlue", wintypes.BYTE),
        ("rgbGreen", wintypes.BYTE),
        ("rgbRed", wintypes.BYTE),
        ("rgbReserved", wintypes.BYTE),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", RGBQUAD * 1)]


def _png_chunk(chunk_type, data):
    body = chunk_type + data
    return struct.pack(">I", len(data)) + body + struct.pack(
        ">I", zlib.crc32(body) & 0xFFFFFFFF
    )


def _bgra_to_png(pixels, width, height):
    stride = width * 4
    scanlines = bytearray()
    for y in range(height):
        row = pixels[y * stride : (y + 1) * stride]
        scanlines.append(0)
        scanlines.extend(row[2::4])
        scanlines.extend(row[1::4])
        scanlines.extend(row[0::4])
    header = struct.pack(">2I5B", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", header)
        + _png_chunk(b"IDAT", zlib.compress(bytes(scanlines), 6))
        + _png_chunk(b"IEND", b"")
    )


def capture_screenshot():
    if os.name != "nt":
        raise ScreenCaptureError(
            "Screenshot capture is available only on Windows."
        )
    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32
    width = user32.GetSystemMetrics(0)
    height = user32.GetSystemMetrics(1)
    if width <= 0 or height <= 0:
        raise ScreenCaptureError("Windows returned invalid screen dimensions.")

    screen_dc = user32.GetDC(None)
    if not screen_dc:
        raise ScreenCaptureError("Could not access the Windows desktop.")
    memory_dc = None
    bitmap = None
    try:
        memory_dc = gdi32.CreateCompatibleDC(screen_dc)
        bitmap = gdi32.CreateCompatibleBitmap(screen_dc, width, height)
        if not memory_dc or not bitmap:
            raise ScreenCaptureError("Could not allocate a screenshot bitmap.")
        previous = gdi32.SelectObject(memory_dc, bitmap)
        if not previous:
            raise ScreenCaptureError("Could not select the screenshot bitmap.")
        try:
            if not gdi32.BitBlt(
                memory_dc, 0, 0, width, height, screen_dc, 0, 0, 0x00CC0020
            ):
                raise ScreenCaptureError("Windows could not copy the screen.")
            if not gdi32.SelectObject(memory_dc, previous):
                raise ScreenCaptureError("Could not release the screenshot bitmap.")
            previous = None
            info = BITMAPINFO()
            info.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
            info.bmiHeader.biWidth = width
            info.bmiHeader.biHeight = -height
            info.bmiHeader.biPlanes = 1
            info.bmiHeader.biBitCount = 32
            info.bmiHeader.biCompression = 0
            buffer = ctypes.create_string_buffer(width * height * 4)
            rows = gdi32.GetDIBits(
                memory_dc,
                bitmap,
                0,
                height,
                buffer,
                ctypes.byref(info),
                0,
            )
            if rows != height:
                raise ScreenCaptureError("Windows returned an incomplete screenshot.")
            png = _bgra_to_png(buffer.raw, width, height)
        finally:
            if previous:
                gdi32.SelectObject(memory_dc, previous)
    finally:
        if bitmap:
            gdi32.DeleteObject(bitmap)
        if memory_dc:
            gdi32.DeleteDC(memory_dc)
        user32.ReleaseDC(None, screen_dc)
    return png, width, height
