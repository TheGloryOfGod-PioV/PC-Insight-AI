"""Daily API usage for a local web server or an isolated remote workspace."""
from contextlib import contextmanager, ExitStack
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
from secrets import token_hex
from threading import Lock

from .money import Clarify

KST=timezone(timedelta(hours=9))
LIMIT=65_000
UNAVAILABLE="토큰 기록을 열 수 없습니다. 서버의 데이터 폴더 권한을 확인하세요."
BUSY="이 PC에서 다른 AI 요청을 처리 중입니다. 완료 후 다시 시도하세요."


def budgeted_payload(body,remaining):
    """Limit output before calling the API. Only reported usage is charged."""
    if remaining<=0:
        raise Clarify("오늘 이 PC의 AI 토큰을 모두 사용했습니다. 한국 시간 자정에 초기화됩니다. 설정에서 토큰 사용량 무제한을 켤 수 있습니다.")
    # Allow for prompt framing, image processing, and web context. Tool usage
    # is only known after the response and can be larger than this allowance.
    data=body.get("input","")
    reserve=256+len(body.get("instructions","").encode("utf-8"))
    reserve+=len(data.encode("utf-8")) if isinstance(data,str) else 4096
    if body.get("tools"):
        reserve+=16_000
    allowed=min(body["max_output_tokens"],remaining-reserve)
    if allowed<128:
        raise Clarify(f"오늘 남은 {remaining:,}토큰으로는 이 요청을 처리하기 어렵습니다. 요청을 줄이거나 설정에서 토큰 사용량 무제한을 켜세요.")
    return {**body,"max_output_tokens":allowed}


class TokenBudget:
    def __init__(self,directory=None):
        self.directory=Path(directory) if directory else None
        self.lock=Lock()
        self.used={}

    def _now(self):
        return datetime.now(KST)

    def _folder(self,day):
        folder=self.directory/day
        if os.name=="nt":
            from .portable import _windows_io_name
            # The per-request file is 32 hex digits plus the .tok suffix.
            folder=Path(_windows_io_name(os.path.abspath(folder),reserve=37))
        for target in (folder.parent.parent,folder.parent,folder):
            if target.is_symlink() or target.is_junction():
                raise OSError
        return folder

    def _total(self,day):
        if not self.directory:
            return self.used.get(day,0)
        folder=self._folder(day)
        if not folder.exists():
            return 0
        total=0
        for path in folder.iterdir():
            if path.suffix!=".tok":
                continue
            if path.is_symlink() or path.stat().st_nlink!=1:
                raise OSError
            with path.open("rb") as stream:
                raw=stream.read(16)
            if raw:
                if not raw.isdigit() or len(raw)>=16:
                    raise OSError
                total+=int(raw)
        return total

    def status(self):
        now=self._now()
        day=now.date().isoformat()
        midnight=now.replace(hour=0,minute=0,second=0,microsecond=0)+timedelta(days=1)
        status=dict(day=day,limit=LIMIT,resetIn=int((midnight-now).total_seconds())+1)
        try:
            used=self._total(day)
            return dict(status,remaining=max(0,LIMIT-used),used=used)
        except OSError:
            return dict(status,remaining=0,error=UNAVAILABLE)

    @contextmanager
    def request(self,body,*,unlimited=False):
        """Serialize the budget check and settlement, including across sessions."""
        with ExitStack() as stack:
            if not self.lock.acquire(blocking=False):
                raise Clarify(BUSY)
            stack.callback(self.lock.release)
            day=self._now().date().isoformat()
            record=None
            try:
                if self.directory:
                    folder=self._folder(day)
                    folder.mkdir(parents=True,exist_ok=True)
                    gate=folder/"gate"
                    try:
                        with gate.open("xb"):
                            pass
                    except FileExistsError:
                        if gate.is_symlink() or gate.stat().st_nlink!=1:
                            raise OSError
                    # A read handle works even when a different account created
                    # the file. Closing it releases the lock on exit or a crash.
                    handle=stack.enter_context(gate.open("rb"))
                    try:
                        if os.name=="nt":
                            import msvcrt
                            msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
                        else:
                            import fcntl
                            fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
                    except OSError as e:
                        raise Clarify(BUSY) from e
                # Opting out lifts only this app's daily limit. Keep the normal
                # per-request output settings and always record real usage.
                payload=body if unlimited is True else budgeted_payload(body,LIMIT-self._total(day))
                if self.directory:
                    # Verify write access before any paid call. Only the
                    # reported integer is stored, never the prompt or key.
                    record=stack.enter_context((folder/(token_hex(16)+".tok")).open("xb"))
            except OSError as e:
                raise Clarify(UNAVAILABLE) from e

            def settle(tokens):
                if record is None:
                    self.used[day]=self.used.get(day,0)+tokens
                    return
                try:
                    record.write(str(tokens).encode("ascii"))
                    record.flush()
                    os.fsync(record.fileno())
                except OSError as e:
                    raise Clarify(UNAVAILABLE) from e

            yield payload,settle
