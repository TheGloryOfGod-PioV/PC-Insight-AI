"""Run PC Insight AI in a browser with a Python web server."""
from pathlib import Path
import os
import sqlite3
import tempfile
import argparse
import sys

def working_database(directory):
    db=directory/"workspace.sqlite3"
    previous=directory/"pricing.sqlite3"
    if not db.exists() and previous.is_file() and not previous.is_symlink():
        with tempfile.TemporaryDirectory(dir=directory) as tmp:
            stage=Path(tmp)/"upgrade.db"
            src=sqlite3.connect(previous.as_uri()+"?mode=ro",uri=True)
            dst=sqlite3.connect(stage)
            try:
                src.backup(dst)
                if dst.execute("PRAGMA quick_check").fetchone()[0]!="ok":
                    raise RuntimeError("기존 DB 복사 확인 실패")
            finally:
                src.close()
                dst.close()
            stage.rename(db)
    return db


def parts_path():
    if getattr(sys,"frozen",False):
        external=Path(sys.executable).resolve().parent/"data"/"parts"
        if external.is_dir():
            return external
    return Path(__file__).resolve().parent/"data"/"parts"


def data_path():
    if os.name=="nt":
        return Path(os.environ["LOCALAPPDATA"])/"PCInsightAI-Web"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home()/".local/share"))/"pc-insight-ai-web"


def main():
    from waitress import create_server
    from pcinsight.webapp import WebApp
    from pcinsight.portable import LIMIT
    parser=argparse.ArgumentParser(description="PC Insight AI Web")
    parser.add_argument("--port",type=int,default=8765)
    parser.add_argument("--data-dir",type=Path,default=data_path())
    parser.add_argument("--origin",help="HTTPS site address behind a local reverse proxy. Disables host PC access.")
    parser.add_argument("--no-hardware",action="store_true",help="Never use host PC data")
    parser.add_argument("--open",action="store_true",help="Open the local site in the default browser")
    args=parser.parse_args()
    if not 1<=args.port<=65535:
        parser.error("포트는 1~65535 사이에서 지정하세요.")
    if args.origin and not args.origin.startswith("https://"):
        parser.error("공유 웹 주소는 https://로 시작해야 합니다.")
    origin=args.origin or f"http://127.0.0.1:{args.port}"
    app=WebApp(args.data_dir,origin,parts=parts_path(),local=not (args.origin or args.no_hardware))
    try:
        server=create_server(app,host="127.0.0.1",port=args.port,threads=8,max_request_body_size=LIMIT+1024,
                             max_request_header_size=16384,clear_untrusted_proxy_headers=False)
        print("PC Insight AI Web",origin,flush=True)
        if args.open and not args.origin:
            import webbrowser
            webbrowser.open(origin)
        try:
            server.run()
        finally:
            server.close()
    finally:
        app.close()


if __name__=="__main__":
    main()
