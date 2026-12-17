import io
import sqlite3
import pandas as pd

DB_PATH = "bookkeeping.db"

US_STATE_TAX_RATES = {
    "Alabama": 5.0,
    "Alaska": 0.0,
    "Arizona": 2.5,
    "Arkansas": 3.9,
    "California": 8.84,
    "Colorado": 4.4,
    "Connecticut": 6.99,
    "Delaware": 6.6,
    "Florida": 0.0,
    "Georgia": 5.19,
    "Hawaii": 6.4,
    "Idaho": 5.695,
    "Illinois": 4.95,
    "Indiana": 3.0,
    "Iowa": 3.8,
    "Kansas": 5.7,
    "Kentucky": 4.0,
    "Louisiana": 3.0,
    "Maine": 7.15,
    "Maryland": 5.75,
    "Massachusetts": 5.0,
    "Michigan": 4.25,
    "Minnesota": 9.85,
    "Mississippi": 4.4,
    "Missouri": 4.8,
    "Montana": 5.9,
    "Nebraska": 5.2,
    "Nevada": 0.0,
    "New Hampshire": 0.0,
    "New Jersey": 6.37,
    "New Mexico": 5.9,
    "New York": 6.85,
    "North Carolina": 3.99,
    "North Dakota": 2.5,
    "Ohio": 3.5,
    "Oklahoma": 4.75,
    "Oregon": 9.9,
    "Pennsylvania": 3.07,
    "Rhode Island": 5.99,
    "South Carolina": 6.2,
    "South Dakota": 0.0,
    "Tennessee": 0.0,
    "Texas": 0.0,
    "Utah": 4.55,
    "Vermont": 8.75,
    "Virginia": 5.75,
    "Washington": 0.0,
    "West Virginia": 4.82,
    "Wisconsin": 7.65,
    "Wyoming": 0.0,
}

# (account_number, account_name, account_type, normal_balance)
CHART_OF_ACCOUNTS = [
    ("1010", "Cash & Bank", "Asset", "Debit"),
    ("1100", "Accounts Receivable", "Asset", "Debit"),
    ("1200", "Equipment & Computers", "Asset", "Debit"),
    ("1210", "Office Furniture & Gear", "Asset", "Debit"),
    ("1300", "Prepaid Expenses", "Asset", "Debit"),
    ("2010", "Accounts Payable", "Liability", "Credit"),
    ("2100", "Notes & Loans Payable", "Liability", "Credit"),
    ("2200", "Estimated Taxes Payable", "Liability", "Credit"),
    ("3010", "Owner's Capital", "Equity", "Credit"),
    ("3020", "Owner's Draws", "Equity", "Debit"),
    ("4010", "Service & Retainer Revenue", "Income", "Credit"),
    ("4020", "Product & Digital Sales", "Income", "Credit"),
    ("4090", "Other Income", "Income", "Credit"),
    ("5010", "Software & Subscriptions", "Expense", "Debit"),
    ("5020", "Contractor Payments", "Expense", "Debit"),
    ("5030", "Marketing & Ads", "Expense", "Debit"),
    ("5040", "Office Supplies", "Expense", "Debit"),
    ("5050", "Rent & Utilities", "Expense", "Debit"),
    ("5060", "Travel & Meals", "Expense", "Debit"),
    ("5090", "Other Expense", "Expense", "Debit"),
]


def get_coa_df() -> pd.DataFrame:
    return pd.DataFrame(
        CHART_OF_ACCOUNTS,
        columns=["Account #", "Account Name", "Account Type", "Normal Balance"],
    )


def get_accounts_by_type(acc_type: str, exclude_cash: bool = False) -> list[str]:
    result = []
    for num, name, t, _ in CHART_OF_ACCOUNTS:
        if t == acc_type:
            if exclude_cash and num == "1010":
                continue
            result.append(f"{num} - {name}")
    return result


def parse_account_label(label: str) -> tuple[str, str]:
    parts = label.split(" - ", 1)
    return parts[0].strip(), parts[1].strip() if len(parts) > 1 else label.strip()


