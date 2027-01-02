"""A password, a token or a secret in the query of an address, as the leak check finds it.

A finding needs one of four names, whole, behind a `?` or an `&`, and a value that is no placeholder.
A false one stops a team's first push, and nothing skips a finding, so each harmless text stands here
beside the values closest to it. The values are made up and joined from parts at run time.
"""

from __future__ import annotations

import os
import re
import time
from pathlib import Path

import pytest
from test_team_project import (
    check,
    cli,
    listed,
    pushed_member,
    refused,
    repository,
    set_up,
    write,
)

from lemmi_ai_kit.leak_check import (
    HOLDS_A_QUERY,
    HOLDS_A_URL,
    looked_for,
    masked,
    masked_name,
    name_reasons,
    places,
    reasons,
    way_out,
)

VALUE = "Zq7" + "rT2x"
REST = "Kw9" + "uB4n"
HOST = "https://h.example.test"


@pytest.mark.parametrize(
    "text",
    [
        pytest.param(f"{HOST}/cb?password={VALUE}", id="password"),
        pytest.param(f"{HOST}/cb?pwd={VALUE}", id="pwd"),
        pytest.param(f"{HOST}/cb?token={VALUE}", id="token"),
        pytest.param(f"{HOST}/cb?secret={VALUE}", id="secret"),
        pytest.param(f"{HOST}/cb?user=a&PassWord={VALUE}#top", id="other letter case"),
        pytest.param(f"GET /cb?token={VALUE} HTTP/1.1", id="an address with no host"),
        pytest.param(f"curl -d 'user=a&password={VALUE}' x", id="a form that is sent"),
        pytest.param(
            f"ws://$HOST:$PORT/db?password=ab@{VALUE}", id="host in variables"
        ),
        pytest.param(f"jdbc:mysql://h/db?user=a&amp;password={VALUE}", id="XML"),
        pytest.param(f'{{"u": "{HOST}/?a=b\\u0026token={VALUE}"}}', id="JSON"),
        pytest.param(f"{HOST}/?to=https%3A%2F%2Fa%2Fcb%3Ftoken%3D{VALUE}", id="nested"),
        pytest.param(
            f"{HOST}/?to=%2Fcb%3Ftoken%3D%7Bt%7D%26password%3D{VALUE}",
            id="nested, second",
        ),
        pytest.param(f"{HOST}/?password=%5A%71{VALUE}", id="percent signs"),
        pytest.param(f"{HOST}/?password=%26%26{VALUE}", id="begins with an encoded &"),
        pytest.param(f"{HOST}/?password=%22{VALUE}%22", id="in encoded quotes"),
        pytest.param(f"{HOST}/?password=$3{VALUE}", id="a $ and no name"),
        pytest.param(f"{HOST}/?password=$ecret!{VALUE}", id="a $, goes on"),
        pytest.param(f"{HOST}/?password=\\R{VALUE}", id="a backslash and a letter"),
        pytest.param(f"{HOST}/?token=<id>{VALUE}", id="behind a placeholder"),
        pytest.param(f"{HOST}/?token={{id}}-{VALUE}", id="behind a name in braces"),
        pytest.param(f"{HOST}/?password=xxx{VALUE}", id="xxx and more"),
        pytest.param(f"{HOST}/?password=your-{VALUE}", id="your- and more"),
        pytest.param(f"?user\\u003da\\u0026pwd\\u003d{VALUE}", id="JSON, each sign"),
        pytest.param(
            f"{HOST}/?password=TOKEN{VALUE}", id="a name in capitals and more"
        ),
        pytest.param(f"{HOST}/?password=my_secret", id="a name in small letters"),
        pytest.param(f"{HOST}/?password=null{VALUE}", id="null and more"),
        pytest.param(f"{HOST}/?password={VALUE}[1]", id="before brackets"),
        pytest.param(f"{HOST}/?token=&password={VALUE}", id="behind an empty one"),
        pytest.param(f"{HOST}/?token=%s&password={VALUE}", id="behind a filled-in one"),
        pytest.param(f"[open]({HOST}/?token={VALUE}), then", id="a link in Markdown"),
        pytest.param(f"{HOST}/?token={VALUE}\\nnext", id="before a written line end"),
        pytest.param(f"{HOST}/?password=%24{VALUE}", id="an encoded $"),
        pytest.param(f"{HOST}/?password=%40{VALUE}", id="an encoded @"),
        pytest.param(f"{HOST}/?password=%3a{VALUE}", id="an encoded colon"),
        pytest.param(f"{HOST}/?password=@{REST}!{VALUE}", id="an @, goes on"),
        pytest.param(f"{HOST}/?password=@{VALUE}!24", id="an @, ends in ! and digits"),
        pytest.param(
            f"{HOST}/?password=:{VALUE}~7", id="a colon, ends in ~ and a digit"
        ),
        pytest.param(f"{HOST}/?password=!@{VALUE}", id="a sign before an @"),
        pytest.param(f"{HOST}/?password=@@{VALUE}!1", id="two @"),
        pytest.param(f"{HOST}/?password=@{{{VALUE}}}24", id="a placeholder inside"),
        pytest.param(
            f"{HOST}/?password=:{VALUE}/12", id="a colon, ends in / and digits"
        ),
        pytest.param(
            f"{HOST}/?token={{id}}:{VALUE}", id="a colon behind a placeholder"
        ),
        pytest.param(f"{HOST}/?password={VALUE}:{REST}", id="a colon inside"),
        pytest.param(f"{HOST}/?password=:3{VALUE}", id="a colon and a digit"),
        pytest.param(f"{HOST}/?password=%[1]s{VALUE}", id="behind Go's numbered %s"),
        pytest.param(f"{HOST}/?password=%1$s{VALUE}", id="behind a numbered %s"),
        pytest.param(f"{HOST}/?password=[1]{VALUE}", id="behind brackets"),
        pytest.param(f"{HOST}/?password=.{VALUE}*", id="behind a dot"),
        pytest.param(f"{HOST}/?password=***/{VALUE}", id="behind stars and a slash"),
        pytest.param(f"{HOST}/?password=/i.{VALUE}", id="begins with a slash"),
        pytest.param(f"sed 's/?token={VALUE}/?token=***/g'", id="taken out by sed"),
        pytest.param(f"sed 's/?token=[^&]*/?token={VALUE}/g'", id="put in by sed"),
        # zsh writes a `\\` before the `?`, `=` and `&` of an address pasted at its prompt.
        pytest.param(f"{HOST}/\\?token\\={VALUE}", id="pasted into zsh"),
        pytest.param(f"{HOST}/\\?a\\=b\\&pwd\\={VALUE}", id="pasted into zsh, second"),
        pytest.param(f'{{"url": "{HOST}/\\\\?token\\\\={VALUE}"}}', id="zsh in JSON"),
        # The value that a shell takes where the variable is not set.
        pytest.param(f"{HOST}/?token=${{TOKEN:-{VALUE}}}", id="a default"),
        pytest.param(f"{HOST}/?token=${{TOKEN-{VALUE}}}", id="a default, no colon"),
        pytest.param(f"{HOST}/?token=${{TOKEN:={VALUE}}}", id="a default that is set"),
        pytest.param(f"{HOST}/?token=${{A:-${{B:-{VALUE}}}}}", id="a second default"),
        pytest.param(
            f"{HOST}/?token=${{A:-${{B:-${{C:-${{D:-{VALUE}}}}}}}}}",
            id="a default that stands deeper than the look goes",
        ),
        # What opens a group of `sed` or ends a JavaScript expression hides no value by itself.
        pytest.param(f"{HOST}/?password=\\({VALUE}", id="behind a group of sed"),
        pytest.param(f"{HOST}/?password=$/{VALUE}", id="behind a dollar and a slash"),
    ],
)
def test_a_value_in_a_query_is_refused(text: str) -> None:
    content = f"first line\n{text}\n".encode()
    assert reasons(content) == {HOLDS_A_QUERY: 2}
    assert {place[:2] for place in places(content)} == {(2, HOLDS_A_QUERY)}
    assert VALUE not in masked(text)


