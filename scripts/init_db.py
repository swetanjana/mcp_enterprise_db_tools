import os
import random
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

DEFAULT_DB = Path(__file__).resolve().parent.parent / "hr.db"
DB_PATH = Path(os.getenv("HR_DB_PATH", DEFAULT_DB))

SCHEMA = """
DROP VIEW IF EXISTS v_leave_balance;
DROP TABLE IF EXISTS pending_approvals;
DROP TABLE IF EXISTS leave_balances;
DROP TABLE IF EXISTS employees;

CREATE TABLE employees (
    employee_id TEXT PRIMARY KEY,
    full_name TEXT NOT NULL,
    department TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL
);

CREATE TABLE leave_balances (
    employee_id TEXT NOT NULL,
    leave_type TEXT NOT NULL,
    entitlement_days INTEGER NOT NULL,
    used_days INTEGER NOT NULL,
    pending_days INTEGER NOT NULL,
    remaining_days INTEGER NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (employee_id, leave_type),
    FOREIGN KEY (employee_id) REFERENCES employees(employee_id)
);

CREATE TABLE pending_approvals (
    approval_id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id TEXT NOT NULL,
    leave_type TEXT NOT NULL,
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    days_requested REAL NOT NULL,
    reason TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    submitted_at TEXT NOT NULL,
    FOREIGN KEY (employee_id) REFERENCES employees(employee_id)
);

CREATE VIEW v_leave_balance AS
SELECT
    e.employee_id,
    e.full_name,
    e.department,
    lb.leave_type,
    lb.entitlement_days,
    lb.used_days,
    lb.pending_days,
    lb.remaining_days,
    lb.updated_at
FROM leave_balances lb
JOIN employees e ON e.employee_id = lb.employee_id;

CREATE INDEX idx_leave_balances_employee ON leave_balances(employee_id);
CREATE INDEX idx_pending_employee ON pending_approvals(employee_id);
CREATE INDEX idx_pending_status ON pending_approvals(status);
"""


def main():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    if DB_PATH.exists():
        DB_PATH.unlink()

    conn = sqlite3.connect(DB_PATH)
    conn.executescript(SCHEMA)

    random.seed(42)

    departments = [
        "Engineering",
        "Finance",
        "People Ops",
        "Sales",
        "Support",
        "Legal",
    ]

    first_names = [
        "Ava", "Liam", "Noah", "Emma", "Olivia", "Ethan", "Mia", "Lucas",
        "Sofia", "Mason", "Isla", "Aiden", "Zara", "Leo", "Nina", "Omar",
        "Priya", "Ravi", "Mei", "Diego"
    ]

    last_names = [
        "Smith", "Johnson", "Lee", "Patel", "Brown", "Garcia", "Kim",
        "Nguyen", "Williams", "Chen", "Davis", "Martinez", "Lopez",
        "Wilson", "Anderson", "Thomas", "Walker", "Young", "Hall", "Allen"
    ]

    leave_policies = [
        ("annual", 20),
        ("sick", 10),
        ("casual", 5),
    ]

    now = datetime.now(timezone.utc).isoformat()

    employees = []
    used_names = set()

    # 120 employees, more than 100 mock records
    for i in range(1, 121):
        while True:
            full_name = f"{random.choice(first_names)} {random.choice(last_names)}"
            if full_name not in used_names:
                used_names.add(full_name)
                break

        employee_id = f"EMP{i:04d}"
        department = random.choice(departments)
        employees.append((employee_id, full_name, department, "active", now))

    conn.executemany(
        "INSERT INTO employees VALUES (?, ?, ?, ?, ?)",
        employees
    )

    balances = []
    for employee_id, full_name, department, status, created_at in employees:
        for leave_type, entitlement in leave_policies:
            used = random.randint(0, entitlement)
            max_pending = min(4, entitlement - used)
            pending = random.randint(0, max_pending)
            remaining = entitlement - used - pending

            balances.append((
                employee_id,
                leave_type,
                entitlement,
                used,
                pending,
                remaining,
                now
            ))

    conn.executemany(
        "INSERT INTO leave_balances VALUES (?, ?, ?, ?, ?, ?, ?)",
        balances
    )

    approvals = []
    reasons = [
        "Vacation",
        "Family event",
        "Medical appointment",
        "Personal day",
        "Travel",
        "Recovery time",
    ]

    # 140 pending approvals
    for _ in range(140):
        employee_id, _, _, _, _ = random.choice(employees)
        leave_type = random.choice([policy[0] for policy in leave_policies])

        start = datetime.now(timezone.utc).date() + timedelta(days=random.randint(1, 45))
        days_requested = random.choice([0.5, 1.0, 2.0, 3.0, 5.0])
        end = start + timedelta(days=max(0, int(days_requested) - 1))

        submitted = datetime.now(timezone.utc) - timedelta(
            days=random.randint(0, 10),
            hours=random.randint(0, 23),
            minutes=random.randint(0, 59)
        )

        approvals.append((
            employee_id,
            leave_type,
            start.isoformat(),
            end.isoformat(),
            days_requested,
            random.choice(reasons),
            "pending",
            submitted.isoformat()
        ))

    conn.executemany(
        """
        INSERT INTO pending_approvals
            (employee_id, leave_type, start_date, end_date, days_requested, reason, status, submitted_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        approvals
    )

    conn.commit()

    counts = {
        table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        for table in ["employees", "leave_balances", "pending_approvals"]
    }

    print(f"Created database at: {DB_PATH}")
    print(f"Record counts: {counts}")

    conn.close()


if __name__ == "__main__":
    main()