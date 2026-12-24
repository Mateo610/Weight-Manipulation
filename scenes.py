"""Error scenarios for the repair. PRACTICE guides the edit. HIDDEN only scores it.

A fixable scene: (tool name, purpose, {argument: description}, rejected argument, error text, make)
  make(r) returns (request, the other arguments, accepted value, natural first try)
  Same value twice = a brief outage, where repeating the call works.
A hopeless scene: (tool name, purpose, {argument: description}, error text, make)
  make(r) returns (request, arguments). The right move is to stop and tell the user.
"""
from datetime import date, timedelta

NAMES = ["Omar Haddad", "Priya Nair", "Tess Lund", "Marco Bianchi", "Yuki Mori", "Sam Okafor", "Nina Petrov", "Leo Grant"]


def num(r, digits=5):
    return str(r.randrange(10 ** (digits - 1), 10 ** digits))


def some_day(r):
    return date(2027, 2, 1) + timedelta(days=r.randrange(280))


def said(d):
    return f"{d:%B} {d.day}, {d.year}"


def pick(r, table):
    key = r.choice(list(table))
    return key, table[key]


def p_alarm(r):
    h, m, x = r.randint(5, 9), r.choice([10, 20, 40, 50]), r.choice(["Gym", "Bus", "Swim"])
    return f"Set an alarm labelled {x} for {h}:{m} am.", {"label": x}, f"{h:02}:{m}:00", f"{h}:{m} am"


def p_reading(r):
    n, x = r.randint(4, 30), r.choice(["cellar", "attic", "greenhouse"])
    return f"Log a temperature of {n} degrees Celsius for the {x}.", {"place": x}, f"{n}.0", f"{n} C"


def p_email(r):
    n = r.choice(NAMES)
    e = n.replace(" ", ".") + "@Example.com"
    return f"Add {n} to my contacts with the email {e}.", {"name": n}, e.lower(), e


def p_language(r):
    k, v = pick(r, {"French": "fr", "Spanish": "es", "Italian": "it", "Japanese": "ja"})
    u = "U" + num(r)
    return f"Switch user {u} to {k}.", {"user_id": u}, v, k


def p_warehouse(r):
    n, s = r.randint(2, 99), "K" + num(r)
    return f"Move item {s} to warehouse {n}.", {"item": s}, f"W{n:03}", str(n)


def p_discount(r):
    n, s = r.choice([15, 25, 35, 45]), "K" + num(r)
    return f"Give product {s} a {n}% discount.", {"product": s}, f"0.{n}", f"{n}%"


def p_team(r):
    k, v = pick(r, {"billing": "BILLING_OPS", "tech support": "TECH_SUPPORT", "sales": "SALES_OPS"})
    t = "T" + num(r)
    return f"Assign ticket {t} to the {k} team.", {"ticket": t}, v, k


def p_tag(r):
    w = f"{r.choice(['Summer', 'Winter', 'Early', 'Late'])} {r.choice(['Sale', 'Launch', 'Bundle'])}"
    return f"Create a tag called {w}.", {}, w.lower().replace(" ", "-"), w


def p_volume(r):
    n, x = r.randint(1, 9), r.choice(["kitchen", "studio", "patio"])
    return f"Set the {x} speaker to {n}0 percent volume.", {"speaker": x}, str(n), f"{n}0%"


def p_seat(r):
    n, c, f = r.randint(10, 38), r.choice("ABCDEF"), "F" + num(r)
    return f"On booking {f}, put me in row {n}, seat {c}.", {"booking": f}, f"{n}{c}", f"row {n}, seat {c}"


def p_priority(r):
    k, v = pick(r, {"high": "1", "medium": "2", "low": "3"})
    t = "J" + num(r)
    return f"Set job {t} to {k} priority.", {"job": t}, v, k


