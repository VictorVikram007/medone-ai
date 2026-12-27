"""Seed demo data mirroring the frontend data/mockData.ts.

Creates:
  * 3 demo login accounts (doctor / patient / pharmacy) with known passwords.
  * 6 patients, 8 doctors, 30 inventory items, 4 consultations.
  * Sample health records (visits + medications + allergies + lab results)
    for the demo patient.

Idempotent: safe to run repeatedly (uses get_or_create / update_or_create).

Demo accounts (roles + verification profiles):
  admin@arogya.test     (role=admin, staff+superuser)
  doctor@arogya.test    (role=doctor, approved directory doctor)
  patient@arogya.test   (role=patient)
  pharmacy@arogya.test  (role=pharmacy, approved)
  doctor2@arogya.test   (role=doctor, PENDING verification)
  pharmacy2@arogya.test (role=pharmacy, PENDING verification)

NOTE (Clerk auth): the seeded passwords below are NO LONGER used for SPA login —
Clerk is now the identity provider, so real login happens via Clerk sign-in. The
password is still set here so the deprecated simplejwt endpoints and the Django
/admin/ site keep working. A seeded account adopts a Clerk identity lazily: on
first Clerk sign-in with a matching email its `clerk_id` is linked and its role
is preserved. Mint the platform admin with `python manage.py set_role
admin@arogya.test admin`. The pending applicant rows (doctor2/pharmacy2) render
in the admin verification queue regardless of the auth mechanism.

A fresh seed leaves >=2 pending applications in the admin review queue.
"""
from datetime import date

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from clinical.models import (
    Allergy,
    Consultation,
    Doctor,
    HealthRecord,
    LabResult,
    Medication,
    Patient,
)
from pharmacy.models import InventoryItem, Pharmacy, Prescription

User = get_user_model()

DEMO_PASSWORD = "Demo@1234"

DEMO_ACCOUNTS = [
    {"email": "doctor@arogya.test", "name": "Dr. Ananya Sharma", "role": "doctor"},
    {"email": "patient@arogya.test", "name": "Ravi Kumar", "role": "patient"},
    {"email": "pharmacy@arogya.test", "name": "Sanjeevani Pharmacy", "role": "pharmacy"},
]

PATIENTS = [
    {"id": "p1", "name": "Ravi Kumar", "mrn": "MRN001", "age": 45, "gender": "Male", "location": "Pune, Maharashtra", "phone": "+91 98220 10101", "email": "ravi.kumar@example.com"},
    {"id": "p2", "name": "Priya Nair", "mrn": "MRN002", "age": 32, "gender": "Female", "location": "Kochi, Kerala", "phone": "+91 94470 10102", "email": "priya.nair@example.com"},
    {"id": "p3", "name": "Suresh Reddy", "mrn": "MRN003", "age": 58, "gender": "Male", "location": "Hyderabad, Telangana", "phone": "+91 98480 10103", "email": "suresh.reddy@example.com"},
    {"id": "p4", "name": "Lakshmi Iyer", "mrn": "MRN004", "age": 29, "gender": "Female", "location": "Chennai, Tamil Nadu", "phone": "+91 94440 10104", "email": "lakshmi.iyer@example.com"},
    {"id": "p5", "name": "Mohammed Irfan", "mrn": "MRN005", "age": 67, "gender": "Male", "location": "Lucknow, Uttar Pradesh", "phone": "+91 94150 10105", "email": "mohammed.irfan@example.com"},
    {"id": "p6", "name": "Kavita Joshi", "mrn": "MRN006", "age": 41, "gender": "Female", "location": "Jaipur, Rajasthan", "phone": "+91 94140 10106", "email": "kavita.joshi@example.com"},
]

