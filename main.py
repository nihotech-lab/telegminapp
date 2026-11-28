from datetime import datetime, timedelta, timezone
from uuid import uuid4
import hmac, secrets, random, hashlib
from fastapi import FastAPI, Depends, Header, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from sqlalchemy import desc
from app.config import settings
from app.database import Base, engine, get_db
from app.models import User, Transaction, GameChallenge, AdEvent, WithdrawalRequest, DailyClaim, utcnow
from app.schemas import TelegramAuthIn, DevAuthIn, QuizAnswerIn
from app.security import validate_telegram_init_data, create_access_token, decode_access_token, verify_admin

Base.metadata.create_all(bind=engine)
app = FastAPI(title="NIHO GAMES API", version="1.0.0")
app.mount("/static", StaticFiles(directory="app/static"), name="static")

def current_user(authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Sign in with Telegram")
    uid = decode_access_token(authorization[7:])
    user = db.query(User).filter(User.id == uid).first()
    if not user:
        raise HTTPException(401, "User not found")
    return user

def add_points(db: Session, user: User, amount: int, kind: str, description: str, reference: str):
    if amount <= 0:
        raise HTTPException(400, "Invalid reward amount")
    tx = Transaction(user_id=user.id, amount=amount, kind=kind,
                     description=description, reference=reference)
    db.add(tx)
    user.points += amount
    db.commit()
    db.refresh(user)
    return tx

@app.get("/")
def home():
    return FileResponse("app/static/index.html")

@app.get("/admin.html")
def admin_page():
    return FileResponse("app/static/admin.html")

@app.get("/api/config")
def public_config():
    return {"adsgram_block_id": settings.adsgram_block_id, "adsgram_reward_points": settings.adsgram_reward_points}

@app.get("/api/health")
def health():
    return {"status": "ok", "app": settings.app_name}

@app.post("/api/auth/telegram")
def telegram_login(body: TelegramAuthIn, db: Session = Depends(get_db)):
    data = validate_telegram_init_data(body.init_data)
    user = db.query(User).filter(User.telegram_id == int(data["id"])).first()
    if not user:
        user = User(telegram_id=int(data["id"]))
        db.add(user)
    user.username = data.get("username")
    user.first_name = data.get("first_name") or "Player"
    user.photo_url = data.get("photo_url")
    db.commit()
    return {"access_token": create_access_token(user.id), "token_type": "bearer",
            "user": {"id": user.id, "first_name": user.first_name,
                     "username": user.username, "points": user.points}}

@app.post("/api/auth/dev")
def dev_login(body: DevAuthIn, db: Session = Depends(get_db)):
    if not settings.dev_auth_enabled or settings.environment == "production":
        raise HTTPException(403, "Development login is disabled")
    telegram_id = 900000000 + int(hashlib.sha256(body.username.encode()).hexdigest()[:7], 16)
    user = db.query(User).filter(User.telegram_id == telegram_id).first()
    if not user:
        user = User(telegram_id=telegram_id, first_name=body.username[:100])
        db.add(user); db.commit(); db.refresh(user)
    return {"access_token": create_access_token(user.id), "token_type": "bearer",
            "user": {"id": user.id, "first_name": user.first_name,
                     "username": user.username, "points": user.points}}

@app.get("/api/me")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    txs = db.query(Transaction).filter(Transaction.user_id == user.id).order_by(desc(Transaction.id)).limit(30).all()
    return {"id": user.id, "telegram_id": user.telegram_id, "first_name": user.first_name,
            "username": user.username, "points": user.points, "games_played": user.games_played,
            "transactions": [{"amount": t.amount, "kind": t.kind, "description": t.description,
                              "created_at": t.created_at.isoformat()} for t in txs],
            "withdrawals": [{"id": w.id, "points": w.points, "reward_note": w.reward_note, "status": w.status, "admin_note": w.admin_note, "created_at": w.created_at.isoformat()} for w in db.query(WithdrawalRequest).filter_by(user_id=user.id).order_by(desc(WithdrawalRequest.id)).limit(20).all()]}

@app.post("/api/daily/claim")
def daily_claim(user: User = Depends(current_user), db: Session = Depends(get_db)):
    today = utcnow().date().isoformat()
    if db.query(DailyClaim).filter_by(user_id=user.id, claim_date=today).first():
        raise HTTPException(409, "Daily reward already claimed. Come back tomorrow.")
    claim = DailyClaim(user_id=user.id, claim_date=today, points=3)
    db.add(claim)
    try:
        db.flush()
        add_points(db, user, 3, "daily", "Daily login reward", today + ":" + str(user.id))
    except Exception:
        db.rollback(); raise HTTPException(409, "Daily reward already claimed")
    return {"ok": True, "points_awarded": 3, "message": "Daily reward claimed!"}

@app.post("/api/withdrawals")
def create_withdrawal(points: int = Query(..., ge=100, le=1000000), reward_note: str = Query("Points redemption", max_length=250), user: User = Depends(current_user), db: Session = Depends(get_db)):
    # Lock the account row so simultaneous requests cannot reserve the same points twice.
    user = db.query(User).filter_by(id=user.id).with_for_update().first()
    if user.points < points: raise HTTPException(400, "Not enough points")
    if db.query(WithdrawalRequest).filter_by(user_id=user.id, status="pending").first(): raise HTTPException(409, "You already have a pending redemption request")
    user.points -= points
    req = WithdrawalRequest(user_id=user.id, points=points, reward_note=reward_note.strip() or "Points redemption")
    db.add(req); db.flush()
    db.add(Transaction(user_id=user.id, amount=-points, kind="redeem", description=f"Points reserved for redemption #{req.id}", reference=f"withdrawal-{req.id}"))
    db.commit(); db.refresh(req)
    return {"id": req.id, "points": req.points, "status": req.status, "message": "Request submitted. Points are reserved until admin review."}

@app.get("/api/leaderboard")
def leaderboard(db: Session = Depends(get_db)):
    users = db.query(User).order_by(desc(User.points)).limit(20).all()
    return [{"rank": i+1, "name": u.first_name, "points": u.points} for i, u in enumerate(users)]

@app.post("/api/games/quiz/start")
def quiz_start(user: User = Depends(current_user), db: Session = Depends(get_db)):
    a, b = random.randint(2, 20), random.randint(2, 20)
    op = random.choice(["+", "-", "*"])
    answer = str(a+b if op=="+" else a-b if op=="-" else a*b)
    challenge = GameChallenge(id=str(uuid4()), user_id=user.id, answer=answer,
        question=f"What is {a} {op} {b}?", expires_at=utcnow()+timedelta(minutes=3))
    db.add(challenge); user.games_played += 1; db.commit()
    return {"challenge_id": challenge.id, "question": challenge.question,
            "expires_in_seconds": 180, "reward_points": settings.quiz_reward_points}

@app.post("/api/games/quiz/submit")
def quiz_submit(body: QuizAnswerIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    challenge = db.query(GameChallenge).filter_by(id=body.challenge_id, user_id=user.id).with_for_update().first()
    if not challenge or challenge.completed:
        raise HTTPException(400, "Challenge is invalid or already used")
    if challenge.expires_at < utcnow():
        raise HTTPException(400, "Challenge expired")
    challenge.completed = True
    if not secrets.compare_digest(body.answer.strip(), challenge.answer):
        db.commit()
        return {"correct": False, "points_awarded": 0, "message": "Incorrect answer"}
    try:
        add_points(db, user, settings.quiz_reward_points, "quiz",
                   "Correct quiz answer", challenge.id)
    except Exception:
        db.rollback()
        raise HTTPException(409, "Challenge already rewarded")
    return {"correct": True, "points_awarded": settings.quiz_reward_points,
            "message": "Correct answer! Points added."}

@app.post("/api/ads/start")
def ads_start(user: User = Depends(current_user), db: Session = Depends(get_db)):
    # A Reward block and server callback secret are required before ads can pay points.
    if not settings.adsgram_block_id or not settings.adsgram_callback_secret:
        raise HTTPException(503, "AdsGram is not configured yet. Add ADSGRAM_BLOCK_ID and ADSGRAM_CALLBACK_SECRET.")
    # One pending ad at a time and a modest daily cap.
    since = utcnow() - timedelta(days=1)
    recent = db.query(AdEvent).filter(AdEvent.user_id == user.id, AdEvent.created_at >= since).count()
    if recent >= 20:
        raise HTTPException(429, "Daily ad limit reached")
    # Expire abandoned sessions so a skipped/failed ad cannot lock the wallet.
    stale = db.query(AdEvent).filter(AdEvent.user_id == user.id, AdEvent.status == "pending", AdEvent.created_at < utcnow()-timedelta(minutes=10)).all()
    for old in stale:
        old.status = "expired"
    db.commit()
    pending = db.query(AdEvent).filter_by(user_id=user.id, status="pending").first()
    if pending:
        raise HTTPException(409, "An ad reward is already pending")
    event = AdEvent(id=str(uuid4()), user_id=user.id)
    db.add(event); db.commit()
    return {"ad_event_id": event.id, "reward_points": settings.adsgram_reward_points,
            "block_id_configured": bool(settings.adsgram_block_id)}

@app.get("/api/ads/status/{event_id}")
def ads_status(event_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    event = db.query(AdEvent).filter_by(id=event_id, user_id=user.id).first()
    if not event:
        raise HTTPException(404, "Ad session not found")
    return {"status": event.status, "completed_at": event.completed_at.isoformat() if event.completed_at else None,
            "points": settings.adsgram_reward_points if event.status == "completed" else 0}

@app.post("/api/ads/cancel/{event_id}")
def ads_cancel(event_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    event = db.query(AdEvent).filter_by(id=event_id, user_id=user.id, status="pending").first()
    if event:
        event.status = "cancelled"
        db.commit()
    return {"ok": True}

@app.get("/api/ads/adsgram-callback")
def adsgram_callback(userid: int = Query(...), token: str = Query(...), db: Session = Depends(get_db)):
    # AdsGram's documented Reward URL substitutes [userId]. The token is a
    # bearer secret in the callback URL; it is not a provider signature.
    secret = settings.adsgram_callback_secret
    if not secret or not hmac.compare_digest(token, secret):
        raise HTTPException(401, "Invalid callback credential")
    user = db.query(User).filter_by(telegram_id=userid).first()
    if not user:
        raise HTTPException(404, "User not found")
    # Lock the pending event and write the event + points transaction atomically.
    event = db.query(AdEvent).filter_by(user_id=user.id, status="pending").order_by(AdEvent.created_at).with_for_update().first()
    if not event:
        return {"ok": True, "status": "no_pending_event"}
    event.status = "completed"
    event.completed_at = utcnow()
    user.points += settings.adsgram_reward_points
    db.add(Transaction(user_id=user.id, amount=settings.adsgram_reward_points, kind="ad",
                       description="AdsGram rewarded video", reference=event.id))
    try:
        db.commit()
    except Exception:
        db.rollback()
        # A repeated callback is harmless; the unique transaction reference prevents double pay.
        existing = db.query(Transaction).filter_by(kind="ad", reference=event.id).first()
        if existing:
            return {"ok": True, "status": "already_rewarded"}
        raise HTTPException(409, "Could not record ad reward; retry callback")
    return {"ok": True, "status": "rewarded"}

@app.get("/api/admin/summary")
def admin_summary(x_admin_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    verify_admin(x_admin_token)
    return {"users": db.query(User).count(), "points_issued": db.query(Transaction).with_entities(
        __import__("sqlalchemy").func.coalesce(__import__("sqlalchemy").func.sum(Transaction.amount), 0)).scalar(),
        "pending_ads": db.query(AdEvent).filter_by(status="pending").count(),
        "transactions": db.query(Transaction).count()}

@app.get("/api/admin/users")
def admin_users(x_admin_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    verify_admin(x_admin_token)
    users = db.query(User).order_by(desc(User.created_at)).limit(200).all()
    return [{"id": u.id, "telegram_id": u.telegram_id, "name": u.first_name,
             "username": u.username, "points": u.points, "games_played": u.games_played}
            for u in users]

@app.get("/api/admin/transactions")
def admin_transactions(x_admin_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    verify_admin(x_admin_token)
    rows = db.query(Transaction).order_by(desc(Transaction.id)).limit(200).all()
    return [{"id": t.id, "user_id": t.user_id, "amount": t.amount, "kind": t.kind,
             "description": t.description, "created_at": t.created_at.isoformat()} for t in rows]

@app.get("/api/admin/withdrawals")
def admin_withdrawals(status: str = "pending", x_admin_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    verify_admin(x_admin_token); q = db.query(WithdrawalRequest)
    if status != "all": q = q.filter_by(status=status)
    return [{"id": w.id, "user_id": w.user_id, "name": w.user.first_name, "telegram_id": w.user.telegram_id, "points": w.points, "reward_note": w.reward_note, "status": w.status, "created_at": w.created_at.isoformat()} for w in q.order_by(desc(WithdrawalRequest.id)).limit(300).all()]

@app.post("/api/admin/withdrawals/{request_id}/review")
def review_withdrawal(request_id: int, decision: str = Query(..., pattern="^(approve|reject)$"), note: str = Query("", max_length=250), x_admin_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    verify_admin(x_admin_token); req = db.query(WithdrawalRequest).filter_by(id=request_id).with_for_update().first()
    if not req or req.status != "pending": raise HTTPException(404, "Pending request not found")
    req.status = "approved" if decision == "approve" else "rejected"; req.admin_note = note; req.reviewed_at = utcnow()
    if decision == "reject":
        req.user.points += req.points
        db.add(Transaction(user_id=req.user_id, amount=req.points, kind="refund", description=f"Refund for rejected redemption #{req.id}", reference=f"withdrawal-refund-{req.id}"))
    db.commit(); return {"ok": True, "status": req.status}

@app.post("/api/admin/users/{user_id}/adjust-points")
def admin_adjust_points(user_id: int, amount: int, reason: str = Query("Admin adjustment"),
                        x_admin_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    verify_admin(x_admin_token)
    if amount == 0 or abs(amount) > 100000:
        raise HTTPException(400, "Adjustment must be between -100000 and 100000 and non-zero")
    user = db.query(User).filter_by(id=user_id).first()
    if not user:
        raise HTTPException(404, "User not found")
    if user.points + amount < 0:
        raise HTTPException(400, "User balance cannot become negative")
    user.points += amount
    tx = Transaction(user_id=user.id, amount=amount, kind="admin",
                     description=reason[:200], reference=str(uuid4()))
    db.add(tx); db.commit()
    return {"ok": True, "new_balance": user.points}
