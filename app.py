from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, abort, get_flashed_messages
from models import db, Admin, Doctor, Patient, Department, DoctorAvailability, Appointment, Treatment
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, date, time, timedelta
from functools import wraps
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError


# ---------- App setup ----------
app = Flask(__name__)
app.config['SECRET_KEY'] = 'replace-with-a-secure-random-key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///hospital.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)

# ---------- Role decorators ----------
def admin_login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'role' not in session or session['role'] != 'admin':
            flash('Please log in as Admin to access this page.', 'danger')
            return redirect(url_for('login_admin'))
        return f(*args, **kwargs)
    return decorated

def doctor_login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'role' not in session or session['role'] != 'doctor':
            flash('Please log in as Doctor to access this page.', 'danger')
            return redirect(url_for('login_doctor'))
        return f(*args, **kwargs)
    return decorated

def patient_login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'role' not in session or session['role'] != 'patient':
            flash('Please log in as Patient to access this page.', 'danger')
            return redirect(url_for('login_patient'))
        return f(*args, **kwargs)
    return decorated

# ---------- DB creation and default admin ----------
with app.app_context():
    db.create_all()
    if not Admin.query.filter_by(email='admin@hospital.com').first():
        admin = Admin(
            username='admin',
            email='admin@hospital.com',
            password=generate_password_hash('admin123'),
            full_name='System Admin'
        )
        db.session.add(admin)
        db.session.commit()
        print("Default admin created: email='admin@hospital.com', password='admin123'")

# ---------- Authentication routes ----------
@app.route('/')
def home():
    return render_template('home.html')


# Admin login (by email)
@app.route('/login/admin', methods=['GET', 'POST'])
def login_admin():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')

        admin = Admin.query.filter_by(email=email).first()

        if admin and check_password_hash(admin.password, password):
            session['user_id'] = admin.id
            session['role'] = 'admin'
            flash('Logged in successfully as Admin', 'success')
            return redirect(url_for('dashboard_admin'))
        else:
            flash('Invalid email or password', 'danger')

    return render_template('auth/admin_login.html')


# Doctor login (doctors are added by admin)
@app.route('/login/doctor', methods=['GET', 'POST'])
def login_doctor():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        doctor = Doctor.query.filter_by(email=email).first()
        if doctor and check_password_hash(doctor.password, password) and doctor.is_active:
            session['user_id'] = doctor.id
            session['role'] = 'doctor'
            flash('Logged in as doctor', 'success')
            return redirect(url_for('doctor_dashboard'))
        flash('Invalid credentials or inactive account', 'danger')
    return render_template('auth/doctor_login.html')


# Patient registration
@app.route('/register/patient', methods=['GET', 'POST'])
def register_patient():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        phone = request.form.get('phone', '').strip()
        blood_group = request.form.get('blood_group') 
        
        if not name or not email or not password:
            flash('Name, email and password are required', 'danger')
            return redirect(url_for('register_patient'))

        if Patient.query.filter((Patient.email==email) | (Patient.phone==phone)).first():
            flash('Patient with given email/phone already exists', 'danger')
            return redirect(url_for('register_patient'))

        p = Patient(
            name=name,
            email=email,
            phone=phone,
            age=request.form.get('age'),
            gender=request.form.get('gender'),
            address=request.form.get('address'),
            blood_group=blood_group, 
            emergency_contact=request.form.get('emergency_contact'),
            medical_history=request.form.get('medical_history'),
            password=generate_password_hash(password)
        )
        try:
            db.session.add(p)
            db.session.commit()
            flash('Registration successful — please log in.', 'success')
            return redirect(url_for('login_patient'))
        except IntegrityError as e:
            db.session.rollback()
            error_message = str(e.orig)
            if 'email' in error_message:
                flash('An account with this email already exists.', 'danger')
            elif 'phone' in error_message:
                flash('An account with this phone number already exists.', 'danger')
            else:
                flash('Duplicate entry — please check your details.', 'danger')
            return redirect(url_for('register_patient'))

    return render_template('auth/register_patient.html')


# Patient login
@app.route('/login/patient', methods=['GET', 'POST'])
def login_patient():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        
        patient = Patient.query.filter_by(email=email).first()
        
        if patient:
            if patient.is_blacklisted:
                flash('Your account has been blacklisted. Please contact hospital administration.', 'danger')
                return redirect(url_for('login_patient'))

            if check_password_hash(patient.password, password) and patient.is_active:
                session['user_id'] = patient.id
                session['role'] = 'patient'
                flash('Logged in', 'success')
                return redirect(url_for('dashboard_patient'))
        
        flash('Invalid credentials or inactive account', 'danger')
        return redirect(url_for('login_patient'))

    # GET request for the login page
    return render_template('auth/patient_login.html')


