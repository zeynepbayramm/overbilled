"""Writes the contract text. The same terms are worded in several ways and two languages."""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from random import Random

from overbilled.money import format_amount
from overbilled.world.catalogue import Seller

_MONTHS_TR = "Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık".split()
_MONTHS_EN = (
    "January February March April May June July August September October November December".split()
)


@dataclass
class Terms:
    """The truth behind a contract. Products are numbered by their place in the catalogue."""

    prices: list[Decimal]
    list_prices: list[Decimal]  # the supplier's public price, mentioned but not agreed
    amended: dict[int, Decimal]
    amended_from: date
    order_rule: tuple[int, int, int]  # product, minimum quantity in one order, percent
    annual_rule: tuple[int, int, int]  # product, yearly quantity to exceed, percent
    price_clause: dict[int, str] = field(default_factory=dict)
    amended_clause: dict[int, str] = field(default_factory=dict)

    def price(self, product: int, day: date) -> Decimal:
        if product in self.amended and day >= self.amended_from:
            return self.amended[product]
        return self.prices[product]

    def price_clause_on(self, product: int, day: date) -> str:
        if product in self.amended and day >= self.amended_from:
            return self.amended_clause[product]
        return self.price_clause[product]


ORDER_CLAUSE, ANNUAL_CLAUSE = "5.1", "5.2"


def write_contract(seller: Seller, terms: Terms, random: Random) -> list[dict[str, str]]:
    """Returns the clauses of the contract and its amendment, and notes where prices ended up."""
    tr = seller.language == "tr"
    clauses: list[tuple[str, str, str]] = []

    def add(number: str, turkish: str, english: str, document: str = "") -> None:
        name = document or ("Tedarik Sözleşmesi" if tr else "Supply Agreement")
        clauses.append((name, number, turkish if tr else english))

    def amount(value: Decimal) -> str:
        return f"{format_amount(value, seller.language)} TL"

    def day(value: date) -> str:
        months = _MONTHS_TR if tr else _MONTHS_EN
        return f"{value.day} {months[value.month - 1]} {value.year}"

    add(
        "1.1",
        f"İşbu sözleşme {seller.name} (Tedarikçi) ile Alıcı arasında yapılmıştır.",
        f"This agreement is made between {seller.name} (the Supplier) and the Buyer.",
    )
    add(
        "2.1",
        "Sözleşme 1 Ocak 2026 tarihinde yürürlüğe girer ve 31 Aralık 2026 tarihinde sona erer.",
        "The agreement takes effect on 1 January 2026 and ends on 31 December 2026.",
    )
    add(
        "3.1",
        "Teslimat, siparişin alınmasından itibaren 5 iş günü içinde yapılır. "
        "Bir sipariş birden fazla parti hâlinde teslim edilebilir.",
        "Goods are delivered within 5 working days of the order. "
        "One order may be delivered in several parts.",
    )
    add(
        "3.2",
        "Tedarikçi yalnızca teslim edilmiş miktarı fatura edebilir.",
        "The Supplier may invoice only the quantity that has been delivered.",
    )

    _write_prices(seller, terms, random, add, amount)

    product, minimum, percent = terms.order_rule
    item = seller.items[product]
    add(
        ORDER_CLAUSE,
        random.choice(
            (
                f"Tek bir siparişte en az {minimum} {item.unit} {item.contract_name} alınması "
                f"hâlinde, bu kalemde %{percent} indirim uygulanır.",
                f"{item.contract_name} için sipariş miktarı {minimum} {item.unit} veya üzerindeyse "
                f"Tedarikçi bu kalemin bedelinden yüzde {percent} indirim yapar.",
            )
        ),
        random.choice(
            (
                f"If a single order contains at least {minimum} units of {item.contract_name}, "
                f"a discount of {percent}% applies to that line.",
                f"Orders of {minimum} or more units of {item.contract_name} are invoiced for that "
                f"line at {percent} percent below the agreed price.",
            )
        ),
    )
    product, minimum, percent = terms.annual_rule
    item = seller.items[product]
    add(
        ANNUAL_CLAUSE,
        f"Bir takvim yılı içinde fatura edilen toplam {item.contract_name} miktarı {minimum} "
        f"{item.unit} sınırını aştıktan sonra, aynı yılın sonraki faturalarında bu kaleme "
        f"%{percent} indirim uygulanır.",
        f"Once the total quantity of {item.contract_name} invoiced in a calendar year has exceeded "
        f"{minimum} units, a discount of {percent}% applies to this item on all later invoices of "
        "that year.",
    )
    add(
        "6.1",
        "Faturalar tebliğ tarihinden itibaren 30 gün içinde ödenir. "
        "Geciken ödemelere aylık %2 vade farkı uygulanabilir.",
        "Invoices are payable within 30 days of receipt. "
        "Late payments may be charged 2% interest per month.",
    )
    add(
        "6.2",
        "Aynı sipariş için birden fazla fatura düzenlenemez.",
        "No order may be invoiced more than once.",
    )
    add(
        "7.1",
        "Fiyatlar ancak iki tarafın imzaladığı bir ek protokol ile değiştirilebilir. "
        "Değişiklik, protokolde yazılı tarihten önceki faturalara uygulanmaz.",
        "Prices can be changed only by an amendment signed by both parties. "
        "A change does not apply to invoices issued before the date stated in the amendment.",
    )
    add(
        "8.1",
        "Taraflar bu sözleşme kapsamında öğrendikleri bilgileri 3 yıl süreyle gizli tutar.",
        "Both parties keep information obtained under this agreement confidential for 3 years.",
    )
    add(
        "9.1",
        "Faturaya itirazlar yazılı olarak bildirilir ve 15 gün içinde yanıtlanır.",
        "Objections to an invoice are made in writing and answered within 15 days.",
    )

    amendment = "Ek Protokol 1" if tr else "Amendment 1"
    for position, (product, price) in enumerate(terms.amended.items(), start=1):
        item = seller.items[product]
        number = f"A1.{position}"
        terms.amended_clause[product] = number
        add(
            number,
            f"{item.contract_name} için sözleşmede belirlenen birim fiyat, "
            f"{day(terms.amended_from)} tarihinden itibaren {amount(price)} olarak "
            "değiştirilmiştir.",
            f"With effect from {day(terms.amended_from)}, the unit price of {item.contract_name} "
            f"set in the agreement is changed to {amount(price)}.",
            document=amendment,
        )
    return [
        {
            "supplier_id": seller.supplier_id,
            "document": document,
            "clause": number,
            "language": seller.language,
            "text": text,
        }
        for document, number, text in clauses
    ]