# Real Indian cities + coordinates so the doctor map / "near me" search works
# out of the box.
DOCTORS = [
    {"name": "Dr. Arjun Mehta", "speciality": "Cardiologist", "hospital_name": "Pune City Hospital", "city": "Pune", "status": "free", "latitude": 18.5204, "longitude": 73.8567},
    {"name": "Dr. Sneha Kulkarni", "speciality": "Neurologist", "hospital_name": "Pune City Hospital", "city": "Pune", "status": "busy", "latitude": 18.5310, "longitude": 73.8446},
    {"name": "Dr. Farhan Qureshi", "speciality": "Pediatrician", "hospital_name": "Mumbai Children's Hospital", "city": "Mumbai", "status": "free", "latitude": 19.0760, "longitude": 72.8777},
    {"name": "Dr. Rahul Patil", "speciality": "Orthopedic Surgeon", "hospital_name": "Nashik Ortho Centre", "city": "Nashik", "status": "unavailable", "latitude": 19.9975, "longitude": 73.7898},
    {"name": "Dr. Meera Krishnan", "speciality": "Dermatologist", "hospital_name": "Nagpur Skin Clinic", "city": "Nagpur", "status": "free", "latitude": 21.1458, "longitude": 79.0882},
    {"name": "Dr. Sandeep Rao", "speciality": "General Practitioner", "hospital_name": "Hyderabad Family Clinic", "city": "Hyderabad", "status": "busy", "latitude": 17.3850, "longitude": 78.4867},
    {"name": "Dr. Kavya Menon", "speciality": "Oncologist", "hospital_name": "Bengaluru Cancer Care Centre", "city": "Bengaluru", "status": "free", "latitude": 12.9716, "longitude": 77.5946},
    {"name": "Dr. Harpreet Singh", "speciality": "Gastroenterologist", "hospital_name": "Jaipur Digestive Care Hospital", "city": "Jaipur", "status": "unavailable", "latitude": 26.9124, "longitude": 75.7873},
]

# South India coverage (fictional doctors and clinics in real cities, real
# coordinates) so "near me" finds doctors anywhere in the south.
# Tuple: name, speciality, clinic, city, status, lat, lng
_SOUTH = [
    ("Dr. Karthik Subramanian", "Cardiologist", "Marina Heart Clinic", "Chennai", "free", 13.0604, 80.2496),
    ("Dr. Priya Raghavan", "Pediatrician", "Little Steps Children's Clinic", "Chennai", "free", 13.0418, 80.2341),
    ("Dr. Senthil Kumar", "General Practitioner", "OMR Family Health Centre", "Chennai", "busy", 12.9496, 80.2402),
    ("Dr. Lakshmi Narayanan", "Gynecologist", "Adyar Women's Care", "Chennai", "free", 13.0012, 80.2565),
    ("Dr. Arvind Swaminathan", "Pulmonologist", "Tambaram Chest & Lung Clinic", "Chennai", "free", 12.9249, 80.1000),
    ("Dr. Divya Srinivasan", "Dermatologist", "Velachery Skin Centre", "Chennai", "unavailable", 12.9815, 80.2180),
    ("Dr. Ramesh Gowda", "Orthopedic Surgeon", "Jayanagar Bone & Joint Clinic", "Bengaluru", "free", 12.9250, 77.5938),
    ("Dr. Shruthi Hegde", "Neurologist", "Indiranagar Neuro Care", "Bengaluru", "free", 12.9784, 77.6408),
    ("Dr. Naveen Reddy", "Cardiologist", "Banjara Hills Heart Centre", "Hyderabad", "free", 17.4126, 78.4482),
    ("Dr. Sravani Rao", "Pediatrician", "Kukatpally Kids Clinic", "Hyderabad", "busy", 17.4948, 78.3996),
    ("Dr. Anoop Nair", "General Practitioner", "Kadavanthra Family Clinic", "Kochi", "free", 9.9663, 76.2985),
    ("Dr. Reshma Thomas", "Gynecologist", "Ernakulam Women's Health", "Kochi", "free", 9.9816, 76.2999),
    ("Dr. Vignesh Palanisamy", "Gastroenterologist", "RS Puram Digestive Care", "Coimbatore", "free", 11.0089, 76.9504),
    ("Dr. Meenakshi Sundaram", "General Practitioner", "Anna Nagar Health Point", "Madurai", "free", 9.9312, 78.1376),
    ("Dr. Arun Pillai", "Pulmonologist", "Pattom Chest Clinic", "Thiruvananthapuram", "free", 8.5241, 76.9366),
    ("Dr. Deepa Shetty", "Dermatologist", "Hampankatta Skin Clinic", "Mangaluru", "busy", 12.8698, 74.8430),
    ("Dr. Manjunath Rao", "General Practitioner", "Saraswathipuram Clinic", "Mysuru", "free", 12.2958, 76.6394),
    ("Dr. Ravi Teja", "Orthopedic Surgeon", "MVP Colony Ortho Care", "Visakhapatnam", "free", 17.7442, 83.3360),
    ("Dr. Padma Chowdary", "Gynecologist", "Benz Circle Women's Clinic", "Vijayawada", "free", 16.5004, 80.6480),
    ("Dr. Saravanan Murugan", "Cardiologist", "Thillai Nagar Heart Clinic", "Tiruchirappalli", "unavailable", 10.8240, 78.6830),
    ("Dr. Gayathri Krishnan", "Pediatrician", "Fairlands Child Care", "Salem", "free", 11.6767, 78.1350),
    ("Dr. Aravind Selvam", "General Practitioner", "White Town Health Clinic", "Puducherry", "free", 11.9340, 79.8330),
    ("Dr. Haritha Menon", "Neurologist", "Mavoor Road Neuro Clinic", "Kozhikode", "free", 11.2588, 75.7804),
    ("Dr. Balaji Venkatesan", "General Practitioner", "Katpadi Family Clinic", "Vellore", "free", 12.9716, 79.1588),
]
DOCTORS += [
    {"name": n, "speciality": s, "hospital_name": h, "city": c, "status": st, "latitude": la, "longitude": lo}
    for n, s, h, c, st, la, lo in _SOUTH
]

