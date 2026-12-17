"""Realistic sample dataset for the roster tool.

36 employees, 4 operational pods, 25 brands, 5 processes.
- 20 brands (80%) are handled by a single dedicated employee.
- 5 brands have 2-3 employees, with a mix of separate and shared processes.
- Each pod has a pod lead who oversees the pod and can step in as backup.
- Buddy backups are defined inside each pod so single-resource brands can be
  covered on the dedicated employee's weekly off.

All brand names are fictional.
"""

from __future__ import annotations

PROCESSES = [
    ("CS", "Customer Support", "Tickets, chat and email support for end customers"),
    ("ACC", "Abandoned Cart Conversion", "Calling / messaging customers who left items in cart"),
    ("NDR", "NDR Management", "Resolving non-delivery reports with couriers and customers"),
    ("RET", "Retention", "Win-back and repeat-purchase outreach"),
    ("RR", "Returns & Refunds", "Processing return requests and refund approvals"),
]

# Calendar rules
#   ALL_DAYS          -> 365 days, including Sundays and public holidays
#   DAILY_NO_HOLIDAY  -> every day, public holidays off
#   MON_SAT_NO_HOLIDAY-> Monday to Saturday, Sundays and public holidays off
#   MON_FRI_NO_HOLIDAY-> Monday to Friday, weekends and public holidays off
CALENDAR_RULES = {
    "ALL_DAYS": "365 days (incl. Sundays & public holidays)",
    "DAILY_NO_HOLIDAY": "Every day, public holidays off",
    "MON_SAT_NO_HOLIDAY": "Mon-Sat, Sundays & public holidays off",
    "MON_FRI_NO_HOLIDAY": "Mon-Fri, weekends & public holidays off",
}

PODS = [
    ("Pod A - Beauty & Care", "Meera Kulkarni"),
    ("Pod B - Fashion & Lifestyle", "Rohan Desai"),
    ("Pod C - Food & Wellness", "Sana Shaikh"),
    ("Pod D - Home & Electronics", "Vikram Iyer"),
]

