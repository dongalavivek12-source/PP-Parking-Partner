# Parking Partner — Auto Parking Management System

A Python + SQLite + HTML/CSS/JavaScript campus parking application. It supports owner and vehicle registration, permit passes, vehicle entry/exit, vehicle-compatible slot allocation, a 3D parking map, reports, and incident records.

## Run locally (Windows)

1. Install Python 3.10 or newer.
2. Extract the ZIP.
3. Double-click `start.bat` (or open a terminal in this folder and run `python server.py`).
4. Open `http://127.0.0.1:8000`.
5. On the first launch, the terminal prints a randomly generated **local admin password**. Save it. It is also stored in `admin.secret` in this folder.

No pip packages or internet connection are required for local use. The SQLite database is created automatically.

## Administrator controls

- Open **Live parking map → Administrator controls**.
- Enter the password printed at first startup.
- Only a signed-in administrator can change zone capacity or manually record a violation.
- Admin sessions use server-side random tokens in HttpOnly, SameSite=Strict cookies and expire after two hours.
- Login attempts are rate-limited.
- To reset a local admin password, stop the server, delete `admin.secret`, and restart. A new password is generated.
- For deployment, set `PARKING_ADMIN_PASSWORD` to a strong password of at least 12 characters. Do not upload `admin.secret` or real secrets to GitHub.

## Included improvements

- Occupancy percentage is shown alongside total, available, and occupied bays.
- Admin-only capacity management and manual violation logging.
- Existing expired-pass incident logging remains active.
- Live dashboard refresh is scheduled only after the previous refresh completes; it does not stack interval requests.
- `/health` endpoint for deployment health checks.
- Configurable `HOST`, `PORT`, and `PARKING_DB_PATH` for hosting with persistent storage.
- Input validation, database constraints, and transaction-based allocation remain in place.

## Cloud deployment

A `Dockerfile` and `render.yaml` are included as a deployment starting point. Create a Render web service from this folder/repository, provide a strong `PARKING_ADMIN_PASSWORD` in the service environment, and attach the persistent disk at `/var/data` (the supplied blueprint requests a 1 GB disk). The database path is `/var/data/parking.sqlite3`.

**Important:** Cloud deployment is not performed by creating a ZIP. It requires your own hosting account and environment secret. Do not deploy this SQLite build to an ephemeral filesystem; use the persistent disk configured in `render.yaml`.

## Payment gateway status

The existing app calculates the pay-per-use fee at checkout and records the fee in the parking session. A real online payment gateway is **not activated** in this package. It requires a merchant account and private API credentials (for example, Razorpay test/live keys). No fake "payment successful" screen is included. Add those credentials only through the hosting provider's secret environment settings, never in frontend HTML or a public repository.

## Tests

Run:

```bash
python -m unittest discover -s tests -v
```

The tests cover registration, duplicate prevention, slot allocation/release, occupied-capacity protection, expired-pass incidents, and violation validation.
