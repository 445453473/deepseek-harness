import importlib.util, sys
from pathlib import Path

def _load():
    spec=importlib.util.spec_from_file_location("m", Path(__file__).with_name("tool-common-access-audit.py"))
    m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m

def test_init_and_append(tmp_path):
    m=_load(); old=sys.argv
    try:
        sys.argv=["x","--module-dir",str(tmp_path),"--init"]; assert m.main()==0
        f=tmp_path/"runtime"/"access_audit.jsonl"; assert not f.exists()
        sys.argv=["x","--module-dir",str(tmp_path),"--append","--scope","git","--path",".","--purpose","t","--impact","r"]; assert m.main()==0
        assert f.is_file() and "git" in f.read_text(encoding="utf-8")
    finally: sys.argv=old
