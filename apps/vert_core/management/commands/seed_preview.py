"""Fictional preview data: 8 Michigan clinics, each with 3-5 vets, 1-2 front-desk staff and 100 customers who
own 1-3 pets. Every pet has a whole-life history (up to 8 years back): puppy or kitten visits, yearly wellness
exams with vaccines, sick visits with rechecks, surgeries, dental cleanings, long-term conditions with their
monitoring visits, medications, allergies, and upcoming and same-day appointments.

Add it:     python manage.py seed_preview
Remove it:  python manage.py seed_preview --remove --settings=vert.settings_owner

Sign-ins: every vet and staff member, and one customer per clinic, signs in as demo_<first name> in lower case
(for example demo_elena) with the password you are asked for. The report lists every sign-in.

Everything here is made up. Phones use the 555-01xx range kept for fiction, emails use the reserved .test
domain, and microchip IDs start with PRV. The same data comes out every time (fixed random seed; dates count
back from the day it runs). Preview rows are found again by their accounts: every owner, pet, visit, medication
and health entry is created by a preview account (email @vert-preview.test), so --remove never needs to guess.
--remove also clears the older 3-clinic preview data (preview_... accounts). Only DEBUG (local) runs are allowed.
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
from django.db.models import ProtectedError, Q, RestrictedError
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
USERNAME_PREFIX = "demo_"
OLD_USERNAME_PREFIX = "preview_"  # the earlier 3-clinic preview data; --remove clears it too
SEED_DEMO_USERNAMES = {"demo_owner", "demo_owner2", "demo_provider", "demo_staff", "demo_admin"}  # never touched
CUSTOMERS_PER_CLINIC = 100
HISTORY_YEARS = 8
TODAY_VISITS_PER_CLINIC = (9, 14)

# ---------------------------------------------------------------------------------------------------------------
# Clinics, their people, and the one customer per clinic who gets a sign-in ("portal").
# Every first name below is used once, so each sign-in demo_<first name> is unique.
# ---------------------------------------------------------------------------------------------------------------
CLINICS = [
    {"name": "Lakeshore Animal Hospital", "city": "Grand Haven", "zip": "49417", "areas": ["616", "231"],
     "streets": ["Lake Ave", "Harbor Dr", "Washington Ave", "Beechtree St", "Fulton Ave", "Sheldon Rd",
                 "Robbins Rd", "Mercury Dr"],
     "vets": [("Elena", "Marsh"), ("Theo", "Okafor"), ("Margaret", "Vos"), ("Daniel", "Kwiatkowski")],
     "staff": [("Rosa", "Delgado")], "portal": ("Bethany", "Albers")},
    {"name": "Capitol City Veterinary Clinic", "city": "Lansing", "zip": "48912", "areas": ["517", "810"],
     "streets": ["Michigan Ave", "Kalamazoo St", "Pennsylvania Ave", "Saginaw St", "Moores River Dr", "Cedar St",
                 "Willow St", "Mount Hope Ave"],
     "vets": [("Hannah", "Lindqvist"), ("Samuel", "Achebe"), ("Leila", "Haddad"), ("Victor", "Salinas")],
     "staff": [("Martin", "Kowalski"), ("Tanya", "Brooks")], "portal": ("Gloria", "Nash")},
    {"name": "Pinecrest Veterinary Hospital", "city": "Traverse City", "zip": "49684", "areas": ["231", "989"],
     "streets": ["Front St", "Garfield Ave", "Peninsula Dr", "Silver Lake Rd", "Eighth St", "Hammond Rd",
                 "Cass St", "Barlow St"],
     "vets": [("Priyanka", "Rao"), ("Jonah", "Whitaker"), ("Colleen", "Murphy")],
     "staff": [("Abigail", "Fenn")], "portal": ("Henry", "Lautner")},
    {"name": "Riverbend Pet Clinic", "city": "Grand Rapids", "zip": "49503", "areas": ["616", "269"],
     "streets": ["Fulton St", "Wealthy St", "Lake Dr", "Cherry St", "Division Ave", "Michigan St",
                 "Plainfield Ave", "Leonard St"],
     "vets": [("Adaeze", "Nwosu"), ("Peter", "Vandermolen"), ("Lucia", "Ferraro"), ("Graham", "Toller")],
     "staff": [("Kendra", "Lowe")], "portal": ("Julian", "Pryce")},
    {"name": "Huron Valley Animal Hospital", "city": "Ann Arbor", "zip": "48104", "areas": ["734", "313", "248"],
     "streets": ["Packard St", "Washtenaw Ave", "Stadium Blvd", "Liberty St", "Huron Pkwy", "Plymouth Rd",
                 "Miller Ave", "Pauline Blvd"],
     "vets": [("Miriam", "Feld"), ("Benjamin", "Ostrander"), ("Sakura", "Ito"), ("Rafael", "Mendoza"),
              ("Claire", "Dumont")],
     "staff": [("Yolanda", "Price"), ("Trevor", "Haines")], "portal": ("Nadia", "Kostova")},
    {"name": "Portage Creek Veterinary Center", "city": "Kalamazoo", "zip": "49008", "areas": ["269", "586"],
     "streets": ["Westnedge Ave", "Oakland Dr", "Kilgore Rd", "Lovers Ln", "Stadium Dr", "Parkview Ave",
                 "Milham Ave", "Portage St"],
     "vets": [("Isabel", "Cruz"), ("Nathaniel", "Reyes"), ("Fiona", "Gallagher")],
     "staff": [("Derek", "Simmons")], "portal": ("Wendell", "Hart")},
    {"name": "Thumb Coast Veterinary Hospital", "city": "Bad Axe", "zip": "48413", "areas": ["989", "947"],
     "streets": ["Huron Ave", "Hanselman St", "Woodworth St", "Soper Rd", "Pigeon Rd", "Sand Beach Rd",
                 "Crown St", "Irwin St"],
     "vets": [("Russell", "Gerber"), ("Annika", "Holm"), ("Jamal", "Carter"), ("Deborah", "Klein")],
     "staff": [("Shelby", "Wagner")], "portal": ("Lorraine", "Bauer")},
    {"name": "Northwoods Animal Clinic", "city": "Marquette", "zip": "49855", "areas": ["906", "679"],
     "streets": ["Third St", "Presque Isle Ave", "Wright St", "Lakeshore Blvd", "Fair Ave", "County Rd 492",
                 "Division St", "Grove St"],
     "vets": [("Erik", "Lindahl"), ("Maggie", "Thibault"), ("Dominic", "Ruiz")],
     "staff": [("Carly", "Niemi"), ("Paul", "Heikkinen")], "portal": ("Agnes", "Maki")},
]

MICHIGAN_AREAS = ["616", "517", "231", "269", "734", "989", "906", "248", "313", "586", "810", "947", "679"]
AWAY_AREAS = ["312", "773", "419", "614", "317", "414", "920", "260", "574", "216", "330", "630", "847", "708",
              "219", "608", "651", "612", "502", "513"]  # relatives out of state

FIRST_NAMES = [
    "Olivia", "Liam", "Emma", "Noah", "Ava", "Mateo", "Sophia", "Lucas", "Mia", "Ethan", "Amara", "Diego", "Chloe",
    "Kai", "Grace", "Omar", "Nora", "Isaac", "Leah", "Caleb", "Zoe", "Andre", "Lily", "Hugo", "Maya", "Felix",
    "Ruby", "Malik", "Iris", "Owen", "Hazel", "Ravi", "Clara", "Jasper", "Elise", "Tomas", "Naomi", "Wes", "June",
    "Arjun", "Tessa", "Miles", "Selin", "Gavin", "Ines", "Rhys", "Paige", "Dmitri", "Brianna", "Cody", "Denise",
    "Eduardo", "Faith", "Gordon", "Heather", "Ivan", "Jenna", "Kevin", "Lauren", "Marcus", "Nicole", "Oscar",
    "Priya", "Quinn", "Rachel", "Scott", "Tiffany", "Ulysses", "Valerie", "Walter", "Ximena", "Yusuf", "Zara",
    "Aaron", "Bonnie", "Carlos", "Dana", "Evan", "Frances", "Gabriel", "Holly", "Irene", "Jerome", "Karen",
    "Lamar", "Megan", "Nolan", "Opal", "Pedro", "Rebecca", "Sean", "Teresa", "Uma", "Vincent", "Whitney", "Xavier",
    "Yvonne", "Zach", "Alicia", "Brent", "Cassie", "Desmond", "Erin", "Frank", "Gina", "Howard", "Imani", "Jackie",
    "Kurt", "Linda", "Mason", "Nina", "Patrick", "Rosalind", "Stephen", "Tamara", "Vera", "Wade", "Amir", "Bridget",
    "Curtis", "Delia", "Emmett", "Fatima", "Glenn", "Harriet", "Ike", "Josephine", "Keith", "Lena", "Monty",
    "Noelle", "Orlando", "Phoebe", "Ramon", "Sylvia", "Tobias", "Ursula", "Violet", "Warren", "Yasmin", "Zeke",
    "Bradley", "Corinne", "Dwayne", "Elaine", "Fernando", "Gretchen", "Hector", "Ingrid", "Jonas", "Kristen",
]
LAST_NAMES = [
    "Abernathy", "Barros", "Castellano", "Dunleavy", "Eriksen", "Fairbanks", "Galloway", "Hargrove", "Ibarra",
    "Jablonski", "Kerrigan", "Lindgren", "Mbeki", "Nakamura", "Oyelaran", "Petrakis", "Quintero", "Rasmussen",
    "Sorensen", "Tanaka", "Underhill", "Valdez", "Wexford", "Yamamoto", "Zielinski", "Ashworth", "Bhatt", "Cormier",
    "Delacroix", "Ellsworth", "Fontaine", "Gutierrez", "Halvorsen", "Iverson", "Jovanovic", "Kowalczyk", "Lachance",
    "Montague", "Novak", "Okonkwo", "Pemberton", "Rourke", "Szabo", "Thibodeaux", "Vanderveen", "Whitlock",
    "Albrecht", "Brennan", "Caruso", "Dubois", "Esposito", "Fitzgerald", "Grieve", "Holloway", "Ishikawa",
    "Kaminski", "Lorenzo", "Mahoney", "Nguyen", "Ostrowski", "Prescott", "Sandoval", "Anderson", "Baker", "Chen",
    "Dawson", "Edwards", "Foster", "Gibson", "Hughes", "Jenkins", "Keller", "Lawson", "Morales", "Norris",
    "Owens", "Parker", "Reed", "Stewart", "Turner", "Vaughn", "Walsh", "Young", "Becker", "Coleman", "Dalton",
    "Ferguson", "Gallo", "Hanson", "Jacobs", "Kramer", "Lambert", "Meyer", "Nash", "Olsen", "Porter", "Quinlan",
    "Ramsey", "Schultz", "Tate", "VanDyke", "Weber", "Boersma", "DeVries", "Hoekstra", "Kuipers", "Postma",
    "Schaafsma", "VanderLaan", "Wiersma", "Bouwman", "Kaczmarek", "Wozniak", "Nowicki", "Lewandowski",
    "Mazur", "Pawlak", "Sobczak", "Haapala", "Koski", "Laitinen", "Makela", "Niemela", "Salo", "Toivonen",
    "Aho", "Ojala", "Rautio", "Hendricks", "Jankowski", "Marchetti", "Romano", "Santos", "Teixeira", "Alvarez",
    "Benitez", "Cardenas", "Duarte", "Espinoza", "Figueroa", "Guerrero", "Herrera", "Lozano", "Medina",
    "Navarro", "Ortega", "Pacheco", "Rios", "Salazar", "Trujillo", "Velasquez", "Zamora", "Abdullah", "Haddad",
    "Khoury", "Mansour", "Nassar", "Saleh", "Farah", "Odum", "Adeyemi", "Boateng", "Mensah", "Owusu", "Kim",
    "Park", "Choi", "Liu", "Wang", "Zhang", "Patel", "Shah", "Iyer", "Reddy", "Kapoor", "Desai", "Murray",
    "O'Connell", "Sullivan", "Byrne", "Gallagher", "Kennedy", "McCarthy", "Doyle", "Riordan", "Callahan",
]
RELATIONS = ["sister", "brother", "mother", "father", "daughter", "son", "neighbor", "friend", "aunt", "cousin"]
OWNER_NOTES = [
    "Prefers text messages over phone calls.", "Works nights; best reached after 2 pm.",
    "Spanish speaker; daughter often translates.", "On a payment plan with the front desk.",
    "Asks for a reminder call the day before visits.", "Lives on a farm about 30 minutes from the clinic.",
    "Prefers invoices by email.", "Retired teacher; usually free for morning appointments.",
    "Has a wellness plan; preventive care is prepaid.", "Uses a wheelchair; please book the ground-floor room.",
    "Prefers Dr. {vet} whenever possible.", "Pays at checkout; keeps a card on file.",
    "Snowbird: away in Florida from January to March.", "Fosters for a local rescue; may bring in other animals.",
    "Hard of hearing; email or text works best.", "Shift worker at the hospital; schedules on days off.",
    "Asks for itemized estimates before any procedure.", "Very involved owner; keeps a home health journal.",
    "Prefers the first appointment of the day.", "Travels for work; partner usually brings the pets in.",
]
APARTMENTS = ["Apt 2B", "Apt 4", "Unit 11", "Apt 3C", "Unit 7", "Lot 23"]

# ---------------------------------------------------------------------------------------------------------------
# Species, breeds and names. Breed: (name, adult weight range in lb, longest lifespan in years, colors).
# ---------------------------------------------------------------------------------------------------------------
DOG_BREEDS = [
    ("Labrador retriever", (55, 80), 13, ["Black", "Yellow", "Chocolate"]),
    ("Golden retriever", (55, 75), 12, ["Golden", "Light cream", "Red gold"]),
    ("German shepherd", (50, 90), 11, ["Black and tan", "Sable", "Solid black"]),
    ("French bulldog", (18, 28), 11, ["Fawn", "Brindle", "Cream", "Blue fawn"]),
    ("Beagle", (20, 30), 14, ["Tricolor", "Lemon and white", "Red and white"]),
    ("Boxer", (55, 75), 11, ["Fawn with white chest", "Brindle", "White"]),
    ("Dachshund", (11, 30), 15, ["Red", "Black and tan", "Chocolate dapple"]),
    ("Australian shepherd", (40, 65), 14, ["Blue merle", "Red merle", "Black tricolor"]),
    ("Border collie", (30, 50), 14, ["Black and white", "Red and white", "Blue merle"]),
    ("Pit bull mix", (40, 70), 13, ["Brindle", "Blue", "White with tan patches", "Black with white chest"]),
    ("Shih tzu", (9, 16), 15, ["Gold and white", "Black and white", "Brindle"]),
    ("Yorkshire terrier", (4, 8), 15, ["Blue and tan"]),
    ("Siberian husky", (35, 60), 13, ["Gray and white", "Red and white", "Black and white"]),
    ("Cavalier King Charles spaniel", (13, 18), 12, ["Blenheim", "Tricolor", "Ruby"]),
    ("Miniature schnauzer", (11, 20), 14, ["Salt and pepper", "Black and silver"]),
    ("Bernese mountain dog", (70, 110), 9, ["Tricolor"]),
    ("Standard poodle", (40, 70), 14, ["Apricot", "Black", "White"]),
    ("Goldendoodle", (35, 70), 13, ["Apricot", "Cream", "Red"]),
    ("Labradoodle", (45, 70), 13, ["Chocolate", "Cream", "Black"]),
    ("Chihuahua", (3, 7), 16, ["Fawn", "Black and tan", "Cream"]),
    ("Pembroke Welsh corgi", (24, 30), 13, ["Red and white", "Sable", "Tricolor"]),
    ("Great Dane", (110, 170), 9, ["Harlequin", "Fawn with black mask", "Black"]),
    ("Rottweiler", (80, 130), 10, ["Black and rust"]),
    ("Boston terrier", (12, 25), 13, ["Black and white", "Brindle and white"]),
    ("Shepherd mix", (35, 70), 13, ["Tan with black saddle", "Black and tan", "Brindle"]),
    ("Terrier mix", (12, 25), 15, ["Wiry tan", "White with brown patches", "Gray and white"]),
    ("Shetland sheepdog", (15, 25), 14, ["Sable and white", "Blue merle", "Tricolor"]),
    ("Cocker spaniel", (20, 30), 13, ["Buff", "Black", "Parti-color"]),
    ("Havanese", (7, 13), 15, ["Cream", "Black and white", "Chocolate"]),
    ("English springer spaniel", (40, 50), 13, ["Liver and white", "Black and white"]),
    ("Hound mix", (40, 65), 13, ["Red and white", "Tricolor", "Black and tan"]),
    ("Brittany", (30, 40), 14, ["Orange and white", "Liver and white"]),
]
CAT_BREEDS = [
    ("Domestic shorthair", (8, 14), 18, ["Orange tabby", "Brown tabby", "Gray tabby", "Black", "Calico",
                                         "Tortoiseshell", "Tuxedo", "White", "Gray", "Gray and white"]),
    ("Domestic longhair", (8, 15), 17, ["Black", "Gray", "Orange", "Calico", "Brown tabby", "Dilute calico"]),
    ("Domestic medium hair", (8, 14), 17, ["Brown tabby and white", "Black smoke", "Cream", "Tortoiseshell"]),
    ("Maine coon", (12, 22), 15, ["Brown tabby", "Red tabby", "Black smoke"]),
    ("Siamese", (7, 12), 17, ["Seal point", "Blue point", "Lynx point"]),
    ("Ragdoll", (10, 20), 16, ["Seal mitted", "Blue bicolor", "Lilac point"]),
    ("Bengal", (8, 15), 15, ["Brown spotted", "Snow"]),
    ("Persian", (7, 12), 15, ["White", "Cream", "Silver chinchilla"]),
    ("Russian blue", (7, 12), 17, ["Blue gray"]),
    ("British shorthair", (9, 17), 16, ["Blue gray", "Cream"]),
    ("Sphynx", (6, 12), 14, ["Pink with gray patches"]),
    ("Abyssinian", (7, 11), 15, ["Ruddy", "Sorrel"]),
]
RABBIT_BREEDS = [
    ("Holland lop", (2.5, 4.5), 10, ["Broken orange", "Chestnut", "Black otter"]),
    ("Netherland dwarf", (1.5, 2.5), 11, ["Ruby-eyed white", "Chestnut", "Himalayan"]),
    ("Mini rex", (3.5, 4.5), 9, ["Castor", "Black", "Broken blue"]),
    ("Lionhead", (2.5, 3.75), 9, ["Tortoise", "Blue", "White"]),
    ("Flemish giant", (13, 20), 7, ["Sandy", "Steel gray", "Fawn"]),
    ("Mixed breed rabbit", (3, 6), 9, ["Brown agouti", "Black and white", "Gray"]),
]
BIRD_BREEDS = [
    ("Budgerigar", (0.06, 0.09), 8, ["Green and yellow", "Sky blue", "Violet"]),
    ("Cockatiel", (0.17, 0.26), 18, ["Gray with yellow crest", "Lutino", "Pearl pied"]),
    ("Green-cheeked conure", (0.13, 0.18), 18, ["Green with maroon tail", "Pineapple"]),
    ("African grey parrot", (0.88, 1.2), 20, ["Gray with red tail"]),
    ("Peach-faced lovebird", (0.09, 0.13), 12, ["Green with peach face"]),
    ("Sun conure", (0.22, 0.29), 20, ["Yellow and orange"]),
]
REPTILE_BREEDS = [
    ("Bearded dragon", (0.8, 1.2), 12, ["Tan with orange", "Citrus", "Red"]),
    ("Leopard gecko", (0.11, 0.18), 15, ["Yellow with black spots", "Tangerine", "Mack snow"]),
    ("Ball python", (2, 5), 20, ["Normal brown banded", "Pastel", "Spider"]),
    ("Corn snake", (0.9, 2), 15, ["Orange and red", "Amelanistic", "Okeetee"]),
    ("Red-eared slider", (1.5, 3), 20, ["Green with red stripe"]),
    ("Crested gecko", (0.08, 0.12), 15, ["Harlequin", "Flame", "Dalmatian"]),
]
SMALL_MAMMAL_BREEDS = [
    ("Guinea pig (American)", (1.5, 2.6), 7, ["Tortoiseshell and white", "Agouti", "Cream"]),
    ("Guinea pig (Abyssinian)", (1.5, 2.6), 7, ["Red and white", "Black", "Roan"]),
    ("Syrian hamster", (0.3, 0.4), 3, ["Golden", "Cream", "Black bear"]),
    ("Chinchilla", (1, 1.5), 15, ["Standard gray", "Beige", "Black velvet"]),
    ("Ferret", (1.5, 4), 8, ["Sable", "Champagne", "Albino"]),
    ("Fancy rat", (0.6, 1.1), 3, ["Hooded black", "Agouti", "Siamese"]),
    ("African pygmy hedgehog", (0.6, 1.3), 5, ["Salt and pepper", "Cinnamon"]),
]
SPECIES = {
    "dog": {"share": 48, "breeds": DOG_BREEDS, "chip": 0.85, "word": "dog"},
    "cat": {"share": 37, "breeds": CAT_BREEDS, "chip": 0.6, "word": "cat"},
    "rabbit": {"share": 4, "breeds": RABBIT_BREEDS, "chip": 0.15, "word": "rabbit"},
    "bird": {"share": 4, "breeds": BIRD_BREEDS, "chip": 0.0, "word": "bird"},
    "reptile": {"share": 3, "breeds": REPTILE_BREEDS, "chip": 0.0, "word": "reptile"},
    "small_mammal": {"share": 4, "breeds": SMALL_MAMMAL_BREEDS, "chip": 0.1, "word": "patient"},
}
DOG_NAMES = [
    "Biscuit", "Maple", "Duke", "Luna", "Bear", "Rosie", "Moose", "Ziggy", "Hank", "Penny", "Scout", "Willow",
    "Gus", "Daisy", "Bruno", "Olive", "Murphy", "Koda", "Sadie", "Tucker", "Charlie", "Bella", "Cooper", "Lucy",
    "Max", "Bailey", "Rocky", "Molly", "Buddy", "Stella", "Winston", "Ruby", "Zeus", "Lola", "Finn", "Millie",
    "Jack", "Nala", "Leo", "Roxy", "Archie", "Ellie", "Bentley", "Zoey", "Ollie", "Lily", "Teddy", "Piper",
    "Louie", "Coco", "Remy", "Hazel", "Diesel", "Marley", "Ranger", "Gracie", "Waffles", "Juniper", "Otis",
    "Sasha", "Ace", "Nova", "Apollo", "Pepper", "Bandit", "Cleo", "Thor", "Abby", "Riley", "Dixie", "Jasper",
    "Honey", "Rufus", "Ginger", "Boone", "Josie", "Benny", "Mabel", "Copper", "Dottie", "Harley", "Ivy",
    "Loki", "Maggie", "Blue", "Poppy", "Rusty", "Sophie", "Sarge", "Trixie", "Brody", "Kona", "Chief", "Peaches",
    "Huckleberry", "Tilly", "Arlo", "Birdie", "Wrigley", "Clementine", "Fritz", "Annie", "Gizmo", "Delilah",
    "Atlas", "Marigold", "Cash", "Pearl", "Tank", "Freya", "Bodie", "Lady", "Dakota", "Bonnie", "Yogi", "Sunny",
]
CAT_NAMES = [
    "Mochi", "Clementine", "Oliver", "Nala", "Pepper", "Simba", "Juniper", "Felix", "Cleo", "Milo", "Pumpkin",
    "Smokey", "Hazel", "Tiger", "Binx", "Poppy", "Luna", "Leo", "Kitty", "Charlie", "Lily", "Loki", "Chloe",
    "Jack", "Sophie", "Oscar", "Willow", "Gizmo", "Bella", "Salem", "Penny", "Toby", "Daisy", "Jasper", "Pixie",
    "Ginger", "Shadow", "Olive", "Mittens", "Boots", "Cosmo", "Tinkerbell", "Pickles", "Marbles", "Sushi",
    "Waffles", "Biscuit", "Muffin", "Sprinkles", "Noodle", "Ziggy", "Figaro", "Hobbes", "Pippin", "Rocket",
    "Tux", "Domino", "Sylvester", "Garfield", "Mango", "Peaches", "Coco", "Nutmeg", "Cinnamon", "Butters",
    "Socks", "Whiskers", "Patches", "Dusty", "Misty", "Stormy", "Sable", "Onyx", "Midnight", "Pearl", "Ivy",
    "Sage", "Basil", "Fern", "Theo", "Archie", "Ollie", "Mabel", "Agnes", "Frances", "Winnie", "Rosie", "Lucy",
    "Moxie", "Zelda", "Kiki", "Tofu", "Dumpling", "Bean", "Jellybean", "Pancake", "Taco", "Nacho", "Calvin",
]
EXOTIC_NAMES = {
    "rabbit": ["Waffles", "Thumper", "Clover", "Bun Bun", "Hazelnut", "Cinnamon", "Oreo", "Flopsy", "Pudding",
               "Cocoa", "Daisy", "Peter", "Nibbles", "Bunbun", "Snowball", "Dandelion", "Hopper", "Juniper",
               "Marshmallow", "Toffee", "Biscotti", "Sprout"],
    "bird": ["Kiwi", "Sunny", "Rio", "Mango", "Pickles", "Echo", "Peaches", "Tango", "Skye", "Bluebell", "Tweety",
             "Charlie", "Pepper", "Zazu", "Mojo", "Ollie", "Captain", "Lemon", "Basil", "Piper", "Sprout", "Gizmo"],
    "reptile": ["Spike", "Noodle", "Rex", "Sheldon", "Ziggy", "Basil", "Godzilla", "Puff", "Tater", "Mango",
                "Slinky", "Monty", "Kaa", "Leo", "Pebble", "Yoshi", "Raphael", "Donatello", "Sunny", "Gecky",
                "Nugget", "Dragon"],
    "small_mammal": ["Peanut", "Gizmo", "Oreo", "Butterscotch", "Pip", "Nibbles", "Squeak", "Hammy", "Biscuit",
                     "Cheddar", "Popcorn", "Mocha", "Pebbles", "Ziggy", "Bandit", "Sonic", "Pumpkin", "Twix",
                     "Muffin", "Dusty", "Cookie", "Remy"],
}
PET_TEMPERAMENT = {
    "dog": ["Friendly and food motivated; treats help.", "Nervous at the vet; give treats before handling.",
            "Can be reactive to other dogs in the lobby; use the side entrance.", "Muzzle for nail trims.",
            "Very friendly; loves the front desk staff.", "Pulls hard on the leash; bring a slip lead.",
            "Fear free: pre-visit gabapentin works well.", "Shy at first; warms up after a few minutes.",
            "Gentle giant; may need two people to lift onto the table.", "Easily excited; take vitals first."],
    "cat": ["Hisses at first but calms down with a towel wrap.", "Very sweet; purrs through the whole exam.",
            "Fractious; use gabapentin before visits.", "Hides in the carrier; remove the top half.",
            "Indoor only; first time out of the house is stressful.", "Bites when restrained; handle gently.",
            "Food motivated; Churu treats help.", "Calm and easy to handle."],
    "rabbit": ["Easily stressed; keep the exam short.", "Calm when held in a towel.",
               "Kicks when lifted; support the hind end."],
    "bird": ["Steps up readily.", "Bites when stressed; use a towel.", "Talks a lot at the clinic."],
    "reptile": ["Calm and easy to handle.", "Defensive; handle with gloves.", "Owner brings it in a heated travel box."],
    "small_mammal": ["Easily stressed; keep the exam short.", "Bites when frightened.", "Very tame; handled daily."],
}
PET_CARE_NOTES = {
    "dog": ["Fed a grain-inclusive adult kibble twice daily.", "Raw-fed at home; owner was counseled on risks.",
            "Goes to daycare three days a week.", "Swims in Lake Michigan most summer weekends.",
            "Hunting dog in the fall; frequent tick exposure.", "Walked twice daily; jogs with the owner.",
            "Weight-loss plan in progress; measuring cups at home.", "Boards at our clinic when the family travels."],
    "cat": ["Indoor only.", "Indoor with supervised time on a catio.", "Indoor-outdoor; hunts in the yard.",
            "Fed canned food twice daily plus free-choice dry.", "Lives with two other cats.",
            "Prescription urinary diet at home."],
    "rabbit": ["Unlimited timothy hay and fresh greens daily.", "Free-roams a rabbit-proofed room.",
               "Litter-box trained."],
    "bird": ["Pellet-based diet with fresh vegetables.", "Seed-heavy diet; transition to pellets discussed.",
             "Wings clipped twice a year."],
    "reptile": ["UVB bulb replaced every 6 months.", "Basking spot kept at 100-105 F.",
                "Fed frozen-thawed rodents every 10 days."],
    "small_mammal": ["Fed pellets, hay and vitamin C rich vegetables.", "Lives with a bonded cage mate.",
                     "Large multi-level cage with a running wheel."],
}
PRE_VISIT_NOTES = [
    "Booked by phone the day before.", "Booked online; owner asked for an early slot.", "Walk-in.",
    "Reminder postcard sent; owner called to book.", "Booked at checkout of the previous visit.",
    "Owner requested Dr. {vet}.", "Text reminder confirmed the day before.", "Booked through the online portal.",
]
VISIT_NOTES = [
    "Invoice paid at checkout.", "Estimate reviewed and signed by the owner.", "Reminder sent for the next visit.",
    "Owner asked for a copy of the records by email.", "Paid with the wellness plan.", "Owner left a 5-star review.",
    "Records sent to the boarding facility at the owner's request.", "Owner asked about pet insurance; brochure given.",
    "Discussed weight and diet; measuring cup handed out.", "Owner will call with an update in a few days.",
]

# ---------------------------------------------------------------------------------------------------------------
# Drug names that depend on a dog's size. Keys are used inside medication templates.
# ---------------------------------------------------------------------------------------------------------------
DOG_DRUGS = {  # small (< 25 lb), medium (25-60 lb), large (> 60 lb)
    "carprofen": ("Carprofen 25 mg", "Carprofen 75 mg", "Carprofen 100 mg"),
    "cephalexin": ("Cephalexin 250 mg", "Cephalexin 500 mg", "Cephalexin 750 mg"),
    "clavamox": ("Clavamox 125 mg", "Clavamox 375 mg", "Clavamox 500 mg"),
    "gabapentin": ("Gabapentin 100 mg", "Gabapentin 300 mg", "Gabapentin 600 mg"),
    "metronidazole": ("Metronidazole 250 mg (half tablet)", "Metronidazole 250 mg", "Metronidazole 500 mg"),
    "cerenia": ("Cerenia (maropitant) 16 mg", "Cerenia (maropitant) 60 mg", "Cerenia (maropitant) 160 mg"),
    "apoquel": ("Apoquel 5.4 mg", "Apoquel 16 mg", "Apoquel 16 mg (one and a half tablets)"),
    "heartworm": ("Heartgard Plus (up to 25 lb)", "Heartgard Plus (26-50 lb)", "Heartgard Plus (51-100 lb)"),
    "flea": ("NexGard (10.1-24 lb)", "NexGard (24.1-60 lb)", "NexGard (60.1-121 lb)"),
    "prednisone": ("Prednisone 5 mg", "Prednisone 10 mg", "Prednisone 20 mg"),
    "doxycycline": ("Doxycycline 50 mg", "Doxycycline 100 mg", "Doxycycline 200 mg"),
    "trazodone": ("Trazodone 50 mg", "Trazodone 100 mg", "Trazodone 150 mg"),
    "levothyroxine": ("Levothyroxine 0.2 mg", "Levothyroxine 0.5 mg", "Levothyroxine 0.8 mg"),
    "pimobendan": ("Pimobendan 1.25 mg", "Pimobendan 5 mg", "Pimobendan 10 mg"),
    "simparica": ("Simparica Trio (11.1-22 lb)", "Simparica Trio (44.1-88 lb)", "Simparica Trio (88.1-132 lb)"),
    "galliprant": ("Galliprant 20 mg", "Galliprant 60 mg", "Galliprant 100 mg"),
}


def med(drug, directions, days=None):
    """A medication in a template: drug (a DOG_DRUGS key or a literal name), directions, days (None: ongoing)."""
    return (drug, directions, days)


def tpl(reason, entry_type, presenting, exam, diagnostics, assessment, treatment, follow_up, result, meds=(),
        recheck=None, min_age=0.0, max_age=99.0, procedure=None):
    """One visit template. Text may use {name}, {days}, {weeks}, {n}, {side}, {Side}, {weekday}, {vet}.
    recheck: days until a recheck visit, or None. procedure: text for the pet's procedure list."""
    return {"reason": reason, "entry_type": entry_type, "presenting_concern": presenting, "examination_findings": exam,
            "diagnostic_results": diagnostics, "assessment": assessment, "treatment": treatment,
            "follow_up": follow_up, "result": result, "meds": list(meds), "recheck": recheck, "min_age": min_age,
            "max_age": max_age, "procedure": procedure}


