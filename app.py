import json
import os
import secrets
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, flash, session, abort

app = Flask(__name__)
app.secret_key = "sirte_medical_secret"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


# Read JSON data
def read_data(filename):
    file_path = os.path.join(BASE_DIR, "data", filename)

    if not os.path.exists(file_path):
        return []

    with open(file_path, "r", encoding="utf-8") as file:
        return json.load(file)


# Save JSON data
def save_data(filename, data):
    file_path = os.path.join(BASE_DIR, "data", filename)

    with open(file_path, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=4, ensure_ascii=False)


def generate_staff_code(users, role):
    """Generate a unique login code for a doctor or staff account."""
    prefix = "DOC" if role == "doctor" else "STF"
    existing_codes = {u.get("login_code", "") for u in users}
    number = 1
    while f"{prefix}{number:04d}" in existing_codes:
        number += 1
    return f"{prefix}{number:04d}"


# Get current patient
def get_current_patient():
    if "username" not in session:
        return None

    users = read_data("users.json")
    patients = read_data("patients.json")

    user = next(
        (u for u in users
         if u["username"] == session["username"]),
        None
    )

    if not user:
        return None

    return next(
        (p for p in patients
         if p.get("email", "").lower() == user["email"].lower()),
        None
    )


def get_role_home():
    """Return the correct dashboard endpoint for the logged-in account."""
    role = session.get("role")

    if role == "doctor":
        return "doctor_dashboard"
    if role == "staff":
        return "staff_dashboard"
    return "dashboard"


def patient_only_redirect():
    """Allow only logged-in patients to open patient information pages."""
    if "username" not in session:
        flash("Please login with a patient account to access this page.")
        return redirect(url_for("login"))

    if session.get("role") != "patient":
        return redirect(url_for(get_role_home()))

    return None


# Home page
@app.route("/")
def index():

    if "username" in session:

        return redirect(url_for(get_role_home()))

    return render_template("index.html")


# Doctors page
@app.route("/doctors")
def doctors():
    access_redirect = patient_only_redirect()
    if access_redirect:
        return access_redirect

    doctors_list = read_data("doctors.json")

    return render_template(
        "doctors.html",
        doctors=doctors_list
    )
# Department Details Page
@app.route("/department/<int:department_id>")
def department_details(department_id):

    access_redirect = patient_only_redirect()
    if access_redirect:
        return access_redirect

    departments_list = read_data("departments.json")
    doctors_list = read_data("doctors.json")

    department = next(
        (d for d in departments_list if d["id"] == department_id),
        None
    )

    if department is None:
        abort(404)

    department_doctors = [
        doctor for doctor in doctors_list
        if doctor.get("specialty", "").strip().lower()
        == department["name"].strip().lower()
    ]

    return render_template(
        "department_details.html",
        department=department,
        doctors=department_doctors
    )

# Departments page
@app.route("/departments")
def departments():
    access_redirect = patient_only_redirect()
    if access_redirect:
        return access_redirect

    departments_list = read_data("departments.json")

    return render_template(
        "departments.html",
        departments=departments_list
    )



# About page
@app.route("/about")
def about():
    # About Us is a public page shown before login only.
    if "username" in session:
        return redirect(url_for(get_role_home()))
    return render_template("about.html")


# Contact page
@app.route("/contact", methods=["GET", "POST"])
def contact():

    access_redirect = patient_only_redirect()
    if access_redirect:
        return access_redirect

    if request.method == "POST":

        messages = read_data("contact_messages.json")

        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        subject = request.form.get("subject", "").strip()
        message = request.form.get("message", "").strip()

        if not all([name, email, subject, message]):
            flash("Please fill in all fields.")
            return redirect(url_for("contact"))

        message_id = max(
            [m["id"] for m in messages], default=0
        ) + 1

        new_message = {
            "id": message_id,
            "name": name,
            "email": email,
            "subject": subject,
            "message": message
        }

        messages.append(new_message)

        save_data("contact_messages.json", messages)

        flash("Your message has been sent successfully!")

        return redirect(url_for("contact"))

    return render_template("contact.html")