@pytest.mark.parametrize(
    "text",
    [
        # Addresses of a sign-in page.
        f"{HOST}/login?next=/home&error=password",
        f"{HOST}/login?reset-password=1&token_type=bearer&passwords=2",
        f"{HOST}/password?user=a {HOST}/token?id=3",
        f"{HOST}/login?token=&user=a",
        f"the page reads `?token=`, `&secret=` and '?password=' ({HOST}/?pwd=).",
        # Placeholders.
        f"{HOST}/?token=<your token>&password=<password>",
        f"{HOST}/?token=%3Cyour%20token%3E {HOST}/?token=%7Btoken%7D",
        f"{HOST}/?to=%2Fcb%3Ftoken%3D%7Bt%7D%26a%3Db {HOST}/?to=%3Ftoken%3D%26a%3Db",
        f"<code>{HOST}/?token=&lt;token&gt;</code> <a>?token=</a>text",
        '{"u": "?token=\\u003ctoken\\u003e", "v": "the \\u0027?token=\\u0027 form"}',
        f"{HOST}/?token=${{TOKEN}} {HOST}/?token=$TOKEN {HOST}/?token=$env:TOKEN",
        f'`{HOST}/?token=${{window.TOKEN || "0"}}&x=1`',
        f"{HOST}/?token={{token}} {HOST}/?token={{{{ token | urlencode }}}}",
        f"{HOST}/?token=${{TOKEN:-}} {HOST}/?token=${{TOKEN:-<your token>}}",
        f"{HOST}/?token=${{TOKEN:-$OTHER}} {HOST}/?token=${{A:-${{B}}}}",
        f"{HOST}/?token=${{TOKEN:?set it first}} {HOST}/?token=${{TOKEN:-none}}",
        f'f"{HOST}/?token={{user["token"]}}&password={{a}}:{{b}}"',
        f'"{HOST}/?token=" + token + "&password=" + password',
        f"'{HOST}/?user=%s&password=%s' % (user, password), '?token=%(token)s'",
        f"curl {HOST}/?token=$(cat token.txt) {HOST}/?token=%TOKEN%",
        f"curl {HOST}/?token=$1 {HOST}/?token=$(cat $(token_file)) '?token=%1$s'",
        f"`{HOST}/?token=${{sign({{id: 1}})}}`",
        f"{HOST}/?token=*** {HOST}/?token=... {HOST}/?token=\u2026 {HOST}/?token=xxxx",
        f'<a href="{HOST}/?token=<?= $user->token ?>&x=1">x</a> ?token=***REDACTED***',
        f"{HOST}/?token=[REDACTED] {HOST}/?token=YOUR_TOKEN {HOST}/?token=your-token",
        f"{HOST}/?token=TOKEN ?token=__TOKEN__ ?password=PASSWORD&secret=MY_SECRET",
        f"{HOST}/?token=YOUR\\_TOKEN {HOST}/?token=your\\_token {HOST}/?token=%24%7Bt%7D",
        f'curl {HOST}/?token=%1 {{"v": "{HOST}/?token=\\u2026"}}',
        f"the page opens {HOST}/?token=undefined, or {HOST}/?token=null&password=None.",
        f"[{HOST}/?token=<token>](https://h.example.test/page) ?token=#top",
        f"url({HOST}/b.png?token=<token>)no-repeat {HOST}/?token=<token>;user=a",
        '{"v": "the form ?token=\\nThen a line"}',
        f"[![badge]({HOST}/b.svg?token=<token>)](https://h.example.test/page)",
        "GET /verify-email?token=:token /reset?token=:reset_token&password=:new",
        '<a href="/Reset?token=@Model.Token"> <a href="?pwd=@Model.User.Pwd&token=@t">',
        "sed 's/?token=.*/?token=:token/g' sed 's/?pwd=.*/?pwd=@Model.User.Pwd/gI'",
        'fmt.Sprintf("/?token=%q&password=%v", t, p) "/?token=%[1]s&secret=%[2]q"',
        # Regular expressions.
        "/[?&]token=([^&#]*)/ (?:\\?|&)password=(.*)",
        "\\?token=([^&\"']+) &secret=\\w+ ?pwd=[A-Za-z0-9_-]{20,}$",
        "\\?token=(?P<token>[^&]+) ?token=(?<token>.+?) (\\?token=|\\?code=)",
        "\\?token=[\\da-f]{32} \\?token=ey[A-Za-z0-9_-]+ &token=v1_[^&]* \\?pwd=(?:a|b)",
        # With what stands behind them: flags, a call, the next part of the expression.
        "url.replace(/\\?token=[^&]*/g, '') sed 's/?token=[^&]*//g' access.log",
        "/&token=[^&]+/i.test(url) /\\?token=\\w+$/i.test(x) /\\?token=.+/.test(url)",
        "/\\?token=ey[A-Z]+/i.test(x) /\\?token=\\d{6}/i.test(x) /\\?pwd=(?:.+x)/",
        "\\?token=(?P<token>ey[A-Z]+) \\?token=(?<token>v1_[a-z]+x) \\?pwd=(ey[A-Z]+x)",
        "\\?token=\\S+\\sHTTP \\?token=[^&]+/callback '\\\\?token=\\\\w+/users'",
        "sed 's/?token=[^&]*/?token=***/g' sed 's/&pwd=[^&]*/\\&pwd=REDACTED/gI'",
        "sed 's/?token=[^&]*/?token=<your token>/g' sed 's/?pwd=.*/?pwd=xxxx/2'",
        "sed 's!?token=.*!?token=***!g' sed 's@?token=.*@?token=***@g' '~\\?token=~i'",
        "/\\?token=/.test(url) /&token=/gi.exec(url) m{\\?token=}i",
        # A group of `sed`, also as JSON writes it, its `\\+` and `\\{`, and an expression that ends
        # with `$`.
        "sed 's/.*?token=\\([^&]*\\).*/\\1/' sed 's/.*&pwd=\\(\\w\\+\\)/\\1/'",
        '{"run": "sed \'s/.*?token=\\\\([^&]*\\\\)/x/\'"}',
        "sed 's/.*?secret=[a-z]\\{8\\}/x/' sed 's/.*&token=\\d\\+//'",
        "/\\?token=$/.test(url) /&pwd=$/i.exec(url)",
        # An expression, and a variable, behind the `=` that zsh writes.
        "\\?token\\=([^&]+) \\?pwd\\=.* \\?secret\\=$SECRET \\?token\\=<token>",
        # Types and code.
        "function send(token?: string, password?: string): void {}",
        "type Login = { token?: string; secret?: string | null }",
        'string? token = null; void f(const string &token, int &secret = x, bool &pwd="");',
        "if (a&&token==b || c&password===d) {}",
        f'"{HOST}/?token=\\(token)&password=\\(form.value(1))" ?token=@(Model.Token)',
        "row,https://h.example.test/?token=,John",
    ],
)
def test_a_text_with_no_value_in_a_query_passes(text: str) -> None:
    content = f"first line\n{text}\n".encode()
    assert (reasons(content), places(content)) == ({}, [])
    assert masked(text) == text