def build_auto_description(
    category_mode: str,
    detail_choice: str,
    acc_num: str,
    acc_name: str,
    amount: float,
    ref_note: str = "",
) -> str:
    """Automatically generate a clear accounting journal description from transaction fields."""
    amt_str = f"${float(amount):,.2f}"
    clean_ref = f" [Ref: {ref_note.strip()}]" if ref_note and ref_note.strip() else ""

    if category_mode == "Income":
        if detail_choice.startswith("Received"):
            return f"Cash received for {acc_name} ({acc_num}) — {amt_str}{clean_ref}"
        return f"Billed on account (A/R) for {acc_name} ({acc_num}) — {amt_str}{clean_ref}"

    if category_mode == "Expense":
        if detail_choice.startswith("Paid in Cash"):
            return f"Paid {acc_name} ({acc_num}) in cash — {amt_str}{clean_ref}"
        return f"Incurred {acc_name} ({acc_num}) on account (A/P) — {amt_str}{clean_ref}"

    # Assets, Liabilities & Owner Draws
    if detail_choice == "Existing Asset (Opening Capital)":
        return f"Recorded existing asset in {acc_name} ({acc_num}) as owner capital — {amt_str}{clean_ref}"
    if detail_choice == "Purchase Asset with Cash":
        return f"Purchased asset ({acc_num} - {acc_name}) with cash — {amt_str}{clean_ref}"
    if detail_choice == "Purchase Asset on Credit / Loan":
        return f"Purchased asset ({acc_num} - {acc_name}) on loan/credit — {amt_str}{clean_ref}"
    if detail_choice == "Withdraw Cash (Owner's Draw)":
        return f"Owner cash withdrawal from Cash & Bank (1010) — {amt_str}{clean_ref}"
    if detail_choice == "Withdraw Asset (Owner's Draw)":
        return f"Owner withdrawal of asset ({acc_num} - {acc_name}) — {amt_str}{clean_ref}"
    if detail_choice == "Incur Liability (Loan / Payable)":
        return f"Incurred liability ({acc_num} - {acc_name}) for cash — {amt_str}{clean_ref}"
    return f"Paid down liability ({acc_num} - {acc_name}) with cash — {amt_str}{clean_ref}"


def sync_opening_cash_entry(conn: sqlite3.Connection, starting_cash: float) -> None:
    amount = round(float(starting_cash), 2)
    existing_opening = conn.execute(
        "SELECT COUNT(*) FROM journal_entries WHERE tx_batch = 1 AND entry_group = 'Opening Balance'"
    ).fetchone()[0]

    if existing_opening > 0:
        conn.execute(
            """
            UPDATE journal_entries
            SET debit = ?
            WHERE tx_batch = 1 AND entry_group = 'Opening Balance' AND account_number = '1010'
            """,
            (amount,),
        )
        conn.execute(
            """
            UPDATE journal_entries
            SET credit = ?
            WHERE tx_batch = 1 AND entry_group = 'Opening Balance' AND account_number = '3010'
            """,
            (amount,),
        )
    elif amount > 0:
        conn.executemany(
            """
            INSERT INTO journal_entries
                (tx_batch, entry_date, entry_group, description, account_number,
                 account_name, account_type, debit, credit, status, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    1,
                    "2026-01-01",
                    "Opening Balance",
                    f"Opening cash balance — ${amount:,.2f}",
                    "1010",
                    "Cash & Bank",
                    "Asset",
                    amount,
                    0.0,
                    "Posted",
                    "Opening capital",
                ),
                (
                    1,
                    "2026-01-01",
                    "Opening Balance",
                    f"Opening cash balance — ${amount:,.2f}",
                    "3010",
                    "Owner's Capital",
                    "Equity",
                    0.0,
                    amount,
                    "Posted",
                    "Opening capital",
                ),
            ],
        )


def init_db(db_path: str = DB_PATH) -> None:
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS settings (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                business_name TEXT NOT NULL,
                us_state TEXT NOT NULL,
                starting_cash REAL NOT NULL,
                tax_rate REAL NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS journal_entries (
                line_id INTEGER PRIMARY KEY AUTOINCREMENT,
                tx_batch INTEGER NOT NULL DEFAULT 1,
                entry_date TEXT NOT NULL,
                entry_group TEXT NOT NULL,
                description TEXT NOT NULL,
                account_number TEXT NOT NULL,
                account_name TEXT NOT NULL,
                account_type TEXT NOT NULL,
                debit REAL NOT NULL DEFAULT 0.0,
                credit REAL NOT NULL DEFAULT 0.0,
                status TEXT NOT NULL DEFAULT 'Posted',
                notes TEXT
            )
            """
        )
        conn.execute(
            """
            INSERT OR IGNORE INTO settings
                (id, business_name, us_state, starting_cash, tax_rate)
            VALUES (1, 'My Studio LLC', 'Texas', 2500.0, 0.0)
            """
        )
        row = conn.execute("SELECT starting_cash FROM settings WHERE id = 1").fetchone()
        start_cash = float(row[0]) if row else 2500.0
        sync_opening_cash_entry(conn, start_cash)
        conn.commit()


