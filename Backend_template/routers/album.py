"""个人相册：用户上传生活照片/视频，他人访问主页可见；可对特定用户隐藏（隐私）。"""
import shutil
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from db import get_db
from models import Photo, User
from routers.chat import current_user

router = APIRouter(prefix="/mobile/album", tags=["album"])

BASE_DIR = Path(__file__).resolve().parent.parent
ALBUM_DIR = BASE_DIR / "static" / "uploads" / "album"

ALLOWED = {
    "image": {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".heic", ".heif"},
    "video": {".mp4", ".mov", ".m4v", ".webm"},
}
IMG_EXTS = ALLOWED["image"]
VID_EXTS = ALLOWED["video"]


def detect_kind(name: str) -> str:
    ext = Path(name).suffix.lower()
    if ext in IMG_EXTS:
        return "image"
    if ext in VID_EXTS:
        return "video"
    raise HTTPException(400, f"不支持的文件类型：{ext}（仅支持图片/视频）")


def photo_dict(p: Photo, owner: bool = False) -> dict:
    d = {
        "id": p.id, "url": p.url, "media_type": p.media_type,
        "time": (p.created_at + timedelta(hours=8)).strftime("%Y-%m-%d") if p.created_at else "",
    }
    if owner:
        d["hidden_to"] = [int(x) for x in (p.hidden_to or "").split(",") if x]
    return d


@router.get("/{uid}")
def get_album(uid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """查看某人的相册。被主人对你隐藏的照片不返回（主人自己全可见）。"""
    rows = db.scalars(select(Photo).where(Photo.user_id == uid)
                      .order_by(Photo.id.desc()).limit(60)).all()
    owner = user.id == uid
    out = []
    for p in rows:
        if not owner and str(user.id) in (p.hidden_to or "").split(","):
            continue  # 主人对访问者隐藏了这张
        out.append(photo_dict(p, owner=owner))
    return out


@router.post("/upload")
async def upload(file: UploadFile = File(...), user: User = Depends(current_user),
                 db: Session = Depends(get_db)):
    """上传生活照片/视频到个人相册（按扩展名自动识别类型）。"""
    kind = detect_kind(file.filename or "")
    ext = Path(file.filename or "").suffix.lower()
    dest_dir = ALBUM_DIR / str(user.id)
    dest_dir.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex[:12]}{ext}"
    dest = dest_dir / name
    with dest.open("wb") as f:
        shutil.copyfileobj(file.file, f)
    p = Photo(user_id=user.id, url=f"/static/uploads/album/{user.id}/{name}",
              media_type=kind, created_at=datetime.now())
    db.add(p)
    db.commit()
    return {"ok": True, "id": p.id, "url": p.url, "media_type": kind}


@router.post("/hide/{photo_id}")
async def hide(photo_id: int, target_id: int = Form(...),
               user: User = Depends(current_user), db: Session = Depends(get_db)):
    """隐私设置：对指定用户隐藏/取消隐藏自己的一张照片（再次调用即取消）。"""
    p = db.get(Photo, photo_id)
    if not p:
        raise HTTPException(404, "照片不存在")
    if p.user_id != user.id:
        raise HTTPException(403, "只能设置自己相册里的内容")
    ids = [x for x in (p.hidden_to or "").split(",") if x]
    if str(target_id) in ids:
        ids.remove(str(target_id))          # 已隐藏 → 取消隐藏
        msg = "已取消对该用户的隐藏"
    else:
        ids.append(str(target_id))          # 未隐藏 → 隐藏
        msg = "已对该用户隐藏这张内容"
    p.hidden_to = ",".join(ids)
    db.commit()
    return {"ok": True, "hidden_to": [int(x) for x in ids], "message": msg}


@router.delete("/{photo_id}")
def delete_photo(photo_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """删除自己相册里的照片/视频。"""
    p = db.get(Photo, photo_id)
    if not p:
        raise HTTPException(404, "照片不存在")
    if p.user_id != user.id:
        raise HTTPException(403, "只能删除自己相册里的内容")
    try:
        Path(str(BASE_DIR) + p.url).unlink(missing_ok=True)
    except Exception:
        pass
    db.delete(p)
    db.commit()
    return {"ok": True}
