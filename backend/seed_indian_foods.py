"""
Seed ~80 common Indian foods into the food_items table.
Run from backend/ with the venv active:
    python seed_indian_foods.py

Nutritional values are based on IFCT 2017 and USDA FoodData Central,
expressed per 100 g of the cooked/served item unless noted.
"""
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from app.db.session import SessionLocal
from app.models.nutrition import FoodItem, FoodSource

# (name, calories, protein, carbs, fats, fibre)  — all per 100 g
INDIAN_FOODS = [
    # ── BREADS ────────────────────────────────────────────────────────────
    # Roti/chapati: whole-wheat, dry-roasted, no fat (1 medium ≈ 35 g)
    ("Roti / Chapati",             297, 10.2, 61.0,  3.7, 11.2),
    # Paratha: whole-wheat, shallow-fried with ~5 g ghee per piece
    ("Paratha (plain)",            326,  8.5, 50.0, 11.5,  7.0),
    # Aloo paratha: filled, shallow-fried
    ("Aloo Paratha",               310,  7.8, 50.5,  9.8,  4.2),
    # Naan: refined flour, tandoor-baked
    ("Naan",                       310,  9.0, 56.0,  5.0,  2.1),
    # Puri: deep-fried whole-wheat
    ("Puri",                       403,  9.0, 51.0, 18.0,  4.5),
    # Bhatura: deep-fried refined-flour, leavened
    ("Bhatura",                    386,  9.5, 55.0, 14.5,  2.0),
    # Dosa: fermented rice-urad batter, thin crispy
    ("Plain Dosa",                 168,  3.8, 29.0,  4.5,  0.8),
    # Masala dosa: with aloo filling
    ("Masala Dosa",                196,  4.5, 32.0,  5.8,  1.2),
    # Idli: steamed, 1 idli ≈ 40 g
    ("Idli",                       134,  4.0, 27.0,  0.4,  0.6),

    # ── RICE DISHES ───────────────────────────────────────────────────────
    # Cooked plain white rice (long-grain)
    ("Plain Cooked Rice",          130,  2.7, 28.2,  0.3,  0.4),
    # Jeera (cumin) rice: rice + ghee + cumin
    ("Jeera Rice",                 155,  2.8, 29.5,  3.0,  0.4),
    # Chicken biryani (mixed serving, meat + rice)
    ("Chicken Biryani",            200,  9.5, 24.0,  7.0,  0.8),
    # Vegetable biryani
    ("Vegetable Biryani",          165,  4.2, 27.5,  4.8,  1.5),
    # Khichdi: rice + moong dal, lightly spiced
    ("Khichdi",                    118,  5.2, 20.5,  1.8,  2.0),
    # Pongal: rice + moong dal + ghee + pepper (South Indian)
    ("Ven Pongal",                 150,  5.0, 22.0,  4.5,  1.5),
    # Pulao: rice cooked with vegetables and whole spices
    ("Vegetable Pulao",            160,  3.8, 28.0,  3.8,  1.8),

    # ── LENTILS / DAL ─────────────────────────────────────────────────────
    # Dal tadka: yellow toor dal, tempered with ghee
    ("Dal Tadka",                   94,  5.4, 13.5,  2.5,  3.0),
    # Dal makhani: black urad + rajma, cream-finished
    ("Dal Makhani",                135,  7.0, 14.5,  5.0,  4.5),
    # Moong dal: yellow, lightly spiced
    ("Moong Dal",                   86,  5.8, 13.0,  1.2,  3.5),
    # Chana dal: split chickpea, spiced
    ("Chana Dal",                  102,  6.5, 15.5,  1.5,  4.2),
    # Rajma: red kidney beans, Punjabi style
    ("Rajma",                      111,  7.0, 16.5,  2.0,  5.0),
    # Chole: white chickpeas, North Indian
    ("Chole",                      120,  7.5, 18.0,  2.5,  5.5),
    # Sambhar: South Indian tamarind-lentil vegetable stew
    ("Sambhar",                     56,  3.0,  8.0,  1.0,  2.5),
    # Masoor dal (red lentil)
    ("Masoor Dal",                  91,  5.5, 13.5,  1.8,  3.8),

    # ── VEGETABLES ────────────────────────────────────────────────────────
    # Aloo sabzi: dry potato stir-fry with mustard seeds
    ("Aloo Sabzi",                 112,  2.0, 18.5,  3.5,  2.0),
    # Palak paneer: spinach + cottage cheese gravy
    ("Palak Paneer",               150, 10.5,  5.5, 10.0,  2.5),
    # Baingan bharta: roasted mashed eggplant
    ("Baingan Bharta",              58,  2.0,  7.5,  2.5,  3.5),
    # Mixed vegetable curry (cauliflower, peas, carrot)
    ("Mixed Veg Curry",             72,  2.5,  9.5,  2.8,  2.8),
    # Bhindi masala: okra stir-fry
    ("Bhindi Masala",               66,  2.0,  8.0,  3.0,  3.5),
    # Gobi sabzi: cauliflower dry stir-fry
    ("Gobi Sabzi",                  68,  2.5,  8.5,  3.0,  2.5),
    # Matar paneer: peas + cottage cheese gravy
    ("Matar Paneer",               150, 10.0,  8.0, 10.0,  2.5),
    # Shahi paneer: rich tomato-cream gravy
    ("Shahi Paneer",               210, 11.5,  6.5, 16.0,  1.0),
    # Aloo gobi: potato-cauliflower dry curry
    ("Aloo Gobi",                   88,  2.5, 13.0,  3.0,  2.8),
    # Methi thepla: fenugreek flatbread (Gujarat)
    ("Methi Thepla",               270,  8.5, 42.0,  7.5,  5.0),

    # ── PROTEINS ──────────────────────────────────────────────────────────
    # Paneer (raw, full-fat): Indian cottage cheese
    ("Paneer (raw)",               321, 18.3,  1.2, 25.9,  0.0),
    # Chicken curry: bone-in, medium gravy
    ("Chicken Curry",              165, 18.5,  4.5,  8.5,  0.5),
    # Mutton curry: bone-in, medium gravy
    ("Mutton Curry",               185, 17.5,  3.5, 11.0,  0.3),
    # Egg curry: hard-boiled eggs in onion-tomato gravy
    ("Egg Curry",                  148, 10.5,  5.0, 10.0,  0.5),
    # Fish curry: average freshwater fish, Bengali/Goan style
    ("Fish Curry",                 130, 15.5,  4.0,  6.0,  0.5),
    # Tofu (firm, raw): widely available in Indian cities
    ("Firm Tofu",                   76,  8.0,  1.9,  4.8,  0.3),
    # Chicken tikka: boneless, marinated, tandoor-grilled
    ("Chicken Tikka",              165, 25.0,  3.5,  5.5,  0.3),
    # Grilled chicken breast: skinless, plain
    ("Grilled Chicken Breast",     165, 31.0,  0.0,  3.6,  0.0),
    # Tandoori chicken: bone-in, skin-on
    ("Tandoori Chicken",           157, 22.0,  2.5,  6.5,  0.2),
    # Keema (minced lamb/goat): cooked dry
    ("Keema (minced mutton)",      250, 20.5,  4.0, 17.0,  0.5),

    # ── SNACKS ────────────────────────────────────────────────────────────
    # Samosa: potato-pea filled, deep-fried pastry (1 piece ≈ 60 g)
    ("Samosa",                     270,  5.0, 32.0, 14.0,  2.5),
    # Pakora: mixed vegetable fritters
    ("Vegetable Pakora",           250,  5.5, 28.0, 13.5,  2.5),
    # Dhokla: steamed fermented gram-flour cake
    ("Dhokla",                     160,  5.5, 26.0,  4.0,  1.0),
    # Poha: flattened rice, tempered with mustard + onion
    ("Poha",                       180,  3.5, 35.0,  3.5,  1.5),
    # Upma: semolina porridge with vegetables
    ("Upma",                       153,  4.0, 24.5,  4.5,  1.5),
    # Sooji/atte ka halwa: semolina or wheat pudding with ghee
    ("Sooji Halwa",                310,  4.0, 48.0, 11.0,  0.8),
    # Kheer: rice pudding with milk, sugar, cardamom
    ("Kheer",                      155,  4.5, 25.0,  4.5,  0.3),
    # Plain raita: yoghurt + cucumber + spices
    ("Raita",                       50,  3.0,  5.0,  1.5,  0.3),
    # Pani puri filling (hollow puri with spiced water) — per 100 g serving
    ("Pani Puri",                  210,  4.0, 32.0,  7.5,  1.5),
    # Bhel puri: puffed rice snack
    ("Bhel Puri",                  150,  3.5, 28.5,  2.5,  1.8),
    # Pav bhaji: spiced vegetable mash with buttered roll
    ("Pav Bhaji (sabzi only)",     110,  3.0, 14.5,  5.0,  2.5),
    # Vada pav: potato fritter in bun — bhaji portion
    ("Vada (batata)",              250,  4.0, 32.0, 12.5,  2.0),
    # Chaat papdi: crispy wafers topped with curd & chutneys
    ("Papdi Chaat",                220,  5.0, 30.0,  9.0,  1.5),
    # Kachori: stuffed deep-fried pastry
    ("Kachori",                    380,  7.5, 45.0, 19.0,  3.0),

    # ── DAIRY / STAPLES ───────────────────────────────────────────────────
    # Curd / plain yoghurt (full-fat, homemade)
    ("Curd (full-fat)",             60,  3.1,  4.7,  3.2,  0.0),
    # Buttermilk (chaas): thin, spiced
    ("Chaas / Buttermilk",          20,  1.1,  2.0,  0.5,  0.0),
    # Ghee: clarified butter
    ("Ghee",                       900,  0.0,  0.0, 99.5,  0.0),
    # White butter (makhan)
    ("White Butter (Makhan)",      737,  0.5,  0.5, 81.0,  0.0),
    # Milk (full-fat, cow's)
    ("Full-Fat Cow's Milk",         61,  3.2,  4.4,  3.3,  0.0),

    # ── LEGUMES / GRAINS (cooked) ─────────────────────────────────────────
    # Boiled whole moong (green gram)
    ("Boiled Whole Moong",         105,  7.0, 18.0,  0.4,  5.0),
    # Kabuli chana (chickpeas), boiled
    ("Boiled Kabuli Chana",        164,  8.9, 27.4,  2.6,  7.6),
    # Boiled black-eyed peas (lobia)
    ("Boiled Lobia",               116,  8.0, 20.0,  0.6,  6.0),
    # Oats (rolled, cooked with water)
    ("Oats (cooked)",               71,  2.5, 12.0,  1.5,  1.7),

    # ── BEVERAGES ─────────────────────────────────────────────────────────
    # Chai: 150 ml standard cup with 50 ml milk + 2 tsp sugar, per 100 ml
    ("Chai (milk + sugar)",         42,  1.4,  7.0,  1.0,  0.0),
    # Sweet lassi: yoghurt blended with sugar, per 100 ml
    ("Lassi (sweet)",               97,  3.5, 16.0,  2.5,  0.0),
    # Nimbu pani: lemon water + sugar, per 100 ml
    ("Nimbu Pani",                  28,  0.1,  7.0,  0.0,  0.1),
    # Coconut water (nariyal pani), per 100 ml
    ("Coconut Water",               19,  0.7,  3.7,  0.2,  1.1),
    # Rose sharbat (diluted), per 100 ml
    ("Rose Sharbat",                55,  0.0, 13.8,  0.0,  0.0),

    # ── SWEETS ────────────────────────────────────────────────────────────
    # Gulab jamun: milk-solid dumplings in sugar syrup
    ("Gulab Jamun",                310,  5.5, 50.0,  9.5,  0.3),
    # Jalebi: deep-fried fermented batter soaked in syrup
    ("Jalebi",                     385,  2.0, 70.0, 11.5,  0.2),
    # Ladoo (besan/motichoor): gram-flour sweet
    ("Besan Ladoo",                440,  8.0, 55.0, 21.0,  1.5),
    # Barfi (plain milk barfi)
    ("Milk Barfi",                 364, 10.0, 52.0, 13.0,  0.0),
    # Payasam / kheer with vermicelli
    ("Vermicelli Kheer",           145,  4.0, 24.5,  3.5,  0.5),
]


def seed():
    db = SessionLocal()
    try:
        existing_names = {
            row[0] for row in db.query(FoodItem.name).filter(
                FoodItem.source == FoodSource.custom
            ).all()
        }

        new_items = [
            FoodItem(
                name=name,
                source=FoodSource.custom,
                calories_per_100g=calories,
                protein_per_100g=protein,
                carbs_per_100g=carbs,
                fats_per_100g=fats,
                fibre_per_100g=fibre,
            )
            for name, calories, protein, carbs, fats, fibre in INDIAN_FOODS
            if name not in existing_names
        ]

        if not new_items:
            print(
                f"All {len(INDIAN_FOODS)} Indian foods already present — skipping seed."
            )
            return

        db.bulk_save_objects(new_items)
        db.commit()
        total = db.query(FoodItem).filter(FoodItem.source == FoodSource.custom).count()
        print(
            f"Seeded {len(new_items)} new Indian food(s). "
            f"Total custom food items in DB: {total}."
        )
    except Exception as e:
        db.rollback()
        print(f"Seed failed: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed()