# (brand, pod, [(process, calendar, min_staff, load)])
# load = share of one person's day needed to run that process for this brand (1.0 = full day)
BRANDS = [
    # ---------------- Pod A ----------------
    ("GlowLeaf Skincare", "Pod A - Beauty & Care", [
        ("CS", "ALL_DAYS", 1, 0.5), ("ACC", "DAILY_NO_HOLIDAY", 1, 0.3), ("NDR", "MON_SAT_NO_HOLIDAY", 1, 0.3)]),
    ("Velvet Hue Cosmetics", "Pod A - Beauty & Care", [
        ("CS", "ALL_DAYS", 2, 0.6), ("ACC", "DAILY_NO_HOLIDAY", 1, 0.5),
        ("NDR", "MON_SAT_NO_HOLIDAY", 1, 0.4), ("RR", "MON_SAT_NO_HOLIDAY", 1, 0.3)]),
    ("PureRoots Haircare", "Pod A - Beauty & Care", [
        ("CS", "DAILY_NO_HOLIDAY", 1, 0.4), ("NDR", "MON_SAT_NO_HOLIDAY", 1, 0.3)]),
    ("Aster Fragrances", "Pod A - Beauty & Care", [
        ("CS", "MON_SAT_NO_HOLIDAY", 1, 0.4), ("ACC", "MON_SAT_NO_HOLIDAY", 1, 0.3)]),
    ("Satva Ayurveda", "Pod A - Beauty & Care", [
        ("CS", "ALL_DAYS", 1, 0.5), ("RR", "MON_SAT_NO_HOLIDAY", 1, 0.3)]),
    ("LittleSprout Baby", "Pod A - Beauty & Care", [
        ("CS", "ALL_DAYS", 1, 0.5), ("NDR", "DAILY_NO_HOLIDAY", 1, 0.3)]),
    ("Bloom Florist", "Pod A - Beauty & Care", [
        ("CS", "ALL_DAYS", 1, 0.6), ("NDR", "ALL_DAYS", 1, 0.3)]),
    # ---------------- Pod B ----------------
    ("UrbanThread Apparel", "Pod B - Fashion & Lifestyle", [
        ("CS", "ALL_DAYS", 1, 0.6), ("ACC", "DAILY_NO_HOLIDAY", 1, 0.5),
        ("NDR", "MON_SAT_NO_HOLIDAY", 1, 0.5), ("RR", "DAILY_NO_HOLIDAY", 1, 0.4)]),
    ("Kosha Ethnic Wear", "Pod B - Fashion & Lifestyle", [
        ("CS", "DAILY_NO_HOLIDAY", 1, 0.5), ("RR", "MON_SAT_NO_HOLIDAY", 1, 0.3)]),
    ("StrideOn Footwear", "Pod B - Fashion & Lifestyle", [
        ("CS", "MON_SAT_NO_HOLIDAY", 1, 0.4), ("NDR", "MON_SAT_NO_HOLIDAY", 1, 0.3), ("RR", "MON_SAT_NO_HOLIDAY", 1, 0.2)]),
    ("Lumen Eyewear", "Pod B - Fashion & Lifestyle", [
        ("CS", "MON_SAT_NO_HOLIDAY", 1, 0.5), ("ACC", "MON_FRI_NO_HOLIDAY", 1, 0.3)]),
    ("Trailblaze Outdoors", "Pod B - Fashion & Lifestyle", [
        ("CS", "DAILY_NO_HOLIDAY", 1, 0.4), ("NDR", "MON_SAT_NO_HOLIDAY", 1, 0.3)]),
    ("Ink & Quill Stationery", "Pod B - Fashion & Lifestyle", [
        ("CS", "MON_FRI_NO_HOLIDAY", 1, 0.4), ("RET", "MON_FRI_NO_HOLIDAY", 1, 0.3)]),
    # ---------------- Pod C ----------------
    ("NutriBowl", "Pod C - Food & Wellness", [
        ("CS", "ALL_DAYS", 1, 0.6), ("RET", "MON_SAT_NO_HOLIDAY", 1, 0.4), ("NDR", "DAILY_NO_HOLIDAY", 1, 0.4)]),
    ("Tiffin Tales Foods", "Pod C - Food & Wellness", [
        ("CS", "ALL_DAYS", 1, 0.6), ("NDR", "ALL_DAYS", 1, 0.3)]),
    ("BrewBean Coffee", "Pod C - Food & Wellness", [
        ("CS", "DAILY_NO_HOLIDAY", 1, 0.4), ("RET", "MON_SAT_NO_HOLIDAY", 1, 0.3)]),
    ("FitFuel Supplements", "Pod C - Food & Wellness", [
        ("CS", "DAILY_NO_HOLIDAY", 1, 0.5), ("ACC", "DAILY_NO_HOLIDAY", 1, 0.3)]),
    ("Spice Route Masala", "Pod C - Food & Wellness", [
        ("CS", "MON_SAT_NO_HOLIDAY", 1, 0.4), ("NDR", "MON_SAT_NO_HOLIDAY", 1, 0.3)]),
    ("ZenTea Co", "Pod C - Food & Wellness", [
        ("CS", "MON_SAT_NO_HOLIDAY", 1, 0.4), ("RET", "MON_FRI_NO_HOLIDAY", 1, 0.3)]),
    # ---------------- Pod D ----------------
    ("VoltNest Electronics", "Pod D - Home & Electronics", [
        ("CS", "ALL_DAYS", 1, 0.6), ("NDR", "MON_SAT_NO_HOLIDAY", 1, 0.4), ("RR", "MON_SAT_NO_HOLIDAY", 1, 0.4)]),
    ("Hearth & Loom Decor", "Pod D - Home & Electronics", [
        ("CS", "MON_SAT_NO_HOLIDAY", 1, 0.4), ("RR", "MON_SAT_NO_HOLIDAY", 1, 0.3)]),
    ("Kitchen Kraft", "Pod D - Home & Electronics", [
        ("CS", "DAILY_NO_HOLIDAY", 1, 0.5), ("NDR", "MON_SAT_NO_HOLIDAY", 1, 0.3)]),
    ("SleepWell Mattress", "Pod D - Home & Electronics", [
        ("CS", "DAILY_NO_HOLIDAY", 1, 0.4), ("ACC", "DAILY_NO_HOLIDAY", 1, 0.3), ("RR", "MON_SAT_NO_HOLIDAY", 1, 0.2)]),
    ("PetPal Supplies", "Pod D - Home & Electronics", [
        ("CS", "ALL_DAYS", 1, 0.5), ("NDR", "DAILY_NO_HOLIDAY", 1, 0.3)]),
    ("AquaPure Purifiers", "Pod D - Home & Electronics", [
        ("CS", "MON_SAT_NO_HOLIDAY", 1, 0.5), ("NDR", "MON_SAT_NO_HOLIDAY", 1, 0.3)]),
]

