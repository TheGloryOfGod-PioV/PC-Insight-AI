"""Read-only Windows display discovery. Adapter and target IDs stay local to one poll."""
from __future__ import annotations

from collections import Counter
import ctypes as ct
import os

U32, I32, U16 = ct.c_uint32, ct.c_int32, ct.c_uint16
# Use the original (non-virtual-mode-aware) path layout and 32-bit mode indices.
ALL_PATHS, ACTIVE_PATHS, PATH_ACTIVE = 1, 2, 1
INSUFFICIENT_BUFFER = 122
PORTS = {
    0:"VGA", 4:"DVI", 5:"HDMI", 6:"LVDS", 10:"DisplayPort", 11:"eDP",
    12:"UDI", 13:"내장 UDI", 15:"Miracast", 16:"간접 연결", 17:"가상 디스플레이",
    18:"DisplayPort (USB)", 0x80000000:"내장 디스플레이",
}


class Luid(ct.Structure):
    _fields_ = [("low", U32), ("high", I32)]


class Ratio(ct.Structure):
    _fields_ = [("n", U32), ("d", U32)]

    def hz(self):
        if not self.d or self.n <= self.d:
            return ""
        return f"{self.n/self.d:.2f}".rstrip("0").rstrip(".")


class Source(ct.Structure):
    _fields_ = [("adapter", Luid), ("id", U32), ("index", U32), ("status", U32)]


class Target(ct.Structure):
    _fields_ = [("adapter", Luid), ("id", U32), ("index", U32), ("output", U32),
                ("rotation", U32), ("scaling", U32), ("rate", Ratio), ("scan", U32),
                ("available", I32), ("status", U32)]


class PathInfo(ct.Structure):
    _fields_ = [("source", Source), ("target", Target), ("flags", U32)]


class Desktop(ct.Structure):
    _fields_ = [("width", U32), ("height", U32), ("pixel", U32), ("x", I32), ("y", I32)]


class Signal(ct.Structure):
    _fields_ = [("pixel_rate", ct.c_uint64), ("hsync", Ratio), ("vsync", Ratio),
                ("width", U32), ("height", U32), ("total_width", U32), ("total_height", U32),
                ("standard", U32), ("scan", U32)]


class ModeData(ct.Union):
    _fields_ = [("desktop", Desktop), ("signal", Signal)]


class Mode(ct.Structure):
    _fields_ = [("type", U32), ("id", U32), ("adapter", Luid), ("data", ModeData)]


class Header(ct.Structure):
    _fields_ = [("type", U32), ("size", U32), ("adapter", Luid), ("id", U32)]


class TargetName(ct.Structure):
    _fields_ = [("header", Header), ("flags", U32), ("output", U32), ("vendor", U16),
                ("product", U16), ("connector", U32), ("name", ct.c_wchar*64),
                ("_unused_path", ct.c_wchar*128)]


class GdiDevice(ct.Structure):
    _fields_ = [("size", U32), ("device", ct.c_wchar*32), ("name", ct.c_wchar*128),
                ("flags", U32), ("_unused", ct.c_wchar*256)]


class DevMode(ct.Structure):
    # DEVMODEW, retaining the display fields and reserving the unused fields.
    _fields_ = [("_name", ct.c_wchar*32), ("spec", U16), ("driver", U16),
                ("size", U16), ("extra", U16), ("fields", U32),
                ("_settings", ct.c_ubyte*92), ("bits", U32), ("width", U32),
                ("height", U32), ("flags", U32), ("frequency", U32), ("_rest", U32*8)]


def _query(api, flags):
    # A cable can be unplugged between the sizing and reading calls.
    for _ in range(4):
        np, nm = U32(), U32()
        error = api.GetDisplayConfigBufferSizes(flags, ct.byref(np), ct.byref(nm))
        if error == INSUFFICIENT_BUFFER:
            continue
        if error:
            raise OSError(error, "GetDisplayConfigBufferSizes")
        if not np.value:
            return [], []
        paths = (PathInfo * np.value)()
        modes = (Mode * nm.value)()
        error = api.QueryDisplayConfig(flags, ct.byref(np), paths, ct.byref(nm), modes, None)
        if error == INSUFFICIENT_BUFFER:
            continue
        if error:
            raise OSError(error, "QueryDisplayConfig")
        return paths[:np.value], modes[:nm.value]
    raise OSError(INSUFFICIENT_BUFFER, "Display topology changed")


def _target_name(api, target):
    x = TargetName()
    x.header = Header(2, ct.sizeof(x), target.adapter, target.id)
    if api.DisplayConfigGetDeviceInfo(ct.byref(x)) != 0:
        return "", False
    # Windows may expose valid EDID manufacturer/product IDs without a model string.
    return " ".join(x.name.split()), bool(x.flags & 0x5)


