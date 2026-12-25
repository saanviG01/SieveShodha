from getpass import getpass

from .auth import Register, hasher, save
from .db import Session, User, log


def main():
    data = Register(
        name=input("Full name: "),
        email=input("Email: "),
        password=getpass("Password (10–128 characters): "),
    )
    if data.password != getpass("Confirm password: "):
        raise SystemExit("Passwords differ")
    with Session() as s:
        if s.query(User).filter_by(email=data.email.lower()).first():
            raise SystemExit("Email already registered")
        u = User(
            name=data.name,
            email=data.email.lower(),
            password=hasher.hash(data.password),
            admin=True,
        )
        s.add(u)
        s.flush()
        log(s, u, "Administrator created")
        save(s)


if __name__ == "__main__":
    main()