# Booking page
@app.route("/booking", methods=["GET", "POST"])
def booking():

    if "username" not in session:
        flash("Please login before booking an appointment.")
        return redirect(url_for("login"))

    if session.get("role") != "patient":
        return redirect(url_for(get_role_home()))

    doctors_list = read_data("doctors.json")
    departments_list = read_data("departments.json")

    if request.method == "POST":

        patients = read_data("patients.json")
        appointments = read_data("appointments.json")

        user = next(
            (u for u in read_data("users.json")
             if u["username"] == session["username"]),
            None
        )

        if not user:
            flash("User account not found.")
            return redirect(url_for("login"))

        patient_email = (user.get("email") or "").strip().lower()

        # Check the selected doctor's working schedule before saving a request.
        try:
            selected_doctor_id = int(request.form.get("doctor_id", ""))
            selected_date = datetime.strptime(request.form.get("date", ""), "%Y-%m-%d").date()
            selected_time = datetime.strptime(request.form.get("time", ""), "%H:%M").time()
        except (TypeError, ValueError):
            flash("Please select a valid doctor, date, and time.", "error")
            return render_template("booking.html", doctors=doctors_list, departments=departments_list, form_data=request.form)

        selected_doctor = next(
            (d for d in doctors_list if d.get("id") == selected_doctor_id),
            None
        )
        selected_department_id = request.form.get("department_id", "")
        selected_department = next(
            (d for d in departments_list if str(d.get("id")) == str(selected_department_id)),
            None
        )
        if (selected_doctor is None or not selected_doctor.get("available", True)
                or selected_department is None
                or selected_doctor.get("specialty", "").strip().casefold() != selected_department.get("name", "").strip().casefold()):
            flash("Please choose a doctor who belongs to the selected department.", "error")
            return render_template("booking.html", doctors=doctors_list, departments=departments_list, form_data=request.form)

        weekday = selected_date.strftime("%A")
        working_days = selected_doctor.get("working_days", [])
        if weekday not in working_days:
            flash("The doctor is not available on this day. Your information is still here; please choose another day.", "error")
            return render_template("booking.html", doctors=doctors_list, departments=departments_list, form_data=request.form)

        working_hours = selected_doctor.get("working_hours", "")
        try:
            start_text, end_text = [part.strip() for part in working_hours.split("-")]
            start_time = datetime.strptime(start_text, "%I:%M %p").time()
            end_time = datetime.strptime(end_text, "%I:%M %p").time()
        except (ValueError, AttributeError):
            flash("The doctor's working hours are not configured correctly. Please contact the hospital.", "error")
            return render_template("booking.html", doctors=doctors_list, departments=departments_list, form_data=request.form)

        if not (start_time <= selected_time < end_time):
            flash("The doctor is not available at this time. Your information is still here; please choose another time.", "error")
            return render_template("booking.html", doctors=doctors_list, departments=departments_list, form_data=request.form)

        # Prevent two active requests from occupying the same doctor's time slot.
        slot_taken = any(
            a.get("doctor_id") == selected_doctor_id
            and a.get("date") == selected_date.isoformat()
            and a.get("time") == selected_time.strftime("%H:%M")
            and a.get("status") in ("Pending", "Accepted")
            for a in appointments
        )
        if slot_taken:
            flash("This appointment time has already been booked. Your information is still here; please choose another time.", "error")
            return render_template("booking.html", doctors=doctors_list, departments=departments_list, form_data=request.form)

        patient = next(
            (p for p in patients
             if p.get("email", "").strip().lower() == patient_email),
            None
        )

        if patient is None:

            patient_id = max(
                [p["id"] for p in patients], default=0
            ) + 1

            patient = {
                "id": patient_id,
                "name": request.form["patient_name"],
                "phone": request.form["patient_phone"],
                "email": patient_email
            }

            patients.append(patient)

        else:
            patient_id = patient["id"]

            patient["name"] = request.form["patient_name"]
            patient["phone"] = request.form["patient_phone"]

        save_data("patients.json", patients)

        appointment_id = max(
            [a["id"] for a in appointments], default=0
        ) + 1

        booking_code = f"APT-{selected_date.year}-{appointment_id:05d}"
        payment_method = request.form.get("payment_method", "cash").lower()
        if payment_method not in ("cash", "online"):
            flash("Please choose a valid payment method.", "error")
            return redirect(url_for("booking"))

        new_appointment = {
            "id": appointment_id,
            "appointment_code": booking_code,
            "patient_id": patient_id,
            "user_email": patient_email,
            "doctor_id": selected_doctor_id,
            "department_id": int(request.form["department_id"]),
            "date": request.form["date"],
            "time": selected_time.strftime("%H:%M"),
            "reason": request.form["reason"],
            "status": "Pending",
            "payment_method": payment_method,
            "payment_amount": 50,
            "payment_status": "Unpaid" if payment_method == "cash" else "Awaiting Payment",
            "notification_seen": False
        }

        appointments.append(new_appointment)
        save_data("appointments.json", appointments)

        if payment_method == "online":
            return redirect(url_for("appointment_payment", appointment_id=appointment_id))

        flash("Appointment request submitted successfully! Payment method: Cash.")
        return redirect(url_for("patient_appointments"))

    return render_template(
        "booking.html",
        doctors=doctors_list,
        departments=departments_list
    )


@app.route("/appointment-payment/<int:appointment_id>", methods=["GET", "POST"])
def appointment_payment(appointment_id):
    if "username" not in session or session.get("role") != "patient":
        return redirect(url_for("login"))

    appointments = read_data("appointments.json")
    appointment = next((a for a in appointments if a.get("id") == appointment_id), None)
    if not appointment or appointment.get("user_email", "").lower() != session.get("email", "").lower():
        abort(404)

    if request.method == "POST":
        # Educational simulation only: never store or transmit card details.
        card_number = "".join(ch for ch in request.form.get("card_number", "") if ch.isdigit())
        cardholder = request.form.get("cardholder", "").strip()
        expiry = request.form.get("expiry", "").strip()
        cvv = request.form.get("cvv", "").strip()
        if not cardholder or len(card_number) != 16 or len(expiry) != 5 or len(cvv) != 3 or not cvv.isdigit():
            flash("Payment could not be completed. Please check your card details.", "error")
            return redirect(url_for("appointment_payment", appointment_id=appointment_id))

        appointment["payment_status"] = "Paid"
        appointment["payment_reference"] = f"SIM-{appointment.get('appointment_code', appointment_id)}"
        appointment["payment_date"] = datetime.now().strftime("%Y-%m-%d %H:%M")
        save_data("appointments.json", appointments)
        flash("Payment completed successfully.")
        return redirect(url_for("patient_appointments"))

    return render_template("payment.html", appointment=appointment)


