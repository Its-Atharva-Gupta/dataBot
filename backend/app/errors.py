"""Errors a visitor can see. Each has a stable code for the front end and a message a non-technical
person can act on."""

from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse


class AppError(Exception):
    status = 400

    def __init__(self, code: str, message: str, status: int | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        if status is not None:
            self.status = status


def unsupported_type(ext: str) -> AppError:
    if ext in (".xls",):
        return AppError("unsupported_type", "This is an old-style .xls file. Open it in Excel, save it as .xlsx, and upload it again.", 415)
    if not ext:
        return AppError("unsupported_type", "This file has no extension. Upload a .csv or .xlsx file.", 415)
    return AppError("unsupported_type", f"This is a {ext} file. Upload a .csv or .xlsx file.", 415)


def not_really(ext: str) -> AppError:
    return AppError("unsupported_type", f"This file is named {ext} but its contents are not a {ext} spreadsheet. Export it again as .csv or .xlsx.", 415)


def empty_file() -> AppError:
    return AppError("empty_file", "This file is empty.")


def no_rows() -> AppError:
    return AppError("no_rows", "The file has column headers but no rows.")


def too_large(max_mb: int) -> AppError:
    return AppError("too_large", f"This file is over {max_mb} MB. The demo handles files up to {max_mb} MB.", 413)


def too_many_rows(rows: int, max_rows: int) -> AppError:
    return AppError("too_many_rows", f"This file has {rows:,} rows. The demo handles up to {max_rows:,}.", 413)


def unreadable(detail: str) -> AppError:
    return AppError("unreadable_file", f"The file couldn't be read: {detail}")


def no_number_columns() -> AppError:
    return AppError(
        "no_number_columns",
        "No number columns found. The dashboard needs at least one column of numbers, like sales or counts.",
        422,
    )


def not_found() -> AppError:
    return AppError("dataset_not_found", "This file is no longer available. Files are deleted an hour after last use. Upload it again.", 404)


async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(status_code=exc.status, content={"code": exc.code, "message": exc.message})
