# Parking Partner

A local interactive 3D parking website for campuses, offices and commercial buildings built with HTML, CSS, JavaScript, Python and SQLite.

## Run the website

1. Extract the ZIP and open a terminal inside the extracted campus-parking folder.
2. Run `python server.py`.
3. Open **http://127.0.0.1:8000** in your browser.

Use Python 3.10 or newer. If your computer uses the `python3` command, substitute it in step 2. There are no external packages. The website stores data in `parking.sqlite3` next to the Python files.

## Parking rules used in this project

| Rule | Implementation |
|---|---|
| Capacity | On a new database, each of the four zones starts with 10 two-wheeler, 10 four-wheeler, and 10 large-vehicle bays. Existing databases retain their saved capacities. Select a zone, set the counts by bay type, and click **Save capacity**. Each zone allows 1–50 bays in total. Shrinking a zone retires available bays and preserves occupied bays and historical records. |
| Facility presets | Campus displays Student / Faculty / Visitor. Office displays Employee / Management / Visitor. Commercial displays Tenant / Building staff / Customer. These are display presets over the same local database, with zones A/B, C and D assigned to those groups respectively. |
| Passes | Monthly ₹300 and yearly ₹3,000. The expiry date is exclusive. Renewals begin when the previous pass ends, or today when it has already expired. |
| Allocation | The gate checks both access category and vehicle type. Motorcycles and scooters use two-wheeler bays. Cars and SUVs use four-wheeler bays. Vans, trucks, and buses use large-vehicle bays. The registered category determines the preferred zones. When they have no compatible bay, the system tries the visitor zone and then the remaining zones. The pass determines the fee. If no compatible bay is available, the gate desk shows a notice without starting a session. |
| Visitor fees | ₹20 per started hour with a one-hour minimum. A pass used at entry covers the session even if the pass expires before checkout. |
| Payments | The website records prices and calculated fees. It has no payment gateway. |
| Reports | Hourly parking counts are measured at each hour's start in the server's local time. Traffic counts entries and exits within the selected date. |

A new database starts with configured bays and no vehicle records. Register vehicles through the website to populate the map and reports. The website runs locally and uses no operator accounts.

## Explore the 3D model

Choose a facility preset, then select Zone A, B, C or D. Each zone has separate sections for two-wheelers, four-wheelers, and large vehicles. Click a bay to see its type and, if occupied, the specific vehicle and plate. Rotate, zoom, or switch to a top-down view. Checking a vehicle out removes its illustration. The map and reports refresh while open in the browser.

The model uses native CSS perspective and 3D transforms. Each bay on screen comes from one SQLite record. The JavaScript constructs the same bay tile for every enabled slot and adds a matching illustration cropped from the supplied reference sheet when there is an open session. The illustrations are embedded in the HTML and work offline. Existing databases automatically assign the Car type to earlier registrations because those records had no vehicle type field.

## First parking session

1. Use the top navigation to open **Overview**, then choose your facility type.
2. Open **Registration and passes** and register an owner and vehicle. Optionally issue a pass for an eligible vehicle.
3. Go to **Gate desk**, find the vehicle by the owner's phone number, then select it and click **Assign slot**.
4. Open **Live parking map** to see the assigned bay. Return to **Gate desk** to check the vehicle out.
5. In **Parking reports**, select the session date to see traffic and parking history.

## Code walkthrough for the viva

| File | Explain it in one sentence |
|---|---|
| `static/index.html` | The HTML forms, CSS layout, and JavaScript that sends requests and displays results are all in this file. |
| `server.py` | The server maps each URL to a Python function and returns results as JSON. |
| `parking.py` | The Python functions check the rules, read and update SQLite, and calculate the reports. |
| `schema.sql` | SQL describes the tables, their relationships and the rules for active sessions. |

Trace one vehicle through the files. The **Find vehicles** form calls the lookup route with a phone number. SQLite finds the owner and every plate linked to that phone. **Assign slot** calls `check_in()`, which checks the permit and finds the first eligible slot whose session is empty. Python inserts a session with a plate, slot and entry time. At exit, `check_out()` fills in the exit time and fee. Any query looking for open sessions now sees the slot as free.

A session is open when its exit time is SQL `NULL`. The database has two unique indexes that apply to open sessions. One protects the slot and the other protects the vehicle. The server also takes a write transaction before checking for a free slot so simultaneous check-ins use a consistent order.

The hourly chart asks whether `entry <= sample_time < exit` for each session. For vehicles still parked, there is no exit time yet. Occupancy percentage is occupied slots divided by all slots, multiplied by 100. The 3D map shows live zone utilization and the traffic table identifies all tied busiest zones.

Suggested split. One teammate explains SQL, passes and slot assignment. The other explains forms, billing and reports. Both should be able to trace the same session end to end.