# (employee, pod, weekly_offs, preferred_off_day, max_consecutive_days)
EMPLOYEES = [
    # Pod leads
    ("Meera Kulkarni", "Pod A - Beauty & Care", 1, "Sun", 6),
    ("Rohan Desai", "Pod B - Fashion & Lifestyle", 1, "Sun", 6),
    ("Sana Shaikh", "Pod C - Food & Wellness", 1, "Sun", 6),
    ("Vikram Iyer", "Pod D - Home & Electronics", 1, "Sun", 6),
    # Pod A
    ("Aarti Pawar", "Pod A - Beauty & Care", 1, "Tue", 6),
    ("Neha Joshi", "Pod A - Beauty & Care", 1, "Sun", 6),
    ("Farhan Qureshi", "Pod A - Beauty & Care", 1, "Fri", 6),
    ("Pooja Nair", "Pod A - Beauty & Care", 1, "Wed", 6),
    ("Ritika Sharma", "Pod A - Beauty & Care", 1, "Sun", 6),
    ("Imran Khan", "Pod A - Beauty & Care", 1, "Thu", 6),
    ("Divya Menon", "Pod A - Beauty & Care", 1, "Mon", 6),
    ("Snehal Patil", "Pod A - Beauty & Care", 1, "Sat", 6),
    ("Tanvi Gokhale", "Pod A - Beauty & Care", 1, "Wed", 6),
    # Pod B
    ("Arjun Mehta", "Pod B - Fashion & Lifestyle", 1, "Mon", 6),
    ("Zoya Ansari", "Pod B - Fashion & Lifestyle", 1, "Fri", 6),
    ("Kunal Bhatia", "Pod B - Fashion & Lifestyle", 1, "Sun", 6),
    ("Priya Rao", "Pod B - Fashion & Lifestyle", 1, "Sun", 6),
    ("Siddharth Jain", "Pod B - Fashion & Lifestyle", 1, "Sun", 6),
    ("Ayesha Siddiqui", "Pod B - Fashion & Lifestyle", 1, "Sun", 6),
    ("Harsh Vora", "Pod B - Fashion & Lifestyle", 2, "Sat", 5),
    ("Nikita Sawant", "Pod B - Fashion & Lifestyle", 1, "Tue", 6),
    # Pod C
    ("Rahul Verma", "Pod C - Food & Wellness", 1, "Thu", 6),
    ("Fatima Sayed", "Pod C - Food & Wellness", 1, "Fri", 6),
    ("Karan Malhotra", "Pod C - Food & Wellness", 1, "Mon", 6),
    ("Shruti Deshmukh", "Pod C - Food & Wellness", 1, "Sun", 6),
    ("Yash Thakur", "Pod C - Food & Wellness", 1, "Tue", 6),
    ("Anjali Chavan", "Pod C - Food & Wellness", 1, "Sun", 6),
    ("Mohit Agarwal", "Pod C - Food & Wellness", 1, "Sun", 6),
    ("Rukhsar Momin", "Pod C - Food & Wellness", 1, "Wed", 6),  # relief / floater
    # Pod D
    ("Aditya Kamat", "Pod D - Home & Electronics", 1, "Wed", 6),
    ("Simran Kaur", "Pod D - Home & Electronics", 1, "Sat", 6),
    ("Omkar Shinde", "Pod D - Home & Electronics", 1, "Sun", 6),
    ("Kavya Reddy", "Pod D - Home & Electronics", 1, "Sun", 6),
    ("Nadeem Shaikh", "Pod D - Home & Electronics", 1, "Thu", 6),
    ("Isha Kapoor", "Pod D - Home & Electronics", 2, "Sun", 5),
    ("Varun Pillai", "Pod D - Home & Electronics", 1, "Sun", 6),
]

# Primary owners. "*" = all processes of the brand.
PRIMARY = [
    # Pod A
    ("Aarti Pawar", "GlowLeaf Skincare", "*"),
    ("Neha Joshi", "GlowLeaf Skincare", "NDR"),          # shares NDR, owns separate process
    ("Farhan Qureshi", "Velvet Hue Cosmetics", "CS"),
    ("Pooja Nair", "Velvet Hue Cosmetics", "CS"),        # two people share CS
    ("Pooja Nair", "Velvet Hue Cosmetics", "RR"),
    ("Ritika Sharma", "Velvet Hue Cosmetics", "ACC"),
    ("Ritika Sharma", "Velvet Hue Cosmetics", "NDR"),
    ("Imran Khan", "PureRoots Haircare", "*"),
    ("Divya Menon", "Satva Ayurveda", "*"),
    ("Snehal Patil", "LittleSprout Baby", "*"),
    ("Tanvi Gokhale", "Bloom Florist", "*"),
    ("Neha Joshi", "Aster Fragrances", "*"),
    # Pod B
    ("Arjun Mehta", "UrbanThread Apparel", "CS"),
    ("Arjun Mehta", "UrbanThread Apparel", "ACC"),
    ("Zoya Ansari", "UrbanThread Apparel", "CS"),
    ("Zoya Ansari", "UrbanThread Apparel", "RR"),
    ("Kunal Bhatia", "UrbanThread Apparel", "NDR"),
    ("Kunal Bhatia", "UrbanThread Apparel", "RR"),
    ("Priya Rao", "Kosha Ethnic Wear", "*"),
    ("Siddharth Jain", "StrideOn Footwear", "*"),
    ("Ayesha Siddiqui", "Lumen Eyewear", "*"),
    ("Harsh Vora", "Ink & Quill Stationery", "*"),
    ("Nikita Sawant", "Trailblaze Outdoors", "*"),
    # Pod C
    ("Rahul Verma", "NutriBowl", "CS"),
    ("Rahul Verma", "NutriBowl", "NDR"),
    ("Fatima Sayed", "NutriBowl", "CS"),
    ("Fatima Sayed", "NutriBowl", "RET"),
    ("Karan Malhotra", "Tiffin Tales Foods", "*"),
    ("Shruti Deshmukh", "BrewBean Coffee", "*"),
    ("Yash Thakur", "FitFuel Supplements", "*"),
    ("Anjali Chavan", "Spice Route Masala", "*"),
    ("Mohit Agarwal", "ZenTea Co", "*"),
    # Pod D
    ("Aditya Kamat", "VoltNest Electronics", "CS"),
    ("Aditya Kamat", "VoltNest Electronics", "NDR"),
    ("Simran Kaur", "VoltNest Electronics", "CS"),
    ("Simran Kaur", "VoltNest Electronics", "RR"),
    ("Omkar Shinde", "Hearth & Loom Decor", "*"),
    ("Kavya Reddy", "Kitchen Kraft", "*"),
    ("Nadeem Shaikh", "SleepWell Mattress", "*"),
    ("Isha Kapoor", "AquaPure Purifiers", "*"),
    ("Varun Pillai", "PetPal Supplies", "*"),
]