def test_a_printed_line_shows_no_value_and_keeps_what_stands_beside_it() -> None:
    line = f"refused: a?user=b&token={VALUE}|{VALUE}&x=1 is no name"
    assert masked(line) == "refused: a?user=b&token=[token]&x=1 is no name"
    assert masked(masked(line)) == masked(line)
    key = "gh" + "p_" + "Q7w8E9r0T1y2U3i4O5p6A7s8D9f0G1h2J3k4"
    assert masked(f"x?token=<{key}>") == "x?token=<[GitHub token]>"


def test_a_name_with_a_value_in_a_query_is_refused() -> None:
    """As `wget` names the file it saves."""
    assert name_reasons(f"docs/index.html?token={VALUE}") == (HOLDS_A_QUERY,)
    assert name_reasons("docs/index.html?token=<token>") == ()


def test_the_value_in_a_name_goes_on_behind_a_space() -> None:
    """In a line a space ends it, since what follows may be the next word."""
    name = f"docs/k.html?pwd={VALUE} {REST}&x=1 {REST}.md"
    assert masked_name(name) == f"docs/k.html?pwd=[pwd]&x=1 {REST}.md"
    assert masked(name) == f"docs/k.html?pwd=[pwd] {REST}&x=1 {REST}.md"
    plain = "docs/a page?pwd=<your token> of ours.md"
    assert masked_name(plain) == plain


