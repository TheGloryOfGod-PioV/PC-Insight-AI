"""Opt-in local hardware snapshot and live counters. Never read identity fields."""
import ctypes as ct
import json
import math
import os
import re
import subprocess
import time
import threading
from collections import deque
from statistics import fmean

import psutil

from . import displays,graphics,memory
from .money import Clarify
from .specs import storage_text

# Resolve C: through the partition. The physical disk list has no defined order.
STORAGE_SCAN=r"""
$ns="root/Microsoft/Windows/Storage"
$d=Get-CimInstance -Namespace $ns -ClassName MSFT_PhysicalDisk -Property DeviceId,MediaType,BusType,Size | Select-Object DeviceId,MediaType,BusType,Size
$numbers=@(Get-CimInstance -Namespace $ns -ClassName MSFT_Partition -Filter "DriveLetter='C'" -Property DiskNumber | Select-Object -ExpandProperty DiskNumber -Unique)
if($numbers.Count -eq 0){
    $numbers=@(Get-CimInstance -Query "ASSOCIATORS OF {Win32_LogicalDisk.DeviceID='C:'} WHERE AssocClass=Win32_LogicalDiskToPartition ResultClass=Win32_DiskPartition" | Select-Object -ExpandProperty DiskIndex -Unique)
}
$mainDisk=$null
if($numbers.Count -eq 1 -and $null -ne $numbers[0]){
    $num=[uint32]$numbers[0]
    $mainDisk=Get-CimInstance -Namespace $ns -ClassName MSFT_Disk -Filter "Number=$num" -Property Number,Model,FriendlyName,BusType,Size | Select-Object -First 1 Number,Model,FriendlyName,BusType,Size
    if(!$mainDisk){
        $legacy=Get-CimInstance Win32_DiskDrive -Filter "Index=$num" -Property Model,Size | Select-Object -First 1 Model,Size
        if($legacy){$mainDisk=[PSCustomObject]@{Number=$num;Model=$legacy.Model;Size=$legacy.Size}}
    }
}
"""

PS_HEADER=r"""
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$ErrorActionPreference="SilentlyContinue"
"""
SCAN=PS_HEADER+r"""
$c=Get-CimInstance Win32_Processor -Property Name,NumberOfCores,NumberOfLogicalProcessors | Select-Object -First 1
$g=Get-CimInstance Win32_VideoController -Property Name,CurrentHorizontalResolution,CurrentVerticalResolution,CurrentRefreshRate,DriverVersion | Sort-Object CurrentHorizontalResolution -Descending | Select-Object Name,CurrentHorizontalResolution,CurrentVerticalResolution,CurrentRefreshRate,DriverVersion
$b=Get-CimInstance Win32_BaseBoard -Property Manufacturer,Product | Select-Object -First 1
$m=Get-CimInstance Win32_PhysicalMemory -Property Capacity,SMBIOSMemoryType,ConfiguredClockSpeed,BankLabel,DeviceLocator,PartNumber,Manufacturer | Select-Object Capacity,SMBIOSMemoryType,ConfiguredClockSpeed,BankLabel,DeviceLocator,PartNumber,Manufacturer
"""+STORAGE_SCAN+r"""
$o=Get-CimInstance Win32_OperatingSystem -Property Caption,Version,BuildNumber,OSArchitecture
$bios=Get-CimInstance Win32_BIOS -Property SMBIOSBIOSVersion
$mobile=Get-CimInstance Win32_Battery -Property BatteryStatus
$slots=Get-CimInstance Win32_PhysicalMemoryArray -Property MemoryDevices | Measure-Object -Property MemoryDevices -Sum
[PSCustomObject]@{cpu=$c.Name;cores=$c.NumberOfCores;threads=$c.NumberOfLogicalProcessors;gpu=@($g);
board=($b.Manufacturer+" "+$b.Product);bios=$bios.SMBIOSBIOSVersion;ram=@($m);slots=$slots.Sum;disks=@($d);mainDisk=$mainDisk;
os=$o.Caption;arch=$o.OSArchitecture;version=$o.Version;build=$o.BuildNumber;laptop=[bool]$mobile} | ConvertTo-Json -Compress -Depth 4
"""


