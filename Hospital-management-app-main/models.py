from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

db=SQLAlchemy()

#Admin Model
class Admin(db.Model):
    _tablename_='admin'
    id=db.Column(db.Integer,primary_key =True)
    username=db.Column(db.String(50),unique=True,nullable=False)
    password=db.Column(db.String(100),nullable=False)
    email = db.Column(db.String(100), unique=True, nullable=False)
    full_name=db.Column(db.String(100))
    created_at=db.Column(db.DateTime,default=db.func.current_timestamp())

#Doctor Model
class Doctor(db.Model):
    _tablename_='doctor'
    id=db.Column(db.Integer,primary_key=True)
    name=db.Column(db.String(100),nullable=False)
    email=db.Column(db.String(100),unique=True,nullable=False)
    phone=db.Column(db.String(15),unique=True,nullable=False)
    specialization=db.Column(db.String(100),nullable=False)
    qualification=db.Column(db.String(100))
    experience=db.Column(db.Integer)
    gender=db.Column(db.String(10))
    address=db.Column(db.String(200))
    availability=db.Column(db.String(100))
    password=db.Column(db.String(100),nullable=False)
    is_active=db.Column(db.Boolean,default=True)
    created_at=db.Column(db.DateTime,default=db.func.current_timestamp())
    department_id = db.Column(db.Integer, db.ForeignKey('department.id'))


    appointments = db.relationship('Appointment', backref='doctor', lazy=True)
    availabilities = db.relationship('DoctorAvailability', backref='doctor', lazy=True)

#Patient Model
class Patient(db.Model):
    _tablename_='patient'
    id=db.Column(db.Integer,primary_key=True)
    name=db.Column(db.String(100),nullable=False)
    email=db.Column(db.String(100),unique=True,nullable=False)
    phone=db.Column(db.String(15),unique=True,nullable=False)
    age=db.Column(db.Integer)
    gender=db.Column(db.String(10))
    address=db.Column(db.String(200))
    blood_group=db.Column(db.String(10))
    emergency_contact=db.Column(db.String(15))
    medical_history=db.Column(db.Text)
    password=db.Column(db.String(100),nullable=False)
    is_active=db.Column(db.Boolean,default=True)
    created_at=db.Column(db.DateTime,default=db.func.current_timestamp())

    appointments = db.relationship('Appointment', backref='patient', lazy=True, cascade='all,delete-orphan')
    is_blacklisted = db.Column(db.Boolean, default=False)


class Department(db.Model):  # specialization
    __tablename__ = 'department'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False)
    description = db.Column(db.Text)
    doctors = db.relationship('Doctor', backref='department', lazy=True)


#Appointment Model
class Appointment(db.Model):
    __tablename__ = 'appointment'
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patient.id'), nullable=False)
    doctor_id = db.Column(db.Integer, db.ForeignKey('doctor.id'), nullable=False)
    appointment_date = db.Column(db.Date, nullable=False)
    appointment_time = db.Column(db.Time, nullable=False)
    status = db.Column(db.String(20), default='Booked')
    reason = db.Column(db.String(300))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    treatment = db.relationship('Treatment', backref='appointment', uselist=False, cascade='all,delete-orphan')


class Treatment(db.Model):
    __tablename__ = 'treatment'
    id = db.Column(db.Integer, primary_key=True)
    appointment_id = db.Column(db.Integer, db.ForeignKey('appointment.id'), nullable=False, unique=True)
    diagnosis = db.Column(db.Text)
    prescription = db.Column(db.Text)
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class DoctorAvailability(db.Model):
    __tablename__ = 'doctor_availability'
    id = db.Column(db.Integer, primary_key=True)
    doctor_id = db.Column(db.Integer, db.ForeignKey('doctor.id'), nullable=False)
    date = db.Column(db.Date, nullable=False)
    start_time = db.Column(db.Time, nullable=False)
    end_time = db.Column(db.Time, nullable=False)
    is_available = db.Column(db.Boolean, default=True)
    
    def __repr__(self):
        return f"<Availability {self.date} {self.start_time}-{self.end_time}>"