CONSULTATIONS = [
    {"title": "Follow-up Checkup", "patient_mrn": "MRN001", "patient_name": "Ravi Kumar", "doctor": "Ananya Sharma", "date": "July 20, 2024", "time": "10:00 AM", "room": "Clinic Room A", "status": "completed", "complaint": "Persistent cough and fatigue.", "notes": "Prescribed new medication. Follow up in 2 weeks."},
    {"title": "Annual Physical Exam", "patient_mrn": "MRN002", "patient_name": "Priya Nair", "doctor": "Ananya Sharma", "date": "July 22, 2024", "time": "02:30 PM", "room": "Clinic Room B", "status": "planned", "complaint": "General wellness check.", "notes": ""},
    {"title": "Consultation for Knee Pain", "patient_mrn": "MRN003", "patient_name": "Suresh Reddy", "doctor": "Ananya Sharma", "date": "July 21, 2024", "time": "11:00 AM", "room": "Clinic Room A", "status": "in-progress", "complaint": "Sharp pain in the right knee after a fall.", "notes": "X-ray ordered."},
    {"title": "Dermatology Consultation", "patient_mrn": "MRN004", "patient_name": "Lakshmi Iyer", "doctor": "Ananya Sharma", "date": "July 25, 2024", "time": "09:00 AM", "room": "Clinic Room C", "status": "planned", "complaint": "Unusual skin rash on arms.", "notes": ""},
]

INVENTORY = [
    {"name": "Paracetamol 500mg", "brand": "Crocin", "category": "Analgesic", "quantity": 150, "price": "25.00", "low_stock_threshold": 50},
    {"name": "Ibuprofen 400mg", "brand": "Brufen", "category": "NSAID", "quantity": 80, "price": "30.00", "low_stock_threshold": 40},
    {"name": "Amoxicillin 500mg", "brand": "Mox", "category": "Antibiotic", "quantity": 45, "price": "95.00", "low_stock_threshold": 30},
    {"name": "Lisinopril 10mg", "brand": "Lipril", "category": "Antihypertensive", "quantity": 120, "price": "60.00", "low_stock_threshold": 50},
    {"name": "Metformin 500mg", "brand": "Glycomet", "category": "Antidiabetic", "quantity": 200, "price": "20.00", "low_stock_threshold": 100},
    {"name": "Atorvastatin 20mg", "brand": "Atorva", "category": "Statin", "quantity": 90, "price": "110.00", "low_stock_threshold": 40},
    {"name": "Cetirizine 10mg", "brand": "Okacet", "category": "Antihistamine", "quantity": 180, "price": "20.00", "low_stock_threshold": 60},
    {"name": "Omeprazole 20mg", "brand": "Omez", "category": "PPI", "quantity": 60, "price": "55.00", "low_stock_threshold": 30},
    {"name": "Aspirin 75mg", "brand": "Ecosprin", "category": "Antiplatelet", "quantity": 300, "price": "5.00", "low_stock_threshold": 100},
    {"name": "Losartan 50mg", "brand": "Losar", "category": "Antihypertensive", "quantity": 70, "price": "70.00", "low_stock_threshold": 30},
    {"name": "Gabapentin 300mg", "brand": "Gabapin", "category": "Anticonvulsant", "quantity": 55, "price": "180.00", "low_stock_threshold": 25},
    {"name": "Hydrochlorothiazide 25mg", "brand": "Aquazide", "category": "Diuretic", "quantity": 110, "price": "25.00", "low_stock_threshold": 50},
    {"name": "Sertraline 50mg", "brand": "Daxid", "category": "Antidepressant", "quantity": 35, "price": "95.00", "low_stock_threshold": 20},
    {"name": "Furosemide 40mg", "brand": "Lasix", "category": "Diuretic", "quantity": 25, "price": "12.00", "low_stock_threshold": 30},
    {"name": "Paracetamol 650mg", "brand": "Dolo 650", "category": "Analgesic", "quantity": 250, "price": "30.00", "low_stock_threshold": 80},
    {"name": "Azithromycin 500mg", "brand": "Azithral", "category": "Antibiotic", "quantity": 15, "price": "120.00", "low_stock_threshold": 10},
    {"name": "Montelukast 10mg", "brand": "Montair", "category": "Antiasthmatic", "quantity": 65, "price": "160.00", "low_stock_threshold": 30},
    {"name": "Aceclofenac 100mg", "brand": "Zerodol", "category": "NSAID", "quantity": 40, "price": "65.00", "low_stock_threshold": 20},
    {"name": "Clopidogrel 75mg", "brand": "Clopilet", "category": "Antiplatelet", "quantity": 85, "price": "75.00", "low_stock_threshold": 40},
    {"name": "Pantoprazole 40mg", "brand": "Pan 40", "category": "PPI", "quantity": 75, "price": "150.00", "low_stock_threshold": 30},
    {"name": "Warfarin 5mg", "brand": "Uniwarfin", "category": "Anticoagulant", "quantity": 20, "price": "40.00", "low_stock_threshold": 15},
    {"name": "Prednisolone 10mg", "brand": "Wysolone", "category": "Corticosteroid", "quantity": 50, "price": "18.00", "low_stock_threshold": 20},
    {"name": "Tramadol 50mg", "brand": "Contramal", "category": "Opioid Analgesic", "quantity": 30, "price": "90.00", "low_stock_threshold": 20},
    {"name": "Levothyroxine 50mcg", "brand": "Thyronorm", "category": "Thyroid Hormone", "quantity": 140, "price": "170.00", "low_stock_threshold": 70},
    {"name": "Alprazolam 0.5mg", "brand": "Alprax", "category": "Anxiolytic", "quantity": 18, "price": "35.00", "low_stock_threshold": 10},
    {"name": "Rosuvastatin 10mg", "brand": "Rosuvas", "category": "Statin", "quantity": 100, "price": "180.00", "low_stock_threshold": 50},
    {"name": "Amlodipine 5mg", "brand": "Amlong", "category": "Antihypertensive", "quantity": 160, "price": "35.00", "low_stock_threshold": 80},
    {"name": "Zolpidem 10mg", "brand": "Zolfresh", "category": "Hypnotic", "quantity": 22, "price": "110.00", "low_stock_threshold": 15},
    {"name": "Escitalopram 10mg", "brand": "Nexito", "category": "Antidepressant", "quantity": 48, "price": "120.00", "low_stock_threshold": 25},
    {"name": "Fexofenadine 120mg", "brand": "Allegra", "category": "Antihistamine", "quantity": 95, "price": "200.00", "low_stock_threshold": 40},
]


class Command(BaseCommand):
    help = "Seed demo accounts and mock data (idempotent)."

    @transaction.atomic
    def handle(self, *args, **options):
        self.stdout.write("Seeding demo accounts...")
        accounts = {}
        for acc in DEMO_ACCOUNTS:
            user, created = User.objects.get_or_create(
                email=acc["email"],
                defaults={"name": acc["name"], "role": acc["role"]},
            )
            # Always (re)set the known demo password so credentials are reliable.
            user.name = acc["name"]
            user.role = acc["role"]
            user.set_password(DEMO_PASSWORD)
            user.save()
            accounts[acc["role"]] = user
            self.stdout.write(f"  {'created' if created else 'updated'}: {acc['email']}")

        # Platform admin — the only account that reviews provider applications.
        # Also staff+superuser so the Django /admin/ site works out of the box.
        admin_user, admin_created = User.objects.get_or_create(
            email="admin@arogya.test",
            defaults={"name": "Platform Admin", "role": "admin"},
        )
        admin_user.name = "Platform Admin"
        admin_user.role = "admin"
        admin_user.is_staff = True
        admin_user.is_superuser = True
        admin_user.set_password(DEMO_PASSWORD)
        admin_user.save()
        accounts["admin"] = admin_user
        self.stdout.write(f"  {'created' if admin_created else 'updated'}: admin@arogya.test")

        self.stdout.write("Seeding patients...")
        patient_by_mrn = {}
        for p in PATIENTS:
            patient, _ = Patient.objects.update_or_create(
                mrn=p["mrn"],
                defaults={
                    "name": p["name"],
                    "age": p["age"],
                    "gender": p["gender"],
                    "location": p["location"],
                    "phone": p["phone"],
                    "email": p["email"],
                },
            )
            patient_by_mrn[p["mrn"]] = patient

        # Link the demo patient account to Ravi Kumar (MRN001).
        demo_patient_record = patient_by_mrn["MRN001"]
        demo_patient_record.user = accounts["patient"]
        demo_patient_record.save(update_fields=["user"])

        self.stdout.write("Seeding doctors...")
        for d in DOCTORS:
            # Seeded directory doctors are pre-approved so they keep showing to
            # patients (the patient-facing list filters approved only).
            Doctor.objects.update_or_create(
                name=d["name"],
                defaults={
                    "speciality": d["speciality"],
                    "hospital_name": d["hospital_name"],
                    "city": d["city"],
                    "status": d["status"],
                    "latitude": d.get("latitude"),
                    "longitude": d.get("longitude"),
                    "verification_status": "approved",
                },
            )
        # Link the demo doctor account to a directory entry.
        demo_doctor_dir, _ = Doctor.objects.update_or_create(
            name="Dr. Ananya Sharma",
            defaults={
                "speciality": "General Practitioner",
                # The doctor with a real login (answers video calls), placed in
                # Chennai near Sathyabama so she is the nearest doctor at demos.
                "hospital_name": "Medone Telehealth Clinic",
                "city": "Chennai",
                "status": "free",
                "latitude": 12.8731,
                "longitude": 80.2229,
                "user": accounts["doctor"],
                "verification_status": "approved",
            },
        )

        self.stdout.write("Seeding consultations...")
        for c in CONSULTATIONS:
            patient = patient_by_mrn.get(c["patient_mrn"])
            Consultation.objects.update_or_create(
                title=c["title"],
                patient_name=c["patient_name"],
                defaults={
                    "patient": patient,
                    "doctor": c["doctor"],
                    "doctor_ref": demo_doctor_dir,
                    "date": c["date"],
                    "time": c["time"],
                    "room": c["room"],
                    "status": c["status"],
                    "complaint": c["complaint"],
                    "notes": c["notes"],
                },
            )

        self.stdout.write("Seeding inventory...")
        for item in INVENTORY:
            InventoryItem.objects.update_or_create(
                name=item["name"],
                brand=item["brand"],
                defaults={
                    "category": item["category"],
                    "quantity": item["quantity"],
                    "price": item["price"],
                    "low_stock_threshold": item["low_stock_threshold"],
                },
            )

        self.stdout.write("Seeding prescription queue...")
        from pharmacy.models import Prescription

        for patient_name, med_name, dosage, qty, instructions in [
            ("Ravi Kumar", "Amoxicillin 500mg", "500mg twice daily", 21, "After food. Finish the full course."),
            ("Lakshmi Iyer", "Cetirizine 10mg", "10mg at night", 30, ""),
            ("Mohammed Irfan", "Lisinopril 10mg", "10mg every morning", 90, "Monitor blood pressure weekly."),
        ]:
            item = InventoryItem.objects.filter(name=med_name).first()
            Prescription.objects.update_or_create(
                patient_name=patient_name,
                medication=med_name,
                defaults={
                    "doctor_name": "Dr. Ananya Sharma",
                    "inventory_item": item,
                    "dosage": dosage,
                    "quantity": qty,
                    "instructions": instructions,
                },
            )

        self.stdout.write("Seeding sample health records for the demo patient...")
        HealthRecord.objects.update_or_create(
            patient=demo_patient_record,
            visit_date=date(2024, 7, 20),
            defaults={
                "visit_type": "Follow-up",
                "provider": "Dr. Ananya Sharma",
                "diagnosis": "Upper respiratory infection",
                "summary": "Persistent cough and fatigue; prescribed medication.",
            },
        )
        Medication.objects.update_or_create(
            patient=demo_patient_record,
            name="Amoxicillin 500mg",
            defaults={"dosage": "500mg", "frequency": "3x daily", "prescribed_by": "Dr. Ananya Sharma", "active": True},
        )
        Allergy.objects.update_or_create(
            patient=demo_patient_record,
            allergen="Penicillin",
            defaults={"reaction": "Hives", "severity": "moderate"},
        )
        LabResult.objects.update_or_create(
            patient=demo_patient_record,
            test_name="Hemoglobin",
            result_date=date(2024, 7, 20),
            defaults={"value": "13.5", "unit": "g/dL", "reference_range": "13.0-17.0", "abnormal": False},
        )

        self.stdout.write("Seeding a sample prescription in the pharmacy queue...")
        Prescription.objects.get_or_create(
            patient_name="Ravi Kumar",
            medication="Amoxicillin 500mg",
            defaults={
                "patient_id": str(demo_patient_record.id),
                "doctor_name": "Dr. Ananya Sharma",
                "dosage": "500mg",
                "quantity": 21,
                "instructions": "Take 1 capsule 3 times daily for 7 days.",
                "status": "pending",
            },
        )

        self.stdout.write("Seeding provider verification profiles...")
        # Primary demo pharmacy account -> an approved Pharmacy profile so the
        # pharmacy console demo is not gated.
        Pharmacy.objects.update_or_create(
            user=accounts["pharmacy"],
            defaults={
                "name": "Sanjeevani Pharmacy",
                "address": "12 MG Road",
                "city": "Pune",
                "pincode": "411001",
                "phone": "+91 20 2612 0150",
                "verification_status": "approved",
            },
        )

        # A pending doctor applicant (populates the admin review queue).
        pending_doctor, _ = User.objects.get_or_create(
            email="doctor2@arogya.test",
            defaults={"name": "Dr. Anil Kumar", "role": "doctor"},
        )
        pending_doctor.name = "Dr. Anil Kumar"
        pending_doctor.role = "doctor"
        pending_doctor.set_password(DEMO_PASSWORD)
        pending_doctor.save()
        Doctor.objects.update_or_create(
            user=pending_doctor,
            defaults={
                "name": "Dr. Anil Kumar",
                "speciality": "General Practitioner",
                "hospital_name": "Rural Health Centre",
                "city": "Nabarangpur",
                "qualification": "MBBS",
                "registration_council": "Odisha Medical Council",
                "credential_number": "OMC-2019-4471",
                "verification_status": "pending",
                "submitted_at": timezone.now(),
            },
        )
        self.stdout.write("  created/updated pending doctor: doctor2@arogya.test")

        # A pending pharmacy applicant.
        pending_pharmacy, _ = User.objects.get_or_create(
            email="pharmacy2@arogya.test",
            defaults={"name": "Janata Medical Store", "role": "pharmacy"},
        )
        pending_pharmacy.name = "Janata Medical Store"
        pending_pharmacy.role = "pharmacy"
        pending_pharmacy.set_password(DEMO_PASSWORD)
        pending_pharmacy.save()
        Pharmacy.objects.update_or_create(
            user=pending_pharmacy,
            defaults={
                "name": "Janata Medical Store",
                "address": "5 Station Bazaar",
                "city": "Nabarangpur",
                "pincode": "764059",
                "phone": "+91 94370 20202",
                "credential_number": "DL-PH-2021-8890",
                "verification_status": "pending",
                "submitted_at": timezone.now(),
            },
        )
        self.stdout.write("  created/updated pending pharmacy: pharmacy2@arogya.test")

        self.stdout.write(self.style.SUCCESS("Demo seed complete."))
        self.stdout.write("Demo credentials (password for all: %s):" % DEMO_PASSWORD)
        for acc in DEMO_ACCOUNTS:
            self.stdout.write(f"  {acc['role']:8s} {acc['email']}")
        self.stdout.write("  admin    admin@arogya.test")
        self.stdout.write("  doctor   doctor2@arogya.test   (pending verification)")
        self.stdout.write("  pharmacy pharmacy2@arogya.test  (pending verification)")
