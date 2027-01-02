"""The addresses of a development server that the leak check takes for no URL with a password, and
the passwords that look like one.

An `@` behind the path of an address, as in a bundler's `/@vite/client`, is where a password with a
`/` in it would end. So each harmless form stands here beside the password closest to it, which stays
refused. So does each placeholder that stands for a whole password, beside what only begins like one.
All are tried on `leak_check.reasons`, without git and without the command;
`tests/test_team_project.py` holds the other forms, through `preflight`. The last tests are on a line
that is printed: it shows no user of such an address.
"""

from __future__ import annotations

import pytest
from test_secret_forms import (
    _EXTRACTOR,  # pyright: ignore[reportPrivateUsage]
    _load,  # pyright: ignore[reportPrivateUsage]
)

from lemmi_ai_kit import leak_check
from lemmi_ai_kit.leak_check import (
    HOLDS_A_URL,
    looked_for,
    masked,
    places,
    reasons,
    stand_ins,
    way_out,
)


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


# --- a placeholder in the place of the password ---------------------------------------------------

# A made-up password, and the address behind it.
_REAL = "Hg7" + "kQ2mZp9x"
_DB = "db.example.test/huts"


@pytest.mark.parametrize("scheme", ["postgres", "https"])
@pytest.mark.parametrize(
    "held",
    [
        "$DB_PASSWORD",
        "$_PW9",
        "${DB_PASSWORD}",
        "${db_password}",
        "${DB_PASSWORD:-}",
        "${DB_PASSWORD-}",
        "${process.env.DB_PASSWORD}",
        "<password>",
        "<db-password>",
        "{password}",
        "{settings.db.password}",
        "{{password}}",
        "$(db-password)",
        "***",
        "...",
        "[REDACTED]",
    ],
)
def test_a_placeholder_for_the_whole_password_passes(held: str, scheme: str) -> None:
    """It passes, and it is counted, for a real password can look so."""
    content = f"first line\nurl: {scheme}://desk:{held}@{_DB}\n".encode()
    assert (reasons(content), places(content)) == ({}, [])
    assert [place.line for place in stand_ins(content)] == [2]


@pytest.mark.parametrize(
    "text",
    [
        # Where an address has no password, a host can take a token in the place of the user.
        "https://${GITHUB_TOKEN}@git.example.test/a.git",
        "https://$GITHUB_TOKEN@git.example.test/a.git",
        "https://<token>@git.example.test/a.git",
        "https://x-access-token:${GITHUB_TOKEN}@git.example.test/a.git",
        "redis://:${REDIS_PASSWORD}@cache:6379/0",
        "postgres://desk:${DB_PASSWORD:?}@db.example.test/huts",
        '{"origin": "https:\\/\\/desk:${TOKEN}@git.example.test\\/a.git"}',
        "postgres://a:${A}@db.example.test,postgres://b:$B@db.example.test",
        f"mail desk@example.test, see postgres://desk:<password>@{_DB}",
        # The word that says what to do with it, where nobody else can reach the server.
        "postgres://desk:changeme@localhost/huts",
        "postgres://desk:changeme@localhost:5432/huts",
        "postgres://desk:ChangeMe@127.0.0.1:5432/huts",
        "postgres://desk:changeme@[::1]:5432/huts",
        "It listens at http://admin:changeme@localhost.",
    ],
)
def test_an_address_with_a_placeholder_passes_wherever_it_stands(text: str) -> None:
    content = f"first line\n{text}\n".encode()
    assert (reasons(content), places(content)) == ({}, [])
    assert {place.line for place in stand_ins(content)} == {2}


@pytest.mark.parametrize("scheme", ["postgres", "https"])
@pytest.mark.parametrize(
    "held",
    [
        # A default is a value, whatever stands before it.
        f"${{DB_PASSWORD:-{_REAL}}}",
        f"${{DB_PASSWORD-{_REAL}}}",
        f"${{DB_PASSWORD:={_REAL}}}",
        # A password can begin with a `$`, and a placeholder can be a part of one.
        "$ecret9x",
        "$Ecret9x",
        f"${{SALT}}{_REAL}",
        f"{_REAL}${{SALT}}",
        "$DB_PASSWORD!",
        "$DB-PASSWORD",
        "{hunter-2}",
        "<password>1",
        # A client reads up to the last `@` before the path.
        "$ECRET@2027",
        f"${{SALT}}@{_REAL}",
        # Words that are a password somewhere.
        "password",
        "PASSWORD",
        "changeme",
        "xxxx",
        "%s",
        "",
        _REAL,
    ],
)
def test_what_is_no_placeholder_as_a_whole_stays_refused(
    held: str, scheme: str
) -> None:
    content = f"first line\nurl: {scheme}://desk:{held}@{_DB}\n".encode()
    assert reasons(content) == {HOLDS_A_URL: 2}
    assert {place[:2] for place in places(content)} == {(2, HOLDS_A_URL)}


@pytest.mark.parametrize(
    "text",
    [
        "https://desk@git.example.test/a.git",
        "https://$token@git.example.test/a.git",
        f"https://{_REAL}@git.example.test/a.git",
        f"https://{_REAL}:x-oauth-basic@git.example.test/a.git",
        "postgres://desk:changeme@localhost.example.test/huts",
        "postgres://desk:changeme@localhost-2/huts",
        "mongodb://desk:changeme@localhost,db.example.test/huts",
        "mongodb://desk:changeme@localhost:27017,db.example.test:27017/huts",
        "postgres://desk:changeme1@localhost/huts",
        "postgres://desk:changeme@127.0.0.10/huts",
    ],
)
def test_an_address_that_others_can_reach_stays_refused(text: str) -> None:
    content = f"first line\n{text}\n".encode()
    assert reasons(content) == {HOLDS_A_URL: 2}
    assert places(content) and stand_ins(content) == []


def test_a_password_behind_placeholders_is_named_at_its_own_line() -> None:
    """On the line of a placeholder too. Each address that passes is counted once, also where the finder knows
    it in two ways, as `git+https` and as `https`."""
    passes, held = (f"git+https://desk:{word}@{_DB}" for word in ("${A}", _REAL))
    content = f"{passes}\n{passes} {held}\n{held}\n{passes} {passes}\n".encode()
    assert reasons(content) == {HOLDS_A_URL: 2}
    assert [place.line for place in places(content)] == [2, 3]
    assert [place.line for place in stand_ins(content)] == [1, 2, 4, 4]


def test_the_placeholders_are_those_of_the_session_report() -> None:
    """That script runs alone and cannot import the module, so there are two copies."""
    ours = leak_check._STAND_IN_RE  # pyright: ignore[reportPrivateUsage]
    theirs = _load(_EXTRACTOR, "extract_sessions_placeholders")._PLACEHOLDER_RE
    assert (ours.pattern, ours.flags) == (theirs.pattern, theirs.flags)


def test_each_placeholder_that_a_refusal_and_the_help_name_passes() -> None:
    """Somebody whose commit is held up writes one of them over the value, and is done."""
    (limit,) = (each for each in looked_for(()) if each.startswith("- An address "))
    told = way_out(HOLDS_A_URL)
    shown = ("<password>", "${DB_PASSWORD}", "$DB_PASSWORD")
    for text, names in (
        (told, shown),
        (limit, ("$NAME", "${NAME}", "<a name>", "{name}", "{{ name }}", "***")),
    ):
        for name in names:
            assert name in text, name
            address = f"postgres://desk:{name}@{_DB}"
            assert reasons(address.encode()) == {}, name
    assert "changeme" in limit and "localhost" in limit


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
