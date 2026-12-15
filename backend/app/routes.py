import re
from datetime import datetime, timedelta, timezone
from functools import wraps

import jwt
from flask import Blueprint, current_app, g, jsonify, request
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from .models import Poll, PollOption, User, Vote, db

bp = Blueprint("api", __name__)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def err(msg, code=400):
    return jsonify({"error": msg}), code


def make_token(user):
    payload = {
        "sub": str(user.id),
        "exp": datetime.now(timezone.utc) + timedelta(hours=12),
    }
    return jwt.encode(payload, current_app.config["SECRET_KEY"], algorithm="HS256")


def auth_required(admin=False):
    def deco(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            header = request.headers.get("Authorization", "")
            if not header.startswith("Bearer "):
                return err("Authentication required", 401)
            try:
                data = jwt.decode(
                    header[7:], current_app.config["SECRET_KEY"], algorithms=["HS256"]
                )
                user = db.session.get(User, int(data["sub"]))
            except Exception:
                return err("Invalid or expired token", 401)
            if not user:
                return err("User not found", 401)
            if admin and not user.is_admin:
                return err("Admin access required", 403)
            g.user = user
            return fn(*a, **kw)

        return wrapper

    return deco


def poll_results(poll):
    counts = dict(
        db.session.query(Vote.option_id, func.count(Vote.id))
        .filter(Vote.poll_id == poll.id)
        .group_by(Vote.option_id)
        .all()
    )
    total = sum(counts.values())
    return {
        "poll_id": poll.id,
        "total_votes": total,
        "options": [
            {
                "id": o.id,
                "text": o.text,
                "votes": counts.get(o.id, 0),
                "percent": round(counts.get(o.id, 0) * 100 / total, 1) if total else 0,
            }
            for o in poll.options
        ],
    }


def poll_json(poll, user=None):
    data = {
        "id": poll.id,
        "question": poll.question,
        "is_active": poll.is_active,
        "created_at": poll.created_at.isoformat(),
        "results": poll_results(poll),
        "my_vote": None,
    }
    if user:
        v = Vote.query.filter_by(poll_id=poll.id, user_id=user.id).first()
        data["my_vote"] = v.option_id if v else None
    return data


def user_json(u):
    return {"id": u.id, "username": u.username, "email": u.email, "is_admin": u.is_admin}


@bp.get("/health")
def health():
    try:
        db.session.execute(db.text("SELECT 1"))
        return jsonify({"status": "ok", "database": "up"})
    except Exception:
        return jsonify({"status": "error", "database": "down"}), 503


@bp.post("/register")
def register():
    d = request.get_json(silent=True) or {}
    username = (d.get("username") or "").strip()
    email = (d.get("email") or "").strip().lower()
    password = d.get("password") or ""
    if not (3 <= len(username) <= 50):
        return err("Username must be 3-50 characters")
    if not EMAIL_RE.match(email):
        return err("Invalid email address")
    if len(password) < 6:
        return err("Password must be at least 6 characters")
    if User.query.filter((User.username == username) | (User.email == email)).first():
        return err("Username or email already registered", 409)
    user = User(
        username=username,
        email=email,
        password_hash=generate_password_hash(password),
        is_admin=User.query.count() == 0,  # first user becomes admin
    )
    db.session.add(user)
    db.session.commit()
    return jsonify({"token": make_token(user), "user": user_json(user)}), 201


@bp.post("/login")
def login():
    d = request.get_json(silent=True) or {}
    email = (d.get("email") or "").strip().lower()
    user = User.query.filter_by(email=email).first()
    if not user or not check_password_hash(user.password_hash, d.get("password") or ""):
        return err("Invalid email or password", 401)
    return jsonify({"token": make_token(user), "user": user_json(user)})


@bp.get("/polls")
@auth_required()
def list_polls():
    polls = Poll.query.order_by(Poll.id.desc()).all()
    return jsonify([poll_json(p, g.user) for p in polls])


@bp.get("/polls/<int:poll_id>")
@auth_required()
def get_poll(poll_id):
    poll = db.session.get(Poll, poll_id)
    if not poll:
        return err("Poll not found", 404)
    return jsonify(poll_json(poll, g.user))


@bp.post("/polls")
@auth_required()
def create_poll():
    d = request.get_json(silent=True) or {}
    question = (d.get("question") or "").strip()
    options = [o.strip() for o in (d.get("options") or []) if isinstance(o, str) and o.strip()]
    if not question or len(question) > 255:
        return err("Question is required (max 255 characters)")
    if len(options) < 2 or len(options) > 10:
        return err("Provide between 2 and 10 options")
    if len({o.lower() for o in options}) != len(options):
        return err("Options must be unique")
    poll = Poll(question=question, created_by=g.user.id)
    poll.options = [PollOption(text=o[:150]) for o in options]
    db.session.add(poll)
    db.session.commit()
    from . import socketio

    socketio.emit("poll_created", poll_json(poll))
    return jsonify(poll_json(poll, g.user)), 201


@bp.post("/polls/<int:poll_id>/vote")
@auth_required()
def vote(poll_id):
    d = request.get_json(silent=True) or {}
    poll = db.session.get(Poll, poll_id)
    if not poll:
        return err("Poll not found", 404)
    if not poll.is_active:
        return err("Poll is closed", 400)
    option = db.session.get(PollOption, d.get("option_id") or 0)
    if not option or option.poll_id != poll.id:
        return err("Invalid option for this poll")
    try:
        db.session.add(Vote(poll_id=poll.id, option_id=option.id, user_id=g.user.id))
        db.session.commit()  # unique (poll_id, user_id) prevents duplicates atomically
    except IntegrityError:
        db.session.rollback()
        return err("You have already voted in this poll", 409)
    results = poll_results(poll)
    from . import socketio

    socketio.emit("results", results, to=f"poll_{poll.id}")
    socketio.emit("results_summary", results)
    return jsonify(results), 201


@bp.post("/polls/<int:poll_id>/close")
@auth_required(admin=True)
def close_poll(poll_id):
    poll = db.session.get(Poll, poll_id)
    if not poll:
        return err("Poll not found", 404)
    poll.is_active = False
    db.session.commit()
    return jsonify(poll_json(poll, g.user))


@bp.delete("/polls/<int:poll_id>")
@auth_required(admin=True)
def delete_poll(poll_id):
    poll = db.session.get(Poll, poll_id)
    if not poll:
        return err("Poll not found", 404)
    Vote.query.filter_by(poll_id=poll.id).delete()
    db.session.delete(poll)
    db.session.commit()
    return jsonify({"deleted": poll_id})


@bp.get("/admin/stats")
@auth_required(admin=True)
def stats():
    return jsonify(
        {
            "users": User.query.count(),
            "polls": Poll.query.count(),
            "active_polls": Poll.query.filter_by(is_active=True).count(),
            "votes": Vote.query.count(),
        }
    )