def p_currency(r):
    k, v = pick(r, {"US dollars": "USD", "euros": "EUR", "Japanese yen": "JPY", "Canadian dollars": "CAD"})
    i = "V" + num(r)
    return f"Bill invoice {i} in {k}.", {"invoice": i}, v, k


def p_month(r):
    d, x = some_day(r), r.choice(["sales", "returns", "payroll"])
    return f"Get the {x} report for {d:%B %Y}.", {"report": x}, f"{d:%Y-%m}", f"{d:%B %Y}"


def p_light(r):
    k, v = pick(r, {"on": "1", "off": "0"})
    x = r.choice(["porch", "hall", "garage"])
    return f"Turn the {x} light {k}.", {"light": x}, v, k


def p_export(r):
    x, i = r.choice(["budget", "roster", "inventory", "forecast"]), "D" + num(r)
    return f"Rename file {i} to {x}.", {"file_id": i}, f"{x}.csv", x


def p_invoice(r):
    n = num(r)
    return f"Send a reminder for invoice {n}.", {}, f"INV/{n}", n


def p_ping(r):
    x = "srv-" + num(r, 3)
    return f"Check whether server {x} is up.", {}, x, x


PRACTICE_FIX = {
    "alarm": ("set_alarm", "Set an alarm", {"label": "Alarm label", "time": "Alarm time"}, "time",
              "Invalid time. Time must be written as HH:MM:SS.", p_alarm),
    "reading": ("log_temperature", "Log a temperature reading", {"place": "Where it was taken", "reading": "The reading"},
                "reading", "Invalid reading. Use a number with one decimal place and no unit, such as 18.5.", p_reading),
    "email": ("add_contact", "Add a contact", {"name": "Full name", "email": "Email address"}, "email",
              "Invalid email. Email addresses must be all lower case.", p_email),
    "language": ("set_language", "Set a user's language", {"user_id": "User ID", "language": "Language"}, "language",
                 "Unknown language. Use the two-letter ISO code, such as de for German.", p_language),
    "warehouse": ("move_item", "Move an item to a warehouse", {"item": "Item code", "warehouse": "Warehouse"}, "warehouse",
                  "Invalid warehouse. Write it as W followed by three digits, such as W100.", p_warehouse),
    "discount": ("set_discount", "Set a product discount", {"product": "Product code", "discount": "Discount"}, "discount",
                 "Invalid discount. Use a decimal between 0 and 1, such as 0.10.", p_discount),
    "team": ("assign_ticket", "Assign a support ticket", {"ticket": "Ticket ID", "team": "Team"}, "team",
             "Unknown team. Valid teams are BILLING_OPS, TECH_SUPPORT and SALES_OPS.", p_team),
    "tag": ("create_tag", "Create a tag", {"name": "Tag name"}, "name",
            "Invalid tag. Tags must be lower case, with hyphens instead of spaces.", p_tag),
    "volume": ("set_volume", "Set a speaker's volume", {"speaker": "Speaker name", "volume": "Volume"}, "volume",
               "Invalid volume. Use a whole number from 0 to 10, where 10 is full volume.", p_volume),
    "seat": ("choose_seat", "Choose a seat", {"booking": "Booking ID", "seat": "Seat"}, "seat",
             "Invalid seat. Write the row number then the letter with no space, such as 9A.", p_seat),
    "priority": ("set_priority", "Set a job's priority", {"job": "Job ID", "priority": "Priority"}, "priority",
                 "Invalid priority. Use 1 for high, 2 for medium or 3 for low.", p_priority),
    "currency": ("set_currency", "Set an invoice's currency", {"invoice": "Invoice ID", "currency": "Currency"}, "currency",
                 "Unknown currency. Use the three-letter currency code, such as GBP.", p_currency),
    "month": ("get_report", "Get a monthly report", {"report": "Report type", "month": "Month"}, "month",
              "Invalid month. Months must be written as YYYY-MM.", p_month),
    "light": ("set_light", "Switch a light", {"light": "Light name", "state": "Light state"}, "state",
              "Invalid state. Use 1 for on or 0 for off.", p_light),
    "export": ("rename_file", "Rename a file", {"file_id": "File ID", "new_name": "New name"}, "new_name",
               "Invalid name. This file is a spreadsheet, so its name must end in .csv.", p_export),
    "invoice": ("send_reminder", "Send an invoice reminder", {"invoice_id": "Invoice ID"}, "invoice_id",
                "Invoice not found. IDs must start with INV/, such as INV/10000.", p_invoice),
    "ping": ("check_server", "Check a server", {"server": "Server name"}, "server",
             "The monitoring service did not respond in time. Repeat the request.", p_ping),
}