def drives():
    items=[]
    for d in psutil.disk_partitions():
        if "fixed" not in d.opts.lower():
            continue
        try:
            v=psutil.disk_usage(d.mountpoint)
            items.append(dict(letter=d.device[:2],used=round(v.percent),gb=v.total/1e9,free=v.free/1e9))
        except (OSError,PermissionError):
            continue
    return sorted(items,key=lambda item:item["letter"].upper()!="C:")


def system_info(*,storage_only=False):
    command=SCAN
    if storage_only:
        command=(PS_HEADER+STORAGE_SCAN+"""
[PSCustomObject]@{disks=@($d);mainDisk=$mainDisk} | ConvertTo-Json -Compress -Depth 4
""")
    path=os.path.join(os.environ["SystemRoot"],"System32","WindowsPowerShell","v1.0","powershell.exe")
    out=subprocess.run([path,"-NoProfile","-NonInteractive","-Command",command],capture_output=True,timeout=22,
                       creationflags=subprocess.CREATE_NO_WINDOW,check=True)
    return json.loads(out.stdout.decode("utf-8-sig"))


def _storage_fields(main,disks,volume):
    """Keep the physical capacity and C: partition usage separate."""
    main=dict(main or {})
    others=[]
    for disk in disks:
        # A matching physical drive can supply the medium type, never the C: mapping.
        same=(main.get("Number") is not None and str(disk.get("DeviceId"))==str(main["Number"])
              and main.get("Size") and abs((disk.get("Size") or 0)-main["Size"])<2**20
              and (not main.get("BusType") or disk.get("BusType")==main["BusType"]))
        if same:
            main["MediaType"]=disk.get("MediaType")
            main["BusType"]=main.get("BusType") or disk.get("BusType")
        else:
            others.append(disk)

    def medium(d):
        if d.get("MediaType")==3:
            return "HDD"
        if d.get("BusType")==17:
            return "NVMe SSD"
        if d.get("MediaType")==4:
            return "SATA SSD" if d.get("BusType")==11 else "SSD"
        return "USB 저장장치" if d.get("BusType")==7 else ""

    def gb_text(gb):
        # Retain the measured value for analysis. Only apply rounding for display.
        return f"{gb:.9f}".rstrip("0").rstrip(".") if gb is not None else None

    def capacity(d):
        return gb_text(d["Size"]/1e9) if d.get("Size") else None

    model=(main.get("Model") or "").strip() or (main.get("FriendlyName") or "").strip()
    bus={7:"USB",10:"SAS",11:"SATA",17:"NVMe"}.get(main.get("BusType"))
    values=dict(label=" ".join(model.split()),type=medium(main),interface=bus,
                capacity_gb=capacity(main) or gb_text(volume.get("gb")),free=gb_text(volume.get("free")))
    # Prefer internal drives in the second slot. Keep removable media in the list.
    others.sort(key=lambda d:d.get("BusType")==7)
    if main and others:
        second=others.pop(0)
        values.update(second=medium(second) or "저장장치",second_gb=capacity(second))
    values["extra"]=", ".join(f"{medium(d) or '저장장치'} {storage_text(capacity(d))}" for d in others if capacity(d))
    return values


