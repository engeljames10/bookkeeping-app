from datetime import date
import pandas as pd
import streamlit as st

from tracker_logic import (
    US_STATE_TAX_RATES,
    build_auto_description,
    build_general_ledger,
    build_traditional_journal,
    build_trial_balance,
    compute_financials,
    export_accounting_workbook,
    get_accounts_by_type,
    get_coa_df,
    get_settings,
    init_db,
    load_journal,
    monthly_cashflow_table,
    parse_account_label,
    post_balanced_entry,
    update_settings,
)

# Single Light Palette:
# #2b6777 (Deep Teal), #c8d8e4 (Ice Blue), #ffffff (White), #f2f2f2 (Light Gray), #52ab98 (Seafoam)
C_DARK = "#2b6777"
C_ICE = "#c8d8e4"
C_WHITE = "#ffffff"
C_BG = "#f2f2f2"
C_SEAFOAM = "#52ab98"

st.set_page_config(page_title="US Small Business Accounting & Ledger", layout="wide")
init_db()

st.markdown(
    f"""
    <style>
        .stApp, [data-testid="stAppViewContainer"], [data-testid="stHeader"] {{
            background-color: {C_BG} !important;
            color: {C_DARK} !important;
        }}
        [data-testid="stSidebar"] {{
            background-color: {C_WHITE} !important;
            border-right: 2px solid {C_ICE} !important;
        }}
        [data-testid="stSidebar"] * {{
            color: {C_DARK} !important;
        }}
        .stMarkdown, .stText, p, span, label, h1, h2, h3, h4 {{
            color: {C_DARK};
        }}
        .stTabs [data-baseweb="tab-list"] {{
            background-color: {C_WHITE};
            border: 1px solid {C_ICE};
            border-radius: 8px;
            padding: 4px 8px;
            gap: 6px;
        }}
        .stTabs [data-baseweb="tab"] {{
            background-color: {C_BG} !important;
            color: {C_DARK} !important;
            border-radius: 6px !important;
            font-weight: 600 !important;
            padding: 6px 14px !important;
        }}
        .stTabs [data-baseweb="tab"] * {{
            color: {C_DARK} !important;
        }}
        .stTabs [aria-selected="true"] {{
            background-color: {C_DARK} !important;
            color: {C_WHITE} !important;
        }}
        .stTabs [aria-selected="true"] * {{
            color: {C_WHITE} !important;
        }}
        .stTabs [data-baseweb="tab-highlight"] {{
            background-color: {C_SEAFOAM} !important;
        }}
        .ui-card {{
            background-color: {C_WHITE};
            border: 1px solid {C_ICE};
            border-top: 4px solid {C_DARK};
            border-radius: 10px;
            padding: 16px 18px;
            margin-bottom: 14px;
            color: {C_DARK};
        }}
        .ui-card-seafoam {{
            border-top: 4px solid {C_SEAFOAM};
        }}
        .ui-label {{
            font-size: 12px;
            font-weight: 700;
            letter-spacing: 0.05em;
            text-transform: uppercase;
            color: {C_DARK};
            margin-bottom: 4px;
        }}
        .ui-value {{
            font-size: 26px;
            font-weight: 800;
            color: {C_DARK};
            margin-bottom: 4px;
        }}
        .ui-sub {{
            font-size: 12px;
            color: {C_DARK};
            opacity: 0.85;
        }}
        .badge {{
            display: inline-block;
            background-color: {C_ICE};
            color: {C_DARK};
            font-size: 12px;
            font-weight: 600;
            padding: 3px 9px;
            border-radius: 999px;
            margin-right: 6px;
            margin-top: 6px;
        }}
        .badge-seafoam {{
            background-color: {C_SEAFOAM};
            color: {C_WHITE};
        }}
        .stButton > button, .stDownloadButton > button {{
            background-color: {C_DARK} !important;
            color: {C_WHITE} !important;
            border: 1px solid {C_DARK} !important;
            border-radius: 6px !important;
            font-weight: 600 !important;
        }}
        .stButton > button *, .stDownloadButton > button * {{
            color: {C_WHITE} !important;
        }}
        .stButton > button:hover, .stDownloadButton > button:hover {{
            background-color: {C_SEAFOAM} !important;
            border-color: {C_SEAFOAM} !important;
            color: {C_WHITE} !important;
        }}
    </style>
    """,
    unsafe_allow_html=True,
)

