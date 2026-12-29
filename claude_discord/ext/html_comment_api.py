"""The owning agent can read HTML comment threads and reply to a comment."""

from aiohttp import web

from ..database.html_comment_repo import HtmlCommentRepository
from ..html_comment import HtmlCommentError, commentable_path, parse_body
from .request_data import read_json


def _error(message: str, status: int) -> web.Response:
    return web.json_response({"error": message}, status=status)


async def handle_list(request: web.Request, repo: HtmlCommentRepository | None) -> web.Response:
    if repo is None:
        return _error("HTML comments are not available", 503)
    path = request.query.get("path", "")
    if commentable_path(path) is None:
        return _error("path must point to a delivered HTML file", 400)
    comments = await repo.list_for_path(path)
    return web.json_response({"comments": [comment.to_json() for comment in comments]})


async def handle_agent_reply(
    request: web.Request, repo: HtmlCommentRepository | None
) -> web.Response:
    if repo is None:
        return _error("HTML comments are not available", 503)
    data, error = await read_json(request)
    if error is not None:
        return error
    if not isinstance(data, dict):
        return _error("Body must be a JSON object", 400)

    problems = []
    thread_id = data.get("thread_id")
    if type(thread_id) is not int or not 0 < thread_id < 2**63:
        problems.append("thread_id must be a positive 64-bit signed integer")
    try:
        text = parse_body(data.get("text"))
    except HtmlCommentError as exc:
        problems.extend(problem.replace("body", "text", 1) for problem in exc.problems)
        text = ""
    if problems:
        return web.json_response({"error": ", ".join(problems), "problems": problems}, status=400)

    comment_id = request.match_info["comment_id"]
    comment = await repo.get(comment_id)
    if comment is None:
        return _error("Unknown comment", 404)
    if thread_id != comment.thread_id:
        return _error("Comment belongs to another thread", 403)
    updated = await repo.reply(comment_id, "agent", text, str(thread_id))
    if updated is None:
        return _error("Unknown comment", 404)
    return web.json_response({"comment": updated.to_json()})