def snapshot(data,volumes,mem,size_cores,monitors=None,firmware=(),adapters=()):
    warnings=[]
    c=re.split(r"\s+(?:\d+-Core|@|(?:with|w/) Radeon|Processor)",data.get("cpu") or "",flags=re.I)[0]
    c=re.sub(r"^\d+th Gen ","",c)
    b=(data.get("board") or "").strip()
    for exp,brand in [(r"Micro-Star International Co\.,?\s*Ltd\.?","MSI"),(r"ASUSTeK COMPUTER INC\.?","ASUS"),
                      (r"Gigabyte Technology Co\.,?\s*Ltd\.?","GIGABYTE")]:
        b=re.sub(exp,brand,b,flags=re.I)
    ram,modules=memory.describe(data.get("ram") or [],mem,firmware)
    if any(not r["manufacturer"] for r in modules):
        warnings.append("일부 메모리의 제조사를 확인할 수 없습니다. 내 PC에서 직접 입력할 수 있습니다.")
    cards=data.get("gpu") or []
    g=cards[0] if cards else {}
    devices=graphics.combine(cards,adapters)
    selected=devices[0] if devices else {}
    monitors=monitors or []
    display=displays.fields(monitors)
    if not monitors:
        # CIM describes the adapter. It cannot tell us how many monitors it drives.
        if g.get("CurrentHorizontalResolution") and g.get("CurrentVerticalResolution"):
            display["resolution"]=f"{g['CurrentHorizontalResolution']}×{g['CurrentVerticalResolution']}"
        if (g.get("CurrentRefreshRate") or 0)>1:
            display["hz"]=g["CurrentRefreshRate"]
        warnings.append("Windows에서 연결된 모니터 목록을 확인하지 못했습니다.")
    volume=next((x for x in volumes if x["letter"].upper()=="C:"),{})
    main=data.get("mainDisk")
    storage=_storage_fields(main,data.get("disks") or [],volume)
    if volume and not main:
        warnings.append("C: 드라이브의 물리 디스크를 확인하지 못해 파티션 용량만 표시합니다.")
    raw=dict(
        cpu=dict(label=c,cores=data.get("cores") or size_cores[0],threads=data.get("threads") or size_cores[1]),
        board=dict(label=b,bios=data.get("bios"),dimm_slots=data.get("slots")),
        gpu={k:v for k,v in selected.items() if k in ("label","driver","type","vram_gb")},
        ram=ram,
        ssd=storage,
        display=display,
        system=dict(os=data.get("os") or ("Windows "+__import__("platform").release()),version=data.get("version"),arch=data.get("arch"),
                    build=data.get("build"),device="노트북" if data.get("laptop") else ""))
    for label,value in (("CPU 모델",c),("그래픽 장치",selected),("메인보드",b),("메모리 규격",raw["ram"]["type"]),("저장장치 종류",storage["type"]),("화면 해상도",display.get("resolution"))):
        if not value:
            warnings.append(label+" 미확인")
    result={k:{f:str(v).strip() for f,v in fields.items() if v not in (None,"",0)} for k,fields in raw.items()}
    return dict(values=result,drives=volumes,mainDrive="C:" if main or volume else "",
                monitors=monitors,memoryModules=modules,warnings=warnings,graphics=[x["label"] for x in devices],gpuAdapters=devices)


def scan():
    try:
        data=system_info()
    except (OSError,ValueError,subprocess.SubprocessError):
        data={}
    return snapshot(data,drives(),psutil.virtual_memory().total,(psutil.cpu_count(False),psutil.cpu_count()),
                    displays.discover(),memory.firmware_for(data.get("ram") or []),
                    graphics.windows_adapters(data.get("gpu") or []))


class Counter:
    """PDH uses English paths even on Korean Windows. Discard all instance identifiers."""
    class Value(ct.Structure):
        _fields_=[("status",ct.c_ulong),("value",ct.c_double)]
    def __init__(self):
        class Item(ct.Structure):
            _fields_=[("name",ct.c_wchar_p),("data",Counter.Value)]
        self.item=Item
        self.p=ct.WinDLL("pdh")
        self.query=ct.c_void_p()
        self.counters={}
        if self.p.PdhOpenQueryW(None,0,ct.byref(self.query)):
            return
        for key,path in (("gpu",r"\GPU Engine(*)\Utilization Percentage"),("disk",r"\PhysicalDisk(_Total)\% Disk Time")):
            ptr=ct.c_void_p()
            if not self.p.PdhAddEnglishCounterW(self.query,path,0,ct.byref(ptr)):
                self.counters[key]=ptr
        self.p.PdhCollectQueryData(self.query)
    def sample(self):
        result={}
        if not self.query or self.p.PdhCollectQueryData(self.query):
            return result
        for k,handle in self.counters.items():
            if k=="disk":
                v=self.Value()
                if not self.p.PdhGetFormattedCounterValue(handle,0x200,None,ct.byref(v)) and v.status<=1:
                    result[k]=round(max(0,min(100,v.value)),1)
            else:
                size,n=ct.c_ulong(),ct.c_ulong()
                f=self.p.PdhGetFormattedCounterArrayW
                f(handle,0x200,ct.byref(size),ct.byref(n),None)
                if not 0<size.value<4_000_000:
                    continue
                buf=ct.create_string_buffer(size.value)
                if f(handle,0x200,ct.byref(size),ct.byref(n),buf):
                    continue
                items=ct.cast(buf,ct.POINTER(self.item))
                totals={}
                for i in range(n.value):
                    item=items[i]
                    key=(item.name or "").partition("_luid_")[2]
                    if "_engtype_3D" in key and item.data.status<=1:
                        totals[key]=totals.get(key,0)+item.data.value
                if totals:
                    result[k]=round(min(100,max(totals.values())),1)
        return result
    def close(self):
        if self.query:
            self.p.PdhCloseQuery(self.query)


