# 🚗 Parking Partner – Smart Campus Parking Management System

**Parking Partner** is a Python-based parking management application designed to make campus parking easier, faster and more organized.

It helps manage vehicle registrations, parking permits, vehicle entry and exit, parking slot allocation, and parking availability through a single web application.

Instead of managing parking manually, administrators can use Parking Partner to monitor parking spaces, manage vehicles and view parking reports in one place.

---

## 📌 Project Overview

Finding an available parking space and managing vehicles in a busy campus can be difficult.

Parking Partner addresses this problem by providing a centralized system that:

- Registers vehicle owners and their vehicles.
- Manages parking permits and passes.
- Assigns suitable parking slots to vehicles.
- Records vehicle entry and exit.
- Displays parking availability through a live parking map.
- Generates parking reports and maintains incident records.

The application uses Python for backend operations, SQLite for storing information, and HTML, CSS and JavaScript for the user interface.

---

## ✨ Key Features

### 1. Vehicle and Owner Registration
- Register vehicle owners and their vehicles.
- Store vehicle information in the database.
- Prevent duplicate registrations.

### 2. Parking Permit Management
- Create and manage parking passes.
- Support monthly and yearly permits.
- Track expired permits and related incidents.

### 3. Smart Parking Slot Allocation
- Assign available parking spaces to vehicles.
- Consider vehicle compatibility when allocating slots.
- Prevent allocation when parking capacity is full.
- Automatically release slots when vehicles exit.

### 4. Live Parking Map
- View the parking layout through a 3D-style parking map.
- Monitor available and occupied parking spaces.
- View total parking capacity.
- Check parking occupancy percentage.

### 5. Vehicle Entry and Exit Management
- Record vehicle entry into the parking area.
- Allocate an appropriate parking slot.
- Record vehicle exit.
- Calculate pay-per-use parking fees at checkout.

### 6. Invite-Only Authentication and Administrator Controls
- Users must sign in before accessing parking data or performing parking operations.
- Public self-registration is disabled.
- Administrators create email-bound invitation codes for Students or Staff.
- Each invitation can be used once and expires after 48 hours.
- Passwords are stored as PBKDF2-HMAC-SHA256 hashes, not plain text.
- User sessions use random, HttpOnly, SameSite cookies and expire after two hours of inactivity.
- Administrator-only controls manage parking zone capacity, create invitations, and record violations.
- Login attempts are rate-limited and protected operations are checked by the Python backend.

### 7. Reports and Incident Records
- Maintain parking-related records.
- Track expired-pass incidents.
- Record parking violations.
- View parking management information.

---

## 🛠️ Technologies Used

| Technology | Purpose |
|---|---|
| Python | Backend logic and application processing |
| SQLite | Database management |
| HTML | Webpage structure |
| CSS | User interface styling |
| JavaScript | Frontend interactions |
| SQL | Database operations |

---

## 📸 Project Screenshots

The following screenshots demonstrate the Parking Partner application interface and its features.

![Parking Partner Screenshot 1](static/images/parking-01.png)

![Parking Partner Screenshot 2](static/images/parking-02.png)

![Parking Partner Screenshot 3](static/images/parking-03.png)

![Parking Partner Screenshot 4](static/images/parking-04.png)

![Parking Partner Screenshot 5](static/images/parking-05.png)

![Parking Partner Screenshot 6](static/images/parking-06.png)

![Parking Partner Screenshot 7](static/images/parking-07.png)

![Parking Partner Screenshot 8](static/images/parking-08.png)

![Parking Partner Screenshot 9](static/images/parking-09.png)

---

## 💻 How to Run the Project Locally


### Requirements
- Python 3.10 or newer.
- Windows, macOS or Linux.
- No additional Python packages are required for the supplied application.

### Installation Steps

1. Download or clone this repository.
2. Extract the project files if downloaded as a ZIP.
3. Open the project folder in your terminal.
4. Start the application.

**For Windows:**

Double-click `start.bat`, or run:

```bash
python server.py
```

**For macOS/Linux:**

Run:

```bash
python3 server.py
```

5. Open your browser and visit:

```text
http://127.0.0.1:8000
```

