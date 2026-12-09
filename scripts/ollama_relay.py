#!/usr/bin/env python3
"""Temporary TCP relay: WSL gateway IP -> Ollama on Windows loopback (not persistent)."""
import socket
import sys
import threading

LISTEN = (sys.argv[1], 11435)
TARGET = ("127.0.0.1", 11434)


def pipe(src, dst):
    try:
        while True:
            data = src.recv(65536)
            if not data:
                break
            dst.sendall(data)
    except OSError:
        pass
    finally:
        for s in (src, dst):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def handle(client):
    upstream = socket.create_connection(TARGET)
    threading.Thread(target=pipe, args=(client, upstream), daemon=True).start()
    threading.Thread(target=pipe, args=(upstream, client), daemon=True).start()


srv = socket.socket()
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(LISTEN)
srv.listen(64)
while True:
    c, _ = srv.accept()
    handle(c)
