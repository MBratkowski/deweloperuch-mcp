"""A stand-in of GitHub's issues behind the ``gh`` CLI, for the report of the live check."""

import json
from typing import Any

import report_live_check as check

REPO = "MBratkowski/deweloperuch-mcp"


class FakeGitHub:
    """One repository's issues behind ``gh api`` and ``gh label create``."""

    def __init__(self) -> None:
        self.issues: list[dict[str, Any]] = []

    def __call__(self, *arguments: str) -> str:
        if arguments[0] == "label":
            return ""
        fields = [arguments[i + 1] for i, word in enumerate(arguments) if word == "-f"]
        values = dict(field.split("=", 1) for field in fields)
        path = next(word for word in arguments if word.startswith("repos/"))
        path = path.removeprefix(f"repos/{REPO}/issues").split("?")[0]
        if not path:
            if not values:
                return json.dumps([issue for issue in self.issues if issue["state"] == "open"])
            return json.dumps(self.add(check.AUTHOR, values["title"], values["body"]))
        issue = self.issues[int(path.split("/")[1]) - 1]
        if path.endswith("/comments"):
            if not values:
                return json.dumps([issue["said"]])
            self.say(issue, check.AUTHOR, values["body"])
        else:
            issue["state"] = values["state"]
        return "{}"

    def add(self, author: str, title: str, body: str) -> dict[str, Any]:
        issue = {
            "number": len(self.issues) + 1,
            "state": "open",
            "title": title,
            "body": body,
            "user": {"login": author},
            "said": [],
        }
        self.issues.append(issue)
        return issue

    @staticmethod
    def say(issue: dict[str, Any], author: str, body: str) -> None:
        issue["said"].append({"user": {"login": author}, "body": body})