6. On the first launch, the terminal displays a randomly generated administrator password. Save it securely; it is also stored locally in `admin.secret` (which is excluded from Git and the supplied ZIP).

7. Open the website and choose **Admin login** on the sign-in screen. After signing in, open **Live parking map → Administrator controls → Invite a campus user**. Enter the person's email and account type. Share the generated invitation code privately with that person.

8. The invited person chooses **Use invitation**, enters the same email address, invitation code, and a password of at least 12 characters. The invitation is single-use and expires after 48 hours.

---

## 🔐 Authentication and Access Control

Parking Partner is invite-only. Visitors cannot create accounts without an administrator-issued invitation.

**First administrator login (local):**
- On first local startup, the application generates a random administrator password and prints it in the terminal.
- The password is saved in `admin.secret` on that machine. Keep this file private and never commit it.
- For Render, set a strong `PARKING_ADMIN_PASSWORD` environment variable (at least 12 characters) in the service settings.

**Inviting users:**
1. Sign in using the administrator password.
2. Open **Live parking map → Administrator controls**.
3. Use **Invite a campus user** to enter an email and select Student or Staff.
4. Share the generated invitation code privately with the invited person.
5. The invited person uses the invitation code and the same email to create an account with a password of at least 12 characters.

Invitation codes are stored as hashes, are bound to the invited email, expire after 48 hours, and can be used once.

**Protected operations:**
- All parking API actions and private lookup/report data require an authenticated session.
- Changing capacity, creating invitations, and recording violations require an administrator session.
- Passwords are hashed using PBKDF2-HMAC-SHA256.
- Sessions use random HttpOnly, SameSite cookies and a two-hour inactivity timeout.
- Login attempts are rate-limited.

---

## ⚙️ Additional Technical Improvements

The application also includes:

- Occupancy percentage alongside total, available and occupied parking spaces.
- Database constraints and input validation.
- Transaction-based parking slot allocation.
- Protection against exceeding parking capacity.
- Automatic release of parking slots after vehicle checkout.
- Scheduled dashboard refresh without overlapping refresh requests.
- A `/health` endpoint for deployment health checks.
- Configurable `HOST`, `PORT` and `PARKING_DB_PATH` settings.

---

## ☁️ Cloud Deployment

The project includes a `Dockerfile` and `render.yaml` as a starting point for deployment using Render.

To deploy:

1. Create a Render web service using this repository.
2. Configure a strong `PARKING_ADMIN_PASSWORD` environment variable.
3. Attach a persistent disk at `/var/data`.
4. Use `/var/data/parking.sqlite3` as the database path.

**Important:** SQLite requires persistent storage in cloud deployments. Do not use an ephemeral filesystem for the production database.

Cloud deployment requires your own hosting account and configuration.

---

## 💳 Payment Gateway Status

The application currently calculates parking fees during checkout and records the amount in the parking session.

A real online payment gateway is not yet integrated.

Integration with a service such as Razorpay would require a merchant account and private API credentials.

---

## 🧪 Running Tests

To run the project's automated tests, execute:

```bash
python3 -m unittest discover -s tests -v
```

The tests cover:
- Unauthenticated access rejection.
- Admin-only invitation creation.
- Email-bound, single-use invitation registration.
- User session access and logout.
- Admin-only capacity changes.
- Vehicle registration.
- Duplicate registration prevention.
- Parking slot allocation and release.
- Occupied-capacity protection.
- Expired parking pass incidents.
- Parking violation validation.

---

## 🎯 Project Objective

The main objective of Parking Partner is to simplify campus parking operations through automation, centralized vehicle management and real-time parking availability information.

The project demonstrates how Python, databases and web technologies can work together to solve a practical parking management problem.

---

## 👨‍💻 Project

**Project Name:** Parking Partner  
**Category:** Smart Parking Management System  
**Backend:** Python  
**Database:** SQLite  
**Frontend:** HTML, CSS and JavaScript

**GitHub Repository:** [PP-Parking-Partner](https://github.com/dongalavivek12-source/PP-Parking-Partner)


## Tests
## Tests are been proceesed
Run:

```bash
python3 -m unittest discover -s tests -v
```

The tests cover registration, duplicate prevention, slot allocation/release, occupied-capacity protection, expired-pass incidents, and violation validation.
