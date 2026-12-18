"""Only explicit actions reach these services. Price search is a browser link."""
from __future__ import annotations

def windows_vault():
    from keyring.backends.Windows import WinVaultKeyring
    vault=WinVaultKeyring()
    vault.persist="LOCAL_MACHINE"
    return vault


import json
from contextlib import contextmanager
from contextvars import ContextVar
import os
import re
import subprocess
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from decimal import Decimal
from urllib.parse import urlsplit

from .money import Clarify, CURRENCIES


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


def https_opener():
    """Construct the same TLS client for runtime requests and offline smoke tests."""
    try:
        return urllib.request.build_opener(NoRedirect(),urllib.request.HTTPSHandler())
    except FileNotFoundError:
        raise Clarify("서버에서 HTTPS 인증서 파일을 찾을 수 없습니다. Python 인증서 설정을 확인하세요.") from None


def request(url,body=None,token=None):
    headers={"User-Agent":"PCInsightAI/0.1"}
    if token:
        headers.update({"Authorization":"Bearer "+token,"Content-Type":"application/json"})
    req=urllib.request.Request(url,json.dumps(body).encode() if body else None,headers)
    try:
        timeout=90 if body and body.get("tools") else 36 if token else 10
        with https_opener().open(req,timeout=timeout) as resp:
            payload=resp.read(1_000_001)
            if len(payload)>1_000_000:
                raise Clarify("응답이 너무 커서 표시하지 않았습니다.")
            return payload
    except Clarify:
        raise
    except urllib.error.HTTPError as e:
        raise Clarify(f"외부 서비스 응답 오류 ({e.code}). 연결과 API 설정을 확인하세요.") from None
    except (OSError, ValueError):
        raise Clarify("외부 서비스에 연결하지 못했습니다. 잠시 후 다시 시도해 주세요.") from None


_charge=ContextVar("pcinsight_usage",default=None)


@contextmanager
def measure(callback,budget,*,unlimited=False):
    mark=_charge.set((callback,budget,unlimited))
    try:
        yield
    finally:
        _charge.reset(mark)


def responses(body,key):
    meter=_charge.get()
    if meter is None:
        raise Clarify("AI 토큰 사용량을 확인할 수 없습니다.")
    callback,budget,unlimited=meter
    with budget.request(body,unlimited=unlimited) as (payload,settle):
        reply=json.loads(request("https://api.openai.com/v1/responses",payload,key))
        # Account before parsing: unusable answers can still incur usage.
        usage=reply.get("usage") or {}
        total=int(usage.get("total_tokens") or (usage.get("input_tokens",0)+usage.get("output_tokens",0)))
        if total<=0:
            raise Clarify("API 응답에 유효한 토큰 사용량이 없습니다. 사용량을 확인하세요.")
        reply["usage"]={**usage,"total_tokens":total}
        settle(total)
    callback(total)
    return reply


def ecb_rates():
    data=request("https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml")
    root=ET.fromstring(data)
    day=next(n for n in root.iter() if n.get("time"))
    values={n.get("currency"):Decimal(n.get("rate")) for n in day if n.get("rate")}
    values["EUR"]=Decimal(1)
    return {u:{"rate":format(values["KRW"]/values[u],".8f"),"date":day.get("time"),"source":"ECB"}
            for u in CURRENCIES if u!="KRW" and u in values}


_active_keys=ContextVar("workspace_keys",default=None)


@contextmanager
def use_keys(provider):
    token=_active_keys.set(provider)
    try:
        yield
    finally:
        _active_keys.reset(token)


def api_key():
    # Web workspaces never inherit the host environment or desktop app's API key.
    keys=_active_keys.get()
    return keys.get() if keys is not None else ""


def configure_key(value):
    if value and not re.fullmatch(r"[\w.\-]{16,512}",value,flags=re.ASCII):
        raise Clarify("API 키 형식을 확인해 주세요.")
    keys=_active_keys.get()
    if keys is None:
        raise Clarify("브라우저에서 다시 연결하세요.")
    keys.set(value)


def browser_link(url):
    if not validate_source(url):
        raise Clarify("유효한 HTTPS 링크를 찾을 수 없습니다.")
    return {"openUrl":url}


def validate_source(url):
    p=urlsplit(url)
    return p.scheme=="https" and p.hostname and "." in p.hostname and not p.username and not re.search(r"[\s\\]",url)


def detect():
    """Only requested on the My PC page. No computer ID, files or user names."""
    cmd=r"""
    $ErrorActionPreference='SilentlyContinue'
    [Console]::OutputEncoding=[System.Text.Encoding]::UTF8
    $c=(Get-CimInstance Win32_Processor | Select-Object -First 1 -ExpandProperty Name)
    $b=(Get-CimInstance Win32_BaseBoard | Select-Object -First 1)
    $g=(Get-CimInstance Win32_VideoController | Select-Object -ExpandProperty Name)
    $m=(Get-CimInstance Win32_PhysicalMemory | Select-Object -First 1 -ExpandProperty PartNumber)
    @{cpu=$c;board=($b.Manufacturer+' '+$b.Product);gpu=@($g);ram=$m}|ConvertTo-Json -Compress
    """
    path=os.path.join(os.environ.get("SystemRoot",r"C:\Windows"),"System32","WindowsPowerShell","v1.0","powershell.exe")
    try:
        output=subprocess.run([path,"-NoProfile","-NonInteractive","-Command",cmd],capture_output=True,
                              timeout=20,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
        items=json.loads(output.stdout.decode("utf-8-sig"))
    except Exception:
        raise Clarify("Windows에서 사양을 읽지 못했습니다. 직접 입력할 수 있습니다.") from None
    results=[]
    for k,v in items.items():
        for name in (v if isinstance(v,list) else [v]):
            name=(name or "").strip()
            if not name:
                continue
            if k=="cpu":
                name=re.split(r"\s+(?:\d+-Core|@|with Radeon|Processor)",name,flags=re.I)[0]
                name=re.sub(r"^\d+th Gen ","",name)
            if k=="board":
                name=re.sub(r"\s*\(MS-\w+\)","",name)
                name=re.sub(r"Micro-Star International Co\.,?\s*Ltd\.?","MSI",name,flags=re.I)
                name=re.sub(r"ASUSTeK COMPUTER INC\.?","ASUS",name,flags=re.I)
                name=re.sub(r"Gigabyte Technology Co\.,?\s*Ltd\.?","GIGABYTE",name,flags=re.I)
            results.append({"kind":k,"name":name.strip()})
    return results
