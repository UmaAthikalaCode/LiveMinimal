"""Optional demo for a fresh clone without the private course fixtures."""
from pathlib import Path
import csv

ROWS = [
    ("Retro Matte Lipstick - Russian Red", "cosmetics", "Demo", "Deep Blue-Red", "n/a", "23.00", "Evening lipstick"),
    ("Tailored Linen Blazer", "clothing", "Demo", "Warm Beige", "tight", "89.99", "Check sleeve fit"),
    ("Beaded Pendant", "jewelry", "Demo", "Turquoise", "n/a", "35.00", "Handmade"),
]


def write_demo(root: Path):
    dest = root / "data/inventory"
    if (root / "chroma_db").exists() or any(dest.glob("*.csv")):
        raise SystemExit("Existing inventory detected. Use a fresh copy for the sample.")
    dest.mkdir(parents=True, exist_ok=True)
    with (dest / "liveminimal_demo_inventory-v2.csv").open("x", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("item_name", "category", "brand", "color_or_shade", "fit", "price", "notes"))
        writer.writerows(ROWS)


if __name__ == "__main__":
    write_demo(Path(__file__).resolve().parent)
