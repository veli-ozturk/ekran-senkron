"""WE çizim penceresini Windows.Graphics.Capture ile yakalamayı dener."""
import sys
import threading
import time

import win32gui
from windows_capture import Frame, InternalCaptureControl, WindowsCapture

target = None


def find(h, _):
    global target
    if win32gui.GetClassName(h) == "Progman":
        def c(ch, __):
            global target
            if win32gui.GetClassName(ch) == "WPEDesktopDX11Window":
                target = ch
            return True
        win32gui.EnumChildWindows(h, c, None)
    return True


win32gui.EnumWindows(find, None)
mode = sys.argv[1] if len(sys.argv) > 1 else "child"
hwnd = target if mode == "child" else win32gui.FindWindow("Progman", None)
print("hedef", mode, hex(hwnd))
n = [0]
done = threading.Event()
cap = WindowsCapture(cursor_capture=False, draw_border=False, window_hwnd=hwnd)


@cap.event
def on_frame_arrived(frame: Frame, control: InternalCaptureControl):
    n[0] += 1
    if n[0] == 5:
        frame.save_as_image(f"_inceleme/wgc_{mode}.png")
    if n[0] >= 60:
        control.stop()
        done.set()


@cap.event
def on_closed():
    done.set()


t0 = time.time()
try:
    cap.start_free_threaded()
    done.wait(8)
except Exception as e:  # noqa: BLE001
    print("HATA", e)
print(f"kare: {n[0]} süre {time.time() - t0:.1f}s")