# Registration for patients, doctors, and hospital staff
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        users = read_data("users.json")
        account_type = request.form.get("account_type", "patient").strip().lower()
        password = request.form.get("password", "")

        # Every account is registered with both a username and an email.
        # Patients can use either value later when logging in.
        if account_type == "patient":
            username = request.form.get("username", "").strip()
            email = request.form.get("email", "").strip().lower()
            if not username or not email:
                flash("Please enter both username and email address.", "error")
                return redirect(url_for("register"))
            if "@" not in email or "." not in email.rsplit("@", 1)[-1]:
                flash("Please enter a valid email address.", "error")
                return redirect(url_for("register"))
        elif account_type in ("doctor", "staff"):
            username = request.form.get("username", "").strip()
            email = request.form.get("email", "").strip().lower()
            if not username or not email:
                flash("Please enter both username and email address.", "error")
                return redirect(url_for("register"))
        else:
            flash("Please select a valid account type.", "error")
            return redirect(url_for("register"))

        if not password:
            flash("Please enter a password.", "error")
            return redirect(url_for("register"))

        if username and any((u.get("username") or "").strip().lower() == username.lower() for u in users):
            flash("Username already exists.", "error")
            return redirect(url_for("register"))
        if email and any((u.get("email") or "").strip().lower() == email for u in users):
            flash("Email already exists.", "error")
            return redirect(url_for("register"))

        new_user = {
            "id": max([u.get("id", 0) for u in users], default=0) + 1,
            "username": username,
            "email": email,
            "password": password,
            "role": account_type
        }

        if account_type in ("doctor", "staff"):
            login_code = request.form.get("login_code", "").strip().upper()
            codes = read_data("registration_codes.json")
            code_record = next((c for c in codes if c.get("code", "").upper() == login_code and c.get("role") == account_type and not c.get("used", False)), None)
            if not code_record:
                flash("This unique code is invalid, already used, or assigned to another account type.", "error")
                return redirect(url_for("register"))
            new_user["login_code"] = login_code
            if account_type == "doctor":
                doctor_id = code_record.get("doctor_id")
                doctor = next((d for d in read_data("doctors.json") if d.get("id") == doctor_id), None)
                if not doctor or any(u.get("role") == "doctor" and u.get("doctor_id") == doctor_id for u in users):
                    flash("This doctor profile already has an account or is unavailable.", "error")
                    return redirect(url_for("register"))
                new_user["doctor_id"] = doctor_id
                new_user["full_name"] = doctor.get("name", username)
            else:
                new_user["full_name"] = request.form.get("full_name", "").strip()
                if not new_user["full_name"]:
                    flash("Please enter your full name.", "error")
                    return redirect(url_for("register"))
            code_record["used"] = True
            save_data("registration_codes.json", codes)

        users.append(new_user)
        save_data("users.json", users)
        flash("Your account has been created successfully. Please log in.")
        return redirect(url_for("login"))

    return render_template("register.html")


# Login page: one username/email field for every role; doctors and staff also need their unique code.
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        users = read_data("users.json")
        account_type = request.form.get("account_type", "patient").strip().lower()
        identifier = request.form.get("identifier", "").strip().lower()
        password = request.form.get("password", "")
        login_code = request.form.get("login_code", "").strip().upper()

        if account_type not in ("patient", "doctor", "staff") or not identifier or not password:
            flash("Please enter your username or email and password.", "error")
            return redirect(url_for("login"))

        if account_type in ("doctor", "staff") and not login_code:
            flash("Please enter your hospital unique code.", "error")
            return redirect(url_for("login"))

        matched_user = None
        for user in users:
            role = "staff" if user.get("role") == "admin" else user.get("role")
            username = (user.get("username") or "").strip().lower()
            email = (user.get("email") or "").strip().lower()
            identifier_matches = identifier == username or (email and identifier == email)
            code_matches = account_type == "patient" or (user.get("login_code") or "").strip().upper() == login_code
            if role == account_type and identifier_matches and code_matches and user.get("password") == password:
                matched_user = user
                break

        if matched_user:
            role = "staff" if matched_user.get("role") == "admin" else matched_user.get("role")
            session.clear()
            session["username"] = matched_user.get("username", matched_user.get("login_code", ""))
            session["email"] = matched_user.get("email", "")
            session["role"] = role
            session["full_name"] = matched_user.get("full_name", matched_user.get("username", ""))
            if role == "doctor":
                session["doctor_id"] = matched_user.get("doctor_id")
            return redirect(url_for(get_role_home()))

        flash("Incorrect username/email, password, account type, or unique code.", "error")
        return redirect(url_for("login"))

    return render_template("login.html")

# Patient dashboard
@app.route("/dashboard")
def dashboard():

    if "username" not in session:
        return redirect(url_for("login"))

    if session.get("role") != "patient":
        return redirect(url_for(get_role_home()))

    return render_template(
        "dashboard.html",
        username=session["username"]
    )


