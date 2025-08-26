"""
Fides Dashboard - Streamlit App
Operation Fidelis Bat - The ultimate friend-tiering dashboard

How to run:
1. Save this file as `fides_dashboard_streamlit.py`.
2. In the environment where Streamlit is installed, run:
   streamlit run fides_dashboard_streamlit.py

Features:
- Persistent CSV storage in ./fides_data/fides_data.csv and logs in ./fides_data/fides_log.csv
- Add / edit friends (tiers 0-5), privileges, trust score, status, notes
- Update tiers and trust with event logging (timestamped)
- Tier distribution chart and individual trust timeline charts (matplotlib)
- Import / Export CSV, download charts
- Simple rule automation examples (demote after N ignores)

Note: This app uses matplotlib for plotting (complies with guidelines).
"""

import streamlit as st
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from datetime import datetime, date
import os
import io

# ------------------
# Configuration
# ------------------
DATA_DIR = "./fides_data"
DATA_CSV = os.path.join(DATA_DIR, "fides_data.csv")
LOG_CSV = os.path.join(DATA_DIR, "fides_log.csv")
os.makedirs(DATA_DIR, exist_ok=True)

DEFAULT_COLUMNS = ["name","tier","privileges","trust_score","last_interaction","status","notes"]
TIERS_LABELS = {
    0: "Tier 0 - Inner (Full Access)",
    1: "Tier 1 - Trusted Ally",
    2: "Tier 2 - Conditional",
    3: "Tier 3 - Acquaintance",
    4: "Tier 4 - Contact",
    5: "Tier 5 - Blocked / Toxic"
}

# ------------------
# Persistence helpers
# ------------------

def init_data():
    # Seed example data if file doesn't exist
    if not os.path.exists(DATA_CSV):
        today = date.today()
        seed = pd.DataFrame([
            {"name":"Alpha","tier":0,"privileges":"full-access","trust_score":92.0,"last_interaction":str(today),"status":"active","notes":"inner circle"},
            {"name":"Beta","tier":1,"privileges":"collab","trust_score":70.0,"last_interaction":str(today - pd.Timedelta(days=3)),"status":"active","notes":"helps sometimes"},
            {"name":"Gamma","tier":3,"privileges":"chat","trust_score":40.0,"last_interaction":str(today - pd.Timedelta(days=10)),"status":"active","notes":"neutral"},
            {"name":"Delta","tier":5,"privileges":"none","trust_score":10.0,"last_interaction":str(today - pd.Timedelta(days=30)),"status":"blocked","notes":"toxic"}
        ])
        seed.to_csv(DATA_CSV, index=False)

    if not os.path.exists(LOG_CSV):
        logs = pd.DataFrame(columns=["timestamp","name","event","from_tier","to_tier","delta_trust","reason"])
        logs.to_csv(LOG_CSV, index=False)


def load_data():
    init_data()
    df = pd.read_csv(DATA_CSV)
    # normalize
    for c in DEFAULT_COLUMNS:
        if c not in df.columns:
            df[c] = ""
    df["tier"] = df["tier"].astype(int)
    df["trust_score"] = df["trust_score"].astype(float)
    df["last_interaction"] = pd.to_datetime(df["last_interaction"], errors="coerce").dt.date
    return df


def save_data(df):
    df_copy = df.copy()
    # Ensure date serializable
    df_copy["last_interaction"] = df_copy["last_interaction"].astype(str)
    df_copy.to_csv(DATA_CSV, index=False)


def load_logs():
    init_data()
    logs = pd.read_csv(LOG_CSV)
    return logs


def save_log(entry: dict):
    logs = load_logs()
    logs = pd.concat([logs, pd.DataFrame([entry])], ignore_index=True)
    logs.to_csv(LOG_CSV, index=False)

# ------------------
# Business logic
# ------------------

def log_event(name, event, from_tier=None, to_tier=None, delta_trust=None, reason=""):
    entry = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "name": name,
        "event": event,
        "from_tier": from_tier,
        "to_tier": to_tier,
        "delta_trust": delta_trust,
        "reason": reason
    }
    save_log(entry)


def add_friend(df, name, tier=4, privileges="chat", trust_score=50, status="active", notes=""):
    if name in df["name"].values:
        return df, False, "Name exists"
    new = pd.DataFrame([{
        "name": name,
        "tier": int(tier),
        "privileges": privileges,
        "trust_score": float(trust_score),
        "last_interaction": date.today(),
        "status": status,
        "notes": notes
    }])
    df = pd.concat([df, new], ignore_index=True)
    save_data(df)
    log_event(name, "add", from_tier=None, to_tier=tier, delta_trust=trust_score, reason="added via UI")
    return df, True, "Added"