@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out successfully!', 'info')
    return redirect(url_for('home'))


# ---------- Admin views ----------
@app.route('/admin/dashboard')
@admin_login_required
def dashboard_admin():
    hour = datetime.now().hour

    # Stats summary
    stats = {
        'total_doctors': Doctor.query.count(),
        'total_patients': Patient.query.count(),
        'total_appointments': Appointment.query.count(),
        'today_appointments': Appointment.query.filter_by(appointment_date=date.today()).count()
    }

    # Recent appointments (show last 5 or 10)
    recent_appointments = Appointment.query.order_by(Appointment.appointment_date.desc()).limit(5).all()

    # Render the dashboard
    return render_template(
        'admin/dashboard_admin.html',
        stats=stats,
        recent_appointments=recent_appointments,
        hour=hour
    )
# List all doctors (admin)
@app.route('/admin/doctors')
@admin_login_required
def admin_doctors():
    # 💡 ADD SEARCH LOGIC
    q = request.args.get('q', '').strip()
    query = Doctor.query.order_by(Doctor.name)
    
    if q:
        # Filter by name, specialization, or email
        # The ilike function is used for case-insensitive partial matching
        query = query.filter(
            (Doctor.name.ilike(f'%{q}%')) | 
            (Doctor.specialization.ilike(f'%{q}%')) | 
            (Doctor.email.ilike(f'%{q}%'))
        )
    
    doctors = query.all()
    
    return render_template('admin/admin_doctors.html', doctors=doctors, search_query=q)

# Admin: add doctor (no doctor self-registration)
# Route 1: Add Doctor
@app.route('/admin/doctors/add', methods=['GET', 'POST'])
@admin_login_required
def admin_add_doctor():
    if request.method == 'POST':
        name = request.form.get('name')
        email = request.form.get('email')
        phone = request.form.get('phone')
        specialization = request.form.get('specialization')
        department_id = request.form.get('department_id') or None
        qualification = request.form.get('qualification')
        experience = request.form.get('experience')
        gender = request.form.get('gender')
        address = request.form.get('address')
        availability = request.form.get('availability')
        password = request.form.get('password')

        if not name or not email or not password:
            flash('Name, email, and password are required.', 'danger')
            return redirect(url_for('admin_add_doctor'))

        # Check duplicate entries
        if Doctor.query.filter_by(email=email).first():
            flash('A doctor with this email already exists!', 'danger')
            return redirect(url_for('admin_add_doctor'))
        if Doctor.query.filter_by(phone=phone).first():
            flash('A doctor with this phone number already exists!', 'danger')
            return redirect(url_for('admin_add_doctor'))

        hashed = generate_password_hash(password)
        doctor = Doctor(
            name=name,
            email=email,
            phone=phone,
            specialization=specialization,
            department_id=department_id,
            qualification=qualification,
            experience=experience,
            gender=gender,
            address=address,
            availability=availability,
            password=hashed,
            is_active=True
        )

        try:
            db.session.add(doctor)
            db.session.commit()
            flash(f'Doctor {doctor.name} added successfully! The doctor can now log in and set their own availability.', 'success')
            return redirect(url_for('admin_doctors'))

        except IntegrityError as e:
            db.session.rollback()
            error_message = str(e.orig)
            if 'email' in error_message:
                flash('A doctor with this email already exists!', 'danger')
            elif 'phone' in error_message:
                flash('A doctor with this phone number already exists!', 'danger')
            else:
                flash('Duplicate entry — please check the data.', 'danger')
            return redirect(url_for('admin_add_doctor'))

    # For GET request: show department list in form
    departments = Department.query.all()
    return render_template('admin/admin_add_doctor.html', departments=departments)


# Route 2: Manage Doctor Availability
@app.route('/admin/doctor/<int:doctor_id>/availability', methods=['GET', 'POST'])
@admin_login_required
def admin_doctor_availability(doctor_id):
    doctor = Doctor.query.get_or_404(doctor_id)

    if request.method == 'POST':
        date_str = request.form.get('date')
        start_str = request.form.get('start_time')
        end_str = request.form.get('end_time')

        try:
            d = datetime.strptime(date_str, '%Y-%m-%d').date()
            start_t = datetime.strptime(start_str, '%H:%M').time()
            end_t = datetime.strptime(end_str, '%H:%M').time()

            if start_t >= end_t:
                flash('Start time must be before end time.', 'danger')
            else:
                exists = DoctorAvailability.query.filter_by(
                    doctor_id=doctor_id, date=d, start_time=start_t, end_time=end_t
                ).first()
                if exists:
                    flash('This slot already exists.', 'warning')
                else:
                    slot = DoctorAvailability(
                        doctor_id=doctor_id,
                        date=d,
                        start_time=start_t,
                        end_time=end_t,
                        is_available=True
                    )
                    db.session.add(slot)
                    db.session.commit()
                    flash('Availability slot added successfully!', 'success')

        except Exception:
            flash('Invalid date/time format.', 'danger')

        return redirect(url_for('admin_doctor_availability', doctor_id=doctor_id))

    # Show next 7 days of availability
    start = date.today()
    end = start + timedelta(days=7)
    slots = DoctorAvailability.query.filter(
        DoctorAvailability.doctor_id == doctor_id,
        DoctorAvailability.date >= start,
        DoctorAvailability.date <= end
    ).order_by(
        DoctorAvailability.date, DoctorAvailability.start_time
    ).all()

    return render_template('admin/doctor_availability.html', doctor=doctor, slots=slots)


