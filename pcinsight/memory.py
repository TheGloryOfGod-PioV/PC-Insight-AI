"""Memory module identification. Retain only module attributes, never serial numbers."""
import ctypes as ct
import os
import re

# JEDEC JEP106 (continuation count, manufacturer code), without parity bits.
# These identify the DIMM vendor, not the individual DRAM chips on the module.
VENDORS={
    (0,0x4e):"Samsung", (0,0x2d):"SK hynix", (0,0x2c):"Micron",
    (1,0x18):"Kingston", (1,0x4f):"Transcend", (2,0x1e):"Corsair",
    (4,0x4b):"ADATA", (4,0x4d):"G.SKILL", (4,0x6f):"TeamGroup",
    (5,0x02):"Patriot Memory", (5,0x1b):"Crucial",
}
TYPES={19:"DDR2",24:"DDR3",26:"DDR4",34:"DDR5",28:"LPDDR",29:"LPDDR2",
       30:"LPDDR3",31:"LPDDR4",35:"LPDDR5"}


def _text(value):
    text=" ".join(str(value or "").replace("\0","").split())
    if text.casefold().strip(" .") in {"unknown","not specified","undefined","unspecified",
            "not available","none","n/a","default string","to be filled by o.e.m","manufacturer","알 수 없음"}:
        return ""
    return text


def _vendor(bank,code):
    return VENDORS.get((bank & 0x7f,code & 0x7f),"")


def windows_name(raw):
    name=_text(raw)
    code=re.fullmatch(r"(?:0x)?([0-9a-f]{2})[ -]?([0-9a-f]{2})(?:00)*",name,re.I)
    if code:
        return _vendor(int(code[1],16),int(code[2],16))
    if re.fullmatch(r"[-?0-9]+|(?:0x)?(?:00|ff)+",name,re.I):
        return ""
    return name


def _firmware_rows(buf):
    """Parse Windows RawSMBIOSData, indexing only populated Type 17 devices."""
    if len(buf)<8:
        return []
    end=min(len(buf),8+int.from_bytes(buf[4:8],"little"))
    rows=[]
    pos=8
    while pos+4<=end and buf[pos]!=127:
        size=buf[pos+1]
        start=pos+size
        if size<4 or start>end:
            break
        stop=buf.find(b"\0\0",start,end)
        if stop<0:
            break
        if buf[pos]==17 and size>=0x2e and (buf[pos+12] or buf[pos+13]):
            # SMBIOS 3.2+, section 7.18. Module Manufacturer ID at 2Ch.
            def string(offset):
                index=buf[pos+offset]
                cursor=start
                for item in range(1,index+1):
                    last=buf.find(b"\0",cursor,stop+1)
                    if last<0:
                        break
                    if item==index:
                        return _text(buf[cursor:last].decode("ascii","replace")).casefold()
                    cursor=last+1
                return ""
            key=(string(0x11),string(0x10),string(0x1a))
            rows.append((key,_vendor(buf[pos+0x2c],buf[pos+0x2d])))
        pos=stop+2
    return rows


def _read_firmware():
    if os.name!="nt":
        return []
    try:
        read=ct.WinDLL("kernel32").GetSystemFirmwareTable
        read.argtypes=[ct.c_uint32,ct.c_uint32,ct.c_void_p,ct.c_uint32]
        read.restype=ct.c_uint32
        table=int.from_bytes(b"RSMB","big")
        size=read(table,0,None,0)
        if not 8<size<=16*1024*1024:
            return []
        buf=bytearray(size)
        ptr=(ct.c_ubyte*size).from_buffer(buf)
        try:
            return _firmware_rows(buf) if read(table,0,ptr,size)==size else []
        finally:
            ct.memset(ptr,0,size)
    except (AttributeError,OSError):
        return []


def firmware_for(modules):
    # Called only inside an authorised scan, and only for missing CIM values.
    if any(not windows_name(m.get("Manufacturer")) for m in modules):
        return _read_firmware()
    return []


def _lookup(module,firmware):
    # Windows and firmware can enumerate slots in different orders. Do not rely
    # on position or pick one of multiple conflicting vendors for the same key.
    key=tuple(_text(module.get(f)).casefold() for f in ("BankLabel","DeviceLocator","PartNumber"))
    def matches(other):
        pairs=[(a,b) for a,b in zip(key,other) if a and b]
        return bool(pairs) and all(a==b for a,b in pairs)
    found={name for ident,name in firmware if matches(ident)}
    return found.pop() if len(found)==1 else ""


def describe(modules,total_bytes,firmware=()):
    rows=[]
    for module in modules:
        name=windows_name(module.get("Manufacturer"))
        vendor=name or _lookup(module,firmware)
        slot=" · ".join(dict.fromkeys(s for s in (_text(module.get("BankLabel")),
                                                   _text(module.get("DeviceLocator"))) if s))
        capacity=module.get("Capacity") or 0
        rows.append(dict(slot=slot,manufacturer=vendor,source="Windows" if name else "SMBIOS" if vendor else "",
                         label=_text(module.get("PartNumber")),type=TYPES.get(module.get("SMBIOSMemoryType"),""),
                         gb=f"{capacity/2**30:g}" if capacity else "",
                         speed=str(module.get("ConfiguredClockSpeed") or "")))

    def common(key):
        return rows[0][key] if rows and all(r[key]==rows[0][key] for r in rows) else ""

    vendors={}
    for row in rows:
        if row["manufacturer"]:
            vendors.setdefault(row["manufacturer"].casefold(),row["manufacturer"])
    total=sum(m.get("Capacity") or 0 for m in modules) or total_bytes
    fields=dict(label=common("label"),manufacturer=" / ".join(vendors.values()),
                total_gb=f"{round(total/2**30,1):g}",modules=len(rows),type=common("type"),
                per_module=common("gb"),memory_speed=common("speed"),
                slots=", ".join(r["slot"] for r in rows if r["slot"]))
    return fields,rows