def get_settings(db_path: str = DB_PATH) -> dict:
    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            "SELECT business_name, us_state, starting_cash, tax_rate FROM settings WHERE id = 1"
        ).fetchone()
    state_name = row[1] if row[1] in US_STATE_TAX_RATES else "Texas"
    return {
        "business_name": row[0],
        "us_state": state_name,
        "starting_cash": float(row[2]),
        "tax_rate": float(row[3]),
    }


def update_settings(
    business_name: str,
    us_state: str,
    starting_cash: float,
    tax_rate: float,
    db_path: str = DB_PATH,
) -> None:
    clean_cash = round(float(starting_cash), 2)
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            UPDATE settings
            SET business_name = ?, us_state = ?, starting_cash = ?, tax_rate = ?
            WHERE id = 1
            """,
            (
                business_name.strip() or "My Studio LLC",
                us_state,
                clean_cash,
                float(tax_rate),
            ),
        )
        sync_opening_cash_entry(conn, clean_cash)
        conn.commit()


def post_balanced_entry(
    entry_date: str,
    entry_group: str,
    description: str,
    lines: list[tuple[str, str, str, float, float]],
    status: str = "Posted",
    notes: str = "",
    db_path: str = DB_PATH,
) -> None:
    total_dr = round(sum(float(l[3]) for l in lines), 2)
    total_cr = round(sum(float(l[4]) for l in lines), 2)
    if abs(total_dr - total_cr) > 0.01 or total_dr <= 0:
        raise ValueError(f"Unbalanced journal entry: Debits={total_dr}, Credits={total_cr}")

    with sqlite3.connect(db_path) as conn:
        max_batch = conn.execute(
            "SELECT COALESCE(MAX(tx_batch), 0) FROM journal_entries"
        ).fetchone()[0]
        next_batch = int(max_batch) + 1

        for acc_num, acc_name, acc_type, dr, cr in lines:
            conn.execute(
                """
                INSERT INTO journal_entries
                    (tx_batch, entry_date, entry_group, description, account_number,
                     account_name, account_type, debit, credit, status, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    next_batch,
                    entry_date,
                    entry_group,
                    description.strip(),
                    acc_num,
                    acc_name,
                    acc_type,
                    round(float(dr), 2),
                    round(float(cr), 2),
                    status,
                    notes.strip(),
                ),
            )
        conn.commit()


def load_journal(db_path: str = DB_PATH) -> pd.DataFrame:
    with sqlite3.connect(db_path) as conn:
        df = pd.read_sql_query(
            "SELECT * FROM journal_entries ORDER BY entry_date ASC, tx_batch ASC, debit DESC, line_id ASC",
            conn,
        )
    if df.empty:
        return pd.DataFrame(
            columns=[
                "line_id",
                "tx_batch",
                "entry_date",
                "entry_group",
                "description",
                "account_number",
                "account_name",
                "account_type",
                "debit",
                "credit",
                "status",
                "notes",
            ]
        )
    df["debit"] = df["debit"].astype(float)
    df["credit"] = df["credit"].astype(float)
    return df


def build_traditional_journal(journal_df: pd.DataFrame) -> pd.DataFrame:
    if journal_df.empty:
        return pd.DataFrame(
            columns=[
                "JE #",
                "Date",
                "Acct #",
                "Account Titles & Explanation",
                "Debit ($)",
                "Credit ($)",
            ]
        )

    rows = []
    for batch_id, grp in journal_df.groupby("tx_batch", sort=True):
        first_row = grp.iloc[0]
        je_date = first_row["entry_date"]
        memo = first_row["description"]

        grp_sorted = grp.sort_values(by=["debit", "line_id"], ascending=[False, True])

        for idx, (_, r) in enumerate(grp_sorted.iterrows()):
            is_credit_only = float(r["credit"]) > 0 and float(r["debit"]) == 0
            title_display = (
                f"      {r['account_name']}" if is_credit_only else f"{r['account_name']}"
            )
            rows.append(
                {
                    "JE #": f"JE-{int(batch_id):04d}" if idx == 0 else "",
                    "Date": je_date if idx == 0 else "",
                    "Acct #": str(r["account_number"]),
                    "Account Titles & Explanation": title_display,
                    "Debit ($)": f"{float(r['debit']):,.2f}" if float(r["debit"]) > 0 else "",
                    "Credit ($)": f"{float(r['credit']):,.2f}" if float(r["credit"]) > 0 else "",
                }
            )

        rows.append(
            {
                "JE #": "",
                "Date": "",
                "Acct #": "",
                "Account Titles & Explanation": f"    {memo}",
                "Debit ($)": "",
                "Credit ($)": "",
            }
        )

    return pd.DataFrame(rows)