# Admin: edit doctor
@app.route('/admin/doctors/edit/<int:doc_id>', methods=['GET', 'POST'])
@admin_login_required
def admin_edit_doctor(doc_id):
    doctor = Doctor.query.get_or_404(doc_id)
    if request.method == 'POST':
        doctor.name = request.form.get('name')
        doctor.email = request.form.get('email')
        doctor.phone = request.form.get('phone')
        doctor.department_id = request.form.get('department_id') or None
        doctor.qualification = request.form.get('qualification')
        doctor.experience = request.form.get('experience')
        doctor.gender = request.form.get('gender')
        doctor.address = request.form.get('address')
        doctor.availability = request.form.get('availability')
        if request.form.get('password'):
            doctor.password = generate_password_hash(request.form.get('password'))
        db.session.commit()
        flash('Doctor details updated!', 'success')
        return redirect(url_for('admin_doctors'))
    departments = Department.query.all()
    return render_template('admin/admin_edit_doctor.html', doctor=doctor, departments=departments)


# Admin: deactivate/delete doctor
@app.route('/admin/doctors/delete/<int:doc_id>', methods=['POST', 'GET'])
@admin_login_required
def admin_delete_doctor(doc_id):
    doctor = Doctor.query.get_or_404(doc_id)
    doctor.is_active = False
    db.session.commit()
    flash('Doctor deactivated', 'info')
    return redirect(url_for('admin_doctors'))


# Admin: View patients list
@app.route('/admin/patients')
@admin_login_required
def admin_patients():
    patients = Patient.query.order_by(Patient.name).all()
    return render_template('admin/admin_patients.html', patients=patients)

# Admin: view all appointments
@app.route('/admin/appointments')
@admin_login_required
def admin_appointments():
    appointments = Appointment.query.order_by(Appointment.appointment_date.desc()).all()
    return render_template('admin/admin_appointments.html', appointments=appointments)

# Admin: edit patient profile
@app.route('/admin/patients/edit/<int:patient_id>', methods=['GET', 'POST'])
@admin_login_required
def admin_edit_patient(patient_id):
    patient = Patient.query.get_or_404(patient_id)

    if request.method == 'POST':
        patient.name = request.form.get('name')
        patient.email = request.form.get('email')
        patient.phone = request.form.get('phone')
        
        patient.age = request.form.get('age')
        patient.gender = request.form.get('gender')
        patient.address = request.form.get('address')
        patient.emergency_contact = request.form.get('emergency_contact')
        patient.medical_history = request.form.get('medical_history')
   
        patient.is_active = True if request.form.get('is_active') == 'on' else False
        
        new_password = request.form.get('password')
        if new_password:
             patient.password = generate_password_hash(new_password)

        try:
            db.session.commit()
            flash(f'Patient {patient.name} details updated!', 'success')
            return redirect(url_for('admin_patients'))
        except IntegrityError:
            db.session.rollback()
            flash('Error updating patient details. Email or phone might be duplicated.', 'danger')
            return redirect(url_for('admin_edit_patient', patient_id=patient_id))
            
    return render_template('admin/admin_edit_patient.html', patient=patient)

# Admin: view patient details
@app.route('/admin/patients/view/<int:patient_id>')
@admin_login_required
def admin_view_patient(patient_id):
    patient = Patient.query.get_or_404(patient_id)
    appointments = Appointment.query.filter_by(patient_id=patient_id).order_by(Appointment.appointment_date.desc()).all()
    return render_template('admin/admin_view_patient.html', patient=patient, appointments=appointments)

