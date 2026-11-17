"""How the result of the guideline check is shown, without any storage on the server.

The whole state is in the address of the result page: `/result/<id>?hide=<classes>&skip=<messages>&group=class&fold=1&open=f0,f3`.

- **Dismissing** (`hide`, `skip`): a *class* is one kind of message, identified by the code `cls` that the checker derives from the
  message text; hiding it hides every message of that kind. A single message is identified by a short hash of its file, text and the
  context around the offending string, **not** by its line number, so that it stays dismissed when text above it is edited.
  Hiding happens only when the page is shown; the result itself is unchanged and the "restore" links bring a message back.
- **Grouping** (`group=class`): inside each file the messages are grouped by kind, instead of being listed in the order of the file.
- **Folding** (`fold=1`): the reports of the files are collapsed, except those named in `open` (each file is a native `<details>`
  element, so the browser also folds and unfolds one file without a request; `open` keeps the file that you are working in open
  when a dismiss link reloads the page).

Because the state is the address, it can be bookmarked or sent to a co-author, and it needs no cookie, session or file. The limits
(`MAX_CLASSES`, `MAX_ITEMS`) keep the address below what web servers accept (Apache: 8190 bytes).
"""

import hashlib
import re
from dataclasses import dataclass, replace

MAX_CLASSES = 40
MAX_ITEMS = 120
MAX_OPEN = 40
_CODE = re.compile(r"[0-9A-Za-z]{1,24}")


def item_key(group: str, filename: str, error: dict) -> str:
    """Twelve hex digits identifying one message (see the module docstring)"""
    text = "\0".join([group, filename, error["msg"], error.get("pre", ""), error.get("offending", ""), error.get("post", "")])
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def _codes(text: str | None, limit: int) -> tuple[str, ...]:
    found = [code for code in (text or "").split(",") if _CODE.fullmatch(code)]
    return tuple(dict.fromkeys(found))[:limit]  # no duplicates, capped; malformed codes are ignored


@dataclass(frozen=True)
class View:
    hide: tuple[str, ...] = ()  # dismissed classes
    skip: tuple[str, ...] = ()  # dismissed single messages
    group: str = "line"  # "line" or "class"
    fold: bool = False
    opened: tuple[str, ...] = ()  # anchors of the files that are open although `fold` is set

    @classmethod
    def from_args(cls, args) -> "View":
        """From the query of a GET or the fields of a form (anything that has `.get`); never raises"""
        return cls(
            hide=_codes(args.get("hide"), MAX_CLASSES),
            skip=_codes(args.get("skip"), MAX_ITEMS),
            group="class" if args.get("group") == "class" else "line",
            fold=args.get("fold") == "1",
            opened=_codes(args.get("open"), MAX_OPEN),
        )

    def query(self) -> dict:
        """The query parameters of this view (defaults left out)"""
        parameters = {"hide": ",".join(self.hide), "skip": ",".join(self.skip), "open": ",".join(self.opened) if self.fold else ""}
        if self.group == "class":
            parameters["group"] = "class"
        if self.fold:
            parameters["fold"] = "1"
        return {name: value for name, value in parameters.items() if value}

    def changed(self, **changes) -> "View":
        return replace(self, **changes)


def apply(files: list[dict], images: list[dict], view: View) -> dict:
    """What the result page shows. `files` and `images` are the groups `{"name", "errors": [{"msg", "cls", ...}]}` of the result.

    Returns `{"files", "images", "hidden", "dismissed_classes", "dismissed_items", "links"}`. A file is `{"name", "anchor", "open",
    "total", "count", "sections"}`; a section is `{"id", "cls", "msg", "color", "count", "query", "next", "errors"}` (one section
    without `cls` when listed by line), an error is the checker's data plus `id`, `item_query`/`item_next` (dismiss this message) and
    `class_query`/`class_next` (dismiss all like it): the parameters of the link and the anchor of what follows."""
    hidden_classes, hidden_items = set(view.hide), set(view.skip)
    class_text, class_hidden, dismissed, hidden = {}, {}, [], 0
    out = {"files": [], "images": []}
    for kind, entries in (("files", files), ("images", images)):
        for number, entry in enumerate(entries):
            anchor = f"{kind[0]}{number}"
            visible = []
            for index, error in enumerate(entry["errors"]):
                key = item_key(kind, entry["name"], error)
                class_text.setdefault(error["cls"], error["msg"])
                if error["cls"] in hidden_classes:
                    class_hidden[error["cls"]] = class_hidden.get(error["cls"], 0) + 1
                    hidden += 1
                elif key in hidden_items:
                    hidden += 1
                    dismissed.append((entry["name"], error, key))
                else:
                    visible.append(dict(error, key=key, id=f"{anchor}-{index}"))
            # a dismiss link reloads the page: keep this file open if the files are folded
            here = view.changed(opened=(*view.opened, anchor)) if view.fold and anchor not in view.opened else view
            if view.group == "class":
                by_class = {}
                for error in visible:
                    by_class.setdefault(error["cls"], []).append(error)
                sections = [{"cls": cls, "msg": errors[0]["msg"], "color": errors[0]["color"], "errors": errors} for cls, errors in by_class.items()]
            else:
                sections = [{"cls": None, "errors": visible}] if visible else []
            for number_s, section in enumerate(sections):
                section["id"] = f"{anchor}-g{number_s}"
                section["count"] = len(section["errors"])
                following = f"{anchor}-g{number_s + 1}" if number_s + 1 < len(sections) else anchor
                if section["cls"]:
                    section["query"] = here.changed(hide=(*view.hide, section["cls"])[-MAX_CLASSES:]).query()
                    section["next"] = following
                for position, error in enumerate(section["errors"]):
                    after = section["errors"][position + 1 :]
                    if section["cls"]:  # grouped: what follows is the next message of the group, else the next group
                        error["item_next"] = after[0]["id"] if after else following
                    else:  # by line: the next message in the file
                        error["item_next"] = after[0]["id"] if after else anchor
                        error["class_next"] = next((e["id"] for e in after if e["cls"] != error["cls"]), anchor)
                        error["class_query"] = here.changed(hide=(*view.hide, error["cls"])[-MAX_CLASSES:]).query()
                    error["item_query"] = here.changed(skip=(*view.skip, error["key"])[-MAX_ITEMS:]).query()
            out[kind].append(
                {
                    "name": entry["name"], "anchor": anchor, "open": not view.fold or anchor in view.opened,
                    "total": len(entry["errors"]), "count": len(visible), "sections": sections,
                }  # fmt: skip
            )
    out["hidden"] = hidden
    out["grouped"] = view.group == "class"
    out["dismissed_classes"] = [
        {"msg": class_text.get(cls, cls), "count": class_hidden.get(cls, 0), "query": view.changed(hide=tuple(c for c in view.hide if c != cls)).query()}
        for cls in view.hide
    ]  # fmt: skip
    out["dismissed_items"] = [
        {"file": name, "line": error.get("line", ""), "offending": error.get("offending", ""), "msg": error["msg"],
         "query": view.changed(skip=tuple(i for i in view.skip if i != key)).query()}
        for name, error, key in dismissed
    ]  # fmt: skip
    out["links"] = {
        "by_line": view.changed(group="line").query(), "by_class": view.changed(group="class").query(),
        "fold": view.changed(fold=True, opened=()).query(), "unfold": view.changed(fold=False, opened=()).query(),
        "restore_all": view.changed(hide=(), skip=()).query(),
    }  # fmt: skip
    return out