def summary(rows,seconds):
    result={"count":len(rows),"seconds":seconds,"stats":{},"series":[]}
    for k in ("cpu","peak","gpu","ram","disk","vram"):
        data=sorted(x[k] for x in rows if x.get(k) is not None)
        if data:
            result["stats"][k]=dict(mean=round(fmean(data),1),max=max(data),count=len(data),
                p95=data[math.ceil(len(data)*.95)-1],above90=round(sum(x>=90 for x in data)/len(data),3),
                above95=round(sum(x>=95 for x in data)/len(data),3))
    for i in range(0,len(rows),10):
        group=rows[i:i+10]
        result["series"].append({k:round(fmean(vs),1) for k in result["stats"] if (vs:=[x[k] for x in group if x.get(k) is not None])})
    return result


class Monitor:
    def __init__(self,complete):
        self.complete=complete
        self.lock=threading.RLock()
        self.event=threading.Event()
        self.window=deque(maxlen=60)
        self.thread=None
        self.current=None
        self.problem=""
    def start(self):
        if self.thread and self.thread.is_alive():
            return
        self.event.clear()
        self.thread=threading.Thread(target=self._loop,daemon=True)
        self.thread.start()
    def _loop(self):
        try:
            counter=Counter()
        except Exception:
            counter=None
        psutil.cpu_percent(percpu=True)
        try:
            while not self.event.wait(1):
                cores=psutil.cpu_percent(percpu=True)
                x=dict(cpu=round(fmean(cores),1) if cores else None,cores=cores,peak=max(cores,default=None),
                       ram=psutil.virtual_memory().percent,gpu=None,disk=None)
                if counter:
                    try:
                        x.update(counter.sample())
                    except Exception:
                        self.problem="그래픽·디스크 성능 카운터를 확인하세요."
                with self.lock:
                    self.window.append(x)
                    if self.current:
                        self.current["rows"].append(x)
                        if self.elapsed()>=self.current["limit"]:
                            self.finish(False)
        finally:
            if counter:
                counter.close()
    def elapsed(self):
        return int(time.monotonic()-self.current["start"]) if self.current else 0
    def begin(self,label,mins):
        if not 1<=mins<=30 or not self.thread:
            raise Clarify("실시간 측정을 켜고 1~30분 사이로 지정해 주세요.")
        with self.lock:
            if self.current:
                raise Clarify("이미 기록 중입니다.")
            self.current=dict(label=label[:80] or "사용량 기록",limit=mins*60,start=time.monotonic(),rows=[])
    def finish(self,partial=True):
        with self.lock:
            cur=self.current
            if cur:
                report=summary(cur["rows"],self.elapsed())
                report.update(label=cur["label"],partial=partial)
                self.current=None
                self.complete(report)
    def read(self):
        with self.lock:
            return dict(window=list(self.window),elapsed=self.elapsed(),limit=self.current["limit"] if self.current else 0,
                        label=self.current["label"] if self.current else "",problem=self.problem)
    def close(self):
        self.event.set()
        if self.thread:
            self.thread.join(timeout=2)
        self.finish()
        self.thread=None
        self.window.clear()
