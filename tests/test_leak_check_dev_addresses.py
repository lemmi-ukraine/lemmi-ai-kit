"""The addresses of a development server that the leak check takes for no URL with a password, and
the passwords that look like one.

An `@` behind the path of an address, as in a bundler's `/@vite/client`, is where a password with a
`/` in it would end. So each harmless form stands here beside the password closest to it, which stays
refused. Both are tried on `leak_check.reasons`, without git and without the command;
`tests/test_team_project.py` holds the other forms, through `preflight`. The last tests are on a line
that is printed: it shows no user of such an address.
"""

from __future__ import annotations

import pytest

from lemmi_ai_kit.leak_check import HOLDS_A_URL, masked, places, reasons


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("ws://$HOST:$PORT/@vite/client", id="variables"),
        pytest.param("ws://$host:$port/@vite/client", id="variables in lower case"),
        pytest.param("ws://$host:$devPort?next=@a", id="variables in camel case"),
        pytest.param("ws://$host:$vite_port/@x", id="variables in snake case"),
        pytest.param("ws://${HOST}:$VITE_PORT/@vite/client", id="host in braces"),
        pytest.param("ws://$HOST:5173/@vite/client", id="variable host"),
        pytest.param("ws://[::1]:5173/@x", id="IPv6 address"),
        pytest.param("ws://[::1]/@x", id="IPv6 address with no port"),
        pytest.param("ws://[::]:5173/@x", id="IPv6 address of two colons"),
        pytest.param("ws://[2001:db8:0:0:0:0:0:1]/@x", id="IPv6 address in full"),
        pytest.param("ws://[fe80::1]:$PORT/@x", id="IPv6 address, variable port"),
        pytest.param("ws://[::ffff:127.0.0.1]:${PORT}/@x", id="IPv4 in IPv6"),
        pytest.param('{"hmr": "ws:\\/\\/[::1]:5173\\/@x"}', id="escaped slashes"),
        pytest.param(
            "mongodb://h1:27017,h2/app?appName=a@b", id="second host, no port"
        ),
        pytest.param(
            "mongodb://h1:27017,h2,h3:27018,h4/?replicaSet=rs0&appName=a@b",
            id="more hosts, no database",
        ),
    ],
)
def test_a_development_address_is_no_url_with_a_password(text: str) -> None:
    content = f"first line\n{text}\n".encode()
    assert (reasons(content), places(content)) == ({}, [])
    assert masked(text) == text


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("ws://user:$ecret/x@db.example.test", id="begins with $"),
        pytest.param("ws://$USER:$ecret/x@db.example.test", id="$, variable user"),
        pytest.param("ws://${USER}:$ecret/x@db.example.test", id="$, user in braces"),
        pytest.param("ws://$USER:$PORTal9/x@db.example.test", id="$ and port, goes on"),
        pytest.param("ws://$USER:$upport#1@db.example.test", id="$ in a word on port"),
        pytest.param("ws://user:$PORT/x@db.example.test", id="$PORT, plain user"),
        pytest.param("ws://$USER:ab/cd@db.example.test", id="variable user"),
        pytest.param("ws://$USER:12ab/cd@db.example.test", id="digits, variable user"),
        pytest.param("ws://a$USER:$PORT/x@db.example.test", id="user with a $ in it"),
        pytest.param("ws://[user:ab]/cd@db.example.test", id="user in brackets"),
        pytest.param("ws://[ab:cd]/ef@db.example.test", id="one colon in brackets"),
        pytest.param("ws://[:cd]:5173/ef@db.example.test", id="one colon and a port"),
        pytest.param("ws://[12.34:56]/ef@db.example.test", id="one colon and dots"),
        pytest.param("ws://[::1]:ab/cd@db.example.test", id="behind an IPv6 address"),
        pytest.param("ws://u:ab/cd@[::1]:5173/x", id="before an IPv6 address"),
        pytest.param(
            "ws://$HOST:$PORT/?to=amqp://u:ab/cd@mq.example.test", id="in an address"
        ),
        pytest.param("mongodb://u:12,ab/cd@db.example.test/app", id="digits and comma"),
        pytest.param("mongodb://u:12,ab/c?d@db.example.test/app", id="comma and ?"),
        pytest.param(
            "mongodb://u:12,ab/cd@h1:27017,h2/app?appName=a@b", id="before hosts"
        ),
    ],
)
def test_a_password_that_looks_like_one_stays_refused(text: str) -> None:
    content = f"first line\n{text}\n".encode()
    assert reasons(content) == {HOLDS_A_URL: 2}
    assert [place[:2] for place in places(content)] == [(2, HOLDS_A_URL)]
    before, mark, behind = masked(text).partition("[user]@")
    assert mark and before.endswith("://")
    assert text.startswith(before) and text.endswith(f"@{behind}")
    assert masked(text.replace("//", "/")) == masked(text).replace("//", "/")


# Joined, so that no line below is a path on a drive.
_DRIVE = "D" + ":"


@pytest.mark.parametrize(
    "text",
    [
        # `<user>` stands for a user, with a password or without, and for the `@` behind them.
        "https://<user>example.test/a",
        "the range 'https://<user>example.test/a..b' is none",
        "mirror/https:/<user>example.test/b.md",
        _DRIVE + "\\mirror\\https:\\<user>example.test",
        '"https:\\/\\/<user>example.test"',
        "postgres://<user>db.example.test and redis://:<user>db.example.test",
    ],
)
def test_the_user_of_an_address_is_masked_in_a_printed_line(text: str) -> None:
    """Also with one slash or a backslash, as the name of a file has it; a content is refused only for two
    slashes, and for those that JSON writes."""
    shown = text.replace(":<user>", "<user>").replace("<user>", "[user]@")
    for user in ("desk:ab12", "desk") if "http" in text else ("desk:ab12",):
        line = text.replace("<user>", f"{user}@")
        assert masked(line) == shown
        assert bool(places(line.encode())) == ("mirror" not in text)


@pytest.mark.parametrize(
    "text",
    [
        # The user of an ssh address is refused nowhere.
        "ssh://git@example.test/a.git and git@example.test:a.git",
        "https://host/path, ssh://[user@]host/path or user@host:path",
        _DRIVE + "\\docs\\a.md:12:desk@example.test",
    ],
)
def test_a_printed_line_with_no_such_user_stays_as_it_is(text: str) -> None:
    assert masked(text) == text