def _write_prices(seller: Seller, terms: Terms, random: Random, add, amount) -> None:
    if random.random() < 0.5:  # one price list
        rows = [
            f"- {item.contract_name}: {amount(price)} / {item.unit}"
            for item, price in zip(seller.items, terms.prices, strict=True)
        ]
        add(
            "4.1",
            "\n".join(["KDV hariç birim fiyatlar:", *rows]),
            "\n".join(["Unit prices excluding VAT:", *rows]),
        )
        terms.price_clause = dict.fromkeys(range(len(seller.items)), "4.1")
        return
    for product, item in enumerate(seller.items):  # one sentence per product
        number = f"4.{product + 1}"
        price, listed = amount(terms.prices[product]), amount(terms.list_prices[product])
        add(
            number,
            random.choice(
                (
                    f"{item.contract_name} ürününün KDV hariç birim fiyatı {price} olarak "
                    "kararlaştırılmıştır.",
                    f"Tedarikçinin {item.contract_name} için liste fiyatı {listed} olmakla "
                    f"birlikte, Alıcıya uygulanacak birim fiyat {price} tutarındadır.",
                )
            ),
            random.choice(
                (
                    f"The Supplier sells {item.contract_name} to the Buyer at {price} per "
                    f"{item.unit}, excluding VAT.",
                    f"While the list price of {item.contract_name} is {listed}, the Buyer pays "
                    f"{price} per {item.unit}.",
                )
            ),
        )
        terms.price_clause[product] = number