#Admin remove patients
@app.route('/admin/patients/remove/<int:patient_id>')
@admin_login_required
def admin_remove_patient(patient_id):
    patient = Patient.query.get_or_404(patient_id)

    appointments_to_delete = Appointment.query.filter_by(patient_id=patient.id).all()
    
    for appt in appointments_to_delete:
        if appt.status == 'Booked': 
            slot = DoctorAvailability.query.filter_by(
                doctor_id=appt.doctor_id,
                date=appt.appointment_date,
                start_time=appt.appointment_time
            ).first()
            
            if slot:
                slot.is_available = True

    db.session.delete(patient) 
    
    db.session.commit()
    flash(f'Patient {patient.name} has been removed from the system, and all associated appointment slots have been freed.', 'success')
    return redirect(url_for('admin_patients'))


# Admin blacklist patient (Soft remove)
@app.route('/admin/patients/blacklist/<int:patient_id>')
@admin_login_required
def admin_blacklist_patient(patient_id):
    patient = Patient.query.get_or_404(patient_id)
    patient.is_blacklisted = True

    appointments = Appointment.query.filter_by(patient_id=patient.id).all()
    for appt in appointments:
        if appt.status == 'Booked': 
            appt.status = 'Cancelled'
            
            slot = DoctorAvailability.query.filter_by(
                doctor_id=appt.doctor_id,
                date=appt.appointment_date,
                start_time=appt.appointment_time
            ).first()

            if slot:
                slot.is_available = True

    db.session.commit()

    flash(f'Patient {patient.name} has been blacklisted and all their appointments have been cancelled.', 'warning')
    return redirect(url_for('admin_patients'))

# Admin search
@app.route('/admin/search')
@admin_login_required
def admin_search():
    query = request.args.get('query', '').strip()
    doctors = []
    patients = []

    if query:
        doctors = Doctor.query.filter(
            or_(
                Doctor.name.ilike(f"%{query}%"),
                Doctor.email.ilike(f"%{query}%"),
                Doctor.phone.ilike(f"%{query}%"),
                Doctor.specialization.ilike(f"%{query}%")
            )
        ).all()

        patients = Patient.query.filter(
            or_(
                Patient.name.ilike(f"%{query}%"),
                Patient.email.ilike(f"%{query}%"),
                Patient.phone.ilike(f"%{query}%"),
                Patient.id.cast(db.String).ilike(f"%{query}%")
            )
        ).all()

    return render_template('admin/admin_search.html', doctors=doctors, patients=patients, query=query)


# ---------- Doctor views ----------
@app.route('/doctor/dashboard', endpoint='doctor_dashboard')
@doctor_login_required
def dashboard_doctor():
    doctor_id = session.get('user_id')
    doctor = Doctor.query.get_or_404(doctor_id)

    hour = datetime.now().hour
    greeting_time = "Morning" if hour < 12 else "Afternoon" if hour < 18 else "Evening"

    today = date.today()
    todays_appointments = Appointment.query.filter_by(
        doctor_id=doctor_id, appointment_date=today
    ).order_by(Appointment.appointment_time.asc()).all()

    upcoming_appointments = Appointment.query.filter(
        Appointment.doctor_id == doctor_id,
        Appointment.appointment_date > today
    ).order_by(Appointment.appointment_date.asc()).limit(5).all()

    assigned_patients = (
        Patient.query.join(Appointment)
        .filter(Appointment.doctor_id == doctor_id)
        .distinct()
        .all()
    )

    return render_template(
        'doctor/dashboard_doctor.html',
        doctor=doctor,
        greeting_time=greeting_time,
        todays_appointments=todays_appointments,
        upcoming_appointments=upcoming_appointments,
        assigned_patients=assigned_patients,
        current_date=today.strftime("%d %B %Y")
    )
@app.route('/doctor/appointments', endpoint='doctor_appointments')
@doctor_login_required
def doctor_appointments():
    doctor_id = session.get('user_id')

    status_filter = request.args.get('status', 'all')
    query = Appointment.query.filter_by(doctor_id=doctor_id)

    if status_filter != 'all':
        query = query.filter_by(status=status_filter)

    appointments = query.order_by(
        Appointment.appointment_date.desc(),
        Appointment.appointment_time.desc()
    ).all()

    return render_template(
        'doctor/appointments.html',
        appointments=appointments,
        status_filter=status_filter
    )