# Doctor Dashboard
@app.route("/doctor-dashboard")
def doctor_dashboard():

    if "username" not in session:
        return redirect(url_for("login"))

    if session.get("role") != "doctor":
        return redirect(url_for(get_role_home()))

    doctor_id = session.get("doctor_id")
    doctor = next(
        (d for d in read_data("doctors.json") if d.get("id") == doctor_id),
        None
    )

    if doctor is None:
        flash("Doctor profile not found. Please contact the administrator.")
        return redirect(url_for("logout"))

    patients = read_data("patients.json")
    departments = read_data("departments.json")
    appointments = []

    for appointment in read_data("appointments.json"):
        if appointment.get("doctor_id") != doctor_id:
            continue

        patient = next(
            (p for p in patients if p.get("id") == appointment.get("patient_id")),
            {}
        )
        department = next(
            (d for d in departments if d.get("id") == appointment.get("department_id")),
            {}
        )

        appointments.append({
            "id": appointment.get("id"),
            "appointment_code": appointment.get("appointment_code", f"APT-{appointment.get('id', 0):05d}"),
            "payment_status": appointment.get("payment_status", "Unpaid"),
            "patient_name": patient.get("name", "Unknown"),
            "patient_phone": patient.get("phone", ""),
            "date": appointment.get("date", ""),
            "time": appointment.get("time", ""),
            "reason": appointment.get("reason", ""),
            "status": appointment.get("status", "Pending"),
            "department_name": department.get("name", "Unknown"),
            "reschedule_request": appointment.get("reschedule_request", {})
        })

    appointment_counts = {
        "total": len(appointments),
        "pending": sum(1 for a in appointments if a["status"] == "Pending"),
        "accepted": sum(1 for a in appointments if a["status"] == "Accepted"),
        "rejected": sum(1 for a in appointments if a["status"] == "Rejected")
    }

    return render_template(
        "doctor_dashboard.html",
        doctor=doctor,
        appointments=appointments,
        appointment_counts=appointment_counts
    )


@app.route("/doctor-appointment-action/<int:appointment_id>", methods=["POST"])
def doctor_appointment_action(appointment_id):
    if "username" not in session or session.get("role") != "doctor":
        return redirect(url_for("login"))

    appointments = read_data("appointments.json")
    action = request.form.get("action")
    target = next((a for a in appointments if a.get("id") == appointment_id), None)
    if target is None or target.get("doctor_id") != session.get("doctor_id"):
        abort(403)

    if target.get("status") != "Pending":
        flash("This appointment has already been processed.")
    elif action == "accept":
        target["status"] = "Accepted"
        target["notification_seen"] = False
        save_data("appointments.json", appointments)
        flash("Appointment accepted.")
    elif action == "reject":
        target["status"] = "Rejected"
        target["notification_seen"] = False
        save_data("appointments.json", appointments)
        flash("Appointment rejected.")
    else:
        flash("Invalid action.")

    return redirect(url_for("doctor_dashboard"))


@app.route("/doctor-reschedule-action/<int:appointment_id>", methods=["POST"])
def doctor_reschedule_action(appointment_id):
    if "username" not in session or session.get("role") != "doctor":
        return redirect(url_for("login"))
    appointments = read_data("appointments.json")
    target = next((a for a in appointments if a.get("id") == appointment_id and a.get("doctor_id") == session.get("doctor_id")), None)
    if not target or target.get("reschedule_request", {}).get("status") != "Requested":
        abort(404)
    action = request.form.get("action")
    if action == "approve":
        req = target["reschedule_request"]
        target["date"] = req["date"]
        target["time"] = req["time"]
        target["reschedule_request"]["status"] = "Approved"
        target["notification_seen"] = False
        flash("New appointment time approved.")
    elif action == "reject":
        target["reschedule_request"]["status"] = "Rejected"
        flash("Reschedule request rejected.")
    else:
        flash("Invalid action.", "error")
    save_data("appointments.json", appointments)
    return redirect(url_for("doctor_dashboard"))


# Hospital Staff Dashboard
@app.route("/staff-dashboard")
def staff_dashboard():

    if "username" not in session:
        return redirect(url_for("login"))

    if session.get("role") != "staff":
        return redirect(url_for(get_role_home()))

    appointments = read_data("appointments.json")
    return render_template(
        "staff_dashboard.html",
        username=session.get("full_name", session.get("username")),
        stats={"patients": len(read_data("patients.json")), "doctors": len(read_data("doctors.json")), "appointments": len(appointments), "pending": sum(a.get("status") == "Pending" for a in appointments)}
    )