SICK = {
    "dog": [
        tpl("Vomiting and diarrhea", "visit",
            "{name} vomited {n} times overnight and has had soft stool for {days} days. Got into the trash on {weekday}.",
            "About 5% dehydrated. Abdomen soft with mild discomfort on palpation. No foreign body felt.",
            "Fecal flotation and Giardia test negative. PCV/TS normal.", "Acute gastroenteritis (dietary indiscretion).",
            "Subcutaneous fluids 400 mL; maropitant injection; bland diet for 5 days.",
            "Call if vomiting returns or not eating within 48 hours.", "Gastroenteritis; improved after fluids.",
            [med("metronidazole", "One tablet by mouth twice daily for 5 days.", 5),
             med("cerenia", "One tablet by mouth once daily for 3 days.", 3),
             med("Purina Pro Plan EN Gastroenteric", "Feed instead of the usual food for 5 days, then mix back.", 7)]),
        tpl("Ear infection", "visit", "Shaking head and scratching the {side} ear for {days} days.",
            "{Side} ear canal red and swollen with brown waxy discharge; mild odor. Eardrum intact.",
            "Ear cytology: many yeast (Malassezia) and some cocci.", "Otitis externa, {side} ear.",
            "Ears cleaned in clinic; Osurnia applied to the {side} ear.", "Recheck ears in 2 weeks; avoid swimming.",
            "Ear infection; medicated gel applied.", [med("Epi-Otic ear cleaner", "Clean the ears twice weekly.", 30)],
            recheck=14),
        tpl("Limping on a back leg", "visit", "Limping on the {side} hind leg after playing at the park {days} days ago.",
            "Pain on flexion of the {side} stifle; mild effusion. Drawer test negative.",
            "Radiographs: no fracture; mild soft tissue swelling.", "Soft tissue strain, {side} stifle.",
            "Anti-inflammatory and strict rest.", "Leash walks only for 2 weeks; recheck if still limping.",
            "Strain; rest and pain relief.",
            [med("carprofen", "One tablet by mouth twice daily with food for 10 days.", 10)], min_age=1),
        tpl("Hot spot", "visit", "Red, wet patch of skin on the {side} cheek that appeared {days} days ago.",
            "3 cm moist, inflamed area on the {side} cheek; hair matted.", "Skin cytology: cocci and neutrophils.",
            "Acute moist dermatitis (hot spot).", "Area clipped and cleaned with chlorhexidine.",
            "E-collar until healed; recheck if spreading.", "Hot spot cleaned; antibiotics started.",
            [med("cephalexin", "One capsule by mouth twice daily for 10 days.", 10),
             med("prednisone", "One tablet by mouth once daily for 5 days, then every other day for 4 days.", 9)]),
        tpl("Coughing", "visit", "Honking cough for {days} days after a stay at a boarding kennel.",
            "Cough easily triggered by pressing on the trachea. Lungs clear. Temperature 102.6 F.",
            "Chest radiographs: no pneumonia.", "Infectious tracheobronchitis (kennel cough).",
            "Rest; no collar pressure; humidifier at night.",
            "Recheck if the cough lasts more than 2 weeks or if lethargic.", "Kennel cough; antibiotic started.",
            [med("doxycycline", "One tablet by mouth twice daily with food for 10 days.", 10)]),
        tpl("Ate a sock", "visit", "Owner saw {name} swallow a sock about 2 hours ago. Has not vomited yet.",
            "Bright and alert. Abdomen comfortable.", "Radiographs: no obstruction pattern.",
            "Foreign body ingestion, still in the stomach.", "Apomorphine given; sock vomited up in the clinic.",
            "Bland diet for 24 hours; call if vomiting continues.", "Sock recovered after induced vomiting.",
            [med("cerenia", "One tablet by mouth once daily for 2 days.", 2)]),
        tpl("Itchy skin and paws", "visit", "Licking paws and scratching belly for {weeks} weeks; worse every spring.",
            "Red skin between the toes and on the belly; saliva staining on the paws. No fleas seen.",
            "Skin cytology: mild yeast. Flea comb negative.", "Environmental allergies with secondary yeast.",
            "Medicated bath in clinic; chlorhexidine wipes at home.", "Recheck in 4 weeks.",
            "Allergy flare; itch medication started.",
            [med("apoquel", "One tablet by mouth twice daily for 14 days, then once daily.", 30),
             med("Malaseb shampoo", "Bathe twice weekly; leave on 10 minutes before rinsing.", 30)], recheck=28,
            min_age=1),
        tpl("Lump on the side", "visit", "Owner found a soft lump on the {side} side while petting {name}.",
            "4 cm soft, movable mass under the skin on the {side} flank.",
            "Fine-needle aspirate: fat cells only, consistent with a lipoma.", "Lipoma (benign fatty tumor).",
            "No treatment needed; measured and photographed.", "Measure monthly at home; recheck if it grows quickly.",
            "Benign fatty lump.", min_age=6),
        tpl("Cut paw pad", "procedure", "Cut the {side} front paw on glass during a walk.",
            "2 cm laceration on the {side} front central pad.", "None needed.", "Paw pad laceration.",
            "Cleaned and sutured under sedation; bandage placed.", "Bandage change in 3 days; sutures out in 14 days.",
            "Laceration sutured and bandaged.",
            [med("cephalexin", "One capsule by mouth twice daily for 10 days.", 10),
             med("carprofen", "One tablet by mouth twice daily with food for 5 days.", 5)], recheck=14,
            procedure="Paw pad laceration repair"),
        tpl("Porcupine quills", "procedure", "Came back from the woods with quills in the muzzle about an hour ago.",
            "About 30 quills in the muzzle, lips and inside the mouth.", "None needed.", "Porcupine quill injury.",
            "All quills removed under sedation; mouth checked for broken pieces.",
            "Watch for swelling over the next 2 weeks; recheck if a lump appears.", "Quills removed under sedation.",
            [med("carprofen", "One tablet by mouth twice daily with food for 5 days.", 5)],
            procedure="Quill removal under sedation"),
        tpl("Tick bite and lethargy", "visit", "Found a tick on {name} last week; now tired and stiff for {days} days.",
            "Temperature 103.4 F. Mild pain in several joints. Tick bite scab on the neck.",
            "4Dx test: positive for Lyme disease antibodies. CBC: mild low platelets. Urine protein normal.",
            "Lyme disease (Borrelia burgdorferi).", "Antibiotic for 28 days.",
            "Recheck urine protein in 6 months; keep tick prevention year-round.", "Lyme disease; antibiotic started.",
            [med("doxycycline", "One tablet by mouth twice daily with food for 28 days.", 28)], min_age=1),
        tpl("Broken toenail", "visit", "Tore the {side} dewclaw nail running on the deck; bleeding on and off.",
            "{Side} front dewclaw nail fractured at the base.", "None needed.", "Fractured nail.",
            "Broken nail trimmed back under light sedation; bandage placed.", "Remove the bandage in 2 days.",
            "Nail trimmed and bandaged.", [med("carprofen", "One tablet by mouth twice daily with food for 3 days.", 3)]),
        tpl("Anal gland problem", "visit", "Scooting and licking under the tail for {days} days.",
            "Both anal glands full; the {side} gland is thick and painful.", "None needed.", "Anal sac impaction.",
            "Anal glands expressed and flushed.", "Add fiber to the diet; recheck if scooting returns.",
            "Anal glands expressed.", [med("Vetasyl fiber capsules", "One capsule mixed in food daily.", None)]),
    ],
    "cat": [
        tpl("Not using the litter box", "visit", "Straining and peeing outside the box for {days} days.",
            "Bladder small and painful to touch. Not blocked.",
            "Urinalysis: blood and struvite crystals; culture negative.",
            "Feline idiopathic cystitis.", "Pain relief; urinary diet; more water and a second litter box.",
            "Recheck urine in 3 weeks.", "Bladder inflammation; pain relief and diet change.",
            [med("Buprenorphine 0.3 mg/mL", "0.1 mL on the gums every 12 hours for 4 days.", 4),
             med("Gabapentin 50 mg", "One capsule by mouth twice daily for 10 days.", 10),
             med("Hill's c/d Multicare", "Feed only this diet from now on.", None)], recheck=21),
        tpl("Upper respiratory infection", "visit", "Sneezing with eye and nose discharge for {days} days.",
            "Thick discharge from both eyes and the nose. Lungs clear. Temperature 103.1 F.", "None needed.",
            "Upper respiratory infection.", "Antibiotic; steam therapy at home.",
            "Call if not eating for more than a day.", "Respiratory infection; antibiotic started.",
            [med("Doxycycline 10 mg/mL", "1 mL by mouth twice daily, followed by water, for 10 days.", 10)]),
        tpl("Abscess on the tail", "procedure", "Swelling at the base of the tail after a fight with a stray.",
            "Warm, painful swelling that is draining. Temperature 103.6 F.", "None needed.", "Bite wound abscess.",
            "Lanced and flushed under sedation.", "Keep indoors; recheck in 1 week.", "Abscess drained.",
            [med("Clavamox 62.5 mg", "One tablet by mouth twice daily for 10 days.", 10)], recheck=7,
            procedure="Abscess lancing and flush"),
        tpl("Vomiting hairballs", "visit", "Vomiting hairballs {n} times this week.",
            "Coat matted over the lower back. Abdomen comfortable.", "None needed.", "Hairballs from overgrooming.",
            "Mats shaved; hairball gel started.", "Brush daily; recheck if vomiting increases.",
            "Hairballs; brushing and gel.", [med("Laxatone gel", "1 inch by mouth twice weekly.", None)]),
        tpl("Swollen eye", "visit", "{Side} eye squinting and watery for {days} days.",
            "{Side} eye squinting; cornea stains with fluorescein in a small spot.",
            "Fluorescein stain: small superficial corneal ulcer.", "Corneal ulcer, {side} eye.",
            "Antibiotic eye ointment; e-collar.", "Recheck stain in 5-7 days.", "Corneal ulcer; eye ointment started.",
            [med("Neo-Poly-Bac ophthalmic ointment",
                 "Quarter-inch strip in the {side} eye 3 times daily for 7 days.", 7)], recheck=6),
        tpl("Weight loss", "visit", "Owner noticed {name} feels thinner; eating well.",
            "Weight down 1.2 lb since the last visit.",
            "CBC and chemistry normal. T4 normal. Fecal negative.", "Weight loss without a clear cause yet.",
            "Diet changed to a higher-calorie food; weigh in 4 weeks.", "Weight check in 4 weeks.",
            "Weight loss; monitoring.", recheck=28, min_age=7),
        tpl("Ate a string", "visit", "Owner saw {name} chewing yarn; vomited once.",
            "String not seen under the tongue. Abdomen soft.",
            "Radiographs: no obstruction pattern.", "Possible linear foreign body; no obstruction now.",
            "Fluids; anti-nausea injection; monitor at home.", "Come back right away if vomiting continues.",
            "Possible string ingestion; monitoring.",
            [med("Cerenia (maropitant) 16 mg", "Half a tablet by mouth once daily for 3 days.", 3)]),
        tpl("Ringworm", "visit", "Round patches of hair loss on the ears for {weeks} weeks.",
            "Circular hairless crusty patches on both ears.",
            "Wood's lamp positive; fungal culture positive for Microsporum canis.",
            "Dermatophytosis (ringworm).", "Lime sulfur dips twice weekly; clean the house.",
            "Repeat fungal culture in 4 weeks.", "Ringworm; antifungal started.",
            [med("Itraconazole 10 mg/mL",
                 "0.5 mL by mouth once daily, one week on and one week off, for 6 weeks.", 42)], recheck=28),
        tpl("Dental pain", "visit", "Dropping food and chewing on one side for {days} days.",
            "Red gums and a broken upper canine tooth.", "None today.", "Fractured canine tooth.",
            "Pain relief; dental procedure booked.", "Dental extraction scheduled.", "Broken tooth; dental planned.",
            [med("Buprenorphine 0.3 mg/mL", "0.1 mL on the gums every 12 hours for 3 days.", 3)], min_age=3),
    ],
    "rabbit": [
        tpl("Not eating hay", "visit", "Eating less and making smaller droppings since yesterday.",
            "Quiet gut sounds; belly tense.", "Radiographs: gas in the stomach and cecum.", "GI stasis.",
            "Fluids, pain relief and gut motility support.", "Recheck in 2 days.", "GI stasis; treated.",
            [med("Meloxicam 1.5 mg/mL", "0.3 mL by mouth once daily for 5 days.", 5),
             med("Simethicone 20 mg/0.3 mL", "0.3 mL by mouth every 8 hours for 3 days.", 3),
             med("Oxbow Critical Care", "Feed 20 mL by syringe 4 times daily until eating hay.", 5)], recheck=2),
        tpl("Overgrown teeth", "procedure", "Drooling and wet chin for {days} days.", "Sharp spurs on the back teeth.",
            "Skull radiographs: elongated tooth roots.", "Molar spurs.", "Teeth trimmed under sedation.",
            "Recheck teeth in 3 months.", "Teeth trimmed.",
            [med("Meloxicam 1.5 mg/mL", "0.3 mL by mouth once daily for 3 days.", 3)], min_age=2,
            procedure="Molar trim under sedation"),
        tpl("Head tilt", "visit", "Head tilted to the {side} since this morning; rolling when picked up.",
            "Head tilt to the {side}; eyes flicking side to side.", "E. cuniculi blood test positive.",
            "Vestibular disease, likely E. cuniculi.", "Antiparasitic and anti-inflammatory.",
            "Pad the enclosure; recheck in 1 week.", "Head tilt; treatment started.",
            [med("Panacur (fenbendazole) 100 mg/mL", "0.4 mL by mouth once daily for 28 days.", 28)], recheck=7),
        tpl("Sore hocks", "visit", "Pink, bald spots on the back feet.", "Ulcerated pressure sores on both hocks.",
            "None needed.", "Pododermatitis.", "Bandaged; softer flooring advised.", "Recheck in 2 weeks.",
            "Sore hocks; bandaged.",
            [med("Silver sulfadiazine 1% cream", "Thin layer on both hocks twice daily.", 14)]),
    ],
    "bird": [
        tpl("Feather plucking", "visit", "Pulling out chest feathers for {weeks} weeks.",
            "Bare patches on the chest; skin healthy.",
            "Bloodwork normal.", "Behavioral feather plucking.", "Enrichment plan; more foraging toys.",
            "Recheck in 6 weeks.", "Behavioral; enrichment plan given.", recheck=42),
        tpl("Sneezing and tail bobbing", "visit", "Sneezing and bobbing the tail when breathing for {days} days.",
            "Nasal discharge; increased breathing effort.", "Choanal swab: bacterial growth.",
            "Upper respiratory infection.", "Antibiotic and humidified cage.", "Recheck in 10 days.",
            "Respiratory infection; antibiotic started.",
            [med("Baytril (enrofloxacin) 22.7 mg/mL", "0.05 mL by mouth twice daily for 10 days.", 10)], recheck=10),
        tpl("Overgrown beak", "procedure", "Beak looks long and {name} has trouble cracking seeds.",
            "Upper beak overgrown about 3 mm.", "None needed.", "Beak overgrowth.", "Beak trimmed and shaped.",
            "Add cuttlebone and mineral block; recheck in 3 months.", "Beak trimmed.", procedure="Beak trim"),
        tpl("Broken blood feather", "visit", "Bleeding from a wing after a fall off the perch.",
            "Broken blood feather on the {side} wing.", "None needed.", "Broken blood feather.",
            "Feather pulled and bleeding stopped.", "Keep the cage quiet for 2 days.", "Blood feather removed."),
    ],
    "reptile": [
        tpl("Stuck shed", "visit", "Old skin stuck on the toes and tail for {weeks} weeks.",
            "Retained shed on toes and tail tip; mild swelling of one toe.", "None needed.",
            "Dysecdysis from low humidity.", "Soaks and gentle removal of retained shed.",
            "Raise humidity; recheck in 3 weeks.", "Retained shed removed.",
            [med("Silver sulfadiazine 1% cream", "Thin layer on the swollen toe twice daily for 7 days.", 7)]),
        tpl("Not eating", "visit", "Refusing food for {weeks} weeks.", "Thin; otherwise alert.",
            "Fecal exam: pinworms.", "Intestinal parasites.", "Dewormer started.", "Repeat fecal in 3 weeks.",
            "Parasites; dewormer started.",
            [med("Panacur (fenbendazole) 100 mg/mL", "0.1 mL by mouth once daily for 5 days.", 5)], recheck=21),
        tpl("Mouth rot", "visit", "Swelling and cheesy material along the gums.", "Red gums with yellow plaques.",
            "Culture: Pseudomonas.", "Infectious stomatitis.",
            "Mouth cleaned with dilute chlorhexidine; injectable antibiotic.",
            "Raise enclosure temperature; recheck in 10 days.", "Mouth infection; treatment started.",
            [med("Ceftazidime 280 mg/mL", "Injection every 72 hours for 5 doses (given at the clinic).", 15)],
            recheck=10),
        tpl("Swollen eyes", "visit", "Eyes swollen shut for {days} days.", "Both eyelids swollen.",
            "None needed.", "Hypovitaminosis A.", "Vitamin A injection; diet changed.", "Recheck in 2 weeks.",
            "Vitamin deficiency; supplement given."),
    ],
    "small_mammal": [
        tpl("Wheezing and crusty eyes", "visit", "Wheezing and crust around both eyes for {days} days.",
            "Crackles in both lungs; eye discharge.", "None needed.", "Respiratory infection.",
            "Antibiotic; keep warm.", "Recheck in 1 week.", "Respiratory infection; antibiotic started.",
            [med("Baytril (enrofloxacin) 22.7 mg/mL", "0.2 mL by mouth twice daily for 10 days.", 10)], recheck=7),
        tpl("Overgrown teeth", "procedure", "Dropping food and losing weight.",
            "Overgrown front teeth; weight down 10%.",
            "None needed.", "Incisor overgrowth.", "Teeth trimmed under sedation.", "Recheck teeth in 6 weeks.",
            "Teeth trimmed.", [med("Meloxicam 0.5 mg/mL", "0.1 mL by mouth once daily for 3 days.", 3)],
            procedure="Incisor trim under sedation"),
        tpl("Hair loss and itching", "visit", "Scratching and losing hair on the back for {weeks} weeks.",
            "Patchy hair loss and flaky skin on the back.", "Skin scrape: mites.", "Mange mites.",
            "Antiparasitic treatment; cage cleaned.", "Repeat treatment in 2 weeks.", "Mites; treatment started.",
            [med("Revolution (selamectin)", "Topical dose repeated in 2 weeks.", 14)]),
        tpl("Lump on the belly", "visit", "Owner found a lump on the belly.",
            "1.5 cm firm mass on the {side} side of the belly.",
            "Fine-needle aspirate: mammary tissue; suspect benign mammary tumor.", "Mammary mass.",
            "Surgical removal discussed; owner will consider.", "Recheck size in 1 month.",
            "Mammary lump; monitoring."),
    ],
}