@pytest.mark.skipif(os.name == "nt", reason="a name on Windows holds no question mark")
def test_preflight_shows_no_part_of_a_value_in_a_name_with_a_space(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """In the list of files, in each kind of refusal that names a file or a folder, and in the name of a
    text that is refused or cannot be read."""
    member = pushed_member(tmp_path)
    held = f"k?pwd={VALUE} {REST}"
    write(member / "docs" / f"{held}.html", "x\n")
    write(member / "docs" / f"{held}.p12", "x\n")
    write(member / held / ".ai" / "tmp" / "a.md", "x\n")
    write(repository(member / f"service {held}") / "a.md", "x\n")
    text = tmp_path / f"title {held}.txt"
    write(text, f"{HOST}/?token={VALUE}\n")
    run = check(capsys, member, "--text", text)
    assert (run.code, len(refused(run))) == (1, 6), run.out
    assert "docs/k?pwd=[pwd]" in listed(run), run.out
    for part in (
        "docs/k?pwd=[pwd]: its name holds",
        "such as k?pwd=[pwd]",
        "local-only folder k?pwd=[pwd]",
        "service folder service k?pwd=[pwd]",
        "--text title k?pwd=[pwd]",
    ):
        assert part in run.out, part
    text.unlink()
    absent = check(capsys, member, "--text", text)
    assert absent.lines[0].startswith("title k?pwd=[pwd]: could not"), absent.out
    for each in (run, absent):
        assert VALUE not in each.out and REST not in each.out, each.out


def test_a_url_with_a_password_and_a_query_with_one_are_two_reasons() -> None:
    text = f"a\nhttps://u:{VALUE}@h.example.test/\n{HOST}/?token={VALUE}\n"
    assert reasons(text.encode()) == {HOLDS_A_URL: 2, HOLDS_A_QUERY: 3}
    assert "<your token>" in way_out(HOLDS_A_QUERY)
    assert "?token=" in looked_for(())[0]


def test_the_limit_on_values_in_a_query_is_true() -> None:
    (said,) = (x for x in looked_for(()) if x.startswith("- In a query "))
    for shown, value in (
        ("$NAME", f"?password=${VALUE}"),
        ("$NAME!24", f"?password=${VALUE}!24"),
        (":name", f"?password=:{VALUE}"),
        ("@Name", f"?password=@{VALUE}"),
        ("regular expression", f"?password=.+{VALUE}"),
        ("&#38;token=", f"?a=b&#38;token={VALUE}"),
    ):
        assert shown in said and reasons(f"{HOST}/{value}".encode()) == {}, shown
    # Each sign that ends a value, and no other. The digit makes no name of what follows.
    passes = {
        sign
        for sign in map(chr, range(33, 127))
        if not reasons(f"{HOST}/?password={sign}3{VALUE}".encode())
    }
    (named,) = re.findall(r"with one of (\S(?: \S)*), or stands", said)
    assert passes == {*named.split()}
    assert masked(said) == said and len(said) < 202


def test_a_long_line_is_read_in_a_time_that_grows_with_its_length() -> None:
    for part in (
        "?token=",
        "?token=[",
        "?token={a",
        "?token=${",
        "&",
        "?token=<",
        "?token=@a.",
        "?token=${A:-",
        ":a",
        "a?",
        "a://:$A@",
        "a://u:$A@b,",
    ):
        text = (part * (400_000 // len(part))).encode()
        began = time.monotonic()
        reasons(text)
        assert time.monotonic() - began < 5, part


def test_preflight_refuses_a_file_with_a_value_in_a_query_and_never_shows_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = set_up(tmp_path, capsys)
    write(project / "held.md", f"# Sign in\n\nOpen {HOST}/cb?token={VALUE} once.\n")
    write(project / "free.md", f"# Sign in\n\nOpen {HOST}/cb?token=<token> once.\n")
    run = cli(capsys, "preflight", project)
    assert refused(run) == [
        f"refused: held.md:3: {HOLDS_A_QUERY}{way_out(HOLDS_A_QUERY)}"
    ], run.out
    assert run.code == 1 and VALUE not in run.out, run.out