# Staff: read-only overview of all appointments
@app.route("/staff-appointments")
def staff_appointments():

    if "username" not in session:
        return redirect(url_for("login"))

    if session.get("role") != "staff":
        return redirect(url_for(get_role_home()))

    patients = read_data("patients.json")
    doctors = read_data("doctors.json")
    departments = read_data("departments.json")
    appointment_details = []

    for appointment in read_data("appointments.json"):
        patient = next(
            (p for p in patients if p.get("id") == appointment.get("patient_id")),
            {}
        )
        doctor = next(
            (d for d in doctors if d.get("id") == appointment.get("doctor_id")),
            {}
        )
        department = next(
            (d for d in departments if d.get("id") == appointment.get("department_id")),
            {}
        )

        # Use the email saved with the appointment (and fall back to the
        # registered account) so Staff sees the patient's real email address.
        patient_email = patient.get("email") or appointment.get("user_email", "")
        if not patient_email:
            registered_user = next(
                (u for u in read_data("users.json")
                 if u.get("role") == "patient"
                 and u.get("email", "").strip().lower() == appointment.get("user_email", "").strip().lower()),
                {}
            )
            patient_email = registered_user.get("email", "")

        appointment_details.append({
            "id": appointment.get("id"),
            "patient_name": patient.get("name", "Unknown"),
            "patient_email": patient_email,
            "doctor_name": doctor.get("name", "Unknown"),
            "department_name": department.get("name", "Unknown"),
            "date": appointment.get("date", ""),
            "time": appointment.get("time", ""),
            "status": appointment.get("status", "Pending"),
            "payment_method": appointment.get("payment_method", "cash"),
            "payment_status": appointment.get("payment_status", "Unpaid")
        })

    return render_template(
        "staff_appointments.html",
        appointments=appointment_details,
        username=session.get("full_name", session.get("username"))
    )


# Staff: confirm or update cash payment status
@app.route("/staff-payment-status/<int:appointment_id>", methods=["POST"])
def staff_payment_status(appointment_id):
    if "username" not in session or session.get("role") != "staff":
        return redirect(url_for("login"))

    appointments = read_data("appointments.json")
    appointment = next((a for a in appointments if a.get("id") == appointment_id), None)
    if appointment is None:
        abort(404)

    payment_status = request.form.get("payment_status")
    if payment_status not in ("Paid", "Unpaid"):
        flash("Invalid payment status.", "error")
    elif appointment.get("payment_method", "cash") != "cash":
        flash("Only cash payments can be confirmed by staff here.", "error")
    else:
        appointment["payment_status"] = payment_status
        if payment_status == "Paid":
            appointment["payment_date"] = datetime.now().strftime("%Y-%m-%d %H:%M")
        else:
            appointment.pop("payment_date", None)
        save_data("appointments.json", appointments)
        flash("Cash payment status updated.")

    return redirect(url_for("staff_appointments"))


# Staff: search registered patients (read-only)
@app.route("/staff-patients")
def staff_patients():

    if "username" not in session:
        return redirect(url_for("login"))

    if session.get("role") != "staff":
        return redirect(url_for(get_role_home()))

    search_term = request.args.get("q", "").strip()
    patients = read_data("patients.json")
    results = []

    if search_term:
        lowered_term = search_term.lower()
        results = [
            patient for patient in patients
            if lowered_term in patient.get("name", "").lower()
            or lowered_term in patient.get("phone", "").lower()
            or lowered_term in patient.get("email", "").lower()
        ]

    return render_template(
        "staff_patients.html",
        patients=results,
        search_term=search_term,
        username=session.get("full_name", session.get("username"))
    )


# Patient appointments
@app.route("/patient-appointments")
def patient_appointments():

    if "username" not in session:
        return redirect(url_for("login"))

    if session.get("role") != "patient":
        return redirect(url_for(get_role_home()))

    appointments = read_data("appointments.json")
    doctors_list = read_data("doctors.json")
    departments_list = read_data("departments.json")

    patient = get_current_patient()
    new_status_messages = []

    if patient:
        changed = False
        for item in appointments:
            if item.get("patient_id") == patient.get("id") and item.get("status") in ("Accepted", "Rejected") and not item.get("notification_seen", True):
                if item.get("status") == "Accepted":
                    new_status_messages.append(f"Your appointment {item.get('appointment_code', '')} has been accepted.")
                else:
                    new_status_messages.append(f"Your appointment {item.get('appointment_code', '')} has been rejected.")
                item["notification_seen"] = True
                changed = True
        if changed:
            save_data("appointments.json", appointments)
        for message in new_status_messages:
            flash(message)

    if not patient:
        my_appointments = []
    else:
        my_appointments = []

        for appointment in appointments:

            if appointment["patient_id"] != patient["id"]:
                continue

            doctor = next(
                (d for d in doctors_list
                 if d["id"] == appointment["doctor_id"]),
                {}
            )

            department = next(
                (d for d in departments_list
                 if d["id"] == appointment["department_id"]),
                {}
            )

            my_appointments.append({
                "id": appointment["id"],
                "appointment_code": appointment.get("appointment_code", f"APT-{appointment.get('id', 0):05d}"),
                "payment_method": appointment.get("payment_method", "cash").title(),
                "payment_amount": appointment.get("payment_amount", 50),
                "payment_status": appointment.get("payment_status", "Unpaid"),
                "payment_reference": appointment.get("payment_reference", ""),
                "payment_date": appointment.get("payment_date", ""),
                "doctor_name": doctor.get("name", "Unknown"),
                "department_name": department.get("name", "Unknown"),
                "date": appointment["date"],
                "time": appointment["time"],
                "reason": appointment["reason"],
                "status": appointment["status"],
                "reschedule_request": appointment.get("reschedule_request", {})
            })

    return render_template(
        "patient_appointments.html",
        appointments=my_appointments
    )


# Admin dashboard
@app.route("/admin")
def admin():

    if "username" not in session:
        return redirect(url_for("login"))

    if session.get("role") != "staff":
        return redirect(url_for(get_role_home()))

    return redirect(url_for("staff_dashboard"))