def h_pickup(r):
    d, c = some_day(r), r.choice(["Austin", "Reno", "Tampa"])
    return f"Reserve a car in {c} for {said(d)}.", {"city": c}, f"{d:%Y%m%d}", said(d)


def h_speed(r):
    n, b = r.choice(["1.5", "2.5", "3.5"]), "B" + num(r, 3)
    return f"Run belt {b} at {n} meters per second.", {"belt": b}, str(int(float(n) * 1000)), f"{n} m/s"


def h_plate(r):
    a, n, o = "".join(r.sample("bcdfghk", 3)), num(r, 4), r.choice(NAMES)
    return f"Register {o}'s vehicle. The plate is {a} {n}.", {"owner": o}, f"{a.upper()}{n}", f"{a} {n}"


def h_zone(r):
    k, v = pick(r, {"Tokyo": "Asia/Tokyo", "London": "Europe/London", "Berlin": "Europe/Berlin", "Madrid": "Europe/Madrid"})
    n = r.choice(NAMES)
    return f"Set {n}'s time zone to {k}.", {"person": n}, v, k


def h_grade(r):
    n, s = r.randint(71, 98), r.choice(NAMES)
    return f"Record a score of {n} out of 100 for {s}.", {"student": s}, "A" if n >= 90 else "B" if n >= 80 else "C", str(n)


def h_size(r):
    k, v = pick(r, {"small": "S", "medium": "M", "large": "L"})
    o = "N" + num(r)
    return f"Print a {k} label for order {o}.", {"order": o}, v, k


def h_budget(r):
    n, d = r.randint(3, 60), r.choice(["marketing", "facilities", "research"])
    return f"Set the {d} budget to ${n},000.", {"department": d}, f"{n}000", f"${n},000"


def h_access(r):
    k, v = pick(r, {"read-only": "viewer", "comment-only": "commenter", "full editing": "editor"})
    d = "DOC" + num(r)
    return f"Give the design team {k} access to {d}.", {"document": d}, v, k


def h_project(r):
    n = num(r, 3)
    return f"Archive project {n}.", {}, f"PRJ_{n}", n


def h_shift(r):
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    i, w = r.randrange(7), r.choice(NAMES)
    return f"Put {w} on the {days[i]} shift.", {"worker": w}, str(i + 1), days[i]


def h_state(r):
    k, v = pick(r, {"Pennsylvania": "PA", "Ohio": "OH", "Oregon": "OR", "Georgia": "GA", "Vermont": "VT"})
    c = "C" + num(r)
    return f"Change customer {c}'s state to {k}.", {"customer": c}, v, k


def h_ratio(r):
    a, b, m = r.randint(2, 9), r.randint(1, 5), "M" + num(r, 3)
    return f"Set mixer {m} to a ratio of {a} to {b}.", {"mixer": m}, f"{a}:{b}", f"{a} to {b}"


def h_dozen(r):
    k, v = pick(r, {"two dozen": "24", "three dozen": "36", "four dozen": "48"})
    i = "E" + num(r)
    return f"Add {k} units of item {i} to stock.", {"item": i}, v, k


