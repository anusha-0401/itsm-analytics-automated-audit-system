import numpy as np
import pandas as pd

# Item, category, service, owner, type, symptom, probable cause, prevention
CAT = [
    (
        "Password reset",
        "Identity",
        "Credentials",
        "Access",
        "Request",
        "Locked out after sign-in",
        "Expired credentials",
        "Enable self-service recovery",
    ),
    (
        "Laptop performance",
        "Devices",
        "Laptop",
        "Desktop",
        "Incident",
        "Slow startup after login",
        "Startup load",
        "Review startup agents",
    ),
    (
        "Printer and scanner",
        "Devices",
        "Print",
        "Desktop",
        "Incident",
        "Print jobs stuck in queue",
        "Spooler crash",
        "Update print drivers",
    ),
    (
        "Network connectivity",
        "Network",
        "LAN",
        "Infrastructure",
        "Incident",
        "Connection drops on office floor",
        "Switch instability",
        "Inspect switch logs",
    ),
    (
        "Microsoft 365",
        "Software",
        "Licensing",
        "Cloud",
        "Request",
        "Need a subscription for onboarding",
        "Licence allocation",
        "Automate onboarding licences",
    ),
    (
        "Outlook",
        "Software",
        "Email",
        "Cloud",
        "Incident",
        "Mailbox no longer syncing",
        "Corrupt profile",
        "Add mailbox health checks",
    ),
    (
        "VPN",
        "Network",
        "Remote",
        "Infrastructure",
        "Incident",
        "Remote tunnel keeps disconnecting",
        "Gateway timeout",
        "Monitor gateway capacity",
    ),
    (
        "Application errors",
        "Software",
        "ERP",
        "Applications",
        "Incident",
        "Error while submitting order",
        "Integration timeout",
        "Trace service latency",
    ),
    (
        "Hardware failure",
        "Devices",
        "Repair",
        "Desktop",
        "Incident",
        "Screen fails to power on",
        "Adapter fault",
        "Maintain spare adapters",
    ),
    (
        "Access management",
        "Identity",
        "Permissions",
        "Access",
        "Request",
        "Need shared drive permissions",
        "Role change",
        "Review role templates",
    ),
]


def generate(n: int = 26000, seed: int = 42) -> pd.DataFrame:
    r = np.random.default_rng(seed)

    def pick(xs, p=None):
        return r.choice(xs, n, p=p)

    def chance(v):
        return r.random(n) < v

    dates = pd.date_range("2025-01-01", periods=365)
    w = np.where(dates.weekday < 5, 1, 0.23) * np.where(
        dates.month.isin([1, 7, 11]), 1.42, 1
    )
    hours = np.array([1] * 8 + [5, 11, 14, 12, 7, 8, 10, 10, 8, 6, 4] + [2] * 5)
    c = pd.DatetimeIndex(pick(dates, w / w.sum())) + pd.to_timedelta(
        pick(24, hours / hours.sum()) * 60 + pick(60), unit="m"
    )
    idx = pick(10, [0.19, 0.12, 0.08, 0.12, 0.08, 0.09, 0.11, 0.08, 0.05, 0.08])
    item, cat, sub, team, kind, sym, cause, _ = np.array(CAT)[idx].T
    site = pick(6)
    impact = pick([1, 2, 3], [0.14, 0.37, 0.49])
    urgency = pick([1, 2, 3])
    p = np.where(chance(0.07), pick([1, 2, 3, 4]), np.minimum(4, impact + urgency - 1))
    tech = pick(12, np.array([20, 15, 12, 10, 9, 8, 7, 6, 5, 4, 3, 1]) / 100)
    dep = chance(0.09)
    response = r.lognormal(-1, 0.96, n) * p**1.3
    duration = response + r.lognormal(0.6, 1, n) * p**1.4 * (1 + dep * 6) * (
        1 + tech / 20
    ) * np.where(idx == 8, 2, 1)
    end = pd.Timestamp("2026-01-01")
    a = c + pd.to_timedelta(response, "h")
    b = c + pd.to_timedelta(duration, "h")
    paused = dep & (duration > response + 4)
    pending = chance(0.022) | (dep & chance(0.12))
    a = a.where(a < end)
    b = b.where((b < end) & ~pending)
    close = b + pd.to_timedelta(pick(48) + 1, "h")
    close = close.where((close < end) & ~chance(0.02))
    priority = np.char.add("P", p.astype(str))
    subject = np.char.add(np.char.add(item, " / "), sym)

    def utc(t):
        return (
            t.tz_localize("Asia/Kolkata").tz_convert("UTC").tz_localize(None).floor("s")
        )

    d = pd.DataFrame(
        dict(
            ticket_id=[f"SD-{i + 100001}" for i in range(n)],
            client=np.array(["Orbin Vale", "Mintara Loop", "Kestrel Loom"])[site // 2],
            site=np.array(
                ["Aster 01", "Birch 02", "Cove 03", "Dune 04", "Elm 05", "Fern 06"]
            )[site],
            created=utc(c),
            first_response=utc(a),
            resolved=utc(b),
            closed=utc(close),
            ticket_type=np.where(chance(0.04), "Request", kind),
            subject=subject,
            description=np.char.add(
                np.char.add(sym, " on asset "), pick(3500).astype(str)
            ),
            category=np.select([chance(0.05), chance(0.04)], ["", "Other"], cat),
            sub_category=np.select([chance(0.06), chance(0.04)], ["", "Other"], sub),
            item=item,
            priority=priority,
            severity=np.char.add("S", impact.astype(str)),
            impact=impact,
            urgency=urgency,
            status=np.select(
                [close.notna(), b.notna(), pending],
                ["Closed", "Resolved", "Pending"],
                "Open",
            ),
            technician=np.char.add("Agent ", (101 + tech).astype(str)),
            workgroup=np.where(chance(0.06), "Triage", team),
            remarks=np.select(
                [b.isna(), chance(0.05), chance(0.1)],
                ["", "", pick(["Done", "OK", "Resolved", "Checked"])],
                np.char.add(
                    cause, " corrected. Verified service recovery with the requester."
                ),
            ),
            pending_reason=np.where(
                pending, np.where(dep, "Third party", "Awaiting user"), ""
            ),
            reopens=chance(0.08).astype(int) * pick([1, 1, 2]),
            csat=np.where(
                b.notna() & chance(0.6),
                np.clip(pick([3, 4, 5, 5]) - (duration > 24), 1, 5),
                np.nan,
            ),
            source=pick(["Portal", "Email", "Phone", "Chat"]),
            root_cause=np.where(b.notna() & chance(0.66), cause, ""),
            pause_start=utc(a.where(paused)),
            pause_end=utc(
                (a + pd.Timedelta(hours=4)).where(
                    paused & (a < end - pd.Timedelta(hours=4))
                )
            ),
        )
    )
    k = n // 55
    if k:
        d.iloc[-k:, 1:] = d.iloc[:k, 1:].values
    return d.sort_values("created").reset_index(drop=True)
