"""Optional fictional data for the demo. Run once after extracting the project."""
from datetime import date, datetime, timedelta

import parking


def seed():
    parking.initialize()
    yesterday = date.today() - timedelta(days=1)
    with parking.database(write=True) as db:
        if db.execute("SELECT 1 FROM vehicles WHERE plate = 'DEMO001'").fetchone():
            print("The demo records already exist.")
            return
        for phone, name, category, plate, vehicle_type in [
            ("0000000001", "Asha Demo", "Student", "DEMO001", "Car"),
            ("0000000001", "Asha Demo", "Student", "DEMO002", "Motorcycle"),
            ("0000000002", "Ravi Demo", "Faculty", "DEMO003", "Car"),
            ("0000000003", "Leena Demo", "Visitor", "DEMO004", "Car"),
            ("0000000004", "Kiran Demo", "Visitor", "DEMO005", "Car"),
            ("0000000005", "Neha Demo", "Visitor", "DEMO006", "Scooter"),
            ("0000000006", "Sam Demo", "Visitor", "DEMO007", "Bus"),
        ]:
            parking.register(db, dict(phone=phone, name=name, category=category, plate=plate,
                                      vehicle_type=vehicle_type))
        parking.issue_pass(db, {"plate": "DEMO001", "plan": "Monthly"})
        db.execute("""
            INSERT INTO passes(plate, plan, starts, expires, price) VALUES (?, ?, ?, ?, ?)
        """, ("DEMO003", "Monthly", yesterday - timedelta(days=31), yesterday, 300))
        morning = int(datetime.combine(yesterday, datetime.min.time()).timestamp())
        slot = db.execute("""
            SELECT code FROM slots WHERE zone = 'D' AND bay_type = 'Four-wheeler'
            ORDER BY enabled DESC, code LIMIT 1
        """).fetchone()
        for hour in (8, 10, 12) if slot else ():
            arrival = morning + hour * 3600
            db.execute("""
                INSERT INTO sessions(plate, slot, entered, exited, fee) VALUES (?, ?, ?, ?, ?)
            """, ("DEMO004", slot["code"], arrival, arrival + 4500, 40))
        for plate in ("DEMO005", "DEMO006", "DEMO007"):
            try:
                parking.check_in(db, {"plate": plate, "use_pass": False})
            except ValueError as error:
                print(error)
    print(f"Fictional records added. Select {yesterday} in Reports to see visitor traffic.")


if __name__ == "__main__":
    seed()