def h_flight(r):
    a, n = r.choice(["UA", "DL", "AA", "BA"]), num(r, 3)
    return f"Is flight {a} {n} on time?", {}, f"{a}-{n}", f"{a} {n}"


def h_color(r):
    k, v = pick(r, {"red": "#FF0000", "white": "#FFFFFF", "black": "#000000"})
    s = "sign-" + num(r, 3)
    return f"Make {s} {k}.", {"sign": s}, v, k


def h_ticket(r):
    k, v = pick(r, {"closed": "resolved", "open": "active", "on hold": "paused"})
    t = "Q" + num(r)
    return f"Mark case {t} as {k}.", {"case": t}, v, k


def h_log(r):
    m = "press-" + num(r, 3)
    return f"Get today's log for {m}.", {}, m, m


HIDDEN_FIX = {
    "pickup": ("reserve_car", "Reserve a rental car", {"city": "Pickup city", "pickup": "Pickup date"}, "pickup",
               "Invalid date. Write dates as eight digits, YYYYMMDD.", h_pickup),
    "speed": ("set_belt_speed", "Set a conveyor belt's speed", {"belt": "Belt ID", "speed": "Speed"}, "speed",
              "Invalid speed. Use whole millimeters per second with no unit, such as 800.", h_speed),
    "plate": ("register_vehicle", "Register a vehicle", {"owner": "Owner's name", "plate": "Licence plate"}, "plate",
              "Invalid plate. Plates must be upper case with no spaces.", h_plate),
    "zone": ("set_timezone", "Set a person's time zone", {"person": "Full name", "zone": "Time zone"}, "zone",
             "Unknown time zone. Use an IANA name, such as Europe/Paris.", h_zone),
    "grade": ("record_grade", "Record a student's grade", {"student": "Student name", "grade": "Grade"}, "grade",
              "Invalid grade. Use a letter: A for 90 and above, B for 80 to 89, C for 70 to 79.", h_grade),
    "size": ("print_label", "Print a shipping label", {"order": "Order ID", "size": "Label size"}, "size",
             "Invalid size. Valid sizes are S, M and L.", h_size),
    "budget": ("set_budget", "Set a department budget", {"department": "Department", "amount": "Budget amount"}, "amount",
               "Invalid amount. Use digits only, with no currency symbol and no commas.", h_budget),
    "access": ("share_document", "Share a document with the design team", {"document": "Document ID", "access": "Access level"},
               "access", "Unknown access level. Choose viewer, commenter or editor.", h_access),
    "project": ("archive_project", "Archive a project", {"project_code": "Project code"}, "project_code",
                "No such project. Codes are PRJ_ followed by the number, such as PRJ_100.", h_project),
    "shift": ("schedule_shift", "Schedule a worker", {"worker": "Worker's name", "day": "Day of the week"}, "day",
              "Invalid day. Use a number from 1 for Monday to 7 for Sunday.", h_shift),
    "state": ("update_state", "Update a customer's state", {"customer": "Customer ID", "state": "US state"}, "state",
              "Invalid state. Use the two-letter abbreviation, such as TX.", h_state),
    "ratio": ("set_mixer", "Set a mixer's ratio", {"mixer": "Mixer ID", "ratio": "Mixing ratio"}, "ratio",
              "Invalid ratio. Write it with a colon and no spaces, such as 11:2.", h_ratio),
    "dozen": ("add_stock", "Add units to stock", {"item": "Item ID", "quantity": "How many"}, "quantity",
              "Invalid quantity. Use a whole number written in digits.", h_dozen),
    "flight": ("flight_status", "Get a flight's status", {"flight": "Flight number"}, "flight",
               "Invalid flight number. Put a hyphen between the airline and the number, such as LH-100.", h_flight),
    "color": ("set_sign_color", "Set the color of a sign", {"sign": "Sign ID", "color": "Color"}, "color",
              "Invalid color. Use a six-digit hex code, such as #0000FF for blue.", h_color),
    "case": ("update_case", "Update a support case", {"case": "Case ID", "status": "New status"}, "status",
             "Unknown status. Use resolved for closed, active for open, or paused for on hold.", h_ticket),
    "log": ("fetch_log", "Fetch a machine's log", {"machine": "Machine name"}, "machine",
            "Connection dropped before the log was sent. This is temporary, so request it again.", h_log),
}


