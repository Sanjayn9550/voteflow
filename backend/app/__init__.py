import os

from flask import Flask
from flask_cors import CORS
from flask_socketio import SocketIO, join_room, leave_room

from .models import db

socketio = SocketIO(async_mode="threading", cors_allowed_origins="*")


def create_app(config=None):
    app = Flask(__name__)
    app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get(
        "DATABASE_URL", "sqlite:///voteflow.db"
    )
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"pool_pre_ping": True}
    app.config["SECRET_KEY"] = os.environ.get(
        "SECRET_KEY", "dev-secret-change-me-dev-secret-change-me"
    )
    if config:
        app.config.update(config)

    CORS(app)
    db.init_app(app)
    socketio.init_app(app)

    from .routes import bp

    app.register_blueprint(bp, url_prefix="/api")

    with app.app_context():
        db.create_all()

    return app


@socketio.on("join_poll")
def _join(data):
    join_room(f"poll_{data.get('poll_id')}")


@socketio.on("leave_poll")
def _leave(data):
    leave_room(f"poll_{data.get('poll_id')}")
