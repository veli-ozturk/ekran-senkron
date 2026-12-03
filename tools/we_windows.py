"""Wallpaper Engine'in çizim pencerelerini listeler."""
import win32gui
import win32process
import psutil  # noqa: F401  (yoksa aşağıda yedek kullanılır)


def proc_name(pid):
    try:
        import psutil as p
        return p.Process(pid).name()
    except Exception:
        return str(pid)


rows = []


def cb(h, _):
    _, pid = win32process.GetWindowThreadProcessId(h)
    name = proc_name(pid)
    if "wallpaper" in name.lower() or win32gui.GetClassName(h) in ("WorkerW", "Progman"):
        r = win32gui.GetWindowRect(h)
        rows.append((hex(h), name, win32gui.GetClassName(h), win32gui.GetWindowText(h)[:40], r, win32gui.IsWindowVisible(h)))
        def child(c, _):
            _, cp = win32process.GetWindowThreadProcessId(c)
            rows.append(("  " + hex(c), proc_name(cp), win32gui.GetClassName(c), win32gui.GetWindowText(c)[:40], win32gui.GetWindowRect(c), win32gui.IsWindowVisible(c)))
            return True
        try:
            win32gui.EnumChildWindows(h, child, None)
        except Exception:
            pass
    return True


win32gui.EnumWindows(cb, None)
for r in rows:
    print(*r)