@app.route('/doctor/appointment/<int:ap_id>', methods=['GET','POST'])
@doctor_login_required
def doctor_appointment_detail(ap_id):
    doctor_id = session.get('user_id')
    appt = Appointment.query.get_or_404(ap_id)
    if appt.doctor_id != doctor_id:
        flash('Not authorized', 'danger')
        return redirect(url_for('doctor_dashboard'))

    t = appt.treatment

    if request.method == 'POST':
        action = request.form.get('action')
        
        if action == 'treatment':
            diagnosis = request.form.get('diagnosis')
            prescription = request.form.get('prescription')
            notes = request.form.get('notes')
            
            if not t:
                t = Treatment(appointment_id=appt.id)
                db.session.add(t)
            
            t.diagnosis = diagnosis
            t.prescription = prescription
            t.notes = notes
            
            appt.status = 'Completed' 
            
            db.session.commit()
            flash('Treatment, Diagnosis, and Prescription saved. Appointment marked as Completed.', 'success')
            return redirect(url_for('doctor_appointment_detail', ap_id=ap_id))
        
        elif action == 'update_status':
            new_status = request.form.get('status')
            
            if new_status == 'Cancelled' and appt.status == 'Booked':
                slot = DoctorAvailability.query.filter_by(
                    doctor_id=appt.doctor_id,
                    date=appt.appointment_date,
                    start_time=appt.appointment_time
                ).first()
                if slot:
                    slot.is_available = True

            appt.status = new_status
            db.session.commit()
            flash(f'Appointment status updated to {new_status}.', 'info')
            return redirect(url_for('doctor_appointment_detail', ap_id=ap_id))

    patient_history = Appointment.query.filter_by(patient_id=appt.patient_id, doctor_id=doctor_id, status='Completed').order_by(Appointment.appointment_date.desc()).all()
    
    return render_template('doctor/appointment_detail.html', appt=appt, patient_history=patient_history, treatment=t)

@app.route('/doctor/availability', methods=['GET','POST'])
@doctor_login_required
def doctor_availability():
    doctor_id = session.get('user_id')
    if request.method == 'POST':
        date_str = request.form.get('date')
        start_str = request.form.get('start_time')
        end_str = request.form.get('end_time')
        try:
            d = datetime.strptime(date_str, '%Y-%m-%d').date()
            start_t = datetime.strptime(start_str, '%H:%M').time()
            end_t = datetime.strptime(end_str, '%H:%M').time()
            if start_t >= end_t:
                flash('Start time must be before end time', 'danger')
            else:
                exists = DoctorAvailability.query.filter_by(doctor_id=doctor_id, date=d, start_time=start_t, end_time=end_t).first()
                if not exists:
                    slot = DoctorAvailability(doctor_id=doctor_id, date=d, start_time=start_t, end_time=end_t, is_available=True)
                    db.session.add(slot)
                    db.session.commit()
                    flash('Availability added', 'success')
                else:
                    flash('Slot already exists', 'warning')
        except Exception:
            flash('Invalid input for date/time', 'danger')
        return redirect(url_for('doctor_availability'))

    start = date.today()
    end = start + timedelta(days=7)
    slots = DoctorAvailability.query.filter(DoctorAvailability.doctor_id==doctor_id, DoctorAvailability.date>=start, DoctorAvailability.date<=end).order_by(DoctorAvailability.date, DoctorAvailability.start_time).all()
    return render_template('doctor/availability.html', slots=slots, start=start, end=end)

@app.route('/doctor/profile', methods=['GET', 'POST'])
@doctor_login_required
def doctor_profile():
    print("Doctor Profile route reached successfully!")


    doctor_id = session.get('user_id')
    doctor = Doctor.query.get_or_404(doctor_id)

    if request.method == 'POST':
        doctor.name = request.form.get('name')
        doctor.email = request.form.get('email')
        doctor.phone = request.form.get('phone')
        doctor.specialization = request.form.get('specialization')
        doctor.qualification = request.form.get('qualification')
        doctor.experience = request.form.get('experience')
        db.session.commit()
        flash('Profile updated successfully!', 'success')
        return redirect(url_for('doctor_profile'))

    return render_template('doctor/profile.html', doctor=doctor)

@app.route('/doctor/patients', endpoint='doctor_patients')
@doctor_login_required
def doctor_patients():
    doctor_id = session.get('user_id')
    
    doctor = Doctor.query.get_or_404(doctor_id)
    
    patients = (
        Patient.query.join(Appointment)
        .filter(Appointment.doctor_id == doctor_id)
        .distinct()
        .all()
    )
    return render_template('doctor/patients.html', patients=patients, doctor=doctor)


# ---------- Patient views ----------
@app.route('/patient/dashboard')
@patient_login_required
def dashboard_patient():
    pid = session.get('user_id')
    upcoming_appointments = Appointment.query.filter_by(patient_id=pid, status='Booked').order_by(Appointment.appointment_date, Appointment.appointment_time).all()
    past_appointments = Appointment.query.filter_by(patient_id=pid, status='Completed').order_by(Appointment.appointment_date.desc()).all()
    departments = Department.query.all()
    
    return render_template('patient/dashboard_patient.html', 
                           upcoming_appointments=upcoming_appointments,
                           past_appointments=past_appointments,
                           departments=departments)

