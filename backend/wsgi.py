import time

from sqlalchemy.exc import OperationalError

from app import create_app, socketio  # noqa: F401

# MySQL may still be starting; retry table creation.
for attempt in range(30):
    try:
        app = create_app()
        break
    except OperationalError:
        print(f"Database not ready (attempt {attempt + 1}/30), retrying...", flush=True)
        time.sleep(2)
else:
    raise SystemExit("Could not connect to the database")

if __name__ == "__main__":
    socketio.run(app, host="0.0.0.0", port=5000, allow_unsafe_werkzeug=True)
