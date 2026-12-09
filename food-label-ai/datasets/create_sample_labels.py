import os
from PIL import Image, ImageDraw, ImageFont

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(BASE_DIR, "datasets", "sample_labels")


def _load_font(size: int):
    for candidate in (
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/DejaVuSans.ttf",
    ):
        if os.path.exists(candidate):
            try:
                return ImageFont.truetype(candidate, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _render_label(filename: str, title: str, lines: list[str], bg=(252, 254, 252)):
    os.makedirs(OUT_DIR, exist_ok=True)
    width, height = 1000, 620
    img = Image.new("RGB", (width, height), bg)
    draw = ImageDraw.Draw(img)

    # Border & header band
    draw.rectangle([20, 20, width - 20, height - 20], outline=(20, 83, 45), width=4)
    draw.rectangle([20, 20, width - 20, 95], fill=(20, 83, 45))

    title_font = _load_font(32)
    body_font = _load_font(24)

    draw.text((45, 40), title, fill=(255, 255, 255), font=title_font)

    y = 125
    for line in lines:
        draw.text((45, y), line, fill=(20, 25, 22), font=body_font)
        y += 42 if line else 20

    out_path = os.path.join(OUT_DIR, filename)
    img.save(out_path, format="PNG")
    return out_path


def generate_all_samples():
    _render_label(
        "choco_biscuit_inconsistency.png",
        "Choco Crunch Biscuits",
        [
            "Ingredients: Refined Wheat Flour (Maida), Sugar, Palm Oil,",
            "Cocoa Solids, Whey Powder, Sodium Caseinate, Soy Lecithin,",
            "Raising Agents (INS 500), Iodised Salt, Vanilla Flavour.",
            "",
            "Contains: Wheat.",
            "May contain peanuts and tree nuts.",
            "",
            "Nutrition Facts (per 100g): Energy 485 kcal, Protein 6.5g,",
            "Carbohydrate 68g, Total Fat 21g, Sodium 240mg.",
        ],
    )

    _render_label(
        "tahini_hummus_sesame.png",
        "Classic Mediterranean Hummus",
        [
            "Ingredients: Cooked Chickpeas, Tahini, Extra Virgin Olive Oil,",
            "Lemon Juice, Garlic, Cumin, Sea Salt.",
            "",
            "Allergen Information: Prepared in a kitchen that handles",
            "tree nuts and dairy.",
            "",
            "Nutrition Facts (per 100g): Energy 240 kcal, Protein 7.8g,",
            "Total Fat 16g, Sodium 360mg.",
        ],
    )

    _render_label(
        "gluten_free_conflict_bar.png",
        "Gluten-Free Oat & Almond Energy Bar",
        [
            "Product Claim: Certified Gluten-Free Snack",
            "Ingredients: Rolled Oats, Barley Malt Extract, Honey,",
            "Roasted Almonds, Sunflower Oil, Sea Salt.",
            "",
            "Contains: Tree nuts (Almonds).",
            "Nutrition Facts (per 40g): Energy 175 kcal, Protein 4.2g.",
        ],
    )

    _render_label(
        "clean_fruit_leather.png",
        "Mango Apple Fruit Strip",
        [
            "Ingredients: Mango Puree, Apple Puree, Cane Sugar,",
            "Fruit Pectin, Citric Acid, Ascorbic Acid (Vitamin C).",
            "",
            "Nutrition Facts (per 25g): Energy 80 kcal, Carbohydrate 20g,",
            "Protein 0.2g, Total Fat 0.0g.",
        ],
    )


if __name__ == "__main__":
    generate_all_samples()
    print("Sample food label images generated in:", OUT_DIR)