@app.route('/patient/profile/edit', methods=['GET', 'POST'])
@patient_login_required
def patient_edit_profile():
    pid = session.get('user_id')
    patient = Patient.query.get_or_404(pid)

    if request.method == 'POST':
        patient.name = request.form.get('name')
        patient.email = request.form.get('email')
        patient.phone = request.form.get('phone')

        patient.age = request.form.get('age')
        patient.gender = request.form.get('gender')
        patient.address = request.form.get('address')
        patient.emergency_contact = request.form.get('emergency_contact')
        patient.medical_history = request.form.get('medical_history')

        new_password = request.form.get('password')
        if new_password:
            patient.password = generate_password_hash(new_password)

        try:
            db.session.commit()
            flash('Profile updated successfully!', 'success')
            return redirect(url_for('dashboard_patient'))
        except IntegrityError:
            db.session.rollback()
            flash('Error updating profile. Email or phone might already be in use.', 'danger')
            return redirect(url_for('patient_edit_profile'))

    # GET: show the edit form
    return render_template('patient/patient_edit_profile.html', patient=patient)

from sqlalchemy import or_

@app.route('/patient/search_doctors', methods=['GET'])
@patient_login_required
def patient_search_doctors():
    query = request.args.get('q', '').strip()

    if query:
        doctors = Doctor.query.filter(
            or_(
                Doctor.name.ilike(f"%{query}%"),
                Doctor.specialization.ilike(f"%{query}%")
            )
        ).all()
    else:
        doctors = Doctor.query.all()

    return render_template('patient/search_doctors.html', doctors=doctors, query=query)
@app.route('/patient/book', methods=['GET', 'POST'], endpoint='book_appointment')
@patient_login_required
def patient_book():
    _ = get_flashed_messages() 
    patient_id = session.get('user_id')

    patient = Patient.query.get(patient_id)
    if not patient:
        flash("Patient not found.", "danger")
        return redirect(url_for('login_patient'))

    if patient.is_blacklisted:
        flash("Your account has been blacklisted. You cannot book appointments.", "danger")
        return redirect(url_for('dashboard_patient'))

    if request.method == 'POST':
        doctor_id = int(request.form.get('doctor_id'))
        date_str = request.form.get('date', '').strip()
        time_str = request.form.get('time', '').strip()
        reason = request.form.get('reason', '').strip()

        try:
            if not date_str or not time_str:
                raise ValueError("Missing date or time")

            parsed = None
            for fmt in ('%Y-%m-%d', '%d-%m-%Y', '%d/%m/%Y', '%Y/%m/%d'):
                try:
                    parsed = datetime.strptime(date_str, fmt).date()
                    break
                except ValueError:
                    continue
            if parsed is None:
                raise ValueError(f"Unrecognized date format: {date_str}")

            date_obj = parsed
            time_obj = datetime.strptime(time_str, '%H:%M').time()

        except Exception as e:
            print("⚠️ Date parse error:", e)
            flash('Invalid date or time format.', 'danger')
            return redirect(url_for('book_appointment'))

        slot = DoctorAvailability.query.filter(
            DoctorAvailability.doctor_id == doctor_id,
            DoctorAvailability.date == date_obj,
            DoctorAvailability.start_time == time_obj,
            DoctorAvailability.is_available == True
        ).first()

        if not slot:
            flash('Doctor not available for this exact time slot.', 'warning')
            return redirect(url_for('book_appointment'))

        existing = Appointment.query.filter_by(
            doctor_id=doctor_id,
            appointment_date=date_obj,
            appointment_time=time_obj
        ).filter(Appointment.status != 'Cancelled').first()

        if existing:
            flash('This time slot is already booked by another patient.', 'danger')
            return redirect(url_for('book_appointment'))

        appointment = Appointment(
            patient_id=patient_id,
            doctor_id=doctor_id,
            appointment_date=date_obj,
            appointment_time=time_obj,
            reason=reason,
            status='Booked'
        )

        try:
            db.session.add(appointment)
            slot.is_available = False
            db.session.commit()
            flash('Appointment booked successfully! Check your appointments history.', 'success')
            return redirect(url_for('patient_appointments'))
        except Exception as e:
            db.session.rollback()
            flash(f'An error occurred during booking: {e}', 'danger')
            return redirect(url_for('book_appointment'))

    doctors = Doctor.query.filter_by(is_active=True).all()
    departments = Department.query.all()

    start_date = date.today()
    end_date = start_date + timedelta(days=7)

    availability = DoctorAvailability.query.filter(
        DoctorAvailability.date >= start_date,
        DoctorAvailability.date <= end_date,
        DoctorAvailability.is_available == True
    ).order_by(DoctorAvailability.date, DoctorAvailability.start_time).all()

    grouped_availability = {}
    for slot in availability:
        doc_id = slot.doctor_id
        date_str = slot.date.isoformat()
        if doc_id not in grouped_availability:
            grouped_availability[doc_id] = {}
        if date_str not in grouped_availability[doc_id]:
            grouped_availability[doc_id][date_str] = []
        grouped_availability[doc_id][date_str].append({
            'time': slot.start_time.strftime('%H:%M')
        })

    return render_template(
        'patient/book_appointment.html',
        doctors=doctors,
        departments=departments,
        availability_data=grouped_availability
    )


