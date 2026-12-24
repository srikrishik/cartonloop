from pydantic import BaseModel


class Issue(BaseModel):
    field: str
    message: str
    row: int | None = None


class DataError(Exception):
    def __init__(self, status: int, *issues: Issue):
        super().__init__(issues[0].message)
        self.status = status
        self.issues = issues


def validation_issues(errors: list[dict], row: int | None = None) -> list[Issue]:
    return [
        Issue(
            field=".".join(str(part) for part in error["loc"] if part != "body") or "record",
            message=error["msg"].removeprefix("Value error, "),
            row=row,
        )
        for error in errors
    ]