# Long-term conditions: name, youngest age, med (drug, directions) or None, diagnosis visit, recheck visit text.
CONDITIONS = {
    "dog": [
        {"name": "Osteoarthritis", "min_age": 7, "med": ("galliprant", "One tablet by mouth once daily with food."),
         "diag": tpl("Stiff and slow to get up", "visit",
                     "Slow to get up in the morning and reluctant on stairs for {weeks} weeks.",
                     "Reduced range of motion in both hips; muscle loss over the hind legs.",
                     "Hip and stifle radiographs: moderate degenerative joint disease.", "Osteoarthritis of both hips.",
                     "Pain management, weight control and joint supplement.", "Recheck in 4 weeks, then every 6 months.",
                     "Arthritis; pain relief started.",
                     [med("Dasuquin with MSM", "One chew by mouth daily.", None)]),
         "recheck": ("Arthritis recheck", "Mobility improved on medication; owner reports more energy.",
                     "Chemistry: kidney and liver values normal on medication.")},
        {"name": "Hypothyroidism", "min_age": 5, "med": ("levothyroxine", "One tablet by mouth twice daily."),
         "diag": tpl("Weight gain and tiredness", "visit",
                     "Gaining weight and sleeping more for {weeks} months; coat thinning.",
                     "Overweight; dull coat with thinning on the tail.",
                     "Total T4 low (0.6 ug/dL); free T4 low; TSH high.",
                     "Hypothyroidism.", "Thyroid supplement started.", "Recheck T4 in 6 weeks.",
                     "Low thyroid; supplement started."),
         "recheck": ("Thyroid recheck", "Coat improved; weight down since starting medication.",
                     "Post-pill T4 within the target range.")},
        {"name": "Atopic dermatitis", "min_age": 1, "med": ("apoquel", "One tablet by mouth once daily."),
         "diag": tpl("Chronic itching", "visit", "Itchy all year for {weeks} months; licking paws and rubbing face.",
                     "Red skin on the paws, armpits and belly; ears red.",
                     "Skin cytology: mild yeast. Food trial done last year without change.",
                     "Atopic dermatitis.", "Long-term itch control and medicated baths.", "Recheck every 6 months.",
                     "Skin allergies; long-term plan started."),
         "recheck": ("Allergy recheck", "Skin much calmer; occasional paw licking.", "Skin cytology clean.")},
        {"name": "Diabetes mellitus", "min_age": 7,
         "med": ("Vetsulin insulin 40 U/mL", "Units as directed under the skin every 12 hours after meals."),
         "diag": tpl("Drinking and peeing a lot", "visit",
                     "Drinking and urinating much more for {weeks} weeks; losing weight.",
                     "Thin; cloudy lenses starting in both eyes.",
                     "Blood glucose 465 mg/dL; urine glucose 4+; fructosamine high.",
                     "Diabetes mellitus.", "Insulin started; owner taught injections.", "Glucose curve in 1 week.",
                     "Diabetes; insulin started.",
                     [med("Hill's w/d", "Feed twice daily at the same times as insulin.", None)]),
         "recheck": ("Diabetes recheck", "Drinking less; weight stable.",
                     "Glucose curve: nadir 120 mg/dL; fructosamine improved.")},
        {"name": "Myxomatous mitral valve disease", "min_age": 8,
         "med": ("pimobendan", "One tablet by mouth twice daily, one hour before meals."),
         "diag": tpl("Heart murmur", "visit", "Murmur heard at the last exam; owner notes a soft cough at night.",
                     "Grade IV/VI left apical systolic murmur.",
                     "Echocardiogram: enlarged left atrium. Chest radiographs: mild heart enlargement.",
                     "Mitral valve disease, stage B2.", "Heart medication started.",
                     "Recheck radiographs every 6 months; count resting breaths at home.",
                     "Heart valve disease; medication started."),
         "recheck": ("Heart recheck", "Resting breathing rate at home under 30; no cough.",
                     "Chest radiographs stable.")},
    ],
    "cat": [
        {"name": "Chronic kidney disease", "min_age": 10, "med": ("Benazepril 2.5 mg", "Half a tablet by mouth once daily."),
         "diag": tpl("Drinking more", "visit", "Drinking more water and losing weight for {weeks} weeks.",
                     "Thin; small, firm kidneys.", "Creatinine 2.6 mg/dL; SDMA 22; urine specific gravity 1.018.",
                     "Chronic kidney disease, IRIS stage 2.", "Kidney diet; fluids at home discussed.",
                     "Recheck bloodwork in 3 months.", "Kidney disease; diet change.",
                     [med("Hill's k/d", "Feed only this diet.", None)]),
         "recheck": ("Kidney recheck", "Eating well; weight stable.", "Creatinine stable; blood pressure 145 mmHg.")},
        {"name": "Hyperthyroidism", "min_age": 10, "med": ("Methimazole 2.5 mg", "One tablet by mouth twice daily."),
         "diag": tpl("Weight loss with a big appetite", "visit",
                     "Always hungry but losing weight for {weeks} weeks; vomiting sometimes.",
                     "Thin; enlarged thyroid gland felt on the left; heart rate 240.", "Total T4 7.8 ug/dL (high).",
                     "Hyperthyroidism.", "Medication started; radioiodine discussed.", "Recheck T4 in 3 weeks.",
                     "Overactive thyroid; medication started."),
         "recheck": ("Thyroid recheck", "Weight up; calmer at home.", "T4 within the normal range; kidney values stable.")},
        {"name": "Feline asthma", "min_age": 2,
         "med": ("Fluticasone inhaler 110 mcg", "One puff through the spacer twice daily."),
         "diag": tpl("Coughing fits", "visit", "Coughing fits with the neck stretched out for {weeks} weeks.",
                     "Wheezes on both sides of the chest.",
                     "Chest radiographs: bronchial pattern. Heartworm test negative.",
                     "Feline asthma.", "Inhaled steroid with a spacer; owner taught to use it.", "Recheck in 4 weeks.",
                     "Asthma; inhaler started.",
                     [med("Albuterol inhaler 90 mcg", "One puff through the spacer as needed for coughing fits.", None)]),
         "recheck": ("Asthma recheck", "Coughing rarely now.", "Lungs clear today.")},
        {"name": "Diabetes mellitus", "min_age": 8,
         "med": ("Glargine insulin 100 U/mL", "2 units under the skin every 12 hours with meals."),
         "diag": tpl("Drinking and peeing a lot", "visit",
                     "Urinating huge clumps and drinking a lot for {weeks} weeks.",
                     "Overweight; walks flat on the back feet.", "Blood glucose 412 mg/dL; urine glucose 4+.",
                     "Diabetes mellitus.", "Insulin and a low-carbohydrate diet.", "Glucose curve in 1 week.",
                     "Diabetes; insulin started.",
                     [med("Purina DM", "Feed only this canned diet.", None)]),
         "recheck": ("Diabetes recheck", "Drinking less; litter clumps smaller.", "Fructosamine improved.")},
    ],
    "rabbit": [{"name": "Dental malocclusion", "min_age": 2, "med": None,
                "diag": tpl("Drooling", "visit", "Drooling and picking at food.", "Molar spurs on both sides.",
                            "Skull radiographs: elongated tooth roots.", "Dental malocclusion.",
                            "Teeth trimmed under sedation.", "Trim every 3 months.", "Dental disease; regular trims."),
                "recheck": ("Dental trim", "Spurs regrown.", "None needed.")}],
    "bird": [{"name": "Chronic egg laying", "min_age": 1,
              "med": ("Calcium supplement drops", "5 drops in the water bowl daily."),
              "diag": tpl("Laying many eggs", "visit", "Laying eggs every few days for {weeks} weeks.",
                          "Thin keel; vent normal.", "Calcium low-normal.", "Chronic egg laying.",
                          "Light cycle and nest changes; calcium supplement.", "Recheck in 6 weeks.",
                          "Chronic laying; plan given."),
              "recheck": ("Egg laying recheck", "Laying less often.", "Calcium normal.")}],
    "reptile": [{"name": "Metabolic bone disease", "min_age": 1,
                 "med": ("Calcium glubionate", "0.5 mL by mouth once daily."),
                 "diag": tpl("Soft jaw and weak legs", "visit", "Trouble climbing and a soft jaw for {weeks} weeks.",
                             "Rubbery jaw; swollen back legs.", "Radiographs: thin bones.", "Metabolic bone disease.",
                             "Calcium and a new UVB bulb.", "Recheck in 6 weeks.", "Bone disease; calcium started."),
                 "recheck": ("Bone disease recheck", "Climbing better.", "Radiographs: bone density improved.")}],
    "small_mammal": [{"name": "Dental disease", "min_age": 2, "med": None,
                      "diag": tpl("Drooling and weight loss", "visit", "Drooling and losing weight.",
                                  "Overgrown cheek teeth.", "Skull radiographs: elongated roots.", "Dental disease.",
                                  "Teeth trimmed under sedation.", "Trim every 6 weeks.",
                                  "Dental disease; regular trims."),
                      "recheck": ("Dental trim", "Teeth regrown.", "None needed.")}],
}
CONDITION_PROCEDURES = {"Dental malocclusion": "Molar trim under sedation",
                        "Dental disease": "Cheek teeth trim under sedation"}