@app.route('/patient/doctor/<int:doctor_id>/availability')
@patient_login_required
def patient_doctor_availability(doctor_id):
    doctor = Doctor.query.get_or_404(doctor_id)

    start_date = date.today()
    end_date = start_date + timedelta(days=7)

    slots = DoctorAvailability.query.filter(
        DoctorAvailability.doctor_id == doctor.id,
        DoctorAvailability.date >= start_date,
        DoctorAvailability.date <= end_date,
        DoctorAvailability.is_available == True
    ).order_by(DoctorAvailability.date, DoctorAvailability.start_time).all()
    _ = get_flashed_messages()
    return render_template('patient/doctor_availability.html',
                           doctor=doctor, slots=slots)


@app.route('/patient/appointments')
@patient_login_required
def patient_appointments():
    pid = session.get('user_id')
    appointments = Appointment.query.filter_by(patient_id=pid).order_by(Appointment.appointment_date.desc(), Appointment.appointment_time.desc()).all()
    return render_template('patient/patient_appointments.html', appointments=appointments)


@app.route('/patient/cancel/<int:ap_id>')
@patient_login_required
def patient_cancel(ap_id):
    pid = session.get('user_id')
    appt = Appointment.query.get_or_404(ap_id)

    if appt.patient_id != pid:
        flash('Not authorized', 'danger')
        return redirect(url_for('patient_appointments'))

    appt.status = 'Cancelled'

    slot = DoctorAvailability.query.filter_by(
        doctor_id=appt.doctor_id,
        date=appt.appointment_date,
        start_time=appt.appointment_time
    ).first()

    if slot:
        slot.is_available = True

    try:
        db.session.commit()
        flash('Appointment cancelled successfully, and the slot is now available for others.', 'info')
    except Exception as e:
        db.session.rollback()
        flash(f'Error cancelling appointment: {e}', 'danger')

    return redirect(url_for('patient_appointments'))


@app.route('/patient/reschedule/<int:ap_id>', methods=['GET','POST'])
@patient_login_required
def patient_reschedule(ap_id):
    pid = session.get('user_id')
    appt = Appointment.query.get_or_404(ap_id)
    if appt.patient_id != pid:
        flash('Not authorized', 'danger')
        return redirect(url_for('patient_appointments'))
    if request.method == 'POST':
        date_str = request.form.get('date')
        time_str = request.form.get('time')
        try:
            d = datetime.strptime(date_str, '%Y-%m-%d').date()
            t = datetime.strptime(time_str, '%H:%M').time()
        except Exception:
            flash('Invalid date/time', 'danger')
            return redirect(url_for('patient_reschedule', ap_id=ap_id))

        doc = appt.doctor
        availability_ok = DoctorAvailability.query.filter(
            DoctorAvailability.doctor_id==doc.id,
            DoctorAvailability.date==d,
            DoctorAvailability.start_time <= t,
            DoctorAvailability.end_time > t,
            DoctorAvailability.is_available==True
        ).first()
        if not availability_ok:
            flash('Doctor not available at new slot', 'danger')
            return redirect(url_for('patient_reschedule', ap_id=ap_id))

        existing = Appointment.query.filter_by(doctor_id=doc.id, appointment_date=d, appointment_time=t).filter(Appointment.status != 'Cancelled').first()
        if existing:
            flash('Slot already booked', 'danger')
            return redirect(url_for('patient_reschedule', ap_id=ap_id))

        appt.appointment_date = d
        appt.appointment_time = t
        appt.status = 'Booked'
        db.session.commit()
        flash('Rescheduled', 'success')
        return redirect(url_for('patient_appointments'))

    return render_template('patient/reschedule.html', appt=appt)