# Admin appointments
@app.route("/admin-appointments")
def admin_appointments():

    if "username" not in session:
        return redirect(url_for("login"))

    if session.get("role") != "staff":
        return redirect(url_for(get_role_home()))

    appointments = read_data("appointments.json")
    patients = read_data("patients.json")
    doctors_list = read_data("doctors.json")
    departments_list = read_data("departments.json")

    appointment_details = []

    for appointment in appointments:

        patient = next(
            (p for p in patients
             if p["id"] == appointment["patient_id"]),
            {}
        )

        doctor = next(
            (d for d in doctors_list
             if d["id"] == appointment["doctor_id"]),
            {}
        )

        department = next(
            (d for d in departments_list
             if d["id"] == appointment["department_id"]),
            {}
        )

        appointment_details.append({
            "id": appointment["id"],
            "patient_name": patient.get("name", "Unknown"),
            "patient_phone": patient.get("phone", "Unknown"),
            "doctor_name": doctor.get("name", "Unknown"),
            "department_name": department.get("name", "Unknown"),
            "date": appointment["date"],
            "time": appointment["time"],
            "reason": appointment["reason"],
            "status": appointment["status"]
        })

    return render_template(
        "admin_appointments.html",
        appointments=appointment_details
    )


# Update or Delete Appointment
@app.route("/update-appointment/<int:appointment_id>", methods=["POST"])
def update_appointment(appointment_id):

    if "username" not in session:
        return redirect(url_for("login"))

    if session.get("role") != "staff":
        return redirect(url_for(get_role_home()))

    appointments = read_data("appointments.json")

    action = request.form.get("action")

    if action != "delete":
        flash("Only the assigned doctor can accept or reject an appointment.")
        return redirect(url_for("admin_appointments"))

    appointments = [a for a in appointments if a.get("id") != appointment_id]
    save_data("appointments.json", appointments)
    flash("Appointment deleted successfully.")
    return redirect(url_for("admin_appointments"))

# Admin Patients
@app.route("/admin-patients")
def admin_patients():

    if "username" not in session:
        return redirect(url_for("login"))

    if session.get("role") != "staff":
        return redirect(url_for(get_role_home()))

    patients = read_data("patients.json")

    return render_template(
        "admin_patients.html",
        patients=patients
    )

# Delete Patient and Appointment History
@app.route("/delete-patient/<int:patient_id>", methods=["POST"])
def delete_patient(patient_id):

    if "username" not in session:
        return redirect(url_for("login"))

    if session.get("role") != "staff":
        return redirect(url_for(get_role_home()))

    patients = read_data("patients.json")
    appointments = read_data("appointments.json")

    # Delete patient
    patients = [
        patient for patient in patients
        if patient["id"] != patient_id
    ]

    # Delete all appointments belonging to this patient
    appointments = [
        appointment for appointment in appointments
        if appointment["patient_id"] != patient_id
    ]

    save_data("patients.json", patients)
    save_data("appointments.json", appointments)

    flash("Patient and appointment history deleted successfully!")

    return redirect(url_for("admin_patients"))


# Admin: Create Doctor and Hospital Staff Accounts
@app.route("/admin-accounts", methods=["GET", "POST"])
def admin_accounts():
    if "username" not in session:
        return redirect(url_for("login"))
    if session.get("role") != "staff":
        return redirect(url_for(get_role_home()))

    users = read_data("users.json")
    doctors = read_data("doctors.json")

    if request.method == "POST":
        account_type = request.form.get("account_type", "")
        password = request.form.get("password", "")
        full_name = request.form.get("full_name", "").strip()
        requested_code = request.form.get("doctor_login_code", "").strip().upper()
        requested_staff_code = request.form.get("staff_login_code", "").strip().upper()

        if account_type not in ["doctor", "staff"] or not password:
            flash("Please complete all required fields.")
            return redirect(url_for("admin_accounts"))

        if account_type == "staff" and not full_name:
            flash("Please enter the staff full name.")
            return redirect(url_for("admin_accounts"))

        if account_type == "doctor":
            login_code = requested_code or generate_staff_code(users, "doctor")
            if not login_code.startswith("DOC") or len(login_code) < 4:
                flash("Doctor login code must start with DOC (example: DOC0001).")
                return redirect(url_for("admin_accounts"))
        else:
            login_code = requested_staff_code
            if not login_code.startswith("STF") or len(login_code) < 4:
                flash("Staff unique number must start with STF (example: STF0001).")
                return redirect(url_for("admin_accounts"))

        if any(u.get("login_code", "").upper() == login_code for u in users):
            flash("This login code is already assigned. Please choose another one.")
            return redirect(url_for("admin_accounts"))

        new_user = {
            "id": max([u.get("id", 0) for u in users], default=0) + 1,
            "username": (full_name or login_code).replace(" ", "").lower(),
            "email": "",
            "password": password,
            "role": account_type,
            "full_name": full_name or "Doctor",
            "login_code": login_code
        }

        if account_type == "doctor":
            try:
                doctor_id = int(request.form.get("doctor_id", ""))
            except (TypeError, ValueError):
                doctor_id = None
            doctor = next((d for d in doctors if d.get("id") == doctor_id), None)
            if doctor is None:
                flash("Please select a valid doctor profile.")
                return redirect(url_for("admin_accounts"))
            if any(u.get("role") == "doctor" and u.get("doctor_id") == doctor_id for u in users):
                flash("This doctor already has a login account.")
                return redirect(url_for("admin_accounts"))
            new_user["doctor_id"] = doctor_id
            new_user["full_name"] = doctor.get("name", full_name)

        users.append(new_user)
        save_data("users.json", users)
        flash(f"Account created. Login code: {new_user['login_code']}")
        return redirect(url_for("admin_accounts"))

    account_users = [u for u in users if u.get("role") in ["doctor", "staff", "admin"]]
    linked_doctor_ids = [u.get("doctor_id") for u in users if u.get("role") == "doctor"]
    available_doctors = [d for d in doctors if d.get("id") not in linked_doctor_ids]
    return render_template("admin_accounts.html", accounts=account_users, doctors=available_doctors)


