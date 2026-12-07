import ctypes
from ctypes import wintypes

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
gdiplus = ctypes.windll.gdiplus
ole32 = ctypes.windll.ole32
kernel32 = ctypes.windll.kernel32
dwmapi = ctypes.windll.dwmapi

# Explicit 64-bit pointer types for all Win32 / GDI+ / COM calls
kernel32.GlobalSize.argtypes = [ctypes.c_void_p]
kernel32.GlobalSize.restype = ctypes.c_size_t
kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
kernel32.GlobalUnlock.restype = wintypes.BOOL

ole32.CreateStreamOnHGlobal.argtypes = [ctypes.c_void_p, wintypes.BOOL, ctypes.POINTER(ctypes.c_void_p)]
ole32.CreateStreamOnHGlobal.restype = ctypes.c_long
ole32.GetHGlobalFromStream.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
ole32.GetHGlobalFromStream.restype = ctypes.c_long

user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowW.restype = wintypes.HWND
user32.GetDC.argtypes = [wintypes.HWND]
user32.GetDC.restype = wintypes.HDC
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
user32.ReleaseDC.restype = ctypes.c_int
user32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
user32.PrintWindow.restype = wintypes.BOOL

gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
gdi32.SelectObject.argtypes = [wintypes.HDC, ctypes.c_void_p]
gdi32.SelectObject.restype = ctypes.c_void_p
gdi32.DeleteObject.argtypes = [ctypes.c_void_p]
gdi32.DeleteObject.restype = wintypes.BOOL
gdi32.DeleteDC.argtypes = [wintypes.HDC]
gdi32.DeleteDC.restype = wintypes.BOOL

gdiplus.GdipCreateBitmapFromHBITMAP.argtypes = [wintypes.HBITMAP, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
gdiplus.GdipCreateBitmapFromHBITMAP.restype = ctypes.c_int
gdiplus.GdipSaveImageToStream.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
gdiplus.GdipSaveImageToStream.restype = ctypes.c_int
gdiplus.GdipDisposeImage.argtypes = [ctypes.c_void_p]
gdiplus.GdipDisposeImage.restype = ctypes.c_int

GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
HWND_BOTTOM = 1

PW_RENDERFULLCONTENT = 0x00000002
SRCCOPY = 0x00CC0020

WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_RBUTTONDOWN = 0x0204
WM_RBUTTONUP = 0x0205
WM_MOUSEWHEEL = 0x020A
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_CHAR = 0x0102
MK_LBUTTON = 0x0001


class GdiplusStartupInput(ctypes.Structure):
    _fields_ = [
        ("GdiplusVersion", ctypes.c_uint32),
        ("DebugEventCallback", ctypes.c_void_p),
        ("SuppressBackgroundThread", ctypes.c_bool),
        ("SuppressExternalCodecs", ctypes.c_bool),
    ]


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_uint32),
        ("Data2", ctypes.c_uint16),
        ("Data3", ctypes.c_uint16),
        ("Data4", ctypes.c_uint8 * 8),
    ]


JPEG_CLSID = GUID(0x557CF401, 0x1A04, 0x11D3, (0x9A, 0x73, 0x00, 0x00, 0xF8, 0x1E, 0xF3, 0x2E))
# EncoderQuality GUID: {1D5BE4B5-FA4A-452D-9CDD-5DB35105E7EB}
ENCODER_QUALITY_GUID = GUID(0x1D5BE4B5, 0xFA4A, 0x452D, (0x9C, 0xDD, 0x5D, 0xB3, 0x51, 0x05, 0xE7, 0xEB))


class EncoderParameter(ctypes.Structure):
    _fields_ = [
        ("Guid", GUID),
        ("NumberOfValues", ctypes.c_ulong),
        ("Type", ctypes.c_ulong),
        ("Value", ctypes.c_void_p),
    ]


class EncoderParameters(ctypes.Structure):
    _fields_ = [
        ("Count", ctypes.c_uint),
        ("Parameter", EncoderParameter * 1),
    ]


_jpeg_quality = ctypes.c_ulong(65)
_encoder_params = EncoderParameters()
_encoder_params.Count = 1
_encoder_params.Parameter[0].Guid = ENCODER_QUALITY_GUID
_encoder_params.Parameter[0].NumberOfValues = 1
_encoder_params.Parameter[0].Type = 4  # EncoderParameterValueTypeLong
_encoder_params.Parameter[0].Value = ctypes.addressof(_jpeg_quality)

