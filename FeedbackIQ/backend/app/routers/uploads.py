from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..auth.deps import get_current_user
from ..auth.models import User
from ..database import get_db
from ..models import Feedback, Upload
from ..schemas import CamelModel
from ..services.insights import rebuild_insights

router = APIRouter(prefix="/api", tags=["uploads"])


class UploadOut(CamelModel):
    id: int
    filename: str
    kind: str
    rows_added: int
    rows_skipped: int
    created_at: datetime


@router.get("/uploads", response_model=list[UploadOut])
def list_uploads(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The signed-in user's upload history, newest first."""
    stmt = select(Upload).where(Upload.user_id == user.id).order_by(Upload.created_at.desc(), Upload.id.desc()).limit(100)
    return list(db.scalars(stmt))


@router.delete("/uploads/{upload_id}", status_code=204)
def delete_upload(upload_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Remove one upload and every comment that came from it, then refresh the insights."""
    upload = db.scalar(select(Upload).where(Upload.id == upload_id, Upload.user_id == user.id))
    if upload is None:
        raise HTTPException(404, "Upload not found.")
    db.execute(delete(Feedback).where(Feedback.upload_id == upload.id, Feedback.user_id == user.id))
    db.delete(upload)
    db.commit()
    rebuild_insights(db, user.id)


@router.delete("/data", status_code=204)
def delete_all_my_data(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Remove all of the signed-in user's feedback, uploads and insights."""
    db.execute(delete(Feedback).where(Feedback.user_id == user.id))
    db.execute(delete(Upload).where(Upload.user_id == user.id))
    db.commit()
    rebuild_insights(db, user.id)
