#
# Aether-gate — same-host stream-destination tests (no hardware, no AE; one loopback UDP socket).
# Copyright (C) 2026 Nigel Fenton (G0JKN). GPL-3.0-or-later.
#
"""With AetherSDR and the gate on ONE PC, a UDP packet "from AE's IP address" can
be the gate's own discovery broadcast coming straight back. Taking it as AE's
prime pointed the stream at the gate itself: AE connected and showed 0 FPS
(seen 2026-12-22 on Windows). On the same host the port AE announces with
`client udpport` is the only trustworthy source.

  1. `client udpport` replaces a wrongly captured destination on the same host
  2. on two hosts an already captured prime is still kept (unchanged behaviour)
  3. prime_loop ignores a same-host packet, and still captures one when the
     peer is another host (the positive control: the packets did arrive)

Test 3 binds a loopback UDP socket on a free port (prime_loop also tries
127.0.0.1:4991 and carries on if it is taken).

Run:  python -m aether_gate.tests.test_same_host_udp
"""
import socket
import sys
import threading
import time


class _Conn:
    def __init__(self):
        self.out = bytearray()

    def sendall(self, b):
        self.out += b


def _bare_radio(ip, peer):
    from aether_gate.core.engine import Radio
    r = Radio.__new__(Radio)
    r.send_lock = threading.Lock()
    r.ip = ip
    r.ae_peer_ip = peer
    r.vita_dest = None
    r.dax_tx_stream_id = None
    r.run = True
    return r


def test_udpport_wins_on_same_host():
    r = _bare_radio("192.168.0.36", "192.168.0.36")
    r.vita_dest = ("192.168.0.36", 4992)          # the gate's own port, captured in error
    conn = _Conn()
    r.on_line(conn, "C22|client udpport 61026")
    assert r.vita_dest == ("192.168.0.36", 61026), r.vita_dest
    assert conn.out.startswith(b"R22|0|"), bytes(conn.out)
    print("ok  same-host: client udpport replaces a self-captured destination")


def test_udpport_keeps_prime_on_two_hosts():
    r = _bare_radio("192.168.0.36", "192.168.0.50")
    r.vita_dest = ("192.168.0.50", 50123)         # a real prime from the other host
    r.on_line(_Conn(), "C22|client udpport 61026")
    assert r.vita_dest == ("192.168.0.50", 50123), r.vita_dest
    r.vita_dest = None                            # and with no prime yet, udpport seeds it
    r.on_line(_Conn(), "C23|client udpport 61026")
    assert r.vita_dest == ("192.168.0.50", 61026), r.vita_dest
    print("ok  two hosts: a captured prime is kept; udpport seeds when there is none")


def _free_udp_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def test_prime_loop_ignores_same_host_packet():
    r = _bare_radio("127.0.0.1", "127.0.0.1")
    r.port = _free_udp_port()
    t = threading.Thread(target=r.prime_loop, daemon=True)
    t.start()
    c = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    c.bind(("127.0.0.1", 0))
    try:
        end = time.monotonic() + 1.0
        while time.monotonic() < end:             # same host: must never be taken
            c.sendto(b"prime", ("127.0.0.1", r.port))
            time.sleep(0.05)
        assert r.vita_dest is None, r.vita_dest
        # Positive control: the same packets, now with the gate believing it is
        # on another host, ARE captured. Without this the assert above could
        # pass simply because nothing was received.
        r.ip = "192.0.2.1"
        end = time.monotonic() + 3.0
        while r.vita_dest is None and time.monotonic() < end:
            c.sendto(b"prime", ("127.0.0.1", r.port))
            time.sleep(0.05)
        assert r.vita_dest == c.getsockname(), r.vita_dest
    finally:
        r.run = False
        c.close()
        t.join(2.0)
    print("ok  prime loop: same-host packet ignored; other-host packet captured")


def main():
    for t in (test_udpport_wins_on_same_host, test_udpport_keeps_prime_on_two_hosts,
              test_prime_loop_ignores_same_host_packet):
        try:
            t()
        except AssertionError as e:
            print(f"FAIL {t.__name__}: {e}")
            sys.exit(1)
    print("\nall same-host udp tests passed")


if __name__ == "__main__":
    main()
