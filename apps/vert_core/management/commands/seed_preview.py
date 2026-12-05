"""Fictional preview data: 3 clinics, their vets and accountants, 60 families and their pets.

Add it:     python manage.py seed_preview
Remove it:  python manage.py seed_preview --remove --settings=vert.settings_owner

Everything here is made up. Phones use the 555-01xx range kept for fiction, emails use the reserved
.test domain, and microchip IDs start with PRV. The same data comes out every time (fixed random seed).
Preview rows are found again by their accounts: every pet, owner, visit, medication and health entry is
created by a preview account (username preview_..., email @vert-preview.test), so --remove never needs
to guess. Only DEBUG (local) runs are allowed.
"""
import getpass
import random
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, connection, transaction
from django.db.models import ProtectedError, RestrictedError
from django.utils import timezone

from apps.vert_core import services
from apps.vert_core.models import Clinic, HealthEntry, Medication, Owner, Pet, PetOwnership, Profile, Visit


def refuse_unless_owner(command):
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT current_user = pg_get_userbyid(datdba) FROM pg_database WHERE datname = current_database()"
            )
            is_owner = cursor.fetchone()[0]
    except DatabaseError:
        raise CommandError("Could not connect to the database. Is PostgreSQL running, and are the settings in .env "
                           "and .env.owner right? (DATABASE.md, 'When something goes wrong')") from None
    if not is_owner:
        raise CommandError(f"{command} must run as the database owner. Use --settings=vert.settings_owner.")


SEED = 2026
EMAIL_DOMAIN = "vert-preview.test"
USERNAME_PREFIX = "preview_"
FAMILIES_PER_VET = 10

CLINICS = [
    {"name": "Lakeshore Animal Hospital", "area": "616", "city": "Grand Haven", "zip": "49417",
     "streets": ["Lake Ave", "Harbor Dr", "Washington Ave", "Beechtree St", "Fulton Ave", "Sheldon Rd"],
     "vets": [("Elena", "Marsh"), ("Theo", "Okafor")], "accountants": [("Rosa", "Delgado")]},
    {"name": "Capitol City Veterinary Clinic", "area": "517", "city": "Lansing", "zip": "48912",
     "streets": ["Michigan Ave", "Kalamazoo St", "Pennsylvania Ave", "Saginaw St", "Moores River Dr", "Cedar St"],
     "vets": [("Hannah", "Lindqvist"), ("Samuel", "Achebe")], "accountants": [("Martin", "Kowalski")]},
    {"name": "Pinecrest Veterinary Hospital", "area": "231", "city": "Traverse City", "zip": "49684",
     "streets": ["Front St", "Garfield Ave", "Peninsula Dr", "Silver Lake Rd", "Eighth St", "Hammond Rd"],
     "vets": [("Priyanka", "Rao"), ("Jonah", "Whitaker")], "accountants": [("Abigail", "Fenn")]},
]

FIRST_NAMES = [
    "Olivia", "Liam", "Emma", "Noah", "Ava", "Mateo", "Sophia", "Lucas", "Mia", "Ethan", "Amara", "Diego",
    "Chloe", "Kai", "Grace", "Omar", "Nora", "Isaac", "Leah", "Caleb", "Zoe", "Andre", "Lily", "Hugo",
    "Maya", "Felix", "Ruby", "Malik", "Iris", "Owen", "Hazel", "Ravi", "Clara", "Jasper", "Elise", "Tomas",
    "Naomi", "Wes", "June", "Arjun", "Tessa", "Miles", "Selin", "Gavin", "Ines", "Rhys", "Paige", "Dmitri",
]
LAST_NAMES = [
    "Abernathy", "Barros", "Castellano", "Dunleavy", "Eriksen", "Fairbanks", "Galloway", "Hargrove", "Ibarra",
    "Jablonski", "Kerrigan", "Lindgren", "Mbeki", "Nakamura", "Oyelaran", "Petrakis", "Quintero", "Rasmussen",
    "Sorensen", "Tanaka", "Underhill", "Valdez", "Wexford", "Yamamoto", "Zielinski", "Ashworth", "Bhatt",
    "Cormier", "Delacroix", "Ellsworth", "Fontaine", "Gutierrez", "Halvorsen", "Iverson", "Jovanovic",
    "Kowalczyk", "Lachance", "Montague", "Novak", "Okonkwo", "Pemberton", "Rourke", "Szabo", "Thibodeaux",
    "Vanderveen", "Whitlock", "Albrecht", "Brennan", "Caruso", "Dubois", "Esposito", "Fitzgerald", "Grieve",
    "Holloway", "Ishikawa", "Kaminski", "Lorenzo", "Mahoney", "Nguyen", "Ostrowski", "Prescott", "Sandoval",
]
OWNER_NOTES = [
    "Prefers text messages over phone calls.", "Works nights; best reached after 2 pm.",
    "Spanish speaker; daughter often translates.", "On a payment plan with the front desk.",
    "Asks for a reminder call the day before visits.", "Lives on a farm about 30 minutes from the clinic.",
    "Prefers invoices by email.", "Has a service dog in training; please keep exam rooms quiet.",
]
PET_NOTES = [
    "Nervous at the vet; give treats before handling.", "Very food motivated.",
    "Hides when frightened; handle slowly.", "Friendly with staff; good for student practice.",
    "Adopted from a rescue; early history unknown.", "Does not like the scale; weigh on the floor.",
]
PRE_VISIT_NOTES = ["Booked by phone the day before.", "Walk-in.", "Booked online; owner asked for an early slot.",
                   "Referred by the front desk after a phone call."]
