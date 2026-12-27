import csv
import io
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from ..auth.deps import get_current_user
from ..auth.models import User
from ..database import get_db
from ..models import Feedback
from ..schemas import CamelModel

router = APIRouter(prefix="/api", tags=["reports"])


class Share(CamelModel):
    count: int
    percent: int


class AreaScore(CamelModel):
    aspect: str
    mentions: int
    positive: int
    neutral: int
    negative: int
    net: float  # (positive - negative) / mentions, from -1 to +1


class Example(CamelModel):
    text: str
    score: float
    source: str


class Examples(CamelModel):
    positive: list[Example]
    neutral: list[Example]
    negative: list[Example]


class SentimentReport(CamelModel):
    total: int
    positive: Share
    neutral: Share
    negative: Share
    net_score: float  # average sentiment score, -1 to +1
    best_areas: list[AreaScore]
    worst_areas: list[AreaScore]
    examples: Examples


def _percents(pos: int, neu: int, neg: int) -> tuple[int, int, int]:
    n = pos + neu + neg
    if n == 0:
        return 0, 0, 0
    p, g = round(100 * pos / n), round(100 * neg / n)
    return p, max(0, 100 - p - g), g


def _examples(db: Session, base: tuple, sentiment: str, order) -> list[Example]:
    rows = db.execute(
        select(Feedback.text, Feedback.sentiment_score, Feedback.source)
        .where(*base, Feedback.sentiment == sentiment)
        .order_by(order)
        .limit(40)
    ).all()
    seen: set[str] = set()
    out: list[Example] = []
    for text, score, source in rows:
        key = text.strip().lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(Example(text=text[:300], score=round(score, 2), source=source))
        if len(out) == 3:
            break
    return out


@router.get("/sentiment-report", response_model=SentimentReport)
def sentiment_report(
    weeks: int = Query(8, ge=1, le=52),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Overall mood split, best and worst areas, and example comments for the signed-in user."""
    start = datetime.utcnow() - timedelta(weeks=weeks)
    base = (Feedback.user_id == user.id, Feedback.created_at >= start)

    counts = dict(db.execute(select(Feedback.sentiment, func.count()).where(*base).group_by(Feedback.sentiment)).all())
    pos_n, neu_n, neg_n = counts.get("positive", 0), counts.get("neutral", 0), counts.get("negative", 0)
    total = pos_n + neu_n + neg_n
    pos_p, neu_p, neg_p = _percents(pos_n, neu_n, neg_n)
    avg = db.scalar(select(func.avg(Feedback.sentiment_score)).where(*base)) or 0.0

    def count_of(s: str):
        return func.sum(case((Feedback.sentiment == s, 1), else_=0))

    rows = db.execute(
        select(Feedback.aspect, func.count(), count_of("positive"), count_of("neutral"), count_of("negative"))
        .where(*base, Feedback.aspect.is_not(None), Feedback.aspect != "Other")
        .group_by(Feedback.aspect)
    ).all()
    areas: list[AreaScore] = []
    for aspect, n, p, u, g in rows:
        if n < 3:  # too few comments to say anything
            continue
        pp, uu, gg = _percents(int(p), int(u), int(g))
        areas.append(AreaScore(aspect=aspect, mentions=n, positive=pp, neutral=uu, negative=gg, net=round((int(p) - int(g)) / n, 2)))
    areas.sort(key=lambda a: a.net, reverse=True)
    best = areas[:3]
    best_names = {a.aspect for a in best}
    worst = [a for a in reversed(areas) if a.aspect not in best_names][:3]

    return SentimentReport(
        total=total,
        positive=Share(count=pos_n, percent=pos_p),
        neutral=Share(count=neu_n, percent=neu_p),
        negative=Share(count=neg_n, percent=neg_p),
        net_score=round(float(avg), 2),
        best_areas=best,
        worst_areas=worst,
        examples=Examples(
            positive=_examples(db, base, "positive", Feedback.sentiment_score.desc()),
            neutral=_examples(db, base, "neutral", func.abs(Feedback.sentiment_score).asc()),
            negative=_examples(db, base, "negative", Feedback.sentiment_score.asc()),
        ),
    )


def _safe(value: str) -> str:
    """Stop Excel from running a comment that starts with = + - or @ as a formula."""
    return "'" + value if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


@router.get("/export/feedback.csv")
def export_feedback_csv(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Every comment of the signed-in user with its sentiment, score and area."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "date", "source", "text", "sentiment", "sentiment_score", "area", "feature_request"])
    stmt = select(Feedback).where(Feedback.user_id == user.id).order_by(Feedback.created_at.desc(), Feedback.id.desc())
    for r in db.scalars(stmt):
        writer.writerow([
            r.id, r.created_at.date().isoformat(), _safe(r.source), _safe(r.text), r.sentiment,
            round(r.sentiment_score, 4), r.aspect or "Other", "yes" if r.is_feature_request else "no",
        ])
    # The leading BOM lets Excel read accents and symbols correctly.
    return Response(
        "\ufeff" + buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="feedbackiq-sentiment.csv"'},
    )
