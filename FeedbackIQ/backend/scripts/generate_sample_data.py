"""Create a large, varied CSV of fictional customer comments for testing.

Usage (from the backend folder):
  python -m scripts.generate_sample_data                      # 2000 comments -> sample_bulk.csv
  python -m scripts.generate_sample_data --rows 20000 --weeks 12 --mood unhappy --out big.csv

Output columns: text, source, date.  Files stay under the 5 MB upload limit; larger sets are split into parts.
"""
import argparse
import csv
import io
import random
from datetime import date, timedelta

TEMPLATES = {
    # category: (kind, [templates])   {n} {secs} {device} {feature} {month} are filled in randomly
    "slow": ("neg", [
        "The app has become very slow since the last update.",
        "The {feature} takes ages to load on my {device}.",
        "Performance got noticeably worse after the {month} update.",
        "It keeps freezing when I open the {feature}.",
        "The app crashes whenever I try to upload a large file.",
        "Everything feels laggy compared to a few weeks ago.",
        "Loading the {feature} takes more than {secs} seconds every time.",
        "The loading spinner never stops on my {device}.",
        "Opening a project is slow since the new version came out.",
        "It used to be fast, but now it lags on every screen.",
        "Pages take forever to load on my {device}.",
    ]),
    "payment": ("neg", [
        "My card was charged twice and the payment still shows as failed.",
        "Payment keeps failing at checkout even though my card is fine.",
        "I was charged but my subscription did not activate.",
        "I requested a refund {n} weeks ago and still have not received it.",
        "The invoice shows the wrong amount and I cannot correct it.",
        "Retrying the payment gives an error every time.",
        "I got a duplicate charge on my card this month.",
        "Checkout froze after I entered my card details.",
    ]),
    "support_neg": ("neg", [
        "Support took {n} days to reply to my simple question.",
        "I have been waiting {n} days for the support team to respond to my ticket.",
        "The agent did not solve my problem and just closed the ticket.",
        "Nobody answered my ticket, so I had to ask again.",
        "Response times from support have gotten much longer.",
        "The helpdesk was friendly but could not fix my issue.",
        "Support replies take far too long and the answers feel copied and pasted.",
    ]),
    "support_pos": ("pos", [
        "Support answered within the hour and fixed my problem.",
        "The agent was friendly, patient and solved my issue quickly.",
        "Great support experience, they followed up to make sure everything worked.",
        "Very helpful support team, they explained every step.",
        "My ticket was handled in {n} hours, impressive.",
    ]),
    "ui_pos": ("pos", [
        "Love the new layout, it is so much easier to find things.",
        "The interface is clean and simple to use.",
        "Navigation is intuitive and I got started without any help.",
        "The design looks modern and professional.",
        "Setting everything up was easy and took only a few minutes.",
        "The menu is well organised and easy to follow on my {device}.",
        "Everything is where I expect it to be, really easy to use.",
    ]),
    "ui_neg": ("neg", [
        "The menu is hard to find on the mobile version.",
        "Navigation is confusing and I keep getting lost.",
        "The new layout is confusing compared to the old design.",
        "Search results feel irrelevant most of the time.",
        "The settings page is hard to find.",
        "The interface feels cluttered on my {device}.",
    ]),
    "price": ("mix", [
        "The price is fair for what you get.",
        "Great value for the subscription.",
        "Too expensive for the features offered.",
        "The cost went up this year and I am not sure it is worth it.",
        "Affordable plan and it does everything I need.",
        "Pricing is reasonable compared to other tools I tried.",
        "The subscription is a bit expensive for a small team.",
    ]),
    "reports": ("mix", [
        "Exporting a report to CSV works well.",
        "The report page is useful for my weekly meetings.",
        "Downloading reports sometimes gives an empty file.",
        "The reports are easy to share with my manager.",
    ]),
    "login": ("mix", [
        "I could not log in after resetting my password.",
        "The verification email never arrived so I could not sign in.",
        "Signing in with my account works smoothly.",
        "I keep getting logged out of my account every day.",
    ]),
    "avail": ("neg", [
        "The service was unavailable for most of Tuesday morning.",
        "There was an outage last week and no one told us.",
        "The app was down again during working hours.",
    ]),
    "request": ("neu", [
        "Would be great to use the app without internet.",
        "It would be nice to have an offline mode for travel.",
        "Please add a way to download reports as PDF.",
        "I wish I could export my dashboard as a PDF.",
        "It would be nice to have dark mode.",
        "Please add a dark theme, my eyes get tired at night.",
        "I wish I could share a dashboard with a link.",
        "Can you add a way to share reports with my team by link?",
        "Please add email alerts when something goes wrong.",
        "It would be great to get notifications for new issues.",
        "The app should include a way to filter by date range.",
    ]),
    "general_pos": ("pos", [
        "Overall I am very happy with the product.",
        "Works well for my daily tasks, thank you.",
        "Does exactly what I need.",
        "Really impressed with how reliable it has been.",
        "Best tool I have used for tracking my work.",
    ]),
    "neutral": ("neu", [
        "I use it a few times a week.",
        "It is okay, nothing special.",
        "Just started using it, still exploring.",
        "Not bad, but not great either.",
        "I switched from another tool a month ago.",
        "I use the web version on my {device}.",
    ]),
    "tricky": ("none", [
        "Oh great, another update that makes everything slower.",
        "Fantastic, the payment failed again.",
        "Wow, {n} days for a reply. Really fast.",
    ]),
}

