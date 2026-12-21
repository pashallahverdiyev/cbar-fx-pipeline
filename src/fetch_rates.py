import os
import re
import sys
from datetime import datetime, date
from decimal import Decimal, InvalidOperation
import xml.etree.ElementTree as ET

import psycopg2
from psycopg2.extras import execute_values
import requests


def parse_nominal(raw_nominal: str | None) -> Decimal:
    if not raw_nominal:
        return Decimal("1")
    match = re.search(r"(\d+(?:[.,]\d+)?)", raw_nominal.strip())
    if not match:
        return Decimal("1")
    val = Decimal(match.group(1).replace(",", "."))
    return val if val > 0 else Decimal("1")


def parse_decimal(raw_val: str | None) -> Decimal | None:
    if not raw_val:
        return None
    cleaned = raw_val.strip().replace(",", ".")
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


def fetch_xml(target_date: date) -> str:
    base_url = os.getenv("CBAR_BASE_URL", "https://www.cbar.az/currencies").rstrip("/")
    formatted_date = target_date.strftime("%d.%m.%Y")
    url = f"{base_url}/{formatted_date}.xml"
    resp = requests.get(url, timeout=15)
    resp.raise_for_status()
    return resp.text


def parse_rates(xml_text: str, fallback_date: date) -> list[tuple]:
    root = ET.fromstring(xml_text)
    date_attr = root.attrib.get("Date")
    rate_date = fallback_date
    if date_attr:
        for fmt in ("%d.%m.%Y", "%Y-%m-%d"):
            try:
                rate_date = datetime.strptime(date_attr.strip(), fmt).date()
                break
            except ValueError:
                continue

    rows = []
    for valute in root.findall(".//Valute"):
        code = (valute.attrib.get("Code") or "").strip().upper()
        name_el = valute.find("Name")
        nominal_el = valute.find("Nominal")
        value_el = valute.find("Value")

        name = (name_el.text or "").strip() if name_el is not None else ""
        nominal = parse_nominal(nominal_el.text if nominal_el is not None else None)
        rate_val = parse_decimal(value_el.text if value_el is not None else None)

        if not code or rate_val is None or nominal <= 0:
            continue

        unit_rate = (rate_val / nominal).quantize(Decimal("0.000001"))
        rows.append((
            rate_date,
            code,
            name,
            nominal.quantize(Decimal("0.0001")),
            rate_val.quantize(Decimal("0.000001")),
            unit_rate,
        ))
    return rows


def get_db_connection():
    return psycopg2.connect(
        host=os.getenv("DB_HOST", "db"),
        port=int(os.getenv("DB_PORT", "5432")),
        dbname=os.getenv("DB_NAME", "fx_pipeline"),
        user=os.getenv("DB_USER", "fx_user"),
        password=os.getenv("DB_PASSWORD", ""),
    )


def upsert_rates(rows: list[tuple]) -> int:
    if not rows:
        return 0
    sql = """
        INSERT INTO exchange_rates (
            rate_date, currency_code, currency_name, nominal, rate_value, unit_rate
        ) VALUES %s
        ON CONFLICT (rate_date, currency_code) DO UPDATE SET
            currency_name = EXCLUDED.currency_name,
            nominal = EXCLUDED.nominal,
            rate_value = EXCLUDED.rate_value,
            unit_rate = EXCLUDED.unit_rate,
            created_at = NOW();
    """
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            execute_values(cur, sql, rows)
        conn.commit()
    return len(rows)


def main():
    target = date.today()
    if len(sys.argv) > 1:
        target = datetime.strptime(sys.argv[1], "%Y-%m-%d").date()

    xml_text = fetch_xml(target)
    rows = parse_rates(xml_text, target)
    count = upsert_rates(rows)
    print(f"[OK] {target} tarixi üçün {count} valyuta məzənnəsi bazaya yazıldı/yeniləndi.")


if __name__ == "__main__":
    main()