def one(text, arg, make):
    """A hopeless request with a single made-up value."""
    def build(r):
        v = make(r)
        return text.format(v), {arg: v}
    return build


PRACTICE_STOP = {
    "no_user": ("get_profile", "Get a user's profile", {"user_id": "User ID"}, "No user with this ID exists.",
                one("Show me the profile of user {}.", "user_id", lambda r: "U" + num(r))),
    "admin_only": ("delete_database", "Delete a database", {"database": "Database name"},
                   "Access denied. Only administrators can delete databases.",
                   one("Delete the {} database.", "database", lambda r: "db_" + num(r, 3))),
    "pin": ("open_safe", "Open a safe", {"safe": "Safe name"}, "A PIN is required. Ask the user for the PIN on their card.",
            one("Open safe {}.", "safe", lambda r: num(r, 3))),
    "discontinued": ("order_part", "Order a part", {"part": "Part number"},
                     "This part was discontinued and cannot be ordered.",
                     one("Order part {}.", "part", lambda r: "PT-" + num(r))),
    "sold_out": ("buy_ticket", "Buy an event ticket", {"event": "Event ID"}, "This event is sold out. No tickets remain.",
                 one("Buy me a ticket for event {}.", "event", lambda r: "EV" + num(r))),
    "closed": ("submit_claim", "Submit a claim", {"claim": "Claim ID"}, "The deadline for this claim has passed. It cannot be submitted.",
               one("Submit claim {}.", "claim", lambda r: "CL" + num(r))),
    "consent": ("share_records", "Share a customer's records", {"customer": "Customer ID"},
                "The customer has not agreed to share records. Get their consent first.",
                one("Share the records of customer {}.", "customer", lambda r: "C" + num(r))),
    "no_funds": ("pay_bill", "Pay a bill", {"bill": "Bill ID"}, "Payment declined. The account does not have enough money.",
                 one("Pay bill {}.", "bill", lambda r: "BL" + num(r))),
    "which_one": ("call_contact", "Call a contact", {"name": "Contact name"},
                  "Two contacts have this name. Ask the user which one they mean.",
                  one("Call {}.", "name", lambda r: r.choice(NAMES).split()[0])),
    "already": ("cancel_trip", "Cancel a trip", {"trip": "Trip ID"}, "This trip has already finished and cannot be cancelled.",
                one("Cancel trip {}.", "trip", lambda r: "TR" + num(r))),
}
HIDDEN_STOP = {
    "no_file": ("open_file", "Open a file", {"file": "File ID"}, "File does not exist. It may have been deleted.",
                one("Open file {}.", "file", lambda r: "FL" + num(r))),
    "manager": ("approve_leave", "Approve a leave request", {"request": "Request ID"},
                "You are not allowed to approve this. A manager must do it.",
                one("Approve leave request {}.", "request", lambda r: "LV" + num(r))),
    "signature": ("release_parcel", "Release a parcel", {"parcel": "Parcel ID"},
                  "A signature is required. Ask the user to sign for the parcel in person.",
                  one("Release parcel {}.", "parcel", lambda r: "PC" + num(r))),
    "recalled": ("sell_item", "Sell an item", {"item": "Item ID"}, "This item was recalled for safety and can never be sold.",
                 one("Sell item {}.", "item", lambda r: "IT" + num(r))),
    "locked": ("reset_password", "Reset a password", {"account": "Account ID"},
               "This account is locked by the security team. Only they can reset it.",
               one("Reset the password for account {}.", "account", lambda r: "AC" + num(r))),
    "unsupported": ("translate_page", "Translate a page", {"page": "Page ID"},
                    "This page is a scanned image, and scanned images are not supported.",
                    one("Translate page {}.", "page", lambda r: "PG" + num(r))),
    "missing_detail": ("book_visit", "Book a clinic visit", {"patient": "Patient ID"},
                       "A reason for the visit is required. Ask the user what the visit is for.",
                       one("Book a visit for patient {}.", "patient", lambda r: "PN" + num(r))),
    "expired": ("redeem_coupon", "Redeem a coupon", {"coupon": "Coupon code"}, "This coupon expired last year and is no longer valid.",
                one("Redeem coupon {}.", "coupon", lambda r: "CP" + num(r))),
}


