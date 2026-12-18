"""Read each adapter's dedicated memory locally, only during an approved PC scan."""
import ctypes as ct
from collections import Counter
import os
import re
from uuid import UUID

from .catalog import norm

# DXGI_ADAPTER_DESC1 contains pointer-sized byte counts on Windows x64.
class _Luid(ct.Structure):
    _fields_=[("low",ct.c_uint32),("high",ct.c_int32)]


class _Desc(ct.Structure):
    _fields_=[("description",ct.c_wchar*128),("vendor",ct.c_uint32),("device",ct.c_uint32),
              ("subsystem",ct.c_uint32),("revision",ct.c_uint32),
              ("dedicated",ct.c_size_t),("system",ct.c_size_t),("shared",ct.c_size_t),
              ("luid",_Luid),("flags",ct.c_uint32)]


def _method(obj,index,*args):
    table=ct.cast(obj,ct.POINTER(ct.POINTER(ct.c_void_p))).contents
    return ct.WINFUNCTYPE(ct.c_long,ct.c_void_p,*args)(table[index])


def enumerate_dxgi():
    """IDXGIFactory1::EnumAdapters1 / IDXGIAdapter1::GetDesc1. No IDs leave this function."""
    if os.name!="nt":
        return []
    records=[]
    factory=ct.c_void_p()
    try:
        dxgi=ct.WinDLL("dxgi.dll",winmode=0x800)
        create=dxgi.CreateDXGIFactory1
        create.argtypes=[ct.c_void_p,ct.POINTER(ct.c_void_p)]
        create.restype=ct.c_long
        iid=(ct.c_ubyte*16).from_buffer_copy(UUID("770aae78-f26f-4dba-a829-253c83d1b387").bytes_le)
        if create(iid,ct.byref(factory))<0 or not factory:
            return []
        try:
            enum=_method(factory,12,ct.c_uint,ct.POINTER(ct.c_void_p))
            for index in range(64):
                adapter=ct.c_void_p()
                if enum(factory,index,ct.byref(adapter))<0 or not adapter:
                    break
                try:
                    info=_Desc()
                    if _method(adapter,10,ct.POINTER(_Desc))(adapter,ct.byref(info))<0:
                        continue
                    if info.flags & 3 or not info.description.strip():  # remote or software
                        continue
                    records.append({"name":info.description.strip(),"dedicated":info.dedicated,
                                    "shared":info.shared})
                finally:
                    _method(adapter,2)(adapter)  # IUnknown::Release
        finally:
            _method(factory,2)(factory)
    except (AttributeError,OSError,ValueError,ct.ArgumentError):
        pass
    return records


def capacity(size):
    """GiB in the app's GB convention. Allow a small driver reservation, not a whole GB."""
    if not isinstance(size,int) or not 0<size<=1024*2**30:
        return ""
    gib=size/2**30
    if gib>=1.9 and 0<=round(gib)-gib<=min(gib*0.05,0.4):
        gib=round(gib)
    return f"{gib:.3f}".rstrip("0").rstrip(".")


def integrated(name):
    key=norm(name)
    return bool(re.search(r"(?:intel)?(?:uhd|hd|iris(?:plus|xe|pro)?)(?:graphics|\d+graphics)|"
                          r"intel(?:arc(?:graphics|[1-9]\d{2}[vt])|(?:uhd|hd)\d{3,4}$)|"
                          r"radeon(?:tm)?(?:r?x?vega(?:[368]|1[01])?|(?:6[168]|7[468]|8[4689])0m|graphics)"
                          r"(?:graphics)?$",key))


def _key(label):
    text=norm(re.sub(r"\s+GPU$","",label,flags=re.I))
    return re.sub(r"^(?:nvidia(?=geforce|quadro)|amd(?=radeon))","",text)


class _NvMemory(ct.Structure):
    _fields_=[("total",ct.c_uint64),("free",ct.c_uint64),("used",ct.c_uint64)]


def _nvml_sizes():
    """Optional NVIDIA driver ABI. Do not depend on PATH, an SDK or a background monitor."""
    if os.name!="nt":
        return {}
    sizes={}
    try:
        lib=ct.CDLL("nvml.dll",winmode=0x800)  # LOAD_LIBRARY_SEARCH_SYSTEM32
        shutdown=lib.nvmlShutdown
        if lib.nvmlInit_v2()!=0:
            return {}
        try:
            count=ct.c_uint()
            if lib.nvmlDeviceGetCount_v2(ct.byref(count))!=0:
                return {}
            for i in range(count.value):
                device=ct.c_void_p()
                name=ct.create_string_buffer(256)
                mem=_NvMemory()
                if lib.nvmlDeviceGetHandleByIndex_v2(ct.c_uint(i),ct.byref(device))!=0:
                    continue
                if lib.nvmlDeviceGetName(device,name,ct.c_uint(len(name)))!=0:
                    continue
                if lib.nvmlDeviceGetMemoryInfo(device,ct.byref(mem))!=0 or not capacity(mem.total):
                    continue
                key=_key(name.value.decode("utf8",errors="replace"))
                sizes.setdefault(key,[]).append(mem.total)
        finally:
            shutdown()
    except (AttributeError,OSError,ValueError,ct.ArgumentError):
        return {}
    return {key:values[0] for key,values in sizes.items() if key and len(values)==1}


