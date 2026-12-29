import asyncio

import pytest

from claude_discord.database.html_comment_repo import HtmlCommentRepository
from claude_discord.html_comment import HtmlCommentError, commentable_path, parse_anchor, parse_body

THREAD = 1234567890123456789
TOKEN = "a" * 32
PATH = f"/console/api/files/{THREAD}/{TOKEN}/a.HTML"
TEXT = dict(kind="text", exact="a phrase", prefix=" ", suffix=".", start=3)
ELEMENT = dict(kind="element", selector="#chart", tag="svg", text="", box=[0, 0.2, 1, 0.5])


def test_parse_anchor_text_ok():
    assert parse_anchor({**TEXT, "extra": "ignore"}) == TEXT
    assert parse_anchor(ELEMENT) == ELEMENT


def test_parse_anchor_lists_every_problem():
    with pytest.raises(HtmlCommentError) as exc:
        parse_anchor(dict(TEXT, exact="x" * 1001, prefix="x" * 65))
    assert len(exc.value.problems) == 2


@pytest.mark.parametrize("x", [-1, 1.1, True, float("nan"), None])
def test_parse_anchor_element_box_out_of_range(x):
    with pytest.raises(HtmlCommentError):
        parse_anchor(dict(ELEMENT, box=[x, 0, 1, 1]))


@pytest.mark.parametrize(
    "value", [None, {}, dict(TEXT, start=True), dict(TEXT, start=-1), dict(ELEMENT, selector="")]
)
def test_invalid_anchor(value):
    with pytest.raises(HtmlCommentError):
        parse_anchor(value)


def test_body():
    assert parse_body("  comment\n") == "comment"
    for value in [" ", None, "x" * 10001]:
        with pytest.raises(HtmlCommentError):
            parse_body(value)


def test_commentable_path_refuses_upload_key_and_other_suffixes():
    assert commentable_path(PATH) == (str(THREAD), TOKEN, "a.HTML")
    assert commentable_path(PATH.replace("a.HTML", "two%20words.htm")) == (
        str(THREAD),
        TOKEN,
        "two words.htm",
    )
    for path in [
        PATH.replace(str(THREAD), "0"),
        PATH + ".drawio",
        PATH.replace(TOKEN, "bad"),
        "https://example.org" + PATH,
        PATH.replace("a.HTML", "..%2Fa.html"),
        "/vault/a.html",
    ]:
        assert commentable_path(path) is None


@pytest.fixture
async def repo(tmp_path):
    store = HtmlCommentRepository(str(tmp_path / "store.sqlite"))
    await store.init_db()
    return store


async def test_status_flow(repo):
    comment = await repo.create(THREAD, PATH, TEXT, "fix", "reader")
    assert comment.status == "needs_agent"
    assert comment.to_json()["thread_id"] == str(THREAD)
    assert comment.to_json()["replies"][0]["role"] == "person"
    assert (await repo.reply(comment.id, "agent", "done", "bot")).status == "needs_person"
    assert (await repo.resolve(comment.id, "reader")).status == "resolved"
    reopened = await repo.reply(comment.id, "person", "again", "reader")
    assert reopened.status == "needs_agent"
    assert await repo.get(comment.id) == reopened


async def test_list_for_path_returns_replies_in_order(repo):
    first = await repo.create(THREAD, PATH, TEXT, "first", "reader")
    await repo.create(THREAD, PATH + ".htm", TEXT, "other", "reader")
    second = await repo.create(THREAD, PATH, ELEMENT, "second", "reader")
    await repo.reply(first.id, "agent", "answer", "bot")
    comments = await repo.list_for_path(PATH)
    assert [c.id for c in comments] == [first.id, second.id]
    assert [r.body for r in comments[0].replies] == ["first", "answer"]
    assert comments[1] == second


async def test_missing_comment(repo):
    assert await repo.get("missing") is None
    assert await repo.reply("missing", "agent", "reply", "bot") is None
    assert await repo.resolve("missing", "reader") is None


async def test_each_reply_returns_its_own_message(repo):
    first = await repo.create(THREAD, PATH, TEXT, "first", "reader")
    responses = await asyncio.gather(
        repo.reply(first.id, "agent", "answer", "bot"),
        repo.reply(first.id, "person", "follow up", "reader"),
    )
    assert [response.replies[-1].body for response in responses] == ["answer", "follow up"]
    assert [response.status for response in responses] == ["needs_person", "needs_agent"]
    assert len((await repo.get(first.id)).replies) == 3