def _key(endpoint):
    return endpoint.adapter.low, endpoint.adapter.high, endpoint.id


def _mode(modes, endpoint, mode_type):
    if endpoint.index >= len(modes):
        return None
    info = modes[endpoint.index]
    if info.type != mode_type or _key(info) != _key(endpoint):
        return None
    return info.data.desktop if mode_type == 1 else info.data.signal


def _rows(paths, modes, identify):
    # ALL_PATHS may contain many possible routings for the same physical output.
    # A clone has one source feeding multiple distinct targets. Never merge by model.
    distinct = {}
    for path in paths:
        active = bool(path.flags & PATH_ACTIVE)
        key = _key(path.target)
        if active or (path.target.available and key not in distinct):
            distinct[key] = path
    sources = Counter(_key(x.source) for x in distinct.values() if x.flags & PATH_ACTIVE)
    rows = []
    for path in distinct.values():
        t = path.target
        active = bool(path.flags & PATH_ACTIVE)
        name, has_edid = identify(t)
        # Unused outputs with no connected monitor must not inflate the count.
        if not active and not (t.available and has_edid):
            continue
        src = _mode(modes, path.source, 1) if active else None
        signal = _mode(modes, t, 2) if active else None
        width, height = (src.width, src.height) if src else (0, 0)
        if not (width and height) and signal:
            width, height = signal.width, signal.height
            if t.rotation in (2, 4):
                width, height = height, width
        hz = t.rate.hz() if active else ""
        if not hz and signal:
            hz = signal.vsync.hz()
        rows.append(dict(name=name, primary=bool(src and src.x==0 and src.y==0),
                         active=active, clone=active and sources[_key(path.source)]>1,
                         resolution=f"{width}×{height}" if width and height else "",
                         hz=hz, port=PORTS.get(t.output,"")))
    return _ordered(rows)


def _ordered(rows):
    rows.sort(key=lambda r:(not r["active"], not r["primary"]))
    # The primary desktop source can be cloned. Mark its first physical output once.
    seen_primary = False
    for i, item in enumerate(rows, 1):
        item["primary"] = item["primary"] and not seen_primary
        seen_primary |= item["primary"]
        item["name"] = item["name"] or f"모니터 {i}"
    return rows


def _gdi(api):
    """Fallback for remote and legacy sessions without QueryDisplayConfig."""
    def devices(parent):
        for index in range(256):
            dev = GdiDevice()
            dev.size = ct.sizeof(dev)
            if not api.EnumDisplayDevicesW(parent,index,ct.byref(dev),0):
                break
            if dev.flags & 1 and not dev.flags & 8:
                yield dev
    rows = []
    for adapter in devices(None):
        mode = DevMode()
        mode.size = ct.sizeof(mode)
        if not api.EnumDisplaySettingsW(adapter.device,-1,ct.byref(mode)):
            mode = DevMode()
        names = [d.name.strip() for d in devices(adapter.device)] or [""]
        for name in names:
            rows.append(dict(name=name, active=True, primary=bool(adapter.flags & 4),
                             clone=len(names)>1, port="",
                             resolution=f"{mode.width}×{mode.height}" if mode.width and mode.height else "",
                             hz=str(mode.frequency) if mode.frequency>1 else ""))
    return _ordered(rows)


def _windows(api):
    # ALL_PATHS includes active paths and available but disabled monitors.
    inactive = []
    for flags in (ALL_PATHS, ACTIVE_PATHS):
        try:
            paths, modes = _query(api,flags)
            rows = _rows(paths,modes,lambda target:_target_name(api,target))
            if any(r["active"] for r in rows):
                return rows
            if rows:
                inactive = rows
        except (OSError,AttributeError):
            continue
    try:
        return _gdi(api) or inactive
    except (OSError,AttributeError):
        return inactive


def discover():
    if os.name != "nt":
        return []
    return _windows(ct.WinDLL("user32"))


def fields(rows):
    """Keep the legacy primary display fields used for comparison and analysis."""
    if not rows:
        return {}
    def describe(d):
        return " · ".join(s for s in (d["name"],d["resolution"],d["hz"]+"Hz" if d["hz"] else "",
                        d["port"],"복제" if d["clone"] else "" if d["active"] else "비활성") if s)
    main = rows[0]
    values = dict(count=str(len(rows)),label=main["name"],resolution=main["resolution"],
                  hz=main["hz"],port=main["port"],secondary=" / ".join(map(describe,rows[1:])))
    return {k:v for k,v in values.items() if v}
