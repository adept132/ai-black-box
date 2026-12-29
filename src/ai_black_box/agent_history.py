"""Session boundaries and Gemini replay for local exports.

Never retain message bodies or tool arguments in the replay index.
"""

from dataclasses import dataclass, field


class Invalid(ValueError):
    """Only fixed reason codes may cross the import boundary."""


def identifier(value):
    if not isinstance(value, str) or not value.strip():
        raise Invalid("invalid_id")
    return value


@dataclass(frozen=True)
class Envelope:
    session: object
    messages: list


def session_of(source, row):
    """Return explicit session metadata only, never infer identity from text."""
    if source == "opencode":
        info = row.get("info", row)
        inner = info.get("sessionID") if isinstance(info, dict) else None
        return inner if inner is not None else row.get("sessionID")
    if source == "copilot" and row.get("type") == "session.start":
        data = row.get("data")
        if isinstance(data, dict) and "sessionId" in data:
            return data["sessionId"]
    return row.get("sessionId")


def agent_rows(source, rows):
    """A new anonymous scope starts with every file or session envelope."""
    scope = object()
    blocked = False
    legacy = False
    for row in rows:
        if isinstance(row, Envelope):
            session = row.session
            try:
                scope = identifier(session) if session is not None else object()
            except Invalid as exc:
                yield None, exc
                continue
            for msg in row.messages:
                if isinstance(msg, dict):
                    inner = session_of(source, msg)
                    if inner is not None and session is not None and inner != session:
                        yield None, Invalid("session_mismatch")
                        continue
                    yield inner if inner is not None else scope, msg
                else:
                    yield None, Invalid("invalid_record")
            scope = object()
            continue
        if not isinstance(row, dict):
            yield None, row
            continue
        kind = row.get("type")
        if source in ("pi", "openclaw") and kind == "session":
            blocked = True
            try:
                version = row.get("version", 1)
                if source == "pi" and (
                    type(version) is not int or version not in (1, 2, 3)
                ):
                    raise Invalid("history_version")
                scope = identifier(row["id"]) if "id" in row else object()
                legacy = source == "pi" and version == 1
                blocked = False
            except Invalid as exc:
                yield None, exc
            continue
        if source == "copilot" and kind == "session.start":
            blocked = False
            scope = object()
            sid = session_of(source, row)
            if sid is not None:
                try:
                    scope = identifier(sid)
                except Invalid as exc:
                    blocked = True
                    yield None, exc
            continue
        if blocked:
            continue
        session = session_of(source, row)
        if (
            source in ("pi", "openclaw", "copilot")
            and isinstance(scope, str)
            and session is not None
            and session != scope
        ):
            yield None, Invalid("session_mismatch")
            continue
        if legacy and "id" not in row:
            yield None, row
        else:
            yield session if session is not None else scope, row


def event_key(source, row, scope):
    if scope is not None and type(scope) is not object:
        identifier(scope)
    kind = row.get("type")
    if source == "claude-code" and kind == "assistant":
        message = row.get("message")
        if not isinstance(message, dict):
            raise Invalid("invalid_record")
        return scope, identifier(message.get("id"))
    if source == "opencode":
        info = row.get("info", row)
        if not isinstance(info, dict) or info.get("role") != "assistant":
            return None
        row = info
    elif source in ("pi", "openclaw"):
        if kind == "message":
            message = row.get("message")
            if not isinstance(message, dict) or message.get("role") != "assistant":
                return None
        elif (
            source != "pi"
            or kind not in ("usage", "compaction", "branch_summary")
            or "usage" not in row
        ):
            return None
    elif source == "copilot":
        if kind != "assistant.usage":
            return None
    else:
        return None
    if "id" in row or isinstance(scope, str):
        return scope, identifier(row.get("id"))
    return None