def update_tier(df, name, to_tier, reason=""):
    if name not in df["name"].values:
        return df, False, "Name not found"
    idx = df.index[df["name"]==name][0]
    from_tier = int(df.at[idx, "tier"])
    df.at[idx, "tier"] = int(to_tier)
    df.at[idx, "last_interaction"] = date.today()
    save_data(df)
    log_event(name, "tier_change", from_tier=from_tier, to_tier=to_tier, delta_trust=None, reason=reason)
    return df, True, f"Tier {from_tier} -> {to_tier}"


def adjust_trust(df, name, delta, reason=""):
    if name not in df["name"].values:
        return df, False, "Name not found"
    idx = df.index[df["name"]==name][0]
    old = float(df.at[idx, "trust_score"])
    new = float(np.clip(old + float(delta), 0, 100))
    df.at[idx, "trust_score"] = new
    df.at[idx, "last_interaction"] = date.today()
    save_data(df)
    log_event(name, "trust_adjust", from_tier=None, to_tier=None, delta_trust=float(delta), reason=reason)
    return df, True, f"Trust {old} -> {new}"

# ------------------
# Plotting helpers (matplotlib only)
# ------------------

def plot_tier_distribution(df):
    fig, ax = plt.subplots()
    counts = df["tier"].value_counts().sort_index()
    # Ensure all tiers 0-5 present
    idx = list(range(0,6))
    counts = counts.reindex(idx, fill_value=0)
    ax.bar([str(i) for i in counts.index], counts.values)
    ax.set_title("Fides: Friend Distribution by Tier")
    ax.set_xlabel("Tier (0=Inner, 5=Arkham)")
    ax.set_ylabel("Count")
    plt.tight_layout()
    return fig


def plot_trust_timeline(name):
    logs = load_logs()
    df = load_data()
    if name not in df["name"].values:
        return None, "Name not found"
    base_trust = float(df.loc[df["name"]==name, "trust_score"].values[0])
    person_logs = logs[logs["name"]==name].copy()
    if person_logs.empty:
        # flat line
        dates = [date.today() - pd.Timedelta(days=14), date.today()]
        trusts = [base_trust, base_trust]
    else:
        person_logs = person_logs.dropna(subset=["delta_trust"])
        if person_logs.empty:
            dates = [date.today() - pd.Timedelta(days=14), date.today()]
            trusts = [base_trust, base_trust]
        else:
            person_logs["timestamp"] = pd.to_datetime(person_logs["timestamp"]).dt.date
            person_logs = person_logs.sort_values("timestamp")
            # back-calc start trust by subtracting cumulative deltas
            cum = person_logs["delta_trust"].astype(float).sum()
            start = base_trust - cum
            dates = [person_logs["timestamp"].min() - pd.Timedelta(days=1)]
            trusts = [start]
            current = start
            for _, row in person_logs.iterrows():
                current += float(row["delta_trust"])
                dates.append(row["timestamp"])
                trusts.append(current)
    fig, ax = plt.subplots()
    ax.plot(dates, trusts, marker="o")
    ax.set_title(f"Trust Timeline: {name}")
    ax.set_ylabel("Trust Score")
    ax.set_xlabel("Date")
    plt.tight_layout()
    return fig, "ok"

# ------------------
# Streamlit UI
# ------------------

st.set_page_config(page_title="Fides Dashboard - Operation Fidelis Bat", page_icon="🦇", layout="wide")
st.title("🦇 Fides Dashboard — Operation Fidelis Bat")
st.markdown("Manage your social clearance levels with logging, charts, and persistence.")

# Load data once
if "df" not in st.session_state:
    st.session_state.df = load_data()
if "logs" not in st.session_state:
    st.session_state.logs = load_logs()

# --- Layout ---
col1, col2 = st.columns([1,2])