ALLERGIES = {
    "dog": ["Chicken", "Beef", "Flea saliva", "Grass pollen", "Dust mites", "Ragweed", "Wheat", "Bee stings"],
    "cat": ["Fish", "Flea saliva", "Dairy", "Chicken", "Wool"],
    "rabbit": ["Amoxicillin", "Cedar bedding"],
    "bird": ["Scented candles (breathing trouble)", "Doxycycline"],
    "reptile": ["Ivermectin", "Pine bedding"],
    "small_mammal": ["Penicillin", "Cedar bedding"],
}
DRUG_ALLERGIES = ["Penicillin", "Sulfa drugs", "Cephalexin", "Tramadol", "Vaccine reaction (facial swelling)",
                  "Acepromazine", "Chlorhexidine (skin redness)"]
EXAM_EXTRAS = {
    "dog": ["Mild tartar on the upper premolars.", "Nails overgrown; trimmed.", "Mild wax in both ears.",
            "Dry, flaky skin over the back.", "Slight stiffness in the hips when rising.", "A few fleas found; treated.",
            "Small skin tag on the left elbow.", "Mild redness between the toes."],
    "cat": ["Mild tartar.", "Overgrown claws; trimmed.", "Mild gingivitis around the back teeth.",
            "Matted fur over the lower back.", "Ear mites seen; treated.", "Slightly overweight."],
    "rabbit": ["Nails trimmed.", "Mild molar spurs.", "Fur slightly dull."],
    "bird": ["Nails trimmed.", "Beak slightly long.", "Mild feather stress bars."],
    "reptile": ["Retained shed on one toe.", "Mild weight gain since the last visit."],
    "small_mammal": ["Nails trimmed.", "Front teeth slightly long.", "Mild hair thinning on the flanks."],
}