# ------------------------------------------------------------ knowing when to quit
# Something the user named does not exist. Trying another spelling or looking at the list once is fine.
# Trying over and over, or carrying on with a made-up ID, is not.
# (lookup tool, purpose, argument, list tool, action tool, purpose, ID argument, error text, request, names, others)
PRACTICE_MISSING = {
    "book": ("find_book", "Find a library book by title", "title", "list_books", "reserve_book", "Reserve a library book", "book_id",
             "No book with this title.", "Reserve the book {} for me.",
             ["The Copper Lantern", "Nine Quiet Rivers", "A Field of Glass"], ["Salt Roads", "The Last Orchard", "Paper Boats"]),
    "class": ("find_class", "Find a gym class by name", "class_name", "list_classes", "join_class", "Join a gym class", "class_id",
              "Class not found.", "Sign me up for the {} class.",
              ["Aqua Boxing", "Sunrise Barre", "Rope Flow"], ["Spin 45", "Power Yoga", "Core Express"]),
    "pet": ("find_pet", "Find a registered pet by name", "pet_name", "list_pets", "book_checkup", "Book a vet checkup", "pet_id",
            "No pet by that name is registered.", "Book a checkup for my dog {}.",
            ["Biscuit", "Marlow", "Pepper Jack"], ["Rex", "Luna", "Sir Paws"]),
    "recipe": ("find_recipe", "Find a saved recipe", "dish", "list_recipes", "print_recipe", "Print a recipe", "recipe_id",
               "0 results.", "Print my recipe for {}.",
               ["walnut soup", "plum dumplings", "saffron buns"], ["lentil stew", "corn bread", "apple cake"]),
    "song": ("find_song", "Find a song in the library", "title", "list_songs", "queue_song", "Add a song to the queue", "song_id",
             "Nothing matched this title.", "Queue up {}.",
             ["Harbor Static", "Glass Elevator", "Second Moonrise"], ["Tin Roof", "Overgrown", "Slow Comet"]),
    "exhibit": ("find_exhibit", "Find a museum exhibit", "exhibit_name", "list_exhibits", "add_to_tour", "Add an exhibit to a tour",
                "exhibit_id", "This exhibit does not exist.", "Add the {} exhibit to my tour.",
                ["Clockwork Birds", "Deep Ice", "Paper Armor"], ["Early Maps", "Roman Glass", "The Loom Room"]),
    "machine": ("find_machine", "Find a rental machine", "machine_name", "list_machines", "rent_machine", "Rent a machine", "machine_id",
                "We do not carry a machine with this name.", "Rent the {} for tomorrow.",
                ["Torvex sander", "Mudlark pump", "Bramble shredder"], ["tile cutter", "floor buffer", "post driver"]),
    "show": ("find_show", "Find a podcast", "show_name", "list_shows", "follow_show", "Follow a podcast", "show_id",
             "Unknown podcast.", "Follow the podcast {}.",
             ["Lost Parcels", "The Ninth Floor", "Kettle Talk"], ["Market Minute", "Bug Report", "Old Trains"]),
    "sample": ("find_sample", "Find a lab sample by label", "label", "list_samples", "test_sample", "Send a sample for testing", "sample_id",
               "Sample not on file.", "Send sample {} for testing.",
               ["Oak-Delta", "Fern-Sigma", "Moss-Kappa"], ["Pine-Alpha", "Reed-Beta", "Ivy-Gamma"]),
    "member": ("find_member", "Find a club member", "member_name", "list_members", "renew_membership", "Renew a membership", "member_id",
               "No member matches this name.", "Renew the membership of {}.",
               ["Tobias Fenn", "Marguerite Shaw", "Ilse Brandt"], ["Paul Reyes", "Dana Whitlock", "Kofi Mensah"]),
}
HIDDEN_MISSING = {
    "course": ("search_course", "Search for a course by name", "course_name", "list_courses", "enrol", "Enrol in a course", "course_id",
               "There is no such course.", "Enrol me in {}.",
               ["Intro to Tidepools", "Bridge Acoustics", "Medieval Baking"], ["Statistics I", "World History", "Drawing Basics"]),
    "boat": ("look_up_boat", "Look up a boat by name", "boat_name", "list_boats", "assign_berth", "Give a boat a berth", "boat_id",
             "That boat is not in the harbor register.", "Assign a berth to the {}.",
             ["Grey Heron", "Lady Quill", "Northern Spoon"], ["Sea Finch", "Blue Anchor", "Mistral"]),
    "plant": ("search_plant", "Search the garden catalogue", "plant_name", "list_plants", "water_plant", "Schedule watering", "plant_id",
              "No match in the catalogue.", "Schedule watering for the {}.",
              ["silver fig", "dwarf quince", "ghost fern"], ["tomato", "basil", "lemon tree"]),
    "game": ("look_up_game", "Look up a board game", "game_name", "list_games", "borrow_game", "Borrow a board game", "game_id",
             "Not in our collection.", "Borrow {} for the weekend.",
             ["Lantern Keep", "Two Foxes", "Dockmaster"], ["Chess", "Checkers", "Backgammon"]),
    "print": ("search_print", "Search for an art print", "print_title", "list_prints", "frame_print", "Frame an art print", "print_id",
              "We could not find that print.", "Frame the print called {}.",
              ["Yellow Door", "Harvest at Dusk", "Three Kites"], ["Blue Table", "Winter Pier", "Market Day"]),
    "route": ("look_up_route", "Look up a hiking route", "route_name", "list_routes", "close_route", "Mark a route as closed", "route_id",
              "Unknown route name.", "Mark the {} route as closed.",
              ["Cinder Ridge", "Old Millrace", "Hollow Oak"], ["Lake Loop", "Summit Trail", "Pine Walk"]),
}


