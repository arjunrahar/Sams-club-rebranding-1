"""The NEW Sam's Club pictogram library \u2014 the approved replacement target set.

Enumerated from the official brand portal (Lingo DAM):
  https://brand.samsclub.com/s/Pictograms-oyJJ15  (09. Illustrative System > Pictograms)

The names below are the canonical vocabulary of approved NEW pictograms. They
are hard-coded so the report can render the list OFFLINE (no portal round-trip).

Historical note: this module used to include a Playwright-driven scraper and a
free-text \u2192 name suggester. Both were dead code in this repo; the report only
needs the two constants below. To refresh the list, re-scrape upstream and paste
in a new tuple. Keep names sorted alphabetically.
"""

from __future__ import annotations

BRAND_PORTAL_URL = "https://brand.samsclub.com/s/Pictograms-oyJJ15?v=23"

# 77 approved NEW pictograms, scraped 2026-07-27.
NEW_PICTOGRAM_NAMES: tuple[str, ...] = (
    "Add_Gift_Complementary",
    "App",
    "Apparel",
    "Appliances",
    "Auto",
    "AutoBuying",
    "Baby_Toddler",
    "Bakery",
    "Beauty",
    "Books",
    "BusinessServices",
    "Car",
    "Cart_1",
    "Cart_2",
    "Club_Experience_Focus",
    "Club_Membership",
    "Club_Membership_Focus",
    "Credit_Card",
    "CurbsidePickup",
    "Delivery",
    "Dining_Card_Perks",
    "Early_Club_Access",
    "Early_Savings",
    "Electronics_Gaming",
    "Email",
    "ExpressDelivery",
    "Extra_Bonus_Savings",
    "Floral",
    "Garage_Appointments",
    "Gift_Card",
    "Grocery",
    "Guarantee",
    "HealthServices",
    "Health_Wellness",
    "Hearing",
    "Home",
    "Household_Essentials",
    "Instant_Savings",
    "Jewelry_Accessories",
    "Laptop_Phone",
    "Location_Find_My_Location_1",
    "Location_Find_My_Location_2",
    "Meat_Poultry_Seafood",
    "Membership_Card",
    "Notification_SMS",
    "Number1_Finger_1",
    "Number1_Finger_2",
    "Offices",
    "Optical",
    "Other_Purchases",
    "Outdoor_Patio_1",
    "Outdoor_Patio_2",
    "Personal_Care",
    "PetHealth",
    "Pet_Supplies",
    "Pharmacy_Health_Appointments",
    "PowerSports_RV_Boat_Buy",
    "PrescriptionDelivery",
    "SamsCafe1",
    "SamsCafe2",
    "SamsCash",
    "SamsFuel",
    "SamsGarage",
    "SamsPharmacy",
    "ScanAndGo_Experience",
    "ScanAndGo_Step1",
    "ScanAndGo_Step2",
    "ScanAndGo_Step3",
    "Shipping",
    "Shoes",
    "Sports_Fitness",
    "Sushi",
    "Thumbs_Up",
    "Toys_Games_1",
    "Toys_Games_2",
    "Travel_Entertainment",
    "Upgrade",
)
