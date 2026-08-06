from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
from pathlib import Path


from mcp.server.mcpserver import MCPServer

# -----------------------------
# Configuration
# -----------------------------
DEFAULT_DB = Path(__file__).resolve().parent / "hr.db"
DB_PATH = Path(os.getenv("HR_DB_PATH", DEFAULT_DB))

EMPLOYEE_ID_RE = re.compile(r"^EMP\d{4,6}$")
DEPARTMENT_RE = re.compile(r"^[A-Za-z0-9 &-]{2,80}$")
VALID_LEAVE_TYPES = {"annual", "sick", "casual"}

mcp = MCPServer("Enterprise DB Tools")


def log(message: str) -> None:
    """
    MCP servers should not print normal logs to stdout,
    because stdout is used for MCP communication.
    Use stderr instead.
    """
    print(message, file=sys.stderr)


def json_response(payload: dict) -> str:
    return json.dumps(payload, indent=2, default=str)


def error_response(code: str, message: str) -> str:
    return json_response({
        "status": "error",
        "code": code,
        "message": message
    })


def connect_read_only() -> sqlite3.Connection:
    """
    Open SQLite in read-only mode.
    This is one of the main security controls in this project.
    """
    if not DB_PATH.exists():
        raise FileNotFoundError(f"Database not found at {DB_PATH}")

    conn = sqlite3.connect(
        f"{DB_PATH.resolve().as_uri()}?mode=ro",
        uri=True
    )
    conn.row_factory = sqlite3.Row

    try:
        conn.execute("PRAGMA query_only = ON")
    except sqlite3.Error:
        # Extra safeguard; read-only mode is already enforced
        pass

    return conn


def run_select(query: str, params: tuple = ()) -> list[dict]:
    """
    Only allow SELECT queries.
    In this app, all SQL is written by us, not by the user.
    """
    if not query.strip().upper().startswith("SELECT"):
        raise PermissionError("Only SELECT queries are allowed")

    conn = connect_read_only()
    try:
        cursor = conn.execute(query, params)
        return [dict(row) for row in cursor.fetchall()]
    finally:
        conn.close()


# -----------------------------
# Tool 1: get_leave_balance
# -----------------------------
@mcp.tool()
def get_leave_balance(employee_id: str) -> str:
    """
    Get leave balance details for one employee.
    Expected employee_id format: EMP0001
    """
    employee_id = str(employee_id or "").strip().upper()

    if not EMPLOYEE_ID_RE.match(employee_id):
        return error_response(
            "invalid_employee_id",
            "employee_id must be in the format EMP0001"
        )

    sql = """
        SELECT
            employee_id,
            full_name,
            department,
            leave_type,
            entitlement_days,
            used_days,
            pending_days,
            remaining_days,
            updated_at
        FROM v_leave_balance
        WHERE employee_id = ?
        ORDER BY leave_type
    """

    try:
        rows = run_select(sql, (employee_id,))
    except Exception as exc:
        log(f"get_leave_balance failed: {exc}")
        return error_response(
            "database_error",
            "Unable to retrieve leave balance right now."
        )

    if not rows:
        return json_response({
            "status": "not_found",
            "employee_id": employee_id,
            "balances": []
        })

    return json_response({
        "status": "ok",
        "employee_id": employee_id,
        "balances": rows
    })


# -----------------------------
# Tool 2: list_pending_approvals
# -----------------------------
@mcp.tool()
def list_pending_approvals(
    department: str | None = None,
    leave_type: str | None = None,
    limit: int = 20
) -> str:
    """
    List pending leave approval requests.
    Optional filters:
      - department, e.g. Engineering
      - leave_type, one of annual, sick, casual
    Limit must be between 1 and 100.
    """
    try:
        limit = int(limit)
    except (TypeError, ValueError):
        return error_response("invalid_limit", "limit must be an integer")

    if not 1 <= limit <= 100:
        return error_response("invalid_limit", "limit must be between 1 and 100")

    sql = """
        SELECT
            pa.approval_id,
            pa.employee_id,
            e.full_name,
            e.department,
            pa.leave_type,
            pa.start_date,
            pa.end_date,
            pa.days_requested,
            pa.reason,
            pa.submitted_at
        FROM pending_approvals pa
        JOIN employees e ON e.employee_id = pa.employee_id
        WHERE pa.status = 'pending'
    """

    params: list[str | int] = []

    if department is not None:
        department = str(department).strip()
        if department:
            if not DEPARTMENT_RE.match(department):
                return error_response(
                    "invalid_department",
                    "department contains invalid characters"
                )

            sql += " AND LOWER(e.department) = LOWER(?)"
            params.append(department)

    if leave_type is not None:
        leave_type = str(leave_type).strip().lower()
        if leave_type:
            if leave_type not in VALID_LEAVE_TYPES:
                return error_response(
                    "invalid_leave_type",
                    "leave_type must be one of: annual, sick, casual"
                )

            sql += " AND LOWER(pa.leave_type) = LOWER(?)"
            params.append(leave_type)

    sql += " ORDER BY pa.submitted_at DESC LIMIT ?"
    params.append(limit)

    try:
        rows = run_select(sql, tuple(params))
    except Exception as exc:
        log(f"list_pending_approvals failed: {exc}")
        return error_response(
            "database_error",
            "Unable to retrieve pending approvals right now."
        )

    return json_response({
        "status": "ok",
        "count": len(rows),
        "approvals": rows
    })


# -----------------------------
# Run server
# -----------------------------
if __name__ == "__main__":
    if not DB_PATH.exists():
        log(f"Warning: database not found at {DB_PATH}. Run scripts/init_db.py first.")

    mcp.run()