# Trained backups (can cover when the primary owner is off).
BACKUP = [
    # Pod A buddies
    ("Imran Khan", "GlowLeaf Skincare", "CS"),
    ("Aarti Pawar", "PureRoots Haircare", "*"),
    ("Snehal Patil", "Satva Ayurveda", "CS"),
    ("Divya Menon", "LittleSprout Baby", "CS"),
    ("Tanvi Gokhale", "Satva Ayurveda", "CS"),
    ("Neha Joshi", "Bloom Florist", "CS"),
    ("Farhan Qureshi", "Velvet Hue Cosmetics", "ACC"),
    # Pod B buddies
    ("Priya Rao", "Trailblaze Outdoors", "CS"),
    ("Nikita Sawant", "Kosha Ethnic Wear", "CS"),
    ("Siddharth Jain", "Lumen Eyewear", "CS"),
    ("Ayesha Siddiqui", "StrideOn Footwear", "CS"),
    ("Harsh Vora", "Lumen Eyewear", "ACC"),
    ("Arjun Mehta", "UrbanThread Apparel", "RR"),
    # Pod C buddies
    ("Shruti Deshmukh", "FitFuel Supplements", "CS"),
    ("Yash Thakur", "BrewBean Coffee", "CS"),
    ("Anjali Chavan", "ZenTea Co", "CS"),
    ("Mohit Agarwal", "Spice Route Masala", "CS"),
    ("Rukhsar Momin", "Tiffin Tales Foods", "*"),      # pod floater
    ("Rukhsar Momin", "FitFuel Supplements", "*"),
    ("Rukhsar Momin", "NutriBowl", "CS"),
    ("Rahul Verma", "NutriBowl", "RET"),
    # Pod D buddies
    ("Omkar Shinde", "AquaPure Purifiers", "CS"),
    ("Isha Kapoor", "Hearth & Loom Decor", "CS"),
    ("Kavya Reddy", "SleepWell Mattress", "CS"),
    ("Nadeem Shaikh", "Kitchen Kraft", "CS"),
    ("Varun Pillai", "Kitchen Kraft", "NDR"),
    ("Kavya Reddy", "PetPal Supplies", "CS"),
]

HOLIDAYS = [
    ("2026-12-25", "Christmas"),
    ("2027-01-26", "Republic Day"),
    ("2027-02-19", "Chhatrapati Shivaji Maharaj Jayanti"),
    ("2027-03-22", "Holi"),
]

# Planned leaves and approved comp-offs already on the books for December 2026.
LEAVES = [
    ("Karan Malhotra", "2026-12-14", "Planned leave", "Family function"),
    ("Karan Malhotra", "2026-12-15", "Planned leave", "Family function"),
    ("Pooja Nair", "2026-12-21", "Planned leave", ""),
    ("Pooja Nair", "2026-12-22", "Planned leave", ""),
    ("Arjun Mehta", "2026-12-28", "Comp-off", "Worked on 2 Oct"),
    ("Varun Pillai", "2026-12-31", "Planned leave", "Year-end travel"),
    ("Siddharth Jain", "2026-12-09", "Unavailable", "Training session"),
    ("Tanvi Gokhale", "2026-12-24", "Planned leave", ""),
]
