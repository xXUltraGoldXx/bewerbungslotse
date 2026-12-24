"""Command line entry point."""
import argparse
import getpass
import os
import sys

from cryptography.fernet import Fernet

from . import __version__


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="bewerbungslotse", description="Self-hosted job application assistant.")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--data", help="data directory (default: $BL_DATA_DIR or ~/.local/share/bewerbungslotse)")
    sub = parser.add_subparsers(dest="cmd")
    serve = sub.add_parser("serve", help="start the web interface (default)")
    serve.add_argument("--host", default=os.environ.get("BL_HOST", "127.0.0.1"))
    serve.add_argument("--port", type=int, default=int(os.environ.get("BL_PORT", "8484")))
    sub.add_parser("search", help="run the job search once")
    sub.add_parser("inbox", help="read the inbox once")
    sub.add_parser("set-password", help="set or reset the interface password")
    sub.add_parser("demo", help="fill an empty database with example data")
    sub.add_parser("genkey", help="print a new key for BL_SECRET_KEY")
    args = parser.parse_args(argv)

    if args.cmd == "genkey":
        print(Fernet.generate_key().decode())
        return 0

    from .store import Store
    store = Store(args.data)

    if args.cmd == "set-password":
        from .web import set_password_cli
        password = os.environ.get("BL_PASSWORD") or getpass.getpass("New password: ")
        if len(password) < 10:
            print("Password too short (at least 10 characters).", file=sys.stderr)
            return 1
        set_password_cli(store, password)
        print("Password set.")
        return 0
    if args.cmd == "demo":
        from .demo import fill
        print("Example data written." if fill(store) else "Database is not empty, nothing changed.")
        return 0
    if args.cmd in ("search", "inbox"):
        from . import runner
        from .mailer import MailError
        try:
            print(runner.run_search(store) if args.cmd == "search" else runner.run_inbox(store))
        except (runner.Busy, MailError) as e:
            print(e, file=sys.stderr)
            return 1
        return 0

    from waitress import serve as run
    from . import runner
    from .web import create_app
    host = getattr(args, "host", os.environ.get("BL_HOST", "127.0.0.1"))
    port = getattr(args, "port", int(os.environ.get("BL_PORT", "8484")))
    app = create_app(store)
    runner.start_background(store)
    if host not in ("127.0.0.1", "localhost", "::1"):
        print(f"Note: listening on {host}. Put a TLS reverse proxy in front before exposing this to a network.",
              file=sys.stderr)
    print(f"Bewerbungslotse {__version__} on http://{host}:{port}  (data: {store.dir})")
    run(app, host=host, port=port, threads=6, ident=None)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