SOURCES = {
    "slow": ["Review", "Support ticket", "Survey"], "payment": ["Support ticket", "Survey", "Review"],
    "support_neg": ["Support ticket", "Survey"], "support_pos": ["Support ticket", "Survey", "Review"],
    "request": ["Feedback form", "Survey"], "login": ["Support ticket", "Survey"], "avail": ["Support ticket", "Review"],
}
DEFAULT_SOURCES = ["Review", "Survey", "Feedback form"]

PREFIXES = ["", "", "", "", "Honestly, ", "To be honest, ", "Lately, ", "Since last week, ", "Quick note: ", "For me, ", "Update: "]
SUFFIXES = {
    "neg": ["Please look into it.", "This has happened more than once.", "I had to try again.", "It is getting frustrating.", "Hope this gets fixed soon."],
    "pos": ["Keep it up.", "Would recommend.", "Very happy so far.", "Thank you.", "Great job, team."],
    "neu": ["Just sharing my thoughts.", "That is all for now.", "Let me know if you need more details."],
}
FILL = {
    "device": ["phone", "laptop", "tablet", "work computer"],
    "feature": ["dashboard", "settings page", "home screen", "upload screen", "project list"],
    "month": ["September", "October", "November"],
}
MOOD = {  # weight multipliers by kind
    "balanced": {"pos": 1.0, "neg": 1.0},
    "happy": {"pos": 2.0, "neg": 0.5},
    "unhappy": {"pos": 0.5, "neg": 2.0},
}


def weight(cat: str, kind: str, recent: float, mood: str) -> float:
    """recent runs from 0 (oldest day) to 1 (today). Slowness complaints grow over time."""
    base = {"slow": 0.6 + 4.5 * recent**2, "payment": 1.8, "support_neg": 1.7, "support_pos": 1.2, "ui_pos": 3.2,
            "ui_neg": 1.0, "price": 2.0, "reports": 0.8, "login": 0.7, "avail": 0.4, "request": 2.2,
            "general_pos": 1.8, "neutral": 1.0, "tricky": 0.3}[cat]
    return base * MOOD[mood].get(kind, 1.0)


def make_comment(rng: random.Random, cat: str) -> str:
    kind, templates = TEMPLATES[cat]
    text = rng.choice(templates).format(
        n=rng.randint(2, 9), secs=rng.randint(8, 30),
        device=rng.choice(FILL["device"]), feature=rng.choice(FILL["feature"]), month=rng.choice(FILL["month"]),
    )
    prefix = rng.choice(PREFIXES)
    if prefix:
        if not text.startswith(("I ", "I'")):
            text = text[0].lower() + text[1:]
        text = prefix + text
    if kind in SUFFIXES and rng.random() < 0.35:
        text += " " + rng.choice(SUFFIXES[kind])
    return text


def to_csv(rows: list[tuple[str, str, str]]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["text", "source", "date"])
    w.writerows(rows)
    return buf.getvalue()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rows", type=int, default=2000)
    ap.add_argument("--weeks", type=int, default=8, help="spread the dates over this many weeks, ending today")
    ap.add_argument("--mood", choices=list(MOOD), default="balanced")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default="sample_bulk.csv")
    ap.add_argument("--max-mb", type=float, default=4.5, help="split into parts above this size (upload limit is 5 MB)")
    args = ap.parse_args()

    rng = random.Random(args.seed)
    today = date.today()
    days = max(1, args.weeks * 7)
    cats = list(TEMPLATES)
    rows = []
    for _ in range(args.rows):
        ago = rng.randint(0, days - 1)
        recent = 1 - ago / days
        ws = [weight(c, TEMPLATES[c][0], recent, args.mood) for c in cats]
        cat = rng.choices(cats, weights=ws)[0]
        rows.append((make_comment(rng, cat), rng.choice(SOURCES.get(cat, DEFAULT_SOURCES)), (today - timedelta(days=ago)).isoformat()))
    rows.sort(key=lambda r: r[2])

    limit = int(args.max_mb * 1024 * 1024)
    whole = to_csv(rows)
    if len(whole.encode("utf-8")) <= limit:
        parts = [(args.out, whole, len(rows))]
    else:
        per = max(1, int(len(rows) * limit / len(whole.encode("utf-8")) * 0.95))
        stem = args.out[:-4] if args.out.lower().endswith(".csv") else args.out
        parts = []
        for i in range(0, len(rows), per):
            chunk = rows[i:i + per]
            parts.append((f"{stem}_part{len(parts) + 1}.csv", to_csv(chunk), len(chunk)))
    for name, content, count in parts:
        with open(name, "w", encoding="utf-8", newline="") as f:
            f.write(content)
        print(f"Wrote {name}: {count} comments, {len(content.encode('utf-8')) / 1024:.0f} KB")
    print(f"Unique comments: {len({r[0] for r in rows})} of {len(rows)}")


if __name__ == "__main__":
    main()
