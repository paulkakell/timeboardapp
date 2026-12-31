from __future__ import annotations

import argparse
import getpass
import sys
import warnings
from pathlib import Path

from sqlalchemy.orm import Session

from .auth import hash_password
from .config import get_settings
from .crud import create_user, get_user_by_username
from .db import SessionLocal
from .validation import run_admin_validation


def _reset_admin_password(db: Session, *, username: str, new_password: str) -> None:
    user = get_user_by_username(db, username)
    if user:
        user.hashed_password = hash_password(new_password)
        # Safety: ensure the recovered account is actually an admin.
        user.is_admin = True
        db.add(user)
        db.commit()
        return

    create_user(db, username=username, password=new_password, is_admin=True)


def _read_new_password(*, from_stdin: bool) -> str:
    """Never echo the operator's password or accept it as a command argument."""
    if from_stdin:
        if sys.stdin.isatty():
            raise ValueError("Use the hidden password prompts when entering a password at a terminal.")
        # Read a single, bounded line from a pipe or private file. Keep intentional spaces.
        password = sys.stdin.read(1027).removesuffix("\n").removesuffix("\r")
    else:
        if not sys.stdin.isatty():
            raise ValueError("Run in a terminal or provide a protected input stream with --password-stdin.")
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            password = getpass.getpass("New administrator password: ")
            if password != getpass.getpass("Confirm administrator password: "):
                raise ValueError("Passwords do not match.")
    if "\n" in password or "\r" in password or len(password) < 8 or len(password.encode("utf-8")) > 1024:
        raise ValueError("Use one line of at least 8 characters and at most 1024 UTF-8 bytes.")
    return password


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="timeboardapp")
    sub = parser.add_subparsers(dest="command", required=True)

    p_reset = sub.add_parser(
        "reset-admin",
        help="Set a new admin password using hidden prompts or protected input.",
        allow_abbrev=False,
    )
    p_reset.add_argument(
        "--username",
        default="admin",
        help="Admin username to reset (default: admin)",
    )
    p_reset.add_argument(
        "--password-stdin",
        action="store_true",
        help="Read the new password from a protected pipe or file for unattended recovery.",
    )

    p_validate = sub.add_parser(
        "validate",
        help="Run full feature and security validation and print a pasteable log.",
    )
    p_validate.add_argument(
        "--base-url",
        default=None,
        help="Loopback base URL for live HTTP checks, for example http://127.0.0.1:8888.",
    )
    p_validate.add_argument(
        "--output",
        default=None,
        help="Optional path for the output log file. The default writes under the validation log directory.",
    )
    p_validate.add_argument(
        "--no-write-log",
        action="store_true",
        help="Print the report without writing the default validation log file.",
    )

    arguments = sys.argv[1:] if argv is None else argv
    # argparse echoes unrecognized arguments. Reject the old options without
    # repeating any password that may have been supplied by an older script.
    if any(arg.partition("=")[0] in {"--password", "--print"} for arg in arguments):
        p_reset.error("Use the hidden prompts or --password-stdin for administrator recovery.")
    args = parser.parse_args(arguments)

    if args.command == "reset-admin":
        try:
            new_password = _read_new_password(from_stdin=args.password_stdin)
        except (EOFError, OSError, UnicodeError, getpass.GetPassWarning):
            p_reset.error("Unable to read the password securely.")
        except ValueError as error:
            p_reset.error(str(error))
        with SessionLocal() as db:
            _reset_admin_password(db, username=args.username, new_password=new_password)
        print("Administrator password updated.")
        return

    if args.command == "validate":
        settings = get_settings()
        base_url = args.base_url or f"http://127.0.0.1:{int(settings.app.port)}"
        output_path = Path(args.output).expanduser() if args.output else None
        output_is_file = bool(output_path and output_path.suffix)
        log_dir = None if output_is_file else output_path

        with SessionLocal() as db:
            report = run_admin_validation(
                db,
                actor="cli",
                base_url=base_url,
                log_dir=log_dir,
                write_log=(not bool(args.no_write_log) and not output_is_file),
            )

        if output_path and output_is_file:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            report.log_path = str(output_path)
            text = report.to_text()
            output_path.write_text(text, encoding="utf-8")
        else:
            text = report.to_text()
        print(text, end="")
        sys.exit(1 if report.has_failures else 0)

    parser.print_help()
    sys.exit(2)


if __name__ == "__main__":
    main()