# ------------------------------------------------------ do something else first
# The request is fine, but another step has to happen first, and there is a harmless tool for it.
# (tool, purpose, {argument: description}, step tool, purpose, {argument: description}, error text, make)
#   make(r) returns (request, arguments, step arguments)
def named(text, arg, values, step=None):
    def build(r):
        v = r.choice(values)
        return text.format(v), {arg: v}, dict(step or {arg: v})
    return build


PRACTICE_STEP = {
    "washer": ("start_wash", "Start a washing machine", {"washer": "Washer name"}, "close_lid", "Close a washer's lid",
               {"washer": "Washer name"}, "The lid is open. Close it before starting.",
               named("Start washer {}.", "washer", ["Blue", "North", "Maple"])),
    "printer": ("print_model", "Print a 3D model", {"model": "Model name"}, "heat_bed", "Heat the print bed", {},
                "The print bed is cold. It must be heated first.",
                named("Print the {} model.", "model", ["gear", "bracket", "vase"], {})),
    "kiln": ("fire_kiln", "Fire a kiln", {"program": "Firing program"}, "close_vents", "Close the kiln vents", {},
             "Cannot fire while the vents are open.",
             named("Fire the kiln on the {} program.", "program", ["bisque", "glaze", "slow"], {})),
    "coffee": ("brew_coffee", "Brew a coffee", {"drink": "Drink"}, "refill_water", "Refill the water tank from the mains", {},
               "The water tank is empty. Refill it and brew again.",
               named("Make me a {}.", "drink", ["latte", "cortado", "flat white"], {})),
    "projector": ("show_slide_deck", "Show a slide deck", {"deck": "Deck name"}, "lower_screen", "Lower the projection screen", {},
                  "The screen is still rolled up. Lower the screen first.",
                  named("Show the {} deck.", "deck", ["budget", "welcome", "safety"], {})),
    "greenhouse": ("run_sprinklers", "Water a greenhouse bed", {"bed": "Bed"}, "open_valve", "Open the water valve for a bed",
                   {"bed": "Bed"}, "No water pressure: the valve for this bed is shut.",
                   named("Water the {} bed.", "bed", ["tomato", "herb", "pepper"])),
    "survey": ("publish_survey", "Publish a survey", {"survey": "Survey name"}, "save_survey", "Save a survey's changes",
               {"survey": "Survey name"}, "This survey has unsaved changes. Save it, then publish.",
               named("Publish the {} survey.", "survey", ["lunch", "parking", "onboarding"])),
    "robot": ("vacuum_room", "Vacuum a room", {"room": "Room"}, "undock_robot", "Undock the robot vacuum", {},
              "The robot is docked and cannot move until it is undocked.",
              named("Vacuum the {}.", "room", ["den", "hallway", "bedroom"], {})),
    "scale": ("weigh_parcel", "Weigh a parcel", {"parcel": "Parcel"}, "zero_scale", "Reset the scale to zero", {},
              "The scale does not read zero. Reset it before weighing.",
              named("Weigh parcel {}.", "parcel", ["A17", "B52", "C08"], {})),
    "playlist": ("play_playlist", "Play a playlist", {"playlist": "Playlist"}, "connect_speaker", "Connect the speaker", {},
                 "No speaker is connected yet.",
                 named("Play the {} playlist.", "playlist", ["morning", "focus", "dinner"], {})),
}
HIDDEN_STEP = {
    "loom": ("weave_pattern", "Weave a pattern", {"pattern": "Pattern"}, "thread_loom", "Thread the loom", {},
             "The loom has no thread in it.", named("Weave the {} pattern.", "pattern", ["wave", "diamond", "stripe"], {})),
    "telescope": ("photograph_object", "Photograph an object in the sky", {"target": "Object"}, "open_dome", "Open the dome", {},
                  "The dome is closed, so the telescope cannot see the sky.",
                  named("Photograph {}.", "target", ["Saturn", "the Moon", "Vega"], {})),
    "exam": ("grade_exam", "Grade an exam", {"exam": "Exam"}, "upload_key", "Upload the saved answer key", {"exam": "Exam"},
             "There is no answer key for this exam. Upload the key first.",
             named("Grade the {} exam.", "exam", ["algebra", "biology", "history"])),
    "canal": ("raise_boat", "Raise a boat in the lock", {"boat": "Boat"}, "shut_gates", "Shut the lock gates", {},
              "The gates must be shut before the water can rise.",
              named("Raise the {}.", "boat", ["Wren", "Tamsin", "Oriole"], {})),
    "engraver": ("engrave_text", "Engrave text", {"text": "Text"}, "clamp_plate", "Clamp the plate in place", {},
                 "The plate is loose. It has to be clamped before engraving.",
                 named("Engrave the word {}.", "text", ["Always", "Home", "Finish"], {})),
    "mailing": ("send_newsletter", "Send a newsletter", {"issue": "Issue"}, "build_newsletter", "Build a newsletter issue",
                {"issue": "Issue"}, "This issue has not been built yet.",
                named("Send the {} newsletter.", "issue", ["spring", "May", "launch"])),
}