settings = get_settings()
states_list = sorted(US_STATE_TAX_RATES.keys())

# ---------------- SIDEBAR: 50-STATE DROPDOWN + AUTO TAX RATE ----------------
with st.sidebar:
    st.markdown(f"### {settings['business_name']}")
    st.caption("U.S. State & Tax Configuration")

    current_state_idx = (
        states_list.index(settings["us_state"])
        if settings["us_state"] in states_list
        else states_list.index("Texas")
    )
    selected_state = st.selectbox(
        "U.S. State (All 50 States)", states_list, index=current_state_idx
    )
    auto_state_rate = US_STATE_TAX_RATES[selected_state]

    if "last_state" not in st.session_state or st.session_state["last_state"] != selected_state:
        st.session_state["last_state"] = selected_state
        st.session_state["tax_rate_input"] = float(auto_state_rate)

    if "tax_rate_input" not in st.session_state:
        st.session_state["tax_rate_input"] = float(settings["tax_rate"] * 100.0)

    with st.form("settings_form"):
        biz_name = st.text_input("Business Name", value=settings["business_name"])
        start_cash = st.number_input(
            "Starting Cash ($)",
            min_value=0.0,
            value=settings["starting_cash"],
            step=100.0,
            format="%.2f",
        )
        st.caption(f"Suggested {selected_state} state tax rate: **{auto_state_rate:.2f}%**")
        tax_rate_pct = st.number_input(
            "Applicable Tax Rate (%)",
            min_value=0.0,
            max_value=60.0,
            key="tax_rate_input",
            step=0.1,
            format="%.2f",
        )
        if st.form_submit_button("Apply & Save Settings", use_container_width=True):
            update_settings(biz_name, selected_state, start_cash, tax_rate_pct / 100.0)
            st.success("Settings saved.")
            st.rerun()

settings = get_settings()
journal_df = load_journal()
trad_journal_df = build_traditional_journal(journal_df)
ledger_df = build_general_ledger(journal_df)
tb_df = build_trial_balance(journal_df)
fin = compute_financials(journal_df, settings["tax_rate"])
monthly_df = monthly_cashflow_table(journal_df)
coa_df = get_coa_df()

# Top Header Card
st.markdown(
    f"""
    <div class="ui-card ui-card-seafoam" style="padding: 14px 20px;">
        <span style="font-size: 23px; font-weight: 800; color: {C_DARK};">
            {settings['business_name']}
        </span>
        <span class="badge badge-seafoam" style="margin-left: 10px;">
            State: {settings['us_state']}
        </span>
        <span class="badge">
            Tax Rate: {settings['tax_rate']*100:.2f}%
        </span>
        <span class="badge">
            Cash Balance: ${fin['cash_balance']:,.2f}
        </span>
        <span class="badge">
            Owner Draws: ${fin['owner_draws']:,.2f}
        </span>
    </div>
    """,
    unsafe_allow_html=True,
)

tabs = st.tabs(
    [
        "Overview Cards",
        "1. Income & Expense",
        "2. Assets, Liabilities & Draws",
        "3. Journal & Ledger",
        "4. Trial Balance & Statements",
        "Chart of Accounts",
    ]
)