VISIT_NOTES = ["Invoice paid at checkout.", "Estimate reviewed and signed by the owner.",
               "Reminder sent for the next visit.", "Owner asked for a copy of the records by email."]
FUTURE_REASONS = ["Recheck", "Vaccination booster", "Nail trim", "Weight check", "Annual wellness exam"]
TODAY_CONCERNS = [("Lethargic since yesterday", "Sleeping more than usual and skipped breakfast."),
                  ("Sudden coughing", "Coughing fits since this morning, worse after exercise.")]
DRUG_ALLERGIES = ["Penicillin", "Sulfa drugs", "Cephalexin", "Tramadol", "Vaccine reaction (facial swelling)"]


def visit(reason, entry_type, presenting, exam, diagnostics, assessment, treatment, follow_up, result, meds=()):
    """One visit template. meds: (name, directions, days; None means it continues)."""
    return {"reason": reason, "entry_type": entry_type, "presenting_concern": presenting,
            "examination_findings": exam, "diagnostic_results": diagnostics, "assessment": assessment,
            "treatment": treatment, "follow_up": follow_up, "result": result, "meds": list(meds)}


def wellness(vaccines, diagnostics, exam="Bright and alert. Heart and lungs normal. Good body condition."):
    return visit("Annual wellness exam", "checkup", "Due for yearly exam.", exam, diagnostics,
                 "Healthy.", vaccines, "Next wellness exam in 12 months.", "Healthy; care plan up to date.")