@dataclass
class Conversation:
    messages: dict = field(default_factory=dict)
    anonymous: bool = False
    rejected: bool = False

    def append(self, row, counters):
        if not isinstance(row, dict):
            raise Invalid("invalid_record")
        if "id" in row:
            key = identifier(row["id"])
        else:
            self.anonymous = True
            key = object()
        if key in self.messages:
            counters["duplicates"] += 1
        kind = row.get("type")
        if kind == "gemini":
            tokens = row.get("tokens")
            if not isinstance(tokens, dict):
                tokens = {}
            self.messages[key] = {
                "type": "gemini",
                "tokens": {
                    k: tokens[k] for k in ("input", "output", "cached") if k in tokens
                },
            }
        elif "tokens" in row:
            raise Invalid("invalid_record")
        else:
            self.messages[key] = None

    def edit(self, row, counters):
        if "$set" in row:
            values = row["$set"]
            if not isinstance(values, dict):
                raise Invalid("history_edit")
            if "messages" in values:
                if not isinstance(values["messages"], list):
                    raise Invalid("history_edit")
                self.messages.clear()
                self.anonymous = False
                for msg in values["messages"]:
                    self.append(msg, counters)
            return
        if self.anonymous:
            raise Invalid("history_edit")
        if "$rewindTo" in row:
            target = identifier(row["$rewindTo"])
            if target not in self.messages:
                raise Invalid("history_edit")
            # Gemini removes the target itself and every message after it.
            while self.messages.popitem()[0] != target:
                pass
            return
        patch = row["$patch"]
        if (
            not isinstance(patch, dict)
            or not patch
            or patch.keys()
            - {"id", "content", "toolCalls", "updates", "removeIds", "orderIds"}
        ):
            raise Invalid("history_edit")
        for name in ("updates", "removeIds", "orderIds"):
            if not isinstance(patch.get(name, []), list):
                raise Invalid("history_edit")
        updates = patch.get("updates", [])
        if "id" in patch:
            updates = [{"id": patch["id"]}, *updates]
        elif "content" in patch or "toolCalls" in patch:
            raise Invalid("history_edit")
        for update in updates:
            if (
                not isinstance(update, dict)
                or update.keys() - {"id", "content", "toolCalls"}
                or identifier(update.get("id")) not in self.messages
            ):
                raise Invalid("history_edit")
        for name in ("removeIds", "orderIds"):
            ids = [identifier(value) for value in patch.get(name, [])]
            if len(set(ids)) != len(ids) or not self.messages.keys() >= set(ids):
                raise Invalid("history_edit")
            for key in ids:
                msg = self.messages.pop(key)
                if name == "orderIds":
                    self.messages[key] = msg


def gemini_rows(rows, counters):
    sessions = {}
    scope = object()

    def apply(session, row):
        if session.rejected:
            return
        try:
            if not isinstance(row, dict):
                raise Invalid("history_edit")
            edits = row.keys() & {"$set", "$patch", "$rewindTo"}
            if len(edits) > 1 or (edits and "tokens" in row):
                raise Invalid("history_edit")
            if edits:
                session.edit(row, counters)
            elif "id" in row or "type" in row:
                session.append(row, counters)
        except Invalid:
            session.rejected = True
            session.messages.clear()

    for row in rows:
        if isinstance(row, Envelope):
            scope = identifier(row.session) if row.session is not None else object()
            current = sessions.setdefault(scope, Conversation())
            for msg in row.messages:
                if (
                    isinstance(msg, dict)
                    and "sessionId" in msg
                    and msg["sessionId"] != scope
                ):
                    current.rejected = True
                    break
                apply(current, msg)
        else:
            if isinstance(row, dict):
                meta = row.get("$set")
                if "sessionId" in row:
                    scope = identifier(row["sessionId"])
                elif isinstance(meta, dict) and "sessionId" in meta:
                    scope = identifier(meta["sessionId"])
            current = sessions.setdefault(scope, Conversation())
            apply(current, row)
    for scope, current in sessions.items():
        if current.rejected:
            yield scope, Invalid("history_edit")
            continue
        for key, row in current.messages.items():
            if row is None:
                counters["ignored"] += 1
            else:
                if isinstance(key, str):
                    row["id"] = key
                yield scope, row