# -------------------- NEW PATIENT CARE FEATURES --------------------
def current_user_record():
    users = read_data("users.json")
    return next((u for u in users if u.get("username") == session.get("username")), {})


@app.route("/medical-records", methods=["GET"])
def medical_records():
    if "username" not in session:
        return redirect(url_for("login"))
    records = read_data("medical_records.json")
    appointments = read_data("appointments.json")
    patients = read_data("patients.json")
    doctors = read_data("doctors.json")
    role = session.get("role")
    if role == "patient":
        patient = get_current_patient() or {}
        visible = [r for r in records if r.get("patient_id") == patient.get("id")]
    elif role == "doctor":
        visible = [r for r in records if r.get("doctor_id") == session.get("doctor_id")]
    elif role == "staff":
        visible = records
    else:
        return redirect(url_for("login"))
    enriched = []
    for record in visible:
        patient = next((x for x in patients if x.get("id") == record.get("patient_id")), {})
        doctor = next((x for x in doctors if x.get("id") == record.get("doctor_id")), {})
        enriched.append({**record, "patient_name": patient.get("name", "Unknown"), "doctor_name": doctor.get("name", "Unknown")})
    return render_template("medical_records.html", records=enriched, role=role)


@app.route("/medical-records/new/<int:appointment_id>", methods=["GET", "POST"])
def add_medical_record(appointment_id):
    if "username" not in session or session.get("role") != "doctor":
        return redirect(url_for("login"))
    appointments = read_data("appointments.json")
    appointment = next((a for a in appointments if a.get("id") == appointment_id and a.get("doctor_id") == session.get("doctor_id") and a.get("status") == "Accepted"), None)
    if not appointment:
        abort(404)
    records = read_data("medical_records.json")
    existing_record = next((r for r in records if r.get("appointment_id") == appointment_id and r.get("doctor_id") == session.get("doctor_id")), None)
    if existing_record:
        return redirect(url_for("edit_medical_record", record_id=existing_record.get("id")))
    patients = read_data("patients.json")
    patient = next((x for x in patients if x.get("id") == appointment.get("patient_id")), {})
    if request.method == "POST":
        diagnosis = request.form.get("diagnosis", "").strip()
        notes = request.form.get("notes", "").strip()
        prescription = request.form.get("prescription", "").strip()
        if not diagnosis:
            flash("Please enter a diagnosis.", "error")
            return redirect(url_for("add_medical_record", appointment_id=appointment_id))
        records = read_data("medical_records.json")
        record_id = max([r.get("id", 0) for r in records], default=0) + 1
        records.append({"id": record_id, "appointment_id": appointment_id, "patient_id": appointment.get("patient_id"), "doctor_id": session.get("doctor_id"), "date": appointment.get("date", datetime.now().strftime("%Y-%m-%d")), "diagnosis": diagnosis, "notes": notes, "prescription": prescription, "created_at": datetime.now().strftime("%Y-%m-%d %H:%M")})
        save_data("medical_records.json", records)
        flash("Medical record saved successfully.")
        return redirect(url_for("medical_records"))
    return render_template("medical_record_form.html", appointment=appointment, patient=patient)