_gdip_token = ctypes.c_ulonglong(0)
_startup_input = GdiplusStartupInput(1, None, False, False)
gdiplus.GdiplusStartup(ctypes.byref(_gdip_token), ctypes.byref(_startup_input), None)


def find_window_by_title(title: str) -> int:
    return user32.FindWindowW(None, title) or 0


def make_stealth_window(hwnd: int):
    if not hwnd:
        return
    ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    ex |= WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex)
    # Cloak with DWM (DWMWA_CLOAK = 13) so it is invisible on screen yet stays composited (never occluded)
    cloak = ctypes.c_int(1)
    dwmapi.DwmSetWindowAttribute(hwnd, 13, ctypes.byref(cloak), ctypes.sizeof(cloak))


def capture_window_jpeg(hwnd: int) -> bytes | None:
    if not hwnd or not user32.IsWindow(hwnd):
        return None
    rect = wintypes.RECT()
    if not user32.GetClientRect(hwnd, ctypes.byref(rect)):
        return None
    w = rect.right - rect.left
    h = rect.bottom - rect.top
    if w <= 0 or h <= 0:
        return None

    hdc_win = user32.GetDC(hwnd)
    hdc_mem = gdi32.CreateCompatibleDC(hdc_win)
    hbmp = gdi32.CreateCompatibleBitmap(hdc_win, w, h)
    old_bmp = gdi32.SelectObject(hdc_mem, hbmp)

    ok = user32.PrintWindow(hwnd, hdc_mem, PW_RENDERFULLCONTENT)
    if not ok:
        ok = gdi32.BitBlt(hdc_mem, 0, 0, w, h, hdc_win, 0, 0, SRCCOPY)

    jpeg_bytes = None
    if ok:
        gp_bmp = ctypes.c_void_p()
        if gdiplus.GdipCreateBitmapFromHBITMAP(hbmp, None, ctypes.byref(gp_bmp)) == 0:
            stream = ctypes.c_void_p()
            if ole32.CreateStreamOnHGlobal(None, True, ctypes.byref(stream)) == 0:
                if gdiplus.GdipSaveImageToStream(gp_bmp, stream, ctypes.byref(JPEG_CLSID), ctypes.byref(_encoder_params)) == 0:
                    hglobal = ctypes.c_void_p()
                    ole32.GetHGlobalFromStream(stream, ctypes.byref(hglobal))
                    size = kernel32.GlobalSize(hglobal)
                    ptr = kernel32.GlobalLock(hglobal)
                    if ptr and size > 0:
                        jpeg_bytes = ctypes.string_at(ptr, size)
                        kernel32.GlobalUnlock(hglobal)
                vtbl = ctypes.cast(stream, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
                release_fn = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtbl[2])
                release_fn(stream)
            gdiplus.GdipDisposeImage(gp_bmp)

    gdi32.SelectObject(hdc_mem, old_bmp)
    gdi32.DeleteObject(hbmp)
    gdi32.DeleteDC(hdc_mem)
    user32.ReleaseDC(hwnd, hdc_win)
    return jpeg_bytes


def _makelparam(x: int, y: int) -> int:
    return ((y & 0xFFFF) << 16) | (x & 0xFFFF)


def send_mouse(hwnd: int, event: str, x: int, y: int, delta: int = 0):
    if not hwnd:
        return
    lp = _makelparam(x, y)
    if event == "down":
        user32.PostMessageW(hwnd, WM_LBUTTONDOWN, MK_LBUTTON, lp)
    elif event == "move":
        user32.PostMessageW(hwnd, WM_MOUSEMOVE, MK_LBUTTON, lp)
    elif event == "up":
        user32.PostMessageW(hwnd, WM_LBUTTONUP, 0, lp)
    elif event == "rclick":
        user32.PostMessageW(hwnd, WM_RBUTTONDOWN, 0, lp)
        user32.PostMessageW(hwnd, WM_RBUTTONUP, 0, lp)
    elif event == "wheel":
        wp = ((delta & 0xFFFF) << 16)
        user32.PostMessageW(hwnd, WM_MOUSEWHEEL, wp, lp)


def send_key(hwnd: int, vk: int = 0, char_code: int = 0):
    if not hwnd:
        return
    if char_code:
        user32.PostMessageW(hwnd, WM_CHAR, char_code, 1)
    elif vk:
        user32.PostMessageW(hwnd, WM_KEYDOWN, vk, 0)
        user32.PostMessageW(hwnd, WM_KEYUP, vk, 0)
