"""Allow `python -m harmony` to start the server."""

from .server.app import run

if __name__ == "__main__":
    run()
