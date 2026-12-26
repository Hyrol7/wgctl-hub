"""The history database: the tables of older versions are moved into the new ones, and an older wgctl can still write."""
import json
import sqlite3
import time

OLD = """
CREATE TABLE m (ts INTEGER NOT NULL, k TEXT NOT NULL, v REAL NOT NULL);
CREATE INDEX m_k_ts ON m(k, ts);
CREATE TABLE h (ts INTEGER NOT NULL, k TEXT NOT NULL, avg REAL, min REAL, max REAL, sum REAL, n INTEGER, PRIMARY KEY (k, ts));
CREATE TABLE last (k TEXT PRIMARY KEY, v REAL NOT NULL);
CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT NOT NULL);
CREATE TABLE visits (day TEXT NOT NULL, site TEXT NOT NULL, who TEXT NOT NULL, n INTEGER NOT NULL,
    denied INTEGER NOT NULL, bytes INTEGER NOT NULL, first INTEGER NOT NULL, last INTEGER NOT NULL, PRIMARY KEY (day, site, who));
CREATE INDEX visits_who ON visits(who, day);
"""


def test_old_file_is_upgraded(hub_en):
    hub = hub_en
    p = hub.root / "var/lib/wgctl/history.db"
    p.parent.mkdir(parents=True, exist_ok=True)
    for x in ("", "-wal", "-shm"):
        (p.parent / (p.name + x)).unlink(missing_ok=True)
    t = int(time.time()) // 60 * 60
    day = time.strftime("%Y-%m-%d")
    db = sqlite3.connect(p)
    db.executescript(OLD)
    db.executemany("INSERT INTO m VALUES (?, ?, ?)", [(t - i * 60, "rx:phone", 10.0) for i in range(5)] + [(t, "rx:phone", 10.0)])
    db.execute("INSERT INTO h VALUES (?, 'load', 1, 1, 1, 1, 1)", (t // 3600 * 3600 - 7200,))
    db.execute("INSERT INTO visits VALUES (?, 'nas', 'phone', 3, 1, 99, ?, ?)", (day, t, t))
    db.commit()
    db.close()
    h = json.loads(hub.run("history", "rx:phone,load", "--range", "24h").stdout)
    assert sum(v for _, v in h["series"]["rx:phone"]) == 50, "a doubled minute is kept once"
    assert json.loads(hub.run("history", "load", "--range", "7d").stdout)["series"]["load"]
    v = json.loads(hub.run("visits", "--site", "nas", "--json").stdout)["rows"]
    assert v[0]["n"] == 3 and v[0]["who"] == "phone"
    db = sqlite3.connect(p)
    assert db.execute("PRAGMA user_version").fetchone()[0] == 2
    assert not [r for r in db.execute("SELECT name FROM sqlite_master WHERE name LIKE '%_old'")]
    # every read goes by an index or the key itself
    for q in ("SELECT SUM(v) FROM m WHERE k = 'a' AND ts >= 5", "SELECT avg FROM h WHERE k = 'a' AND ts >= 5",
              "SELECT n FROM visits WHERE site = 'a' AND day >= 'b'", "SELECT n FROM visits WHERE who = 'a' AND day >= 'b'"):
        plan = " ".join(r[3] for r in db.execute("EXPLAIN QUERY PLAN " + q))
        assert "SEARCH" in plan and "SCAN" not in plan, (q, plan)
    # after a rollback the older version runs its own statements on the same file
    db.executescript(OLD.replace("CREATE TABLE", "CREATE TABLE IF NOT EXISTS").replace("CREATE INDEX", "CREATE INDEX IF NOT EXISTS"))
    db.execute("DELETE FROM m WHERE ts = ?", (t,))
    db.execute("INSERT INTO m (ts, k, v) VALUES (?, 'rx:phone', 1)", (t,))
    db.commit()
    db.close()
    hub.run("history", "rx:phone", "--range", "24h")
