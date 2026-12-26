"""API errors with the standard codes from LLD section 7.1."""
from __future__ import annotations


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def invalid(msg: str) -> ApiError:
    return ApiError(422, "INVALID_INPUT", msg)


def not_found(what: str) -> ApiError:
    return ApiError(404, "NOT_FOUND", f"{what} not found")


def conflict(msg: str) -> ApiError:
    return ApiError(409, "CONFLICT", msg)


def wrong_stage(msg: str) -> ApiError:
    return ApiError(409, "NOT_PERMITTED_FOR_STAGE", msg)
