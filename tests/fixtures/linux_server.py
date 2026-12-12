"""Single-port Linux game fixture. All traffic stays on loopback."""

import socket
import sys


def main(port: int) -> None:
    occupied = True
    join_on_save = False
    saves = 0
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("127.0.0.1", port))
        print("ready", flush=True)
        while True:
            command, source = sock.recvfrom(128)
            if command == b"players":
                reply = b"1" if occupied else b"0"
            elif command == b"list":
                reply = b"player" if occupied else b"empty"
            elif command in {b"leave", b"return-on-save"}:
                occupied = False
                join_on_save = command == b"return-on-save"
                reply = b"ok"
            elif command == b"save":
                saves += 1
                if join_on_save:
                    occupied = True
                reply = b"saved"
            elif command == b"saves":
                reply = str(saves).encode()
            else:
                continue
            sock.sendto(reply, source)


if __name__ == "__main__":
    main(int(sys.argv[1]))