# ---------------- TAB 0: OVERVIEW CARDS ----------------
with tabs[0]:
    r1_1, r1_2, r1_3 = st.columns(3)
    with r1_1:
        st.markdown(
            f"""
            <div class="ui-card">
                <div class="ui-label">RECEIVABLES & CASH</div>
                <div class="ui-value">${fin['cash_balance']:,.2f}</div>
                <div class="ui-sub">Cash & Bank (1010) • Open A/R (1100): ${fin['unpaid_receivables']:,.2f}</div>
                <span class="badge badge-seafoam">Cash: ${fin['cash_balance']:,.2f}</span>
                <span class="badge">A/R: ${fin['unpaid_receivables']:,.2f}</span>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with r1_2:
        st.markdown(
            f"""
            <div class="ui-card ui-card-seafoam">
                <div class="ui-label">INCOME & EXPENSES</div>
                <div class="ui-value">${fin['net_income']:,.2f}</div>
                <div class="ui-sub">Net Income (Rev ${fin['total_income']:,.2f} − Exp ${fin['total_expenses']:,.2f})</div>
                <span class="badge badge-seafoam">Rev: ${fin['total_income']:,.2f}</span>
                <span class="badge">Exp: ${fin['total_expenses']:,.2f}</span>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with r1_3:
        st.markdown(
            f"""
            <div class="ui-card">
                <div class="ui-label">ASSETS, LIABILITIES & DRAWS</div>
                <div class="ui-value">${fin['total_assets']:,.2f}</div>
                <div class="ui-sub">Assets (1xxx) • Liabilities (2xxx): ${fin['total_liabilities']:,.2f} • Draws: ${fin['owner_draws']:,.2f}</div>
                <span class="badge">Liab: ${fin['total_liabilities']:,.2f}</span>
                <span class="badge badge-seafoam">Draws: ${fin['owner_draws']:,.2f}</span>
            </div>
            """,
            unsafe_allow_html=True,
        )

    c_left, c_right = st.columns([1.2, 1.0])
    with c_left:
        st.markdown(
            '<div class="ui-card"><div class="ui-label">MONTHLY CASH FLOW & PROFIT</div></div>',
            unsafe_allow_html=True,
        )
        st.dataframe(monthly_df.set_index("Month"), use_container_width=True)

    with c_right:
        st.markdown(
            '<div class="ui-card ui-card-seafoam"><div class="ui-label">REVENUE VS. EXPENSES BY MONTH</div></div>',
            unsafe_allow_html=True,
        )
        st.bar_chart(
            monthly_df.set_index("Month")[["Revenue ($)", "Expenses ($)"]],
            color=[C_DARK, C_SEAFOAM],
            height=260,
        )

    wb_bytes = export_accounting_workbook(
        coa_df, trad_journal_df, ledger_df, tb_df, monthly_df, fin
    )
    st.download_button(
        label="Download Full Accounting Workbook (.xlsx)",
        data=wb_bytes,
        file_name="us_accounting_cycle_workbook.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

# ---------------- TAB 1: REACTIVE INCOME & EXPENSE ENTRY (AUTO DESCRIPTION) ----------------
with tabs[1]:
    st.markdown(
        '<div class="ui-card"><div class="ui-label">RECORD INCOME OR EXPENSE (AUTO-GENERATED JOURNAL DESCRIPTION)</div></div>',
        unsafe_allow_html=True,
    )

    top_c1, top_c2, top_c3 = st.columns([1.2, 2.0, 1.8])
    ie_kind = top_c1.selectbox("Entry Type", ["Income", "Expense"], key="ie_entry_type")
    acc_options = get_accounts_by_type(ie_kind)
    ie_acc_label = top_c2.selectbox(
        f"{ie_kind} Account (#)",
        acc_options,
        key=f"ie_acc_select_{ie_kind}",
    )
    settlement_options = (
        ["Received in Cash (1010)", "Billed on Account / Receivable (1100)"]
        if ie_kind == "Income"
        else ["Paid in Cash (1010)", "On Account / Payable (2010)"]
    )
    settlement = top_c3.selectbox(
        "Settlement Method",
        settlement_options,
        key=f"ie_settle_select_{ie_kind}",
    )

    f1, f2, f3 = st.columns([1.1, 1.3, 2.2])
    ie_date = f1.date_input("Date", value=date.today(), key="ie_date")
    ie_amount = f2.number_input("Amount ($)", min_value=0.01, step=25.0, format="%.2f", key="ie_amount")
    ie_ref = f3.text_input("Optional Ref / Invoice #", placeholder="e.g., INV-104 or Stripe", key="ie_ref")

    acc_num, acc_name = parse_account_label(ie_acc_label)
    auto_ie_desc = build_auto_description(
        category_mode=ie_kind,
        detail_choice=settlement,
        acc_num=acc_num,
        acc_name=acc_name,
        amount=float(ie_amount),
        ref_note=ie_ref,
    )
    st.info(f"**Auto Journal Description:** {auto_ie_desc}")

    if st.button("Post Income / Expense Entry", key="post_ie_btn"):
        amt = float(ie_amount)
        if ie_kind == "Income":
            if settlement.startswith("Received"):
                lines = [
                    ("1010", "Cash & Bank", "Asset", amt, 0.0),
                    (acc_num, acc_name, "Income", 0.0, amt),
                ]
                st_lbl = "Cash Received"
            else:
                lines = [
                    ("1100", "Accounts Receivable", "Asset", amt, 0.0),
                    (acc_num, acc_name, "Income", 0.0, amt),
                ]
                st_lbl = "Unpaid / Open"
        else:
            if settlement.startswith("Paid in Cash"):
                lines = [
                    (acc_num, acc_name, "Expense", amt, 0.0),
                    ("1010", "Cash & Bank", "Asset", 0.0, amt),
                ]
                st_lbl = "Paid"
            else:
                lines = [
                    (acc_num, acc_name, "Expense", amt, 0.0),
                    ("2010", "Accounts Payable", "Liability", 0.0, amt),
                ]
                st_lbl = "Unpaid / Payable"

        post_balanced_entry(
            entry_date=ie_date.isoformat(),
            entry_group=ie_kind,
            description=auto_ie_desc,
            lines=lines,
            status=st_lbl,
            notes=ie_ref,
        )
        st.success(f"Posted: {auto_ie_desc}")
        st.rerun()

# ---------------- TAB 2: ASSETS, LIABILITIES & DRAWS (AUTO DESCRIPTION) ----------------
with tabs[2]:
    st.markdown(
        '<div class="ui-card ui-card-seafoam"><div class="ui-label">RECORD ASSETS, LIABILITIES & OWNER WITHDRAWALS (AUTO-GENERATED DESCRIPTION)</div></div>',
        unsafe_allow_html=True,
    )

    al_actions = [
        "Existing Asset (Opening Capital)",
        "Purchase Asset with Cash",
        "Purchase Asset on Credit / Loan",
        "Withdraw Cash (Owner's Draw)",
        "Withdraw Asset (Owner's Draw)",
        "Incur Liability (Loan / Payable)",
        "Pay Down Liability with Cash",
    ]
    a_top1, a_top2 = st.columns([1.8, 2.0])
    al_action = a_top1.selectbox("Action", al_actions, key="al_action_select")

    if al_action == "Withdraw Cash (Owner's Draw)":
        al_choices = ["1010 - Cash & Bank"]
        acc_field_label = "Cash Account Withdrawn From (#)"
    elif al_action in {"Incur Liability (Loan / Payable)", "Pay Down Liability with Cash"}:
        al_choices = get_accounts_by_type("Liability")
        acc_field_label = "Target Liability Account (#)"
    else:
        al_choices = get_accounts_by_type("Asset", exclude_cash=True)
        acc_field_label = "Target Asset Account (#)"

    al_acc_label = a_top2.selectbox(
        acc_field_label,
        al_choices,
        key=f"al_acc_select_{al_action}",
    )

    af1, af2, af3 = st.columns([1.1, 1.3, 2.2])
    al_date = af1.date_input("Date", value=date.today(), key="al_date")
    al_amount = af2.number_input("Amount ($)", min_value=0.01, step=50.0, format="%.2f", key="al_amount")
    al_ref = af3.text_input("Optional Ref / Note", placeholder="e.g., Serial # or loan ref", key="al_ref")

    acc_num, acc_name = parse_account_label(al_acc_label)
    auto_al_desc = build_auto_description(
        category_mode="AssetLiabDraw",
        detail_choice=al_action,
        acc_num=acc_num,
        acc_name=acc_name,
        amount=float(al_amount),
        ref_note=al_ref,
    )
    st.info(f"**Auto Journal Description:** {auto_al_desc}")

    if st.button("Post Asset / Liability / Draw Entry", key="post_al_btn"):
        amt = float(al_amount)
        if al_action == "Existing Asset (Opening Capital)":
            lines = [
                (acc_num, acc_name, "Asset", amt, 0.0),
                ("3010", "Owner's Capital", "Equity", 0.0, amt),
            ]
            grp, st_lbl = "Existing Asset", "Posted"
        elif al_action == "Purchase Asset with Cash":
            lines = [
                (acc_num, acc_name, "Asset", amt, 0.0),
                ("1010", "Cash & Bank", "Asset", 0.0, amt),
            ]
            grp, st_lbl = "Asset Purchase", "Paid"
        elif al_action == "Purchase Asset on Credit / Loan":
            lines = [
                (acc_num, acc_name, "Asset", amt, 0.0),
                ("2100", "Notes & Loans Payable", "Liability", 0.0, amt),
            ]
            grp, st_lbl = "Asset Financing", "Financed"
        elif al_action == "Withdraw Cash (Owner's Draw)":
            lines = [
                ("3020", "Owner's Draws", "Equity", amt, 0.0),
                ("1010", "Cash & Bank", "Asset", 0.0, amt),
            ]
            grp, st_lbl = "Owner Cash Draw", "Withdrawn"
        elif al_action == "Withdraw Asset (Owner's Draw)":
            lines = [
                ("3020", "Owner's Draws", "Equity", amt, 0.0),
                (acc_num, acc_name, "Asset", 0.0, amt),
            ]
            grp, st_lbl = "Owner Asset Draw", "Withdrawn"
        elif al_action == "Incur Liability (Loan / Payable)":
            lines = [
                ("1010", "Cash & Bank", "Asset", amt, 0.0),
                (acc_num, acc_name, "Liability", 0.0, amt),
            ]
            grp, st_lbl = "Liability Incurred", "Active"
        else:
            lines = [
                (acc_num, acc_name, "Liability", amt, 0.0),
                ("1010", "Cash & Bank", "Asset", 0.0, amt),
            ]
            grp, st_lbl = "Liability Payment", "Paid"

        post_balanced_entry(
            entry_date=al_date.isoformat(),
            entry_group=grp,
            description=auto_al_desc,
            lines=lines,
            status=st_lbl,
            notes=al_ref,
        )
        st.success(f"Posted: {auto_al_desc}")
        st.rerun()

# ---------------- TAB 3: TRADITIONAL GENERAL JOURNAL & LEDGER ----------------
with tabs[3]:
    st.markdown(
        '<div class="ui-card ui-card-seafoam"><div class="ui-label">GENERAL JOURNAL (TRADITIONAL DEBIT / INDENTED CREDIT FORMAT)</div></div>',
        unsafe_allow_html=True,
    )
    st.dataframe(trad_journal_df, use_container_width=True, hide_index=True)

    st.markdown(
        '<div class="ui-card"><div class="ui-label">GENERAL LEDGER (ACCOUNT RUNNING BALANCES)</div></div>',
        unsafe_allow_html=True,
    )
    f1, f2, f3 = st.columns([1.2, 2.0, 1.6])
    type_filter = f1.selectbox("Account Type", ["All", "Asset", "Liability", "Equity", "Income", "Expense"])
    search_q = f2.text_input("Search Acct #, Account Name, or Description", placeholder="e.g., 1010, Cash, Retainer...")
    acc_filter = f3.selectbox(
        "Specific Account",
        ["All Accounts"] + [f"{r['Account #']} - {r['Account Name']}" for _, r in coa_df.iterrows()],
    )

    view_gl = ledger_df.copy()
    if not view_gl.empty:
        if type_filter != "All":
            view_gl = view_gl[view_gl["Type"] == type_filter]
        if acc_filter != "All Accounts":
            f_num, _ = parse_account_label(acc_filter)
            view_gl = view_gl[view_gl["Acct #"] == f_num]
        if search_q.strip():
            q = search_q.strip().lower()
            mask = (
                view_gl["Acct #"].astype(str).str.lower().str.contains(q, na=False)
                | view_gl["Account Name"].str.lower().str.contains(q, na=False)
                | view_gl["Description"].str.lower().str.contains(q, na=False)
            )
            view_gl = view_gl[mask]

    st.dataframe(view_gl, use_container_width=True, hide_index=True)

# ---------------- TAB 4: TRIAL BALANCE & FINANCIAL STATEMENTS ----------------
with tabs[4]:
    tb_dr_sum = round(float(tb_df["Debit Balance ($)"].sum()), 2)
    tb_cr_sum = round(float(tb_df["Credit Balance ($)"].sum()), 2)
    balanced_msg = (
        "Balanced (Total Debits = Total Credits)"
        if abs(tb_dr_sum - tb_cr_sum) < 0.01
        else "Out of Balance"
    )

    st.markdown(
        f"""
        <div class="ui-card">
            <div class="ui-label">TRIAL BALANCE</div>
            <div class="ui-value">{balanced_msg}</div>
            <div class="ui-sub">Total Debit Balances: ${tb_dr_sum:,.2f} • Total Credit Balances: ${tb_cr_sum:,.2f}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.dataframe(tb_df, use_container_width=True, hide_index=True)

    s1, s2 = st.columns(2)
    with s1:
        st.markdown(
            '<div class="ui-card ui-card-seafoam"><div class="ui-label">INCOME STATEMENT (PROFIT & LOSS)</div></div>',
            unsafe_allow_html=True,
        )
        inc_stmt = pd.DataFrame(
            [
                {"Line Item": "Total Revenue / Income (4xxx)", "Amount ($)": round(fin["total_income"], 2)},
                {"Line Item": "Total Expenses (5xxx)", "Amount ($)": round(fin["total_expenses"], 2)},
                {"Line Item": "Net Income (Before Tax)", "Amount ($)": round(fin["net_income"], 2)},
                {
                    "Line Item": f"Estimated State Tax ({settings['tax_rate']*100:.2f}%)",
                    "Amount ($)": round(fin["estimated_tax"], 2),
                },
                {"Line Item": "Net Income After Estimated Tax", "Amount ($)": round(fin["net_after_tax"], 2)},
            ]
        )
        st.dataframe(inc_stmt, use_container_width=True, hide_index=True)

    with s2:
        st.markdown(
            '<div class="ui-card"><div class="ui-label">BALANCE SHEET SUMMARY</div></div>',
            unsafe_allow_html=True,
        )
        bs_stmt = pd.DataFrame(
            [
                {"Line Item": "Total Assets (1xxx)", "Amount ($)": round(fin["total_assets"], 2)},
                {"Line Item": "Total Liabilities (2xxx)", "Amount ($)": round(fin["total_liabilities"], 2)},
                {"Line Item": "Owner's Draws (3020)", "Amount ($)": round(fin["owner_draws"], 2)},
                {"Line Item": "Total Equity (incl. Net Income)", "Amount ($)": round(fin["total_equity_incl_ni"], 2)},
                {
                    "Line Item": "Liabilities + Equity",
                    "Amount ($)": round(fin["total_liabilities"] + fin["total_equity_incl_ni"], 2),
                },
            ]
        )
        st.dataframe(bs_stmt, use_container_width=True, hide_index=True)

# ---------------- TAB 5: CHART OF ACCOUNTS ----------------
with tabs[5]:
    st.markdown(
        '<div class="ui-card"><div class="ui-label">CHART OF ACCOUNTS</div></div>',
        unsafe_allow_html=True,
    )
    st.dataframe(coa_df, use_container_width=True, hide_index=True)