"""Lets hooks and MCP tools notice that no companion is running, so they never stall the desktop."""
import json
import os
from pathlib import Path
import socket

FILE='companion.json'


def announce(directory,port):
    from companion.question_bridge import save
    save(Path(directory)/FILE,{'port':port,'pid':os.getpid()})


def alive(directory):
    try:
        port=json.loads((Path(directory)/FILE).read_text())['port']
        with socket.create_connection(('127.0.0.1',port),timeout=.3):return True
    except (OSError,ValueError,KeyError,TypeError):return False