with col1:
    st.header("Quick Actions")
    st.subheader("Add Friend")
    with st.form("add_friend_form"):
        name = st.text_input("Name")
        tier = st.selectbox("Tier", options=list(TIERS_LABELS.keys()), format_func=lambda x: f"{x} - {TIERS_LABELS[x]}")
        privileges = st.text_input("Privileges (comma-separated)", value="chat")
        trust_score = st.number_input("Trust Score (0-100)", min_value=0.0, max_value=100.0, value=50.0)
        status = st.selectbox("Status", ["active","inactive","blocked"], index=0)
        notes = st.text_area("Notes (optional)")
        add_sub = st.form_submit_button("Add")
    if add_sub:
        if not name:
            st.error("Name required")
        else:
            st.session_state.df, ok, msg = add_friend(st.session_state.df, name.strip(), tier, privileges, trust_score, status, notes)
            st.session_state.logs = load_logs()
            if ok:
                st.success(msg)
            else:
                st.error(msg)

    st.subheader("Update / Manage")
    with st.form("manage_form"):
        sel_name = st.selectbox("Select person to manage", options=list(st.session_state.df["name"]))
        new_tier = st.selectbox("New Tier", options=list(TIERS_LABELS.keys()), index=3, format_func=lambda x: f"{x} - {TIERS_LABELS[x]}")
        trust_delta = st.number_input("Trust delta (+/-)", value=0.0)
        reason = st.text_input("Reason (optional)")
        manage_sub = st.form_submit_button("Apply")
    if manage_sub:
        if trust_delta != 0.0:
            st.session_state.df, ok, msg = adjust_trust(st.session_state.df, sel_name, trust_delta, reason)
            if ok:
                st.success(msg)
            else:
                st.error(msg)
        if new_tier is not None:
            st.session_state.df, ok, msg = update_tier(st.session_state.df, sel_name, new_tier, reason)
            if ok:
                st.success(msg)
            else:
                st.error(msg)
        st.session_state.logs = load_logs()

    st.subheader("Import / Export")
    uploaded = st.file_uploader("Import CSV (columns: name,tier,privileges,trust_score,last_interaction,status,notes)", type=["csv"])
    if uploaded is not None:
        try:
            new_df = pd.read_csv(uploaded)
            # basic validation
            missing = [c for c in DEFAULT_COLUMNS if c not in new_df.columns]
            if missing:
                st.error(f"Missing columns: {missing}")
            else:
                new_df["tier"] = new_df["tier"].astype(int)
                new_df["trust_score"] = new_df["trust_score"].astype(float)
                # convert last_interaction to date
                new_df["last_interaction"] = pd.to_datetime(new_df["last_interaction"], errors="coerce").dt.date
                save_data(new_df)
                st.session_state.df = load_data()
                st.success("Imported CSV and saved")
        except Exception as e:
            st.error(f"Import failed: {e}")

    csv_data = st.session_state.df.to_csv(index=False).encode("utf-8")
    st.download_button("Download CSV", csv_data, "fides_data_export.csv", "text/csv")

    log_data = load_logs().to_csv(index=False).encode("utf-8")
    st.download_button("Download Logs", log_data, "fides_logs.csv", "text/csv")

    if st.button("Reset to seed data (Confirm)"):
        try:
            os.remove(DATA_CSV)
            os.remove(LOG_CSV)
        except Exception:
            pass
        init_data()
        st.session_state.df = load_data()
        st.session_state.logs = load_logs()
        st.success("Reset and reloaded seed data")

with col2:
    st.header("Dashboard")
    st.subheader("Friend Table")
    st.dataframe(st.session_state.df.sort_values(["tier","trust_score"], ascending=[True, False]).reset_index(drop=True), use_container_width=True)

    st.subheader("Tier Distribution")
    fig = plot_tier_distribution(st.session_state.df)
    st.pyplot(fig)

    st.subheader("Individual Trust Timeline")
    person = st.selectbox("Select person for timeline", options=list(st.session_state.df["name"]))
    if st.button("Generate Timeline"):
        fig_t, status = plot_trust_timeline(person)
        if fig_t is None:
            st.error(status)
        else:
            st.pyplot(fig_t)
            # provide download
            buf = io.BytesIO()
            fig_t.savefig(buf, format="png")
            buf.seek(0)
            st.download_button("Download Timeline PNG", buf, file_name=f"trust_timeline_{person}.png", mime="image/png")

    st.subheader("Logs")
    st.dataframe(load_logs().sort_values("timestamp", ascending=False).head(200), use_container_width=True)

# ------------------
# Optional: Simple automation rules (examples)
# ------------------

st.markdown("---")
with st.expander("Automation & Rules (examples)"):
    st.write("You can enable simple rules that automatically demote or flag users based on interactions. These are examples — modify to taste.")
    rule_ignore = st.checkbox("Auto-demote: If last interaction > 60 days -> demote by 1 tier", value=False)
    if st.button("Run Rules"):
        changed = 0
        df = st.session_state.df.copy()
        today = date.today()
        for idx, row in df.iterrows():
            last = row["last_interaction"]
            if pd.isna(last):
                last = today - pd.Timedelta(days=9999)
            if isinstance(last, str):
                try:
                    last = pd.to_datetime(last).date()
                except Exception:
                    last = today - pd.Timedelta(days=9999)
            days = (today - last).days
            if rule_ignore and days > 60 and row["tier"] < 5:
                new_t = min(5, row["tier"] + 1)
                df.at[idx, "tier"] = new_t
                log_event(row["name"], "auto_demote", from_tier=row["tier"], to_tier=new_t, reason="inactive >60d")
                changed += 1
        if changed > 0:
            save_data(df)
            st.session_state.df = load_data()
            st.success(f"Applied rules. {changed} changes made.")
        else:
            st.info("No changes made by rules.")

st.markdown("---")
st.caption("Operation Fidelis Bat — Built for Aayan")

# End of file
