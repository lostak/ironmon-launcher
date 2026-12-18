"""Keeps the test run the same on every PC: no internet, and text that survives a Windows console (pc-setup#25).

The release builder runs   python tests\\run_tests.py --fast   with its output going to a pipe. On Dec 16 2026 that run
failed on a dropped connection in one test and on a "·" in a text check, so no build went out. Two things make the
run hermetic:

- offline(): every socket that isn't this machine (127.0.0.0/8, ::1, localhost, a local pipe) is refused at once
  with OfflineError, and no proxy is used (one on this PC would carry requests out past that check), so a test that forgot to fake GitHub fails the same way on every run instead of hanging or
  passing only while the network is up. The launcher's own server and node/Chromium on 127.0.0.1 keep working.
  OfflineError is an OSError, so the launcher's code sees what it would see with the network unplugged.
- safe_console(): stdout and stderr write what their code page can't hold as \\u escapes instead of raising
  UnicodeEncodeError (a Windows console or a pipe is cp1252 unless told otherwise), and child Pythons print UTF-8,
  which is how the tests read them back.

Run another test command under the same rules:   python tests/hermetic.py -m unittest discover -s tests
"""
import ipaddress
import os
import runpy
import socket
import sys

# Says what happened without words like "timed out" or "connection reset": the builder retries a run whose output
# looks like a network hiccup, and this is a bug in a test, not a hiccup.
WHY = "tests run offline: {} is not this computer (fake the request instead)"

_real = {}


class OfflineError(OSError):
    """A test tried to reach a computer other than this one."""


def is_local(host):
    if host is None:
        return True
    if isinstance(host, bytes):
        host = host.decode("ascii", "replace")
    host = str(host).strip("[]").lower()
    if host in ("", "localhost", "localhost.", "ip6-localhost"):   # "" is bind()'s "any", never a connect target
        return True
    try:
        ip = ipaddress.ip_address(host.split("%")[0])
    except ValueError:
        return False   # a name: only localhost resolves without a DNS server
    return ip.is_loopback or ip.is_unspecified or (ip.version == 6 and ip.ipv4_mapped is not None
                                                   and ip.ipv4_mapped.is_loopback)


def _check(address):
    if isinstance(address, (str, bytes)):   # AF_UNIX path or a Windows pipe: on this machine
        return
    if isinstance(address, tuple) and address and not is_local(address[0]):
        raise OfflineError(WHY.format(f"{address[0]}:{address[1]}" if len(address) > 1 else address[0]))


def offline():
    """Refuses every connection that leaves this computer, for the rest of this process. Safe to call twice."""
    if _real:
        return
    import urllib.request
    _real.update(connect=socket.socket.connect, connect_ex=socket.socket.connect_ex,
                 getaddrinfo=socket.getaddrinfo, create_connection=socket.create_connection,
                 getproxies=urllib.request.getproxies)
    # no proxy either: a proxy on this PC (an env variable, or Windows' Internet settings, which urllib also reads)
    # would carry a request out past the check below. Child processes (node, Chromium, Python) get none too.
    for k in [k for k in os.environ if k.lower() in ("http_proxy", "https_proxy", "all_proxy", "ftp_proxy")]:
        _real.setdefault("env", {})[k] = os.environ.pop(k)
    urllib.request.getproxies = lambda: {}
    urllib.request.install_opener(None)   # an opener built earlier still has the old proxies

    def connect(self, address):
        _check(address)
        return _real["connect"](self, address)

    def connect_ex(self, address):
        _check(address)
        return _real["connect_ex"](self, address)

    def getaddrinfo(host, *a, **k):
        if not is_local(host):
            raise OfflineError(WHY.format(host if isinstance(host, str) else repr(host)))
        return _real["getaddrinfo"](host, *a, **k)

    def create_connection(address, *a, **k):
        _check(address)
        return _real["create_connection"](address, *a, **k)

    socket.socket.connect, socket.socket.connect_ex = connect, connect_ex
    socket.getaddrinfo, socket.create_connection = getaddrinfo, create_connection


def online():
    """Undoes offline() (only the tests of offline() itself need this)."""
    if _real:
        import urllib.request
        socket.socket.connect, socket.socket.connect_ex = _real["connect"], _real["connect_ex"]
        socket.getaddrinfo, socket.create_connection = _real["getaddrinfo"], _real["create_connection"]
        urllib.request.getproxies = _real["getproxies"]
        urllib.request.install_opener(None)
        os.environ.update(_real.get("env", {}))
        _real.clear()


def safe_console(*streams):
    """Text the console can't show comes out as \\u escapes instead of stopping the run with UnicodeEncodeError.
    Child Pythons (the stats module's tests, the launcher in a subprocess) print UTF-8, which is how the tests read
    their output."""
    for s in streams or (sys.stdout, sys.stderr):
        try:
            s.reconfigure(errors="backslashreplace")
        except (AttributeError, ValueError):
            pass   # not a TextIOWrapper (a test runner's capture): it has no code page to trip on
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")


def main(argv):
    """python tests/hermetic.py -m <module> [args]  or  python tests/hermetic.py <script> [args]: runs it offline
    with a safe console. The script's own folder (or the current one for -m) comes first on sys.path, as usual."""
    safe_console()
    offline()
    if len(argv) >= 2 and argv[0] == "-m":
        sys.argv = [argv[1], *argv[2:]]
        sys.path[0] = os.getcwd()
        runpy.run_module(argv[1], run_name="__main__", alter_sys=True)
    elif argv:
        sys.argv = list(argv)
        sys.path[0] = os.path.dirname(os.path.abspath(argv[0]))
        runpy.run_path(argv[0], run_name="__main__")
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
