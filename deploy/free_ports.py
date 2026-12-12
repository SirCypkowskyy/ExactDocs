"""Free TCP ports on 127.0.0.1 for the test-server scripts' ``docker run -p`` (#817).

    free_ports.py [count]   <count> (default 1) distinct free ports, one per line

The scripts pass these as ``-p 127.0.0.1:<port>:<container port>`` instead of leaving the choice
to Docker (``-p 127.0.0.1::<container port>``). Docker 28.0, on GitHub's ubuntu-24.04 image, offers
the first ports of its range for that address even when containers already publish them on
0.0.0.0, and gives up after 10 tries; the Python integration job's service containers hold more
than that. Stdlib only.

shortcut: the ports are free when printed, not reserved; another process could take one before
`docker run` binds it. Fine for one CI job; reserve them (or move to Docker 28.3+) if that bites.
"""

import socket
import sys

if __name__ == "__main__":
    sockets = [socket.socket() for _ in range(int(sys.argv[1]) if len(sys.argv) > 1 else 1)]
    for s in sockets:  # all held open at once, so the ports differ
        s.bind(("127.0.0.1", 0))
    print(*(s.getsockname()[1] for s in sockets), sep="\n")
