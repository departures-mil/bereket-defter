"""İki cihazın kayıtları gerçek HTTP üzerinden, yalnız loopback üzerinde birleşir."""
import json
from urllib.request import Request, urlopen

from db import DB
from lan import LanServer
from sync import SyncEngine, enc


def test_lan_single_letter_and_pending_after_restart(tmp_path, monkeypatch):
    import lan

    bind = lan.ThreadingHTTPServer
    monkeypatch.setattr(lan, "ThreadingHTTPServer", lambda addr, handler: bind(("127.0.0.1", 0), handler))
    db = DB(str(tmp_path / "test.db"))
    pid = db.add_person("Ada")
    uid = db.person(pid)["uid"]
    engine = SyncEngine(str(tmp_path), db.path)
    server = LanServer(engine)
    key = server.code()
    assert server.start()

    def exchange(docs):
        url = f"http://127.0.0.1:{server.httpd.server_port}/bereket/lan/sync"
        req = Request(url, json.dumps({"key": key, "docs": docs}).encode(), {"Content-Type": "application/json"})
        with urlopen(req, timeout=5) as res:
            return json.load(res)["docs"]["persons"][0]

    try:
        old = exchange({})
        assert old["name"] == enc("Ada")
        new = dict(old, name=enc("Ayda"), m=enc(int(old["m"]["integerValue"]) + 1))
        assert exchange({"persons": [new]})["name"] == enc("Ayda")
        db.con.close()
        db = DB(str(tmp_path / "test.db"))
        assert db.person(pid)["dirty"] == 1
        db.con.execute("UPDATE persons SET dirty=0 WHERE uid=?", (uid,))
        db.con.commit()
        assert exchange({"persons": [old]})["name"] == enc("Ayda")
    finally:
        server.httpd.shutdown()
        server.httpd.server_close()
        engine.stop()
        engine._thread.join(5)
        db.con.close()
