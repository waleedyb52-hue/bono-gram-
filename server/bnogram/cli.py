"""Owner's tools.  python -m bnogram.cli make-owner you@example.com   |   python -m bnogram.cli init-db"""
import argparse
import getpass
import sys

from sqlalchemy import select
from . import db as T
from . import security
from .config import settings


def main(argv=None):
    ap = argparse.ArgumentParser(prog="bnogram"); sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init-db")
    m = sub.add_parser("make-owner"); m.add_argument("email")
    a = ap.parse_args(argv); s = settings(); _, Session = T.init(s.database_url)
    if a.cmd == "init-db":
        print("database ready"); return 0
    email = security.norm_email(a.email)
    with Session() as d:
        u = d.scalar(select(T.User).where(T.User.email == email))
        if not u:
            pw = getpass.getpass("password for the new owner account: ")
            if (why := security.password_problem(pw, email)):
                print("password rejected:", why); return 1
            u = T.User(email=email, pw=security.hash_pw(pw)); d.add(u)
        u.role = "admin"; d.add(T.Audit(actor=None, action="owner.make", target=email, detail={})); d.commit()
    print(email, "is now the owner"); return 0


if __name__ == "__main__":
    sys.exit(main())