def build_general_ledger(journal_df: pd.DataFrame) -> pd.DataFrame:
    if journal_df.empty:
        return pd.DataFrame(
            columns=[
                "JE #",
                "Date",
                "Acct #",
                "Account Name",
                "Type",
                "Description",
                "Debit ($)",
                "Credit ($)",
                "Running Balance ($)",
                "Status",
            ]
        )

    normal_map = {num: norm for num, _, _, norm in CHART_OF_ACCOUNTS}
    df = journal_df.copy()

    def signed_delta(row) -> float:
        norm = normal_map.get(row["account_number"], "Debit")
        return (row["debit"] - row["credit"]) if norm == "Debit" else (row["credit"] - row["debit"])

    df["delta"] = df.apply(signed_delta, axis=1)
    df["running_bal"] = df.groupby("account_number")["delta"].cumsum()

    return pd.DataFrame(
        {
            "JE #": df["tx_batch"].apply(lambda x: f"JE-{int(x):04d}"),
            "Date": df["entry_date"],
            "Acct #": df["account_number"],
            "Account Name": df["account_name"],
            "Type": df["account_type"],
            "Description": df["description"],
            "Debit ($)": df["debit"].round(2),
            "Credit ($)": df["credit"].round(2),
            "Running Balance ($)": df["running_bal"].round(2),
            "Status": df["status"],
        }
    )


def build_trial_balance(journal_df: pd.DataFrame) -> pd.DataFrame:
    coa = get_coa_df()
    if journal_df.empty:
        coa["Total Debits ($)"] = 0.0
        coa["Total Credits ($)"] = 0.0
        coa["Debit Balance ($)"] = 0.0
        coa["Credit Balance ($)"] = 0.0
        return coa

    grouped = (
        journal_df.groupby("account_number", as_index=False)[["debit", "credit"]]
        .sum()
        .rename(
            columns={
                "account_number": "Account #",
                "debit": "Total Debits ($)",
                "credit": "Total Credits ($)",
            }
        )
    )
    tb = pd.merge(coa, grouped, on="Account #", how="left").fillna(
        {"Total Debits ($)": 0.0, "Total Credits ($)": 0.0}
    )

    dr_bal = []
    cr_bal = []
    for _, r in tb.iterrows():
        diff = r["Total Debits ($)"] - r["Total Credits ($)"]
        if diff >= 0:
            dr_bal.append(round(diff, 2))
            cr_bal.append(0.0)
        else:
            dr_bal.append(0.0)
            cr_bal.append(round(abs(diff), 2))

    tb["Total Debits ($)"] = tb["Total Debits ($)"].round(2)
    tb["Total Credits ($)"] = tb["Total Credits ($)"].round(2)
    tb["Debit Balance ($)"] = dr_bal
    tb["Credit Balance ($)"] = cr_bal
    return tb


