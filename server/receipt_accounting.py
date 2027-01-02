"""Receipt-calendar accounting, separate from the shift-based financial series.

No network or source mutations. Money is summed from line sums, never unit prices
or a repeated receipt total. Unknown item revenue is retained, not guessed away.
"""
from __future__ import annotations

import csv
import datetime as dt
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from .series import DayTotal, classify_ticket, parse_day
from .metrics import today_block, week7_block, mtd_block, prev_month_block, ytd_block

FIELDS = ('admission', 'extras', 'other', 'paid', 'free', 'visitors', 'receipt_total')
REFUNDS = {'2', '3', '4', 'PAYBACK', 'REFUND'}


def number(value: str | None) -> Decimal:
    return Decimal((value or '0').replace(' ', '').replace(',', '.'))


def read_receipt_accounting(paths: list[Path]):
    daily = defaultdict(lambda: {k: Decimal(0) for k in FIELDS})
    latest = {}
    unknown = set()
    for path in paths:
        if not path.exists():
            continue
        with path.open(encoding='utf-8-sig', newline='') as f:
            for row in csv.DictReader(f):
                day = parse_day(row.get('receiptDate'))
                if day is None:
                    continue
                sign = -1 if str(row.get('operationType') or '1') in REFUNDS else 1
                qty = abs(number(row.get('quantity'))) * sign
                # The export's sum is in rubles, includes the entire line quantity.
                amount = number(row.get('sum'))
                # Platforma CSV refunds are already negative; raw/other exports may be unsigned.
                if sign < 0:
                    amount = -abs(amount)
                price = number(row.get('price'))
                group = classify_ticket(row.get('name'))
                bucket = 'extras' if group == 'extra' else 'admission' if group else 'other'
                daily[day][bucket] += amount
                daily[day]['receipt_total'] += amount
                if group and group != 'extra':
                    daily[day]['free' if price == 0 else 'paid'] += qty
                    daily[day]['visitors'] += qty
                if group is None:
                    unknown.add(row.get('name') or '')
                stamp = (row.get('receiptDate') or '').replace('.', '-', 2)
                parsed = dt.datetime.fromisoformat(stamp)
                msk = dt.timezone(dt.timedelta(hours=3))
                if parsed.tzinfo is None:
                    parsed = parsed.replace(tzinfo=msk)
                stamp = parsed.astimezone(msk).isoformat(timespec='seconds')
                latest[day] = max(latest.get(day, ''), stamp)
    series = {k: {d: DayTotal(float(v[k]), True) for d, v in daily.items()} for k in FIELDS}
    return series, latest, sorted(unknown)


def blocks(series, today):
    """Use dashboard periods; absence of receipts is unavailable, not zero sales."""
    result = {'today': today_block(series, today), 'week7': week7_block(series, today),
              'mtd': mtd_block(series, today), 'prev_month': prev_month_block(series, today),
              'ytd': ytd_block(series, today)}
    for key, block in result.items():
        if key == 'today':
            present = today in series
        elif key == 'prev_month':
            present = any(d.strftime('%Y-%m') == block['month'] for d in series)
        else:
            present = any(block['from'] <= d.isoformat() <= block['to'] for d in series)
        if not present:
            block['value'] = None
            block['pct'] = None
            if key == 'week7':
                block['avg_day'] = None
    return result


def build_receipt_accounting(paths, authoritative, today):
    series, latest, unknown = read_receipt_accounting(paths)
    result = {'basis': 'receipt_calendar_line_sums', 'components': {}, 'unknown_item_names': unknown,
              'latest_receipt_at': max(latest.values()) if latest else None,
              'source_files_modified_at': [dt.datetime.fromtimestamp(p.stat().st_mtime, dt.timezone.utc).isoformat()
                                           for p in paths if p.exists()],
              'current_day_open': True,
              'reconciliation_note': 'Позиции чеков учитываются по дате продажи, дневной финансовый итог — по дате открытия смены. Сегодня API и выгрузка позиций могут иметь разное время получения. Остаток не распределяется по категориям.',
              'free_note': 'Только оформленные бесплатные билеты; отсутствие таких билетов в истории не доказывает отсутствие бесплатных гостей.'}
    for key in FIELDS:
        result['components'][key] = blocks(series[key], today)
    result['components']['accounted_revenue'] = {
        'today': today_block(authoritative, today), 'week7': week7_block(authoritative, today),
        'mtd': mtd_block(authoritative, today), 'prev_month': prev_month_block(authoritative, today),
        'ytd': ytd_block(authoritative, today)}
    average = {}
    for period in ('today', 'week7', 'mtd', 'prev_month', 'ytd'):
        entry = result['components']['admission'][period]
        paid = result['components']['paid'][period]
        # Do not round the operands before division; display values are rubles/person.
        cur = round(entry['value'] / paid['value'], 2) if paid['value'] and paid['value'] > 0 else None
        prev = round(entry['prev'] / paid['prev'], 2) if entry['prev'] is not None and paid['prev'] and paid['prev'] > 0 else None
        average[period] = {'value': cur, 'prev': prev,
                           'pct': round((cur / prev - 1) * 100) if cur is not None and prev and prev > 0 else None}
        # The current open day is never comparable to a full previous day.
        for component in result['components'].values():
            if period == 'today':
                component[period]['complete'] = False
                component[period]['pct'] = None
        if period == 'today':
            average[period]['pct'] = None
    result['average_paid_entry'] = average
    return result