@app.route("/medical-records/edit/<int:record_id>", methods=["GET", "POST"])
def edit_medical_record(record_id):
    if "username" not in session or session.get("role") != "doctor":
        return redirect(url_for("login"))
    records = read_data("medical_records.json")
    record = next((r for r in records if r.get("id") == record_id and r.get("doctor_id") == session.get("doctor_id")), None)
    if not record:
        abort(404)
    if request.method == "POST":
        diagnosis = request.form.get("diagnosis", "").strip()
        if not diagnosis:
            flash("Please enter a diagnosis.", "error")
            return redirect(url_for("edit_medical_record", record_id=record_id))
        record["diagnosis"] = diagnosis
        record["notes"] = request.form.get("notes", "").strip()
        record["prescription"] = request.form.get("prescription", "").strip()
        record["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
        save_data("medical_records.json", records)
        flash("Medical record updated successfully.")
        return redirect(url_for("medical_records"))
    appointments = read_data("appointments.json")
    patients = read_data("patients.json")
    appointment = next((a for a in appointments if a.get("id") == record.get("appointment_id")), {})
    patient = next((x for x in patients if x.get("id") == record.get("patient_id")), {})
    return render_template("medical_record_form.html", appointment=appointment, patient=patient, record=record, editing=True)


@app.route("/notifications")
def notifications():
    if "username" not in session:
        return redirect(url_for("login"))
    role = session.get("role")
    appointments = read_data("appointments.json")
    patients = read_data("patients.json")
    doctors = read_data("doctors.json")
    items = []
    for a in appointments:
        if role == "patient" and a.get("user_email", "").lower() != session.get("email", "").lower():
            continue
        if role == "doctor" and a.get("doctor_id") != session.get("doctor_id"):
            continue
        patient = next((x for x in patients if x.get("id") == a.get("patient_id")), {})
        doctor = next((x for x in doctors if x.get("id") == a.get("doctor_id")), {})
        status = a.get("status", "Pending")
        if role == "patient":
            message = {"Accepted": "Your appointment has been accepted.", "Rejected": "Your appointment was rejected.", "Pending": "Your appointment request is awaiting review."}.get(status, "Appointment update")
        else:
            message = f"Appointment request from {patient.get('name', 'a patient')} — {status}."
        items.append({"code": a.get("appointment_code", f"APT-{a.get('id')}"), "message": message, "date": a.get("date", ""), "time": a.get("time", ""), "status": status})
    items.sort(key=lambda x: (x.get("date", ""), x.get("time", "")), reverse=True)
    return render_template("notifications.html", items=items, role=role)


@app.route("/cancel-appointment/<int:appointment_id>", methods=["POST"])
def cancel_appointment(appointment_id):
    if "username" not in session or session.get("role") != "patient":
        return redirect(url_for("login"))
    appointments = read_data("appointments.json")
    target = next((a for a in appointments if a.get("id") == appointment_id and a.get("user_email", "").lower() == session.get("email", "").lower()), None)
    if not target:
        abort(404)
    if target.get("status") != "Pending":
        flash("Only pending appointments can be cancelled.", "error")
    else:
        target["status"] = "Cancelled"
        target["cancelled_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
        save_data("appointments.json", appointments)
        flash("Appointment cancelled successfully.")
    return redirect(url_for("patient_appointments"))


@app.route("/request-reschedule/<int:appointment_id>", methods=["POST"])
def request_reschedule(appointment_id):
    if "username" not in session or session.get("role") != "patient":
        return redirect(url_for("login"))
    appointments = read_data("appointments.json")
    target = next((a for a in appointments if a.get("id") == appointment_id and a.get("user_email", "").lower() == session.get("email", "").lower()), None)
    if not target:
        abort(404)
    if target.get("status") not in ("Pending", "Accepted"):
        flash("This appointment cannot be rescheduled.", "error")
    else:
        try:
            new_date = datetime.strptime(request.form.get("new_date", ""), "%Y-%m-%d").date()
            new_time = datetime.strptime(request.form.get("new_time", ""), "%H:%M").time()
            if new_date < datetime.now().date():
                raise ValueError
        except ValueError:
            flash("Please choose a valid future date and time.", "error")
            return redirect(url_for("patient_appointments"))
        target["reschedule_request"] = {"date": new_date.isoformat(), "time": new_time.strftime("%H:%M"), "status": "Requested"}
        save_data("appointments.json", appointments)
        flash("Your reschedule request has been sent to the doctor.")
    return redirect(url_for("patient_appointments"))


@app.route("/patient-profile", methods=["GET", "POST"])
def patient_profile():
    if "username" not in session or session.get("role") != "patient":
        return redirect(url_for("login"))
    users = read_data("users.json")
    patients = read_data("patients.json")
    user = next((u for u in users if u.get("username") == session.get("username")), None)
    patient = next((x for x in patients if x.get("email", "").lower() == session.get("email", "").lower()), None)
    if not user:
        abort(404)
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        phone = request.form.get("phone", "").strip()
        if not full_name or not phone:
            flash("Please complete your name and phone number.", "error")
        else:
            user["full_name"] = full_name
            save_data("users.json", users)
            if patient:
                patient["name"] = full_name
                patient["phone"] = phone
                save_data("patients.json", patients)
            else:
                patients.append({"id": max([x.get("id", 0) for x in patients], default=0) + 1, "name": full_name, "phone": phone, "email": session.get("email", "")})
                save_data("patients.json", patients)
            session["full_name"] = full_name
            flash("Your profile has been updated.")
            return redirect(url_for("patient_profile"))
    return render_template("patient_profile.html", user=user, patient=patient or {})


@app.route("/staff-reports")
def staff_reports():
    if "username" not in session or session.get("role") != "staff":
        return redirect(url_for("login"))
    appointments = read_data("appointments.json")
    return render_template("staff_reports.html", total=len(appointments), pending=sum(a.get("status")=="Pending" for a in appointments), accepted=sum(a.get("status")=="Accepted" for a in appointments), rejected=sum(a.get("status")=="Rejected" for a in appointments), cancelled=sum(a.get("status")=="Cancelled" for a in appointments), revenue=sum(float(a.get("payment_amount", 0)) for a in appointments if a.get("payment_status")=="Paid"))


# Logout
@app.route("/logout")
def logout():

    session.clear()

    return redirect(url_for("login"))


if __name__ == "__main__":
    app.run(debug=True)