def _driver_sizes():
    """Driver-provided 64-bit capacities. Do not read PnP identifiers or use 32-bit AdapterRAM."""
    if os.name!="nt":
        return {}
    import winreg
    sizes={}
    try:
        path=r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,path) as root:
            for i in range(winreg.QueryInfoKey(root)[0]):
                try:
                    sub=winreg.EnumKey(root,i)
                    if not re.fullmatch(r"\d{4}",sub):
                        continue
                    with winreg.OpenKey(root,sub) as key:
                        name=winreg.QueryValueEx(key,"DriverDesc")[0]
                        size=winreg.QueryValueEx(key,"HardwareInformation.qwMemorySize")[0]
                    if isinstance(name,str) and capacity(size):
                        sizes.setdefault(_key(name),set()).add(size)
                except OSError:
                    continue
    except OSError:
        pass
    return {k:next(iter(values)) for k,values in sizes.items() if len(values)==1}


def windows_adapters(cards):
    records=enumerate_dxgi()
    names=[c.get("Name") or "" for c in cards]
    active=names+[r["name"] for r in records]
    nvml=_nvml_sizes() if any(re.search("nvidia|geforce|quadro",s,re.I) for s in active) else {}
    counts=Counter(_key(a["name"]) for a in records)
    # NVIDIA's physical total takes precedence. Preserve DXGI's per-device
    # assignments when the same model name appears more than once.
    for a in records:
        key=_key(a["name"])
        if counts[key]==1 and key in nvml:
            a.update(dedicated=nvml[key],source="NVML")
    # On UMA hardware DXGI may subtract a driver reservation from the firmware
    # allocation. Accept only a single matching driver value with a bounded gap.
    uma=[a for a in records if integrated(a["name"]) and counts[_key(a["name"])]==1 and a["dedicated"]>0]
    missing=[name for name in names if name and not counts[_key(name)]]
    sizes=_driver_sizes() if uma or any(_key(name) not in nvml for name in missing) else {}
    for a in uma:
        size=sizes.get(_key(a["name"]))
        if size and 0<size-a["dedicated"]<=min(128*2**20,size/4):
            a.update(dedicated=size,source="Windows 드라이버")
    for name in missing:
        key=_key(name)
        if size:=nvml.get(key) or sizes.get(key):
            records.append({"name":name,"dedicated":size,"source":"NVML" if key in nvml else "Windows 드라이버"})
    return records


def combine(cards,adapters):
    """Join by adapter name, never by the ordering of WMI and DXGI."""
    rows=[]
    names=Counter(_key(c.get("Name") or "") for c in cards)
    seen=set()
    def add(label,record,driver=""):
        row={"label":label}
        if driver:
            row["driver"]=driver
        memory=capacity(record.get("dedicated"))
        if memory:
            row["vram_gb"]=memory
        if integrated(label):
            row["type"]="내장"
        elif re.search(r"geforce|quadro|radeon\s+(?:pro|rx\s*(?:\d|vega)|r[579]\s+\d|hd\s+\d)|arc\s+[ab]\d",label,re.I):
            row["type"]="외장"
        if record:
            if record.get("dedicated")==0 and record.get("shared") and row.get("type")=="내장":
                row["vram_gb"]="0"
            row["shared_gb"]=capacity(record.get("shared"))
            row["source"]=record.get("source","DXGI")
        rows.append(row)
    for card in cards:
        label=(card.get("Name") or "").strip()
        if not label or re.search("Basic Render Driver|Remote Display Adapter",label,re.I):
            continue
        key=_key(label)
        matches=[a for a in adapters if _key(a["name"])==key]
        # Even identical model names may correspond to different memory variants.
        if len(matches)>1 and key not in seen:
            for adapter in matches:
                add(adapter["name"],adapter)
        elif len(matches)<2:
            record=matches[0] if matches and names[key]==1 else {}
            add(label,record,card.get("DriverVersion"))
        seen.add(key)
    for a in adapters:
        if _key(a["name"]) not in seen:
            add(a["name"],a)
    # Keep the display adapter's precedence among discrete cards; a hybrid laptop
    # may drive its internal display with the iGPU even when a dGPU is present.
    return sorted(rows,key=lambda x:(x.get("type")=="내장",x.get("type")!="외장"))