@app.route('/patient/prescriptions')
@patient_login_required
def patient_prescriptions():
    pid = session.get('user_id')
    
    completed_appointments = Appointment.query.filter_by(
        patient_id=pid, 
        status='Completed'
    ).order_by(Appointment.appointment_date.desc()).all()

    prescriptions = []
    for appt in completed_appointments:
        if appt.treatment and appt.treatment.prescription:
            prescriptions.append({
                'date': appt.appointment_date,
                'doctor_name': appt.doctor.name,
                'specialization': appt.doctor.specialization,
                'diagnosis': appt.treatment.diagnosis,
                'prescription': appt.treatment.prescription
            })

    return render_template('patient/patient_prescriptions.html', prescriptions=prescriptions)


@app.route('/patient/medical_records')
@patient_login_required
def patient_medical_records():
    pid = session.get('user_id')
    patient = Patient.query.get_or_404(pid)
    
    all_appointments = Appointment.query.filter_by(patient_id=pid).order_by(Appointment.appointment_date.desc(), Appointment.appointment_time.desc()).all()

    medical_history_text = patient.medical_history or "No primary medical history recorded."

    return render_template(
        'patient/patient_medical_records.html', 
        patient=patient, 
        all_appointments=all_appointments,
        medical_history_text=medical_history_text
    )


# ---------- APIs (JSON) ----------
@app.route('/api/doctors', methods=['GET'])
def api_get_doctors():
    doctors = Doctor.query.filter_by(is_active=True).all()
    out = []
    for d in doctors:
        out.append({
            'id': d.id, 'name': d.name, 'email': d.email, 'phone': d.phone,
            'department': d.department.name if d.department else None,
            'qualification': d.qualification, 'experience': d.experience
        })
    return jsonify(out), 200


@app.route('/api/patients/<int:patient_id>', methods=['GET'])
def api_get_patient(patient_id):
    p = Patient.query.get_or_404(patient_id)
    return jsonify({
        'id': p.id, 'name': p.name, 'email': p.email, 'phone': p.phone,
        'medical_history': p.medical_history
    }), 200


@app.route('/api/appointments', methods=['GET','POST'])
def api_appointments():
    if request.method == 'GET':
        appts = Appointment.query.order_by(Appointment.appointment_date.desc()).all()
        out = []
        for a in appts:
            out.append({
                'id': a.id, 'patient_id': a.patient_id, 'doctor_id': a.doctor_id,
                'date': a.appointment_date.isoformat(), 'time': a.appointment_time.strftime('%H:%M'),
                'status': a.status, 'reason': a.reason
            })
        return jsonify(out)
    else:
        data = request.get_json() or {}
        try:
            patient_id = int(data.get('patient_id'))
            doctor_id = int(data.get('doctor_id'))
            d = datetime.strptime(data.get('date'), '%Y-%m-%d').date()
            t = datetime.strptime(data.get('time'), '%H:%M').time()
        except Exception:
            return jsonify({'error': 'Invalid payload'}), 400
        doc = Doctor.query.get(doctor_id)
        if not doc or not doc.is_active:
            return jsonify({'error': 'Doctor not found or inactive'}), 404
        available = DoctorAvailability.query.filter(
            DoctorAvailability.doctor_id==doctor_id,
            DoctorAvailability.date==d,
            DoctorAvailability.start_time <= t,
            DoctorAvailability.end_time > t,
            DoctorAvailability.is_available==True
        ).first()
        if not available:
            return jsonify({'error': 'Not available at that slot'}), 409
        existing = Appointment.query.filter_by(doctor_id=doctor_id, appointment_date=d, appointment_time=t).filter(Appointment.status != 'Cancelled').first()
        if existing:
            return jsonify({'error': 'Double booked'}), 409
        appt = Appointment(patient_id=patient_id, doctor_id=doctor_id, appointment_date=d, appointment_time=t, reason=data.get('reason',''), status='Booked')
        db.session.add(appt); db.session.commit()
        return jsonify({'id': appt.id}), 201
    
# ---------- API: Doctor Availability ----------
@app.route('/api/doctor/<int:doctor_id>/availability/<date_str>', methods=['GET'])
def api_doctor_availability(doctor_id, date_str):
    """
    Return a JSON list of available time slots for a given doctor and date.
    Used by the patient booking page's JavaScript to show available slots dynamically.
    """
    try:
        date_obj = datetime.strptime(date_str, '%Y-%m-%d').date()
    except ValueError:
        return jsonify({'error': 'Invalid date format. Use YYYY-MM-DD'}), 400

    slots = DoctorAvailability.query.filter_by(
        doctor_id=doctor_id,
        date=date_obj,
        is_available=True
    ).order_by(DoctorAvailability.start_time).all()

    available_times = [slot.start_time.strftime('%H:%M') for slot in slots]

    return jsonify({
        'doctor_id': doctor_id,
        'date': date_str,
        'available_times': available_times
    }), 200



# ---------- Run ----------
if __name__ == '__main__':
    app.run(debug=True)
