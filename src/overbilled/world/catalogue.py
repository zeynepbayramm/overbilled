"""What the invented suppliers sell. Invoices often name a product differently than contracts."""

from typing import NamedTuple


class Item(NamedTuple):
    contract_name: str
    invoice_name: str
    unit: str
    price: str


class Seller(NamedTuple):
    supplier_id: str
    name: str
    language: str
    items: tuple[Item, ...]


SELLERS = (
    Seller(
        "S01",
        "Kuzeyli Kırtasiye Ltd. Şti.",
        "tr",
        (
            Item("A4 fotokopi kağıdı, 80 g", "FOTOKOPİ KAĞIDI A4 80GR", "koli", "640.00"),
            Item("Geniş klasör, mavi", "Klasör geniş mavi", "adet", "78.50"),
            Item("Tükenmez kalem, siyah", "Tükenmez kalem siyah", "kutu", "215.00"),
            Item("Yazıcı toneri, siyah", "TONER SİYAH", "adet", "1480.00"),
            Item("Yapışkanlı not kağıdı", "Not kağıdı yapışkanlı", "paket", "46.75"),
        ),
    ),
    Seller(
        "S02",
        "Lodosan Temizlik A.Ş.",
        "tr",
        (
            Item("Yüzey temizleyici, 5 litre", "Yüzey temizleyici 5L", "bidon", "189.90"),
            Item("Kağıt havlu, 12'li", "KAĞIT HAVLU 12'Lİ", "paket", "264.00"),
            Item("Sıvı sabun, 5 litre", "Sıvı sabun 5L", "bidon", "172.40"),
            Item("Çöp torbası, büyük boy", "Çöp torbası büyük", "rulo", "58.25"),
            Item("Nitril eldiven, 100'lü", "Eldiven nitril 100'lü", "kutu", "310.00"),
        ),
    ),
    Seller(
        "S03",
        "Çınardibi Ambalaj Ltd. Şti.",
        "tr",
        (
            Item("Oluklu mukavva kutu, orta boy", "Karton kutu orta", "adet", "24.60"),
            Item("Streç film, 50 cm", "STREÇ FİLM 50CM", "rulo", "148.00"),
            Item("Koli bandı, şeffaf", "Koli bandı şeffaf", "rulo", "32.90"),
            Item("Balonlu naylon, 100 metre", "Balonlu naylon 100M", "rulo", "415.00"),
            Item("Palet köşebendi", "Köşebent palet", "adet", "11.80"),
        ),
    ),
    Seller(
        "S04",
        "Mavihat İkram Hizmetleri A.Ş.",
        "tr",
        (
            Item("Filtre kahve, 1 kg", "Filtre kahve 1KG", "paket", "520.00"),
            Item("Bardak suyu, 60'lı", "BARDAK SU 60'LI", "koli", "134.00"),
            Item("Demlik poşet çay, 100'lü", "Çay demlik poşet 100'lü", "kutu", "228.50"),
            Item("Küp şeker, 1 kg", "Küp şeker 1KG", "kutu", "64.20"),
            Item("Kuru pasta tabağı", "Kuru pasta tabak", "adet", "355.00"),
        ),
    ),
    Seller(
        "S05",
        "Brackwold Packaging Ltd.",
        "en",
        (
            Item("Corrugated box, medium", "Cardboard box M", "piece", "26.40"),
            Item("Pallet wrap, 50 cm", "PALLET WRAP 50CM", "roll", "155.00"),
            Item("Packing tape, clear", "Packing tape clear", "roll", "35.20"),
            Item("Void fill paper", "Paper void fill", "roll", "390.00"),
            Item("Shipping label, thermal", "Thermal shipping label", "roll", "82.50"),
        ),
    ),
    Seller(
        "S06",
        "Norvane Facility Supplies Ltd.",
        "en",
        (
            Item("Floor cleaner, 10 litres", "Floor cleaner 10L", "can", "345.00"),
            Item("Hand towel, folded", "HAND TOWELS FOLDED", "case", "498.00"),
            Item("Microfibre cloth, blue", "Cloth microfibre blue", "pack", "92.30"),
            Item("Air filter, class F7", "Filter F7 air", "piece", "618.00"),
            Item("Hand sanitiser, 500 ml", "Hand sanitiser 500ML", "bottle", "74.90"),
        ),
    ),
    Seller(
        "S07",
        "Tillhurst Electrical Ltd.",
        "en",
        (
            Item("LED panel, 60 x 60", "LED panel 60x60", "piece", "890.00"),
            Item("Network cable, 305 metres", "CAT6 CABLE 305M", "box", "3250.00"),
            Item("Power strip, six sockets", "Power strip 6-way", "piece", "268.00"),
            Item("Cable tie, 300 mm", "Cable ties 300MM", "bag", "49.60"),
            Item("Emergency exit light", "Exit light emergency", "piece", "735.00"),
        ),
    ),
    Seller(
        "S08",
        "Ostreya Catering Ltd.",
        "en",
        (
            Item("Lunch menu, standard", "Standard lunch menu", "portion", "245.00"),
            Item("Coffee break package", "COFFEE BREAK PKG", "person", "118.00"),
            Item("Fruit basket, large", "Fruit basket L", "basket", "560.00"),
            Item("Sandwich platter", "Platter sandwich", "platter", "1240.00"),
            Item("Bottled water, 0.5 litre", "Water bottled 0.5L", "bottle", "9.75"),
        ),
    ),
)
