"""The addresses of a development server that the leak check takes for no URL with a password, and
the passwords that look like one.

An `@` behind the path of an address, as in a bundler's `/@vite/client`, is where a password with a
`/` in it would end. So each harmless form stands here beside the password closest to it, which stays
refused. Both are tried on `leak_check.reasons`, without git and without the command;
`tests/test_team_project.py` holds the other forms, through `preflight`.
"""

from __future__ import annotations

import pytest

from lemmi_ai_kit.leak_check import HOLDS_A_URL, reasons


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
    assert reasons(f"first line\n{text}\n".encode()) == {}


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
    assert reasons(f"first line\n{text}\n".encode()) == {HOLDS_A_URL: 2}