SPECIES = {
    "dog": {
        "share": 45, "weight": (8, 95), "years": 14, "chip": 0.85,
        "names": ["Biscuit", "Maple", "Duke", "Luna", "Bear", "Rosie", "Moose", "Ziggy", "Hank", "Penny",
                  "Scout", "Willow", "Gus", "Daisy", "Bruno", "Olive", "Murphy", "Koda", "Sadie", "Tucker"],
        "breeds": ["Labrador retriever", "Golden retriever", "German shepherd", "Beagle", "Boxer",
                   "Border collie", "Dachshund", "Pit bull mix", "Australian shepherd", "Shih tzu"],
        "colors": ["Black with white chest", "Yellow", "Tricolor", "Brindle", "Red merle", "Tan with black mask"],
        "allergies": ["Chicken", "Beef", "Flea saliva", "Grass pollen", "Dust mites"],
        "conditions": [("Osteoarthritis", ("Carprofen 75 mg", "One tablet by mouth twice daily with food.")),
                       ("Hypothyroidism", ("Levothyroxine 0.5 mg", "One tablet by mouth twice daily.")),
                       ("Atopic dermatitis", ("Apoquel 16 mg", "One tablet by mouth once daily.")),
                       ("Diabetes mellitus", ("Vetsulin insulin", "4 units under the skin every 12 hours after meals.")),
                       ("Heart murmur, grade II", None)],
        "routine": ("Heartgard Plus (ivermectin/pyrantel)", "One chewable by mouth on the first of each month."),
        "visits": [
            wellness("DHPP and rabies vaccines given.", "Heartworm test negative. Fecal exam negative."),
            visit("Vomiting and diarrhea", "visit", "Vomited three times overnight; soft stool since yesterday.",
                  "About 5% dehydrated. Abdomen soft, mildly uncomfortable.", "Fecal exam negative. Bloodwork normal.",
                  "Acute gastroenteritis, likely from eating something in the yard.",
                  "Fluids under the skin; anti-nausea injection; bland diet.",
                  "Call if vomiting returns or not eating within 48 hours.", "Improved; home on a bland diet.",
                  [("Metronidazole 250 mg", "One tablet by mouth twice daily for 5 days.", 5),
                   ("Cerenia (maropitant) 60 mg", "One tablet by mouth once daily for 3 days.", 3)]),
            visit("Ear infection", "visit", "Shaking head and scratching the right ear for a week.",
                  "Right ear canal red and swollen with brown discharge.", "Ear cytology: yeast and cocci.",
                  "Otitis externa, right ear.", "Ear cleaned in clinic.", "Recheck ears in 2 weeks.",
                  "Ear cleaned; drops started.",
                  [("Mometamax otic", "8 drops in the right ear once daily for 7 days.", 7)]),
            visit("Limping on a back leg", "visit", "Limping on the left hind leg after playing at the park.",
                  "Pain when the left knee is bent. Joint stable.", "X-rays: no fracture; mild joint changes.",
                  "Soft tissue strain, left knee.", "Anti-inflammatory and strict rest.",
                  "Leash walks only for 2 weeks; recheck if still limping.", "Strain; rest and pain relief.",
                  [("Carprofen 75 mg", "One tablet by mouth twice daily with food for 10 days.", 10)]),
            visit("Dental cleaning", "procedure", "Bad breath and heavy tartar noted at the last exam.",
                  "Grade 2 dental disease with gingivitis.", "Pre-anesthetic bloodwork normal. Dental X-rays taken.",
                  "Periodontal disease, grade 2.", "Scale and polish under anesthesia; one premolar extracted.",
                  "Soft food for 5 days; check the extraction site in 10 days.", "Cleaned; one tooth extracted.",
                  [("Clindamycin 150 mg", "One capsule by mouth twice daily for 7 days.", 7),
                   ("Gabapentin 100 mg", "One capsule by mouth every 12 hours as needed for pain.", 5)]),
            visit("Cut paw pad", "procedure", "Cut the front right paw on glass during a walk.",
                  "2 cm cut on the right front central pad.", "None needed.", "Paw pad laceration.",
                  "Cleaned and stitched under sedation; bandage placed.",
                  "Bandage change in 3 days; stitches out in 14 days.", "Stitched and bandaged.",
                  [("Cephalexin 500 mg", "One capsule by mouth twice daily for 10 days.", 10)]),
        ],
    },
    "cat": {
        "share": 35, "weight": (6, 16), "years": 17, "chip": 0.8,
        "names": ["Mochi", "Clementine", "Oliver", "Nala", "Pepper", "Simba", "Juniper", "Felix", "Cleo", "Milo",
                  "Pumpkin", "Smokey", "Hazel", "Tiger", "Binx", "Poppy"],
        "breeds": ["Domestic shorthair", "Domestic longhair", "Maine coon", "Siamese", "Ragdoll", "Bengal"],
        "colors": ["Orange tabby", "Gray tabby", "Black", "Calico", "Tuxedo", "Seal point"],
        "allergies": ["Fish", "Flea saliva", "Dairy", "Wool"],
        "conditions": [("Chronic kidney disease", ("Benazepril 2.5 mg", "Half a tablet by mouth once daily.")),
                       ("Hyperthyroidism", ("Methimazole 2.5 mg", "One tablet by mouth twice daily.")),
                       ("Feline asthma", ("Fluticasone inhaler 110 mcg", "One puff through the spacer twice daily.")),
                       ("Diabetes mellitus", ("Glargine insulin", "2 units under the skin every 12 hours with meals."))],
        "routine": ("Revolution Plus (selamectin/sarolaner)", "Apply one tube to the skin at the back of the neck monthly."),
        "visits": [
            wellness("FVRCP and rabies vaccines given.", "Fecal exam negative. Senior bloodwork normal."),
            visit("Not using the litter box", "visit", "Straining and peeing outside the box for 2 days.",
                  "Bladder small and painful to touch.", "Urinalysis: blood and crystals; culture negative.",
                  "Feline idiopathic cystitis.", "Pain relief; urinary diet; more water.", "Recheck urine in 3 weeks.",
                  "Bladder inflammation; pain relief and diet change.",
                  [("Buprenorphine 0.3 mg/mL", "0.1 mL on the gums every 12 hours for 4 days.", 4),
                   ("Gabapentin 50 mg", "One capsule by mouth twice daily for 10 days.", 10)]),
            visit("Upper respiratory infection", "visit", "Sneezing with eye and nose discharge for 4 days.",
                  "Thick discharge from both eyes. Lungs clear. Mild fever.", "None needed.",
                  "Upper respiratory infection.", "Antibiotic; steam therapy at home.",
                  "Call if not eating for more than a day.", "Respiratory infection; antibiotic started.",
                  [("Doxycycline 25 mg/mL", "1 mL by mouth twice daily, followed by water, for 10 days.", 10)]),
            visit("Abscess on the tail", "procedure", "Swelling at the base of the tail after a fight with a stray.",
                  "Warm, painful swelling that is draining.", "None needed.", "Bite wound abscess.",
                  "Lanced and flushed under sedation.", "Keep indoors; recheck in 1 week.", "Abscess drained.",
                  [("Clavamox 62.5 mg", "One tablet by mouth twice daily for 10 days.", 10)]),
            visit("Dental cleaning", "procedure", "Drooling and dropping food.", "Resorptive lesions on two teeth.",
                  "Dental X-rays confirm two resorptive lesions.", "Tooth resorption.",
                  "Two teeth extracted under anesthesia.", "Soft food for 7 days.", "Two teeth extracted.",
                  [("Buprenorphine 0.3 mg/mL", "0.1 mL on the gums every 12 hours for 3 days.", 3)]),
        ],
    },
    "rabbit": {
        "share": 6, "weight": (2, 10), "years": 9, "chip": 0.2,
        "names": ["Waffles", "Thumper", "Clover", "Bun Bun", "Hazelnut", "Cinnamon"],
        "breeds": ["Holland lop", "Netherland dwarf", "Flemish giant", "Mini rex"],
        "colors": ["Brown and white", "Gray", "White with black ears", "Fawn"],
        "allergies": ["Amoxicillin", "Cedar bedding"],
        "conditions": [("Dental malocclusion", None)],
        "routine": ("Oxbow Critical Care (as needed)", "Feed 20 mL by syringe 3 times daily on days of low appetite."),
        "visits": [
            wellness("RHDV2 vaccine given.", "Fecal exam negative."),
            visit("Not eating hay", "visit", "Eating less and smaller droppings for a day.",
                  "Quiet gut sounds; belly tense.", "X-rays: gas in the stomach and cecum.", "GI stasis.",
                  "Fluids, pain relief and gut motility support.", "Recheck in 2 days.", "GI stasis; treated.",
                  [("Meloxicam 1.5 mg/mL", "0.3 mL by mouth once daily for 5 days.", 5),
                   ("Simethicone 20 mg/0.3 mL", "0.3 mL by mouth every 8 hours for 3 days.", 3)]),
            visit("Overgrown teeth", "procedure", "Drooling and wet chin.", "Sharp spurs on the back teeth.",
                  "Skull X-rays: elongated tooth roots.", "Molar spurs.", "Teeth trimmed under sedation.",
                  "Recheck teeth in 3 months.", "Teeth trimmed.",
                  [("Meloxicam 1.5 mg/mL", "0.3 mL by mouth once daily for 3 days.", 3)]),
        ],
    },
    "bird": {
        "share": 5, "weight": (0.1, 2.2), "years": 20, "chip": 0.1,
        "names": ["Kiwi", "Sunny", "Rio", "Mango", "Pickles", "Echo"],
        "breeds": ["Budgerigar", "Cockatiel", "African grey parrot", "Green-cheeked conure"],
        "colors": ["Green and yellow", "Gray with red tail", "Blue", "Gray with yellow crest"],
        "allergies": ["Doxycycline", "Scented candles (breathing trouble)"],
        "conditions": [("Chronic egg laying", ("Calcium supplement drops", "5 drops in the water bowl daily."))],
        "routine": ("Avian multivitamin drops", "2 drops in fresh water daily."),
        "visits": [
            wellness("No vaccines needed; diet reviewed.", "Gram stain of droppings normal.",
                     "Bright and alert. Feathers in good condition. Keel normal."),
            visit("Feather plucking", "visit", "Pulling out chest feathers for a month.",
                  "Bare patches on the chest; skin healthy.", "Bloodwork normal.", "Behavioral feather plucking.",
                  "Enrichment plan; more foraging toys.", "Recheck in 6 weeks.", "Behavioral; enrichment plan given."),
            visit("Sneezing and tail bobbing", "visit", "Sneezing and bobbing the tail when breathing.",
                  "Nasal discharge; increased breathing effort.", "Choanal swab: bacterial growth.",
                  "Upper respiratory infection.", "Antibiotic and humidified cage.", "Recheck in 10 days.",
                  "Respiratory infection; antibiotic started.",
                  [("Baytril (enrofloxacin) 22.7 mg/mL", "0.05 mL by mouth twice daily for 10 days.", 10)]),
        ],
    },
    "reptile": {
        "share": 4, "weight": (0.2, 10), "years": 20, "chip": 0.1,
        "names": ["Spike", "Noodle", "Rex", "Sheldon", "Ziggy", "Basil"],
        "breeds": ["Bearded dragon", "Leopard gecko", "Ball python", "Red-eared slider"],
        "colors": ["Tan with orange", "Yellow with black spots", "Brown banded", "Green with red stripe"],
        "allergies": ["Ivermectin", "Pine bedding"],
        "conditions": [("Metabolic bone disease", ("Calcium glubionate", "0.5 mL by mouth once daily."))],
        "routine": ("Calcium with D3 powder", "Dust feeder insects or food 3 times a week."),
        "visits": [
            wellness("No vaccines needed; enclosure setup reviewed.", "Fecal exam negative.",
                     "Alert. Good muscle tone. Clear eyes and vent."),
            visit("Stuck shed", "visit", "Old skin stuck on the toes and tail for 2 weeks.",
                  "Retained shed on toes and tail tip; mild swelling of one toe.", "None needed.",
                  "Dysecdysis from low humidity.", "Soaks and gentle removal of retained shed.",
                  "Raise humidity; recheck in 3 weeks.", "Retained shed removed.",
                  [("Silver sulfadiazine 1% cream", "Thin layer on the swollen toe twice daily for 7 days.", 7)]),
            visit("Not eating", "visit", "Refusing food for 3 weeks.", "Thin; otherwise alert.",
                  "Fecal exam: pinworms.", "Intestinal parasites.", "Dewormer started.", "Repeat fecal in 3 weeks.",
                  "Parasites; dewormer started.",
                  [("Panacur (fenbendazole) 100 mg/mL", "0.1 mL by mouth once daily for 5 days.", 5)]),
        ],
    },
    "small_mammal": {
        "share": 5, "weight": (0.2, 3), "years": 7, "chip": 0.1,
        "names": ["Peanut", "Gizmo", "Oreo", "Butterscotch", "Pip", "Nibbles"],
        "breeds": ["Guinea pig (American)", "Guinea pig (Abyssinian)", "Syrian hamster", "Chinchilla"],
        "colors": ["Tortoiseshell and white", "Golden", "Gray", "Black and white"],
        "allergies": ["Penicillin", "Cedar bedding"],
        "conditions": [("Dental malocclusion", None)],
        "routine": ("Vitamin C drops 50 mg/mL", "0.5 mL by mouth once daily."),
        "visits": [
            wellness("No vaccines needed; diet reviewed.", "Fecal exam negative."),
            visit("Wheezing and crusty eyes", "visit", "Wheezing and crust around both eyes for 3 days.",
                  "Crackles in both lungs; eye discharge.", "None needed.", "Respiratory infection.",
                  "Antibiotic; keep warm.", "Recheck in 1 week.", "Respiratory infection; antibiotic started.",
                  [("Baytril (enrofloxacin) 22.7 mg/mL", "0.2 mL by mouth twice daily for 10 days.", 10)]),
            visit("Overgrown teeth", "procedure", "Dropping food and losing weight.",
                  "Overgrown front teeth; weight down 10%.", "None needed.", "Incisor overgrowth.",
                  "Teeth trimmed under sedation.", "Recheck teeth in 6 weeks.", "Teeth trimmed.",
                  [("Meloxicam 0.5 mg/mL", "0.1 mL by mouth once daily for 3 days.", 3)]),
        ],
    },
}


