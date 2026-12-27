"""Count the topics BERTopic finds in one user's comments.

Usage (from the backend folder, virtual environment active):
  python -m scripts.count_topics --email you@example.com
  python -m scripts.count_topics --email you@example.com --save topic_model
"""
import argparse

from sqlalchemy import select

from app.auth.models import User
from app.database import SessionLocal
from app.models import Feedback


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--email", required=True, help="the account whose comments to analyse")
    ap.add_argument("--save", help="folder name to save the fitted model, so BERTopic.load() works later")
    args = ap.parse_args()

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == args.email.lower().strip()))
        if user is None:
            raise SystemExit("No account with that email.")
        texts = list(db.scalars(select(Feedback.text).where(Feedback.user_id == user.id)))
    if len(texts) < 50:
        raise SystemExit(f"Only {len(texts)} comments. BERTopic needs at least about 50.")

    from bertopic import BERTopic

    model = BERTopic(min_topic_size=max(5, len(texts) // 50), verbose=False)  # same settings as the app
    model.fit_transform(texts)

    info = model.get_topic_info()
    print("Topics found:", int((info["Topic"] != -1).sum()))
    print(info[["Topic", "Count", "Name"]].to_string(index=False))

    if args.save:
        model.save(args.save)
        print(f"Saved to {args.save}. Reload it with BERTopic.load('{args.save}').")


if __name__ == "__main__":
    main()