def compute_financials(journal_df: pd.DataFrame, tax_rate: float) -> dict:
    if journal_df.empty:
        return {
            "total_income": 0.0,
            "total_expenses": 0.0,
            "net_income": 0.0,
            "estimated_tax": 0.0,
            "net_after_tax": 0.0,
            "total_assets": 0.0,
            "total_liabilities": 0.0,
            "total_equity_incl_ni": 0.0,
            "cash_balance": 0.0,
            "unpaid_receivables": 0.0,
            "unpaid_payables": 0.0,
            "owner_draws": 0.0,
        }

    inc_df = journal_df[journal_df["account_type"] == "Income"]
    exp_df = journal_df[journal_df["account_type"] == "Expense"]

    total_income = float((inc_df["credit"] - inc_df["debit"]).sum())
    total_expenses = float((exp_df["debit"] - exp_df["credit"]).sum())
    net_income = total_income - total_expenses
    estimated_tax = max(0.0, net_income * tax_rate)
    net_after_tax = net_income - estimated_tax

    assets_df = journal_df[journal_df["account_type"] == "Asset"]
    liab_df = journal_df[journal_df["account_type"] == "Liability"]
    eq_df = journal_df[journal_df["account_type"] == "Equity"]

    total_assets = float((assets_df["debit"] - assets_df["credit"]).sum())
    total_liabilities = float((liab_df["credit"] - liab_df["debit"]).sum())
    base_equity = float((eq_df["credit"] - eq_df["debit"]).sum())
    total_equity_incl_ni = base_equity + net_income

    draws_df = journal_df[journal_df["account_number"] == "3020"]
    owner_draws = float((draws_df["debit"] - draws_df["credit"]).sum())

    cash_df = journal_df[journal_df["account_number"] == "1010"]
    cash_balance = float((cash_df["debit"] - cash_df["credit"]).sum())

    ar_df = journal_df[journal_df["account_number"] == "1100"]
    unpaid_receivables = max(0.0, float((ar_df["debit"] - ar_df["credit"]).sum()))

    ap_df = journal_df[journal_df["account_number"] == "2010"]
    unpaid_payables = max(0.0, float((ap_df["credit"] - ap_df["debit"]).sum()))

    return {
        "total_income": total_income,
        "total_expenses": total_expenses,
        "net_income": net_income,
        "estimated_tax": estimated_tax,
        "net_after_tax": net_after_tax,
        "total_assets": total_assets,
        "total_liabilities": total_liabilities,
        "total_equity_incl_ni": total_equity_incl_ni,
        "cash_balance": cash_balance,
        "unpaid_receivables": unpaid_receivables,
        "unpaid_payables": unpaid_payables,
        "owner_draws": owner_draws,
    }


def monthly_cashflow_table(journal_df: pd.DataFrame) -> pd.DataFrame:
    months = [
        "Jan", "Feb", "Mar", "Apr", "May", "Jun",
        "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
    ]
    rows = []
    running_cash = 0.0
    parsed = (
        pd.to_datetime(journal_df["entry_date"], errors="coerce")
        if not journal_df.empty
        else pd.Series(dtype="datetime64[ns]")
    )

    for idx, m_name in enumerate(months, start=1):
        if not journal_df.empty:
            m_mask = parsed.dt.month == idx
            cash_mask = m_mask & (journal_df["account_number"] == "1010")
            cash_in = float(journal_df.loc[cash_mask, "debit"].sum())
            cash_out = float(journal_df.loc[cash_mask, "credit"].sum())

            inc_mask = m_mask & (journal_df["account_type"] == "Income")
            exp_mask = m_mask & (journal_df["account_type"] == "Expense")
            rev = float(
                (journal_df.loc[inc_mask, "credit"] - journal_df.loc[inc_mask, "debit"]).sum()
            )
            exp = float(
                (journal_df.loc[exp_mask, "debit"] - journal_df.loc[exp_mask, "credit"]).sum()
            )
        else:
            cash_in = cash_out = rev = exp = 0.0

        net_cash = cash_in - cash_out
        running_cash += net_cash
        rows.append(
            {
                "Month": m_name,
                "Revenue ($)": round(rev, 2),
                "Expenses ($)": round(exp, 2),
                "Net Income ($)": round(rev - exp, 2),
                "Cash In ($)": round(cash_in, 2),
                "Cash Out ($)": round(cash_out, 2),
                "Ending Cash ($)": round(running_cash, 2),
            }
        )

    return pd.DataFrame(rows)


def export_accounting_workbook(
    coa_df: pd.DataFrame,
    trad_journal_df: pd.DataFrame,
    ledger_df: pd.DataFrame,
    tb_df: pd.DataFrame,
    monthly_df: pd.DataFrame,
    fin: dict,
) -> bytes:
    buffer = io.BytesIO()
    fin_df = pd.DataFrame([fin])
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        fin_df.to_excel(writer, sheet_name="Financial_Summary", index=False)
        monthly_df.to_excel(writer, sheet_name="Monthly_Cash_Flow", index=False)
        tb_df.to_excel(writer, sheet_name="Trial_Balance", index=False)
        ledger_df.to_excel(writer, sheet_name="General_Ledger", index=False)
        trad_journal_df.to_excel(writer, sheet_name="General_Journal", index=False)
        coa_df.to_excel(writer, sheet_name="Chart_of_Accounts", index=False)
    buffer.seek(0)
    return buffer.getvalue()