def preview_accounts():
    return get_user_model().objects.filter(username__startswith=USERNAME_PREFIX, email__endswith=f"@{EMAIL_DOMAIN}")


class Command(BaseCommand):
    help = ("Add fictional preview data (3 clinics, 6 vets, 3 accountants, 60 families with pets), or remove it "
            "with --remove --settings=vert.settings_owner.")

    def add_arguments(self, parser):
        parser.add_argument("--remove", action="store_true", help="Remove all preview data (owner settings only).")
        parser.add_argument("--password", help="Password for the preview staff accounts. Asked for when left out.")

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_preview is for local development and only runs with DEBUG on.")
        if options["remove"]:
            self.remove()
        else:
            self.add(options["password"])

    # ---- adding ----

    def add(self, password):
        names = [clinic["name"] for clinic in CLINICS]
        if preview_accounts().exists() or Clinic.objects.filter(name__in=names).exists():
            raise CommandError("Preview data is already here. Remove it first: "
                               "python manage.py seed_preview --remove --settings=vert.settings_owner")
        password = password or self.ask_password()
        try:
            validate_password(password)
        except ValidationError as error:
            raise CommandError(" ".join(error.messages)) from None

        self.rng = random.Random(SEED)
        self.today = timezone.localdate()
        self.chip_count = 0
        last_names = self.rng.sample(LAST_NAMES, len(LAST_NAMES))
        with transaction.atomic():  # all or nothing
            for clinic_data in CLINICS:
                self.add_clinic(clinic_data, password, last_names)
        self.report()

    def add_clinic(self, data, password, last_names):
        phones = (f"+1{data['area']}55501{n:02d}" for n in range(100))
        clinic = Clinic(name=data["name"], phone=next(phones),
                        address=f"{self.rng.randint(100, 4999)} {data['streets'][0]}, {data['city']}, MI {data['zip']}")
        clinic.full_clean()
        clinic.save()
        joined = self.today - timedelta(days=900)
        vets = [self.add_account("vet", first, last, Profile.Role.VETERINARIAN, clinic, password, joined)
                for first, last in data["vets"]]
        accountants = [self.add_account("acct", first, last, Profile.Role.CLINIC_STAFF, clinic, password, joined)
                       for first, last in data["accountants"]]
        for vet in vets:
            for _ in range(FAMILIES_PER_VET):
                self.add_family(data, clinic, vet, self.rng.choice(accountants), phones, last_names.pop())

    def add_account(self, kind, first, last, role, clinic, password, joined):
        account = get_user_model().objects.create_user(
            f"{USERNAME_PREFIX}{kind}_{last.lower()}", email=f"{first}.{last}@{EMAIL_DOMAIN}".lower(),
            password=password, first_name=first, last_name=last)
        profile = account.profile  # made by the post_save signal
        profile.role, profile.clinic = role, clinic
        profile.approved_at = timezone.make_aware(datetime.combine(joined, time(9)))
        profile.save()
        return account

    def add_family(self, data, clinic, vet, accountant, phones, last_name):
        rng = self.rng
        address = f"{rng.randint(100, 9899)} {rng.choice(data['streets'])}, {data['city']}, MI {data['zip']}"
        first = rng.choice(FIRST_NAMES)
        relative = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)} ({rng.choice(['sister', 'brother', 'parent', 'neighbor', 'friend'])})"
        primary = services.create_owner(
            actor=accountant, clinic=clinic, first_name=first, last_name=last_name, phone=next(phones),
            email=f"{first}.{last_name}@{EMAIL_DOMAIN}".lower(), address=address,
            emergency_contact_name=relative, emergency_contact_phone=next(phones),
            notes=f"{rng.choice(OWNER_NOTES)} Primary veterinarian: Dr. {vet.last_name}.")
        owners = [primary]
        if rng.random() < 0.55:  # a partner on the same record
            partner_first = rng.choice([name for name in FIRST_NAMES if name != first])
            partner_last = last_name if rng.random() < 0.7 else rng.choice(LAST_NAMES)
            owners.append(services.create_owner(
                actor=accountant, clinic=clinic, first_name=partner_first, last_name=partner_last, phone=next(phones),
                email=f"{partner_first}.{partner_last}@{EMAIL_DOMAIN}".lower(), address=address,
                emergency_contact_name=f"{first} {last_name} (partner)", emergency_contact_phone=primary.phone,
                notes=f"Partner of {first} {last_name}. Primary veterinarian: Dr. {vet.last_name}."))
        for _ in range(rng.randint(1, 4)):
            self.add_pet(clinic, vet, owners)

    def add_pet(self, clinic, vet, owners):
        rng = self.rng
        kind = rng.choices(list(SPECIES), weights=[s["share"] for s in SPECIES.values()])[0]
        info = SPECIES[kind]
        age_days = int(rng.uniform(0.5, info["years"]) * 365)
        born = self.today - timedelta(days=age_days)
        templates = [info["visits"][0]] + rng.sample(info["visits"][1:], rng.randint(1, min(3, len(info["visits"]) - 1)))
        chipped = rng.random() < info["chip"]
        if chipped:
            self.chip_count += 1
        name = rng.choice(info["names"])
        breed = rng.choice(info["breeds"])
        sex = rng.choice(["male", "female"])
        if kind in ("dog", "cat") and rng.random() < 0.8:
            reproductive_status = "neutered" if sex == "male" else "spayed"
        else:
            reproductive_status = rng.choice(["intact", "unknown"])
        pet = services.create_pet(
            primary_owner=owners[0], actor=vet, name=name, species=kind, date_of_birth=born,
            breed=breed, sex=sex, reproductive_status=reproductive_status,
            is_birth_date_estimated=rng.random() < 0.25,
            weight_lbs=Decimal(f"{rng.uniform(*info['weight']):.2f}"), color_markings=rng.choice(info["colors"]),
            microchip_status="yes" if chipped else "no",
            microchip_id=f"PRV{rng.randrange(10 ** 8):08d}{self.chip_count:04d}" if chipped else None,
            notes=rng.choice(PET_NOTES),
            procedures_state="recorded" if any(t["entry_type"] == "procedure" for t in templates) else "absent")
        for owner in owners[1:]:
            services.link_owner(pet, owner, actor=vet)

        services.set_health(pet, "allergy", "recorded",
                            rng.sample(info["allergies"] + DRUG_ALLERGIES, rng.randint(1, 2)), actor=vet)
        condition = None
        if age_days > 4 * 365 and rng.random() < 0.6:
            condition = rng.choice(info["conditions"])
            services.set_health(pet, "chronic_condition", "recorded", [condition[0]], actor=vet)
        else:
            services.set_health(pet, "chronic_condition", "absent" if rng.random() < 0.85 else "unknown", actor=vet)

        earliest = max(born + timedelta(days=30), self.today - timedelta(days=3 * 365))
        span = max((self.today - timedelta(days=1) - earliest).days, 1)
        days = sorted(earliest + timedelta(days=rng.randrange(span)) for _ in templates)
        first_visit = None
        for template, day in zip(templates, days):
            row = self.add_visit(pet, clinic, vet, owners, day, "completed", **{
                k: v for k, v in template.items() if k != "meds"},
                pre_visit_notes=rng.choice(PRE_VISIT_NOTES), notes=rng.choice(VISIT_NOTES))
            first_visit = first_visit or row
            for name, directions, length in template["meds"]:
                self.add_medication(pet, row, name, directions, day, length)

        # Everyone gets a medication they take now: the species routine, given at the wellness visit.
        self.add_medication(pet, first_visit, *info["routine"], days[0], None)
        if condition and condition[1]:
            started = max(born + timedelta(days=60), self.today - timedelta(days=rng.randint(60, 700)))
            self.add_medication(pet, None, *condition[1], started, None)

        roll = rng.random()
        if roll < 0.4:
            self.add_visit(pet, clinic, vet, owners, self.today + timedelta(days=rng.randint(1, 30)), "scheduled",
                           reason=rng.choice(FUTURE_REASONS), entry_type="checkup",
                           pre_visit_notes="Owner asked for a morning slot.", notes="Reminder text scheduled.")
        elif roll < 0.5:
            self.add_visit(pet, clinic, vet, owners, self.today - timedelta(days=rng.randint(5, 90)), "cancelled",
                           reason="Nail trim", entry_type="visit", pre_visit_notes="Booked online.",
                           notes="Owner cancelled the day before; will rebook.")
        elif roll < 0.55:
            reason, concern = rng.choice(TODAY_CONCERNS)
            self.add_visit(pet, clinic, vet, owners, self.today, rng.choice(["checked_in", "in_progress"]),
                           reason=reason, entry_type="visit", presenting_concern=concern,
                           pre_visit_notes="Walk-in.", notes="Owner waiting in the lobby.")

    def add_visit(self, pet, clinic, vet, owners, day, status, **fields):
        when = timezone.make_aware(datetime.combine(day, time(self.rng.randint(8, 17), self.rng.choice([0, 15, 30, 45]))))
        return services.save_visit(actor=vet, pet=pet, clinic=clinic, clinician=vet, occurred_at=when, status=status,
                                   brought_in_by=self.rng.choice(owners), **fields)

    def add_medication(self, pet, visit_row, name, directions, started, length):
        ended = started + timedelta(days=length) if length else None
        status = "inactive" if ended and ended < self.today else "active"
        services.save_medication(actor=visit_row.created_by if visit_row else pet.created_by, pet=pet, visit=visit_row,
                                 name=name, directions=directions, status=status, started_on=started, ended_on=ended)

    def report(self):
        accounts = preview_accounts()
        pets = Pet.objects.filter(created_by__in=accounts)
        self.stdout.write(self.style.SUCCESS(
            f"Preview data added: {Clinic.objects.filter(name__in=[c['name'] for c in CLINICS]).count()} clinics, "
            f"{accounts.count()} staff accounts, {Owner.objects.filter(created_by__in=accounts).count()} owners, "
            f"{pets.count()} pets, {Visit.objects.filter(pet__in=pets).count()} visits, "
            f"{Medication.objects.filter(pet__in=pets).count()} medications, "
            f"{HealthEntry.objects.filter(pet__in=pets).count()} allergies and conditions."))
        self.stdout.write("Staff sign-ins (the password you gave): "
                          + ", ".join(accounts.order_by("username").values_list("username", flat=True)))

    def ask_password(self):
        password = getpass.getpass("Password for the preview staff accounts: ")
        if password != getpass.getpass("Password again: "):
            raise CommandError("The passwords did not match.")
        return password

    # ---- removing ----

    def remove(self):
        refuse_unless_owner("seed_preview --remove")  # the app login may not delete records
        accounts = preview_accounts()
        pets = Pet.objects.filter(created_by__in=accounts)
        steps = [  # children before parents; PROTECT stops anything outside the preview data
            ("medications", Medication.objects.filter(pet__in=pets)),
            ("allergies and conditions", HealthEntry.objects.filter(pet__in=pets)),
            ("visits", Visit.objects.filter(pet__in=pets)),
            ("owner links", PetOwnership.objects.filter(pet__in=pets)),
            ("pets", pets),
            ("owners", Owner.objects.filter(created_by__in=accounts, email__endswith=f"@{EMAIL_DOMAIN}")),
            ("staff accounts", accounts),
            ("clinics", Clinic.objects.filter(name__in=[clinic["name"] for clinic in CLINICS])),
        ]
        removed = []
        try:
            with transaction.atomic():
                for label, rows in steps:
                    count = rows.count()
                    rows.delete()
                    removed.append(f"{count} {label}")
        except (ProtectedError, RestrictedError) as error:
            blockers = sorted({f"{row._meta.verbose_name} {row.pk}" for row in list(error.args[1])[:5]})
            raise CommandError("Nothing was removed: records outside the preview data point at it "
                               f"({', '.join(blockers)}). Change or archive those first.") from None
        if not any(not part.startswith("0 ") for part in removed):
            self.stdout.write("No preview data found.")
        else:
            self.stdout.write(self.style.SUCCESS("Preview data removed: " + ", ".join(removed) + "."))
