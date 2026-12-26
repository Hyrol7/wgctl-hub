"""Live data: the agent's one-second stream of counters and the panel's server-sent events."""
import http.client
import json
import socket
import time

from conftest import Agent, Client


def lines(sock, n):
    f = sock.makefile("rb")
    return [json.loads(f.readline()) for _ in range(n)]


def test_agent_stream_has_only_names_and_numbers(hub_en):
    hub_en.run("add", "phone")
    hub_en.set_online("phone")
    pub = hub_en.state()["clients"]["phone"]["pubkey"]
    a = Agent(hub_en)
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as c:
            c.settimeout(10)
            c.connect(a.sock)
            c.sendall(b'{"argv": ["live"]}')
            c.shutdown(socket.SHUT_WR)
            one, two = lines(c, 2)
        assert one["p"]["c/phone"][1:] == [1000, 2000] and one["wg"] is True and two["t"] > one["t"]
        assert pub not in json.dumps(one) and "psk" not in json.dumps(one) and one["e"]["c/phone"].startswith("176.122")
        assert a.call(["live", "--json"])["rc"] == 126, "no options"
        time.sleep(1.5)
        assert "error" not in a.journal()
    finally:
        a.stop()


def events(c, seconds, want=None):
    """What an open page receives."""
    h = http.client.HTTPConnection("127.0.0.1", c.p.port, timeout=seconds)
    h.request("GET", "/api/live", headers={"X-Forwarded-For": c.ip, "Cookie": c.cookie})
    r, out = h.getresponse(), []
    assert r.status == 200 and r.getheader("Content-Type").startswith("text/event-stream")
    until = time.time() + seconds
    try:
        while time.time() < until:
            line = r.readline().decode()
            if not line:
                break
            if line.startswith(("data:", "event:")):
                k, v = line.split(":", 1)
                out.append(json.loads(v) if k == "data" else v.strip())
                if want and want(out):
                    break
    except TimeoutError:
        pass
    h.close()
    return out


def test_page_gets_changes_only(panel, hub_en):
    c = Client(panel)
    assert c.req("GET", "/api/live")[0] in (302, 303), "only for a signed-in admin"
    c.login()
    hub_en.set_online("phone")
    out = events(c, 8, lambda o: any("p" in x for x in o if isinstance(x, dict)))
    first = [x for x in out if "p" in x][0]
    assert first["p"]["c/phone"][:3] == [1, 1000, 2000] and first["v"] and "176.122" not in json.dumps(out)
    out = events(c, 4)
    assert len([x for x in out if x.get("p")]) == 1, "nothing changed: nothing is sent"


def test_new_version_after_a_change(panel, hub_en):
    c = Client(panel)
    c.login()
    state = {"done": False}

    def want(o):
        v = [x["v"] for x in o if isinstance(x, dict) and "v" in x]
        if v and not state["done"]:
            state["done"] = True
            hub_en.run("set", "phone", "--note", "changed")
        return len(v) > 1
    vs = [x["v"] for x in events(c, 15, want) if isinstance(x, dict) and "v" in x]
    assert len(vs) == 2 and vs[0] != vs[1]


def test_stream_ends_with_the_session(panel):
    c = Client(panel)
    c.login()
    csrf = c.csrf(c.req("GET", "/")[2])

    def want(o):
        if len(o) == 1:
            other = Client(panel)
            other.cookie = c.cookie
            other.req("POST", "/logout", {"csrf": csrf})
        return "bye" in o
    assert "bye" in events(c, 15, want)