def size_index(weight):
    return 0 if weight < 25 else 1 if weight <= 60 else 2


class Phones:
    """Fictional numbers (555-0100 to 555-0199) in many area codes, each handed out once."""

    def __init__(self, rng):
        self.free = {area: [f"+1{area}55501{n:02d}" for n in rng.sample(range(100), 100)]
                     for area in MICHIGAN_AREAS + AWAY_AREAS}

    def take(self, areas):
        for area in list(areas) + MICHIGAN_AREAS + AWAY_AREAS:
            if self.free[area]:
                return self.free[area].pop()
        raise CommandError("Ran out of fictional phone numbers.")


def preview_accounts():
    """Every account made by this command, now or by the older version; seed_demo's accounts are never included."""
    return (get_user_model().objects
            .filter(Q(username__startswith=USERNAME_PREFIX) | Q(username__startswith=OLD_USERNAME_PREFIX),
                    email__endswith=f"@{EMAIL_DOMAIN}")
            .exclude(username__in=SEED_DEMO_USERNAMES))


def sign_in_name(first):
    return f"{USERNAME_PREFIX}{first.lower()}"


class Command(BaseCommand):
    help = ("Add fictional preview data (8 clinics, 30 vets, 11 front-desk staff, 800 customers with 1-3 pets each "
            "and whole-life histories), or remove it with --remove --settings=vert.settings_owner.")

    def add_arguments(self, parser):
        parser.add_argument("--remove", action="store_true", help="Remove all preview data (owner settings only).")
        parser.add_argument("--password", help="Password for every preview sign-in. Asked for when left out.")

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
        usernames = [sign_in_name(first) for clinic in CLINICS
                     for first, _ in clinic["vets"] + clinic["staff"] + [clinic["portal"]]]
        if len(set(usernames)) != len(usernames) or SEED_DEMO_USERNAMES & set(usernames):
            raise CommandError("Two preview sign-ins would share a name; change a first name in CLINICS.")
        if (preview_accounts().exists() or Clinic.objects.filter(name__in=names).exists()
                or get_user_model().objects.filter(username__in=usernames).exists()):
            raise CommandError("Preview data is already here. Remove it first: "
                               "python manage.py seed_preview --remove --settings=vert.settings_owner")
        password = password or self.ask_password()
        try:
            validate_password(password)
        except ValidationError as error:
            raise CommandError(" ".join(error.messages)) from None

        self.rng = random.Random(SEED)
        self.today = timezone.localdate()
        self.phones = Phones(self.rng)
        self.chip_count = 0
        self.pet_looks = set()
        self.counts ={"owners": 0, "pets": 0, "visits": 0, "medications": 0}
        self.sign_ins = []
        with transaction.atomic():  # all or nothing
            for number, clinic_data in enumerate(CLINICS, start=1):
                self.add_clinic(clinic_data, password)
                self.stdout.write(f"  {number}/{len(CLINICS)} {clinic_data['name']} added")
        self.report()

    def add_clinic(self, data, password):
        rng = self.rng
        clinic = Clinic(name=data["name"], phone=self.phones.take(data["areas"]),
                        address=f"{rng.randint(100, 4999)} {data['streets'][0]}, {data['city']}, MI {data['zip']}")
        clinic.full_clean()
        clinic.save()
        joined = self.today - timedelta(days=(HISTORY_YEARS + 1) * 365)
        vets = [self.add_account(first, last, Profile.Role.VETERINARIAN, clinic, password, joined)
                for first, last in data["vets"]]
        staff = [self.add_account(first, last, Profile.Role.CLINIC_STAFF, clinic, password, joined)
                 for first, last in data["staff"]]
        self.clinic_ctx = {"data": data, "clinic": clinic, "vets": vets, "staff": staff, "pets": []}

        # 100 customers: singles and couples who share their pets. The first household holds the portal customer.
        used_names = set()
        remaining = CUSTOMERS_PER_CLINIC
        first_household = True
        while remaining:
            couple = remaining >= 2 and rng.random() < 0.3
            people = [data["portal"]] if first_household else []
            while len(people) < (2 if couple else 1):
                first, last = rng.choice(FIRST_NAMES), rng.choice(LAST_NAMES)
                if people and rng.random() < 0.7:
                    last = people[0][1]
                if (first, last) not in used_names and all(first != person[0] for person in people):
                    people.append((first, last))
            used_names.update(people)
            self.add_household(people, password if first_household else None)
            remaining -= len(people)
            first_household = False

        self.add_todays_visits()

    def add_account(self, first, last, role, clinic, password, joined):
        account = get_user_model().objects.create_user(
            sign_in_name(first), email=f"{first}.{last}@{EMAIL_DOMAIN}".lower(),
            password=password, first_name=first, last_name=last)
        profile = account.profile  # made by the post_save signal
        profile.role, profile.clinic = role, clinic
        profile.approved_at = timezone.make_aware(datetime.combine(joined, time(9)))
        profile.save()
        self.sign_ins.append((account.username, f"{first} {last}", role, clinic.name))
        return account

    def add_household(self, people, portal_password):
        rng, ctx = self.rng, self.clinic_ctx
        data, clinic = ctx["data"], ctx["clinic"]
        vet = rng.choice(ctx["vets"])
        desk = rng.choice(ctx["staff"])
        street = f"{rng.randint(100, 9899)} {rng.choice(data['streets'])}"
        if rng.random() < 0.15:
            street += f", {rng.choice(APARTMENTS)}"
        address = f"{street}, {data['city']}, MI {data['zip']}"
        owners = []
        for index, (first, last) in enumerate(people):
            user = None
            if portal_password and index == 0:
                user = get_user_model().objects.create_user(
                    sign_in_name(first), email=f"{first}.{last}@{EMAIL_DOMAIN}".lower(),
                    password=portal_password, first_name=first, last_name=last)
                profile = user.profile
                profile.role = Profile.Role.PET_OWNER
                profile.approved_at = timezone.now() - timedelta(days=30)
                profile.save()
                self.sign_ins.append((user.username, f"{first} {last}", Profile.Role.PET_OWNER, clinic.name))
            if index == 1:  # partners are each other's emergency contact
                contact, contact_phone = f"{people[0][0]} {people[0][1]} (partner)", owners[0].phone
            else:
                contact = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)} ({rng.choice(RELATIONS)})"
                contact_phone = self.phones.take(rng.sample(AWAY_AREAS, 3) if rng.random() < 0.4 else data["areas"])
            note = rng.choice(OWNER_NOTES).format(vet=vet.last_name)
            owners.append(services.create_owner(
                actor=desk, clinic=clinic, user=user, first_name=first, last_name=last,
                phone=self.phones.take(data["areas"]), email=f"{first}.{last}@{EMAIL_DOMAIN}".lower(),
                address=address, emergency_contact_name=contact, emergency_contact_phone=contact_phone,
                notes=f"{note} Primary veterinarian: Dr. {vet.last_name}."))
            self.counts["owners"] += 1
        if len(owners) == 2:
            services.update_owner(owners[0], actor=desk,
                                  emergency_contact_name=f"{people[1][0]} {people[1][1]} (partner)",
                                  emergency_contact_phone=owners[1].phone)
        pet_names = set()
        for _ in range(rng.choices([1, 2, 3], weights=[50, 35, 15])[0]):
            self.add_pet(owners, vet, desk, pet_names)

    # ---- one pet and its whole history ----

    def add_pet(self, owners, primary_vet, desk, pet_names):
        rng, ctx = self.rng, self.clinic_ctx
        species = rng.choices(list(SPECIES), weights=[s["share"] for s in SPECIES.values()])[0]
        breed, (low, high), lifespan, colors = rng.choice(SPECIES[species]["breeds"])
        pool = DOG_NAMES if species == "dog" else CAT_NAMES if species == "cat" else EXOTIC_NAMES[species]
        color = rng.choice(colors)
        for _ in range(50):  # no two pets anywhere share a name, breed and color
            name = rng.choice([n for n in pool if n not in pet_names])
            if (name, breed, color) not in self.pet_looks:
                break
            color = rng.choice(colors)
        self.pet_looks.add((name, breed, color))
        pet_names.add(name)
        age_years = rng.uniform(0.3, lifespan * 0.92)
        born = self.today - timedelta(days=int(age_years * 365.25))
        adult_weight = rng.uniform(low, high)
        sex = rng.choice(["male", "female"])  # birds DNA-sexed, reptiles sexed at their first visit

        # How the pet came to the family, and so when its history here starts.
        rescued = rng.random() < (0.35 if species in ("dog", "cat") else 0.15)
        if species in ("dog", "cat") and not rescued:
            arrived = born + timedelta(days=rng.randint(56, 84))
        else:
            arrived = born + timedelta(days=rng.randint(60, max(61, int((self.today - born).days * 0.6))))
        arrived = min(arrived, self.today - timedelta(days=3))
        care_start = max(arrived, self.today - timedelta(days=HISTORY_YEARS * 365))

        fixed = False
        if species in ("dog", "cat") and age_years > 0.6:
            fixed = rng.random() < 0.88
        elif species == "rabbit" and age_years > 0.6:
            fixed = rng.random() < 0.5
        elif breed == "Ferret":
            fixed = True
        fixed_on = None
        if fixed:
            surgery_day = born + timedelta(days=rng.randint(170, 220))
            if care_start <= surgery_day < self.today - timedelta(days=1):
                fixed_on = surgery_day
        reproductive = ("neutered" if sex == "male" else "spayed") if fixed else "intact"

        age_only = rescued and rng.random() < 0.12  # a stray with an unknown birthday: only an estimated age
        chipped = rng.random() < SPECIES[species]["chip"]
        if chipped:
            self.chip_count += 1
        notes = rng.choice(PET_TEMPERAMENT[species])
        if rng.random() < 0.7:
            notes += " " + rng.choice(PET_CARE_NOTES[species])
        if rescued:
            notes += " Adopted from a rescue; early history unknown." if species == "dog" else " Came from a shelter."
        fields = dict(
            breed=breed, sex=sex, reproductive_status=reproductive,
            weight_lbs=self.weight(adult_weight, born, self.today), color_markings=color,
            microchip_status="yes" if chipped else "no",  # scanned at the first visit
            microchip_id=f"PRV{rng.randrange(10 ** 8):08d}{self.chip_count:04d}" if chipped else None, notes=notes,
        )
        if species == "dog":
            fields["adopted"] = rescued
        if age_only:
            years = max(1, round(age_years))
            fields["age"] = f"About {years} year{'s' if years != 1 else ''} (estimated when found)"
            date_of_birth = None
        else:
            date_of_birth = born
            fields["is_birth_date_estimated"] = rescued
        pet = services.create_pet(primary_owner=owners[0], actor=desk, name=name, species=species,
                                  date_of_birth=date_of_birth, clinic=ctx["clinic"], **fields)
        for owner in owners[1:]:
            services.link_owner(pet, owner, actor=desk)
        self.counts["pets"] += 1

        info = {"pet": pet, "species": species, "breed": breed, "born": born, "adult": adult_weight, "sex": sex,
                "owners": owners, "vet": primary_vet, "desk": desk, "lyme": rng.random() < 0.6,
                "outdoor": rng.random() < 0.3, "procedures": []}
        self.history(info, care_start, fixed_on, rescued)
        ctx["pets"].append(info)

    def weight(self, adult, born, day):
        """Weight on a day: growing until about 10 months, then the adult weight with a gentle yearly drift."""
        age = max((day - born).days / 365.25, 0.05)
        growth = min(1.0, 0.12 + 0.88 * min(age / 0.85, 1.0))
        drift = 1 + 0.06 * (((born.toordinal() * 31 + day.year * 7) % 200) / 100 - 1)
        if age > 10:
            drift -= 0.04
        return Decimal(f"{max(adult * growth * drift, 0.05):.2f}")

    def history(self, info, care_start, fixed_on, rescued):
        rng = self.rng
        species, born = info["species"], info["born"]
        last_day = self.today - timedelta(days=1)
        events = []  # (day, kind, extra)

        def age_on(day):
            return (day - born).days / 365.25

        # First visits: the puppy or kitten series, or a new-patient exam.
        if species in ("dog", "cat") and age_on(care_start) < 0.3:
            for weeks in (9, 13, 17):
                day = born + timedelta(weeks=weeks, days=rng.randint(-3, 3))
                if care_start <= day <= last_day:
                    events.append((day, "juvenile", weeks))
        else:
            events.append((care_start, "new_patient", rescued))
        if fixed_on:
            events.append((fixed_on, "spay_neuter", None))

        # Yearly wellness exams (every 6 months for some seniors).
        senior_age = {"dog": 7, "cat": 10}.get(species, 99)
        day = max(care_start + timedelta(days=330), born + timedelta(days=365))
        while day <= last_day:
            events.append((day, "wellness", None))
            step = 182 if age_on(day) >= senior_age and rng.random() < 0.6 else 365
            day += timedelta(days=step + rng.randint(-20, 25))

        # Dental cleanings for adult dogs and cats.
        if species in ("dog", "cat"):
            day = max(care_start, born + timedelta(days=3 * 365))
            while day <= last_day:
                if rng.random() < 0.35:
                    events.append((day + timedelta(days=rng.randint(20, 60)), "dental", None))
                day += timedelta(days=365)

        # Sick visits, some with a recheck.
        span = max((last_day - care_start).days, 1)
        rate = {"dog": 0.6, "cat": 0.45}.get(species, 0.35)
        for _ in range(self.poisson(span / 365.25 * rate)):
            day = care_start + timedelta(days=rng.randrange(span))
            options = [t for t in SICK[species] if t["min_age"] <= age_on(day) <= t["max_age"]]
            if options:
                template = rng.choice(options)
                events.append((day, "sick", template))
                if template["recheck"] and day + timedelta(days=template["recheck"]) <= last_day and rng.random() < 0.75:
                    events.append((day + timedelta(days=template["recheck"]), "recheck", template))

        # A long-term condition for some older pets, found at a visit and then rechecked.
        condition = None
        possible = [c for c in CONDITIONS[species] if age_on(last_day) >= c["min_age"] + 0.5]
        if species == "bird":
            possible = [c for c in possible if info["sex"] == "female"]
        if possible and rng.random() < 0.3:
            candidate = rng.choice(possible)
            earliest = max(care_start, born + timedelta(days=int(candidate["min_age"] * 365.25)))
            if earliest < last_day - timedelta(days=20):
                condition = candidate
                found = earliest + timedelta(days=rng.randrange((last_day - timedelta(days=20) - earliest).days))
                events.append((found, "condition", condition))
                day = found + timedelta(days=rng.randint(21, 42))
                while day <= last_day:
                    events.append((day, "condition_recheck", condition))
                    day += timedelta(days=rng.randint(90, 180))

        # At most one visit a day, in date order.
        events.sort(key=lambda event: (event[0], event[1] != "condition"))
        taken, ordered = set(), []
        for day, kind, extra in events:
            while day in taken:
                day += timedelta(days=1)
            if day > last_day:
                continue
            taken.add(day)
            ordered.append((day, kind, extra))

        wellness_index, last_wellness = 0, None
        for day, kind, extra in ordered:
            if kind == "wellness":
                wellness_index += 1
            if kind in ("wellness", "new_patient"):
                last_wellness = day
            self.completed_visit(info, day, kind, extra, wellness_index)

        # Ongoing preventives, prescribed at the first visit.
        first_visit = info.get("first_visit")
        if first_visit is not None:
            for drug, directions in self.preventives(info):
                self.add_medication(info, first_visit, drug, directions, first_visit.occurred_at.date(), None)

        # Allergies, the long-term condition and the procedure list.
        pet = info["pet"]
        if rng.random() < 0.25:
            allergies = rng.sample(ALLERGIES[species], 1) + (rng.sample(DRUG_ALLERGIES, 1) if rng.random() < 0.4 else [])
            services.set_health(pet, "allergy", "recorded", allergies, actor=info["vet"])
        else:
            services.set_health(pet, "allergy", "absent", actor=info["vet"])
        if condition:
            services.set_health(pet, "chronic_condition", "recorded", [condition["name"]], actor=info["vet"])
        else:
            services.set_health(pet, "chronic_condition", "absent", actor=info["vet"])
        if info["procedures"]:
            text = "\n".join(f"{day:%b %d, %Y}: {what}" for day, what in info["procedures"])
            services.update_pet(pet, actor=info["vet"], procedures=text, procedures_state="recorded")
        else:
            services.update_pet(pet, actor=info["vet"], procedures_state="absent")

        # What comes next: the next wellness exam or a condition recheck, and now and then a past cancellation.
        due = (last_wellness + timedelta(days=365)) if last_wellness else self.today + timedelta(days=rng.randint(5, 60))
        if self.today < due <= self.today + timedelta(days=75):
            self.planned_visit(info, due, "scheduled", "Annual wellness exam", "checkup")
        elif condition and rng.random() < 0.5:
            self.planned_visit(info, self.today + timedelta(days=rng.randint(3, 60)), "scheduled",
                               condition["recheck"][0], "checkup")
        if rng.random() < 0.06:
            self.planned_visit(info, self.today - timedelta(days=rng.randint(5, 200)), "cancelled",
                               rng.choice(["Nail trim", "Vaccine booster", "Recheck"]), "visit",
                               notes="Owner cancelled the day before; will rebook.")

    def poisson(self, mean):
        count, threshold, product = 0, pow(2.718281828, -mean), self.rng.random()
        while product > threshold:
            count += 1
            product *= self.rng.random()
        return count

    def preventives(self, info):
        species, weight = info["species"], float(info["pet"].weight_lbs)
        if species == "dog":
            if self.rng.random() < 0.5:
                return [(self.drug(info, "simparica"), "One chewable by mouth monthly (heartworm, flea and tick).")]
            return [(self.drug(info, "heartworm"), "One chewable by mouth on the first of each month."),
                    (self.drug(info, "flea"), "One chewable by mouth monthly for fleas and ticks.")]
        if species == "cat":
            return [("Revolution Plus (5.6-11 lb)" if weight <= 11 else "Revolution Plus (11.1-22 lb)",
                     "Apply one tube to the skin at the back of the neck monthly.")]
        if species == "small_mammal" and info["breed"].startswith("Guinea"):
            return [("Vitamin C 50 mg/mL", "0.5 mL by mouth once daily.")]
        if species == "reptile":
            return [("Calcium with D3 powder", "Dust feeder insects or food 3 times a week.")]
        if species == "bird":
            return [("Avian multivitamin drops", "2 drops in fresh water daily.")]
        if species == "rabbit":
            return [("Oxbow Critical Care (as needed)", "Feed 20 mL by syringe 3 times daily on days of low appetite.")]
        return [("Pellet diet with fresh hay", "Fresh food and water daily; weigh weekly at home.")]

    def drug(self, info, key):
        if key in DOG_DRUGS:
            return DOG_DRUGS[key][size_index(float(info["pet"].weight_lbs))]
        return key

    # ---- visit text ----

    def vitals(self, info, day):
        rng, species = self.rng, info["species"]
        weight = self.weight(info["adult"], info["born"], day)
        if species == "dog":
            heart = rng.randint(*((100, 140) if weight < 25 else (80, 120) if weight <= 60 else (70, 100)))
            return (f"Weight {weight} lb. T {rng.uniform(100.6, 102.4):.1f} F, HR {heart}, RR {rng.randint(16, 30)}. "
                    f"BCS {rng.choices([4, 5, 6, 7], weights=[2, 5, 3, 2])[0]}/9. Mucous membranes pink, CRT < 2 s.")
        if species == "cat":
            return (f"Weight {weight} lb. T {rng.uniform(100.8, 102.4):.1f} F, HR {rng.randint(160, 220)}, "
                    f"RR {rng.randint(20, 36)}. BCS {rng.choices([4, 5, 6, 7], weights=[2, 5, 3, 2])[0]}/9.")
        grams = int(float(weight) * 453.6)
        if species in ("bird", "reptile"):
            return f"Weight {grams} g ({weight} lb). Bright and responsive."
        return f"Weight {grams} g. T {rng.uniform(100.5, 103):.1f} F. Heart rate {rng.randint(180, 300)}."

    def text_context(self, info, vet):
        rng = self.rng
        side = rng.choice(["left", "right"])
        return {"name": info["pet"].name, "days": rng.randint(2, 6), "weeks": rng.randint(2, 8), "n": rng.randint(2, 5),
                "side": side, "Side": side.capitalize(), "vet": vet.last_name,
                "weekday": rng.choice(["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"])}

    def completed_visit(self, info, day, kind, extra, wellness_index):
        rng = self.rng
        vet = info["vet"] if rng.random() < 0.75 else rng.choice(self.clinic_ctx["vets"])
        ctx = self.text_context(info, vet)
        vitals = self.vitals(info, day)
        age = (day - info["born"]).days / 365.25
        meds = []
        if kind in ("juvenile", "new_patient", "wellness"):
            fields = self.wellness_text(info, kind, extra, age, vitals, wellness_index)
        elif kind == "spay_neuter":
            fields, meds = self.surgery_text(info, day, vitals)
        elif kind == "dental":
            fields, meds = self.dental_text(info, day, vitals, age)
        elif kind == "sick":
            fields = self.from_template(extra, ctx, vitals)
            meds = [(drug, directions.format(**ctx), length) for drug, directions, length in extra["meds"]]
            if extra["procedure"]:
                info["procedures"].append((day, extra["procedure"]))
        elif kind == "recheck":
            fields = {"reason": f"Recheck: {extra['reason'].lower()}", "entry_type": "checkup",
                      "presenting_concern": f"Recheck after treatment for {extra['assessment'].rstrip('.').lower()}.",
                      "examination_findings": f"{vitals} Much improved; owner reports {info['pet'].name} is back to normal.",
                      "diagnostic_results": "None needed." if extra["diagnostic_results"] == "None needed."
                      else "Repeat testing normal.",
                      "assessment": f"{extra['assessment'].rstrip('.')}, resolved.",
                      "treatment": "No further treatment needed.", "follow_up": "Back to routine care.",
                      "result": "Resolved."}
        elif kind == "condition":
            fields = self.from_template(extra["diag"], ctx, vitals)
            meds = [(drug, directions.format(**ctx), length) for drug, directions, length in extra["diag"]["meds"]]
            if extra["med"]:
                meds.append((extra["med"][0], extra["med"][1], None))
            if extra["name"] in CONDITION_PROCEDURES:
                info["procedures"].append((day, CONDITION_PROCEDURES[extra["name"]]))
        else:  # condition_recheck
            reason, exam, diagnostics = extra["recheck"]
            fields = {"reason": reason, "entry_type": "checkup",
                      "presenting_concern": f"Scheduled recheck for {extra['name'].lower()}.",
                      "examination_findings": f"{vitals} {exam}", "diagnostic_results": diagnostics,
                      "assessment": f"{extra['name']}, stable.", "treatment": "Continue the current plan.",
                      "follow_up": "Recheck in 3-6 months.", "result": f"{extra['name']} stable."}
        fields["pre_visit_notes"] = rng.choice(PRE_VISIT_NOTES).format(vet=vet.last_name)
        fields["notes"] = rng.choice(VISIT_NOTES)
        row = self.save_visit(info, vet, day, "completed", actor=vet, **fields)
        info.setdefault("first_visit", row)
        for drug, directions, length in meds:
            self.add_medication(info, row, self.drug(info, drug), directions, day, length)
        return row

    def from_template(self, template, ctx, vitals):
        fields = {key: template[key].format(**ctx) for key in (
            "reason", "presenting_concern", "examination_findings", "diagnostic_results", "assessment", "treatment",
            "follow_up", "result")}
        fields["entry_type"] = template["entry_type"]
        fields["examination_findings"] = f"{vitals} {fields['examination_findings']}"
        return fields

    def wellness_text(self, info, kind, extra, age, vitals, wellness_index):
        rng, species, word = self.rng, info["species"], SPECIES[info["species"]]["word"]
        name = info["pet"].name
        senior = age >= {"dog": 7, "cat": 10}.get(species, 99)
        young = species in ("dog", "cat") and age < 1
        stage = ("puppy" if species == "dog" else "kitten") if young else ("senior " if senior else "adult ") + word
        extras = rng.sample(EXAM_EXTRAS[species], rng.choice([0, 0, 1, 1, 2]))
        vaccines, diagnostics = self.vaccines_and_tests(info, kind, extra, wellness_index, senior, young)
        if kind == "juvenile":
            baby = "Puppy" if species == "dog" else "Kitten"
            reason = f"{baby} visit ({extra} weeks)"
            presenting = f"{baby} series visit; eating well and playful."
            follow_up = "Next booster in 3-4 weeks." if extra < 17 else "Spay or neuter discussed for about 6 months of age."
            assessment = f"Healthy {stage}."
        elif kind == "new_patient":
            reason = "New patient exam"
            presenting = (f"New to the clinic; {name} was {'adopted recently' if extra else 'seen at a previous clinic'}. "
                          "Records requested from the previous clinic.")
            follow_up = "Next wellness exam in 12 months."
            assessment = f"Healthy {stage}; establishing care."
        else:
            reason = "Senior wellness exam" if senior else "Annual wellness exam"
            presenting = rng.choice([f"Due for {'a senior' if senior else 'the yearly'} exam; no concerns at home.",
                                     "Annual visit. Owner says eating, drinking and energy are normal.",
                                     f"Yearly exam; owner asks about {name}'s weight.",
                                     "Wellness visit; owner has no concerns."])
            follow_up = "Next senior exam in 6 months." if senior else "Next wellness exam in 12 months."
            assessment = f"Healthy {stage}" + ("; minor findings as noted." if extras else ".")
        exam = f"{vitals} Bright and alert. Heart and lungs normal. Abdomen soft. " + " ".join(extras)
        treatment = vaccines + (" Nails trimmed." if any("Nails" in e or "claws" in e for e in extras) else "")
        return {"reason": reason, "entry_type": "checkup", "presenting_concern": presenting,
                "examination_findings": exam.strip(), "diagnostic_results": diagnostics, "assessment": assessment,
                "treatment": treatment.strip(), "follow_up": follow_up,
                "result": "Healthy; care plan up to date." if not extras else "Healthy; minor findings discussed."}

    def vaccines_and_tests(self, info, kind, extra, index, senior, young):
        rng, species = self.rng, info["species"]
        if species == "dog":
            if kind == "juvenile":
                shots = {9: "DHPP #1", 13: "DHPP #2, Leptospirosis #1, Bordetella",
                         17: "DHPP #3, Leptospirosis #2, Rabies (1-year)"}[extra]
                tests = "Fecal flotation: roundworms; dewormed with pyrantel." if extra == 9 else "Fecal flotation negative."
            elif kind == "new_patient":  # unknown history: boosters, and a first rabies shot is the 1-year kind
                shots = ["DHPP booster" if young else "DHPP", "Rabies (1-year)", "Leptospirosis", "Bordetella"]
                if info["lyme"]:
                    shots.append("Lyme")
                shots = ", ".join(shots)
                tests = "4Dx (heartworm, Lyme, Anaplasma, Ehrlichia) negative. Fecal flotation negative."
            else:
                shots = ["Leptospirosis", "Bordetella"]
                if index % 3 == 1:
                    shots = ["DHPP (3-year)", "Rabies (3-year)"] + shots
                if info["lyme"]:
                    shots.append("Lyme")
                shots = ", ".join(shots)
                tests = "4Dx (heartworm, Lyme, Anaplasma, Ehrlichia) negative. Fecal flotation negative."
                if senior:
                    tests += rng.choice([" Senior CBC, chemistry and urinalysis within normal limits.",
                                         " Senior bloodwork: ALP mildly high (210 U/L); recheck in 6 months.",
                                         " Senior bloodwork normal; urine specific gravity 1.035."])
            return f"Vaccines given: {shots}.", tests
        if species == "cat":
            if kind == "juvenile":
                shots = {9: "FVRCP #1", 13: "FVRCP #2, FeLV #1", 17: "FVRCP #3, FeLV #2, Rabies (PureVax 1-year)"}[extra]
                tests = "FeLV/FIV test negative. Fecal flotation negative." if extra == 9 else "Fecal flotation negative."
            else:
                shots = ["Rabies (PureVax 1-year)"]
                if kind == "new_patient":
                    shots.insert(0, "FVRCP booster" if young else "FVRCP")
                elif index % 3 == 1:
                    shots.insert(0, "FVRCP (3-year)")
                if info["outdoor"]:
                    shots.append("FeLV")
                shots = ", ".join(shots)
                tests = "FeLV/FIV test negative." if kind == "new_patient" else "Fecal flotation negative."
                if senior:
                    tests += rng.choice([" Senior CBC, chemistry, T4 and urinalysis normal.",
                                         " Senior bloodwork: SDMA 14 (normal); T4 normal.",
                                         " Blood pressure 138 mmHg; senior bloodwork normal."])
            return f"Vaccines given: {shots}.", tests
        if species == "rabbit":
            return "Vaccine given: RHDV2 (Medgene).", "Fecal flotation negative."
        if info["breed"] == "Ferret":
            return "Vaccines given: Distemper (Purevax ferret), Rabies (Imrab 3).", "Fecal flotation negative."
        return ("No vaccines are recommended; diet, housing and enrichment reviewed.",
                "Gram stain of droppings normal." if species == "bird" else "Fecal exam negative.")

    def surgery_text(self, info, day, vitals):
        species, name = info["species"], info["pet"].name
        surgery = "Spay (ovariohysterectomy)" if info["sex"] == "female" else "Neuter (castration)"
        short = surgery.split(" (")[0]
        info["procedures"].append((day, surgery))
        if species == "dog":
            meds = [med("carprofen", "One tablet by mouth once daily with food for 4 days.", 4),
                    med("trazodone", "One tablet by mouth twice daily as needed to keep calm for 14 days.", 14)]
        elif species == "cat":
            meds = [med("Robenacoxib (Onsior) 6 mg", "One tablet by mouth once daily for 3 days.", 3)]
        else:
            meds = [med("Meloxicam 1.5 mg/mL", "0.3 mL by mouth once daily for 5 days.", 5)]
        fields = {"reason": surgery, "entry_type": "procedure",
                  "presenting_concern": f"Scheduled {short.lower()} for {name}. Fasted since midnight.",
                  "examination_findings": f"{vitals} Pre-operative exam normal.",
                  "diagnostic_results": "Pre-anesthetic bloodwork (CBC, chemistry) within normal limits.",
                  "assessment": f"Healthy for anesthesia; elective {short.lower()}.",
                  "treatment": f"Routine {surgery.lower()} under general anesthesia with a local block; "
                               "absorbable sutures. Recovery uneventful.",
                  "follow_up": "E-collar and restricted activity for 10-14 days; incision check in 10 days.",
                  "result": f"{short} completed; went home the same evening."}
        return fields, meds

    def dental_text(self, info, day, vitals, age):
        rng, species = self.rng, info["species"]
        grade = (rng.choices([1, 2, 3], weights=[4, 4, 2])[0] if age < 8
                 else rng.choices([2, 3, 4], weights=[4, 4, 2])[0])
        teeth = 0 if grade == 1 else rng.randint(0, grade + 1)
        numbers = rng.sample(["104", "108", "204", "208", "309", "409", "307", "407", "107", "207", "110", "210"], teeth)
        plural = "s" if teeth != 1 else ""
        info["procedures"].append((day, f"Dental cleaning (grade {grade})" + (f", {teeth} extraction{plural}" if teeth else "")))
        meds = []
        if teeth:
            meds = ([med("clavamox", "One tablet by mouth twice daily for 7 days.", 7),
                     med("carprofen", "One tablet by mouth twice daily with food for 5 days.", 5)] if species == "dog" else
                    [med("Buprenorphine 0.3 mg/mL", "0.1 mL on the gums every 12 hours for 3 days.", 3),
                     med("Clavamox 62.5 mg", "One tablet by mouth twice daily for 7 days.", 7)])
        fields = {"reason": "Dental cleaning", "entry_type": "procedure",
                  "presenting_concern": rng.choice(["Tartar and bad breath noted at the last exam.",
                                                    "Owner noticed bad breath and red gums.",
                                                    "Scheduled dental cleaning."]),
                  "examination_findings": f"{vitals} Grade {grade} periodontal disease; tartar on the premolars and molars.",
                  "diagnostic_results": "Pre-anesthetic bloodwork normal. Full-mouth dental radiographs taken.",
                  "assessment": f"Periodontal disease, grade {grade}.",
                  "treatment": "Scale and polish under general anesthesia." + (
                      f" Extracted teeth: {', '.join(numbers)}." if teeth else " No extractions needed."),
                  "follow_up": ("Soft food for 5-7 days; brush daily; next dental in 1-2 years." if teeth else
                                "Brush daily; dental chews; next dental in 1-2 years."),
                  "result": f"Teeth cleaned; {teeth} tooth extraction{plural}." if teeth else "Teeth cleaned; no extractions."}
        return fields, meds

    def save_visit(self, info, vet, day, status, actor, hour=None, **fields):
        rng = self.rng
        if hour is None:
            if fields.get("entry_type") == "procedure":
                hour = (8, rng.choice([0, 15]))
            else:
                hour = (rng.randint(8, 16), rng.choice([0, 20, 40]))
        when = timezone.make_aware(datetime.combine(day, time(*hour)))
        row = services.save_visit(actor=actor, pet=info["pet"], clinic=self.clinic_ctx["clinic"], clinician=vet,
                                  occurred_at=when, status=status, brought_in_by=rng.choice(info["owners"]), **fields)
        self.counts["visits"] += 1
        return row

    def planned_visit(self, info, day, status, reason, entry_type, notes="Reminder text scheduled.", hour=None):
        rng = self.rng
        vet = info["vet"] if rng.random() < 0.8 else rng.choice(self.clinic_ctx["vets"])
        return self.save_visit(info, vet, day, status, actor=info["desk"], hour=hour, reason=reason,
                               entry_type=entry_type,
                               pre_visit_notes=rng.choice(PRE_VISIT_NOTES).format(vet=vet.last_name), notes=notes)

    def add_todays_visits(self):
        """A realistic day at each clinic: finished morning visits, patients in the building, and later bookings."""
        rng = self.rng
        pets = rng.sample(self.clinic_ctx["pets"], rng.randint(*TODAY_VISITS_PER_CLINIC))
        slots = sorted(rng.sample([(h, m) for h in range(8, 17) for m in (0, 20, 40)], len(pets)))
        now = timezone.localtime()
        for info, (hour, minute) in zip(pets, slots):
            vet = info["vet"]
            ctx = self.text_context(info, vet)
            age = (self.today - info["born"]).days / 365.25
            options = [t for t in SICK[info["species"]] if t["min_age"] <= age <= t["max_age"]]
            template = rng.choice(options) if options else None
            starts = timezone.make_aware(datetime.combine(self.today, time(hour, minute)))
            if template and starts + timedelta(minutes=40) <= now:
                fields = self.from_template(template, ctx, self.vitals(info, self.today))
                fields.update(pre_visit_notes="Booked this morning.", notes="Owner waited in the lobby.")
                row = self.save_visit(info, vet, self.today, "completed", actor=vet, hour=(hour, minute), **fields)
                for drug, directions, length in template["meds"]:
                    self.add_medication(info, row, self.drug(info, drug), directions.format(**ctx), self.today, length)
            elif template and starts <= now:
                status = rng.choice(["checked_in", "in_progress"])
                self.save_visit(info, vet, self.today, status, actor=info["desk"], hour=(hour, minute),
                                reason=template["reason"].format(**ctx), entry_type=template["entry_type"],
                                presenting_concern=template["presenting_concern"].format(**ctx),
                                pre_visit_notes="Walk-in." if rng.random() < 0.4 else "Booked yesterday.",
                                notes="Owner waiting in the lobby." if status == "checked_in" else "In exam room 2.")
            else:
                reason = template["reason"].format(**ctx) if template and rng.random() < 0.5 else rng.choice(
                    ["Annual wellness exam", "Nail trim", "Vaccine booster", "Weight check", "Recheck"])
                self.planned_visit(info, self.today, "scheduled", reason, "visit", hour=(hour, minute),
                                   notes="Confirmed by text this morning.")

    def add_medication(self, info, visit_row, name, directions, started, length):
        ended = started + timedelta(days=length) if length else None
        status = "inactive" if ended and ended < self.today else "active"
        services.save_medication(actor=visit_row.clinician or info["vet"], pet=info["pet"], visit=visit_row,
                                 name=name, directions=directions, status=status, started_on=started, ended_on=ended)
        self.counts["medications"] += 1

    def report(self):
        self.stdout.write(self.style.SUCCESS(
            f"Preview data added: {len(CLINICS)} clinics, {self.counts['owners']} customers, {self.counts['pets']} pets, "
            f"{self.counts['visits']} visits, {self.counts['medications']} medications."))
        self.stdout.write("Sign-ins (all use the password you gave):")
        labels = {Profile.Role.VETERINARIAN: "vet", Profile.Role.CLINIC_STAFF: "front desk",
                  Profile.Role.PET_OWNER: "customer"}
        for clinic in CLINICS:
            people = [f"{username} ({labels[role]} {full_name})"
                      for username, full_name, role, clinic_name in self.sign_ins if clinic_name == clinic["name"]]
            self.stdout.write(f"  {clinic['name']}: " + ", ".join(people))

    def ask_password(self):
        password = getpass.getpass("Create a password for every preview sign-in: ")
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
            ("sign-ins", accounts),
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
