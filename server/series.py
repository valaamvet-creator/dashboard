"""Чтение дневного ряда выручки объекта p1 из локальных файлов сервера.

Ничего не скачивает: только CSV/JSON, уже лежащие в revenue_sources/.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional, Tuple


@dataclass(frozen=True)
class DayValue:
    day: float = 0.0        # дневные кассы (Платформа ОФД)
    night: float = 0.0      # ночная касса (ОФД.ру)
    complete: bool = True   # False — за дату не удалось получить одну из касс

    @property
    def total(self) -> float:
        return self.day + self.night


@dataclass(frozen=True)
class DayTotal:
    """Дневная выручка объекта без разбивки по кассам (Водопады, «Всё»)."""
    total: float = 0.0
    complete: bool = True


def parse_day(value: Optional[str]) -> Optional[dt.date]:
    value = (value or "").strip()
    if len(value) < 10:
        return None
    head = value[:10]
    if head[4] == "." and head[7] == ".":          # 2025.01.01 — так пишет выгрузка чеков Платформы ОФД
        head = head.replace(".", "-")
    try:
        return dt.date.fromisoformat(head)
    except ValueError:
        return None


def _num(value: Optional[str]) -> float:
    try:
        return float((value or "0").replace(" ", "").replace(",", "."))
    except ValueError:
        return 0.0


def read_day_z(path: Path) -> Dict[dt.date, float]:
    """Дневные кассы по Z-отчётам: выручка дня = incomeSumm − refundIncomeSumm, дата — открытие смены."""
    result: Dict[dt.date, float] = defaultdict(float)
    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            day = parse_day(row.get("shiftOpenDate"))
            if not day:
                continue
            result[day] += _num(row.get("incomeSumm")) - _num(row.get("refundIncomeSumm"))
    return dict(result)


def read_night_sell(path: Path) -> Dict[dt.date, float]:
    """Ночная касса по чекам. В CSV одна строка на позицию — считаем каждый чек один раз."""
    result: Dict[dt.date, float] = defaultdict(float)
    if not path.exists():
        return {}
    seen: set = set()
    with path.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            day = parse_day(row.get("receiptDate"))
            if not day:
                continue
            key = (row.get("rqId") or "", row.get("fiscalDocumentNumber") or "", row.get("requestNumber") or "")
            if key in seen:
                continue
            seen.add(key)
            op = str(row.get("operationType") or "1")
            sign = -1 if op in {"2", "3", "PAYBACK", "REFUND"} else 1
            result[day] += sign * _num(row.get("totalSum") or row.get("amount"))
    return dict(result)


def read_sync_dump(path: Path) -> Tuple[Dict[dt.date, DayValue], Optional[dt.datetime]]:
    """Дамп дневного ряда, который пишет sync_paaso_revenue_google_sheet.py (см. server/patches/)."""
    if not path.exists():
        return {}, None
    data = json.loads(path.read_text(encoding="utf-8"))
    days: Dict[dt.date, DayValue] = {}
    for key, v in (data.get("days") or {}).items():
        day = parse_day(key)
        if not day:
            continue
        days[day] = DayValue(float(v.get("day") or 0), float(v.get("night") or 0), bool(v.get("complete", True)))
    updated: Optional[dt.datetime] = None
    if data.get("updated_at"):
        try:
            updated = dt.datetime.fromisoformat(str(data["updated_at"]))
        except ValueError:
            updated = None
    return days, updated


def merge_series(
    day: Dict[dt.date, float],
    night: Dict[dt.date, float],
    dump: Dict[dt.date, DayValue],
) -> Dict[dt.date, DayValue]:
    """База — CSV (оба года), поверх — дамп sync-скрипта (в нём сегодняшний день из API)."""
    result: Dict[dt.date, DayValue] = {}
    for d in set(day) | set(night):
        result[d] = DayValue(day.get(d, 0.0), night.get(d, 0.0), True)
    for d, fresh in dump.items():
        previous = result.get(d)
        if previous is None:
            result[d] = fresh
            continue
        # Дамп зависит от промежуточной Google-вкладки. Если её очистили, но
        # запись оборвалась, в дамп попадают нули. Они не должны затирать
        # авторитетные локальные Z-отчёты и чеки за закрытые дни.
        result[d] = DayValue(
            fresh.day if fresh.day != 0 or previous.day == 0 else previous.day,
            fresh.night if fresh.night != 0 or previous.night == 0 else previous.night,
            fresh.complete,
        )
    return result


def read_daily_total_csv(path: Path) -> Dict[dt.date, DayTotal]:
    """Дневной ряд объекта из CSV с колонками date,total (остальные колонки игнорируются)."""
    if not path.exists():
        return {}
    result: Dict[dt.date, DayTotal] = {}
    with path.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            day = parse_day(row.get("date"))
            if not day:
                continue
            result[day] = DayTotal(_num(row.get("total")), True)
    return result


def read_waterfalls_dump(path: Path) -> Dict[dt.date, DayTotal]:
    """Ряд объекта w1 из дампа sync-скрипта: поля wf1, wf2, wf_complete (дни без них пропускаются)."""
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    result: Dict[dt.date, DayTotal] = {}
    for key, v in (data.get("days") or {}).items():
        day = parse_day(key)
        if not day or not isinstance(v, dict) or "wf1" not in v:
            continue
        result[day] = DayTotal(float(v.get("wf1") or 0) + float(v.get("wf2") or 0), bool(v.get("wf_complete", True)))
    return result


def sum_series(a: Dict[dt.date, object], b: Dict[dt.date, object]) -> Dict[dt.date, DayTotal]:
    """Объект «Всё»: сумма двух рядов по датам; день полный, только если полны оба слагаемых."""
    result: Dict[dt.date, DayTotal] = {}
    for d in set(a) | set(b):
        parts = [x for x in (a.get(d), b.get(d)) if x is not None]
        result[d] = DayTotal(sum(x.total for x in parts), all(x.complete for x in parts))
    return result


read_waterfalls_csv = read_daily_total_csv  # старое имя


# --- Посетители объекта p1 по билетам в чеках -------------------------------------------------------

TICKET_GROUPS = ("full", "conc", "grp_full", "grp_conc", "free", "extra")
_EXTRA_WORDS = ("вездеход", "раутакангус")   # экспериментальные доп. маршруты — не посетители


def classify_ticket(name: Optional[str]) -> Optional[str]:
    """Название позиции чека → группа билета. None — не билет (булка, пустое)."""
    n = (name or "").strip().lower().lstrip("0123456789. ")
    if not n:
        return None
    # Owner confirmed: these legacy names are main Paaso admission, not add-ons.
    if n in {"гора", "льготный гора"}:
        return "conc" if "льгот" in n else "full"
    if any(w in n for w in _EXTRA_WORDS):
        return "extra"
    # New cashbox uses service names rather than the older numbered tickets.
    if n.startswith("услуги") and "паасо" in n:
        tail = n[n.rfind("(") + 1:].rstrip(")").strip() if "(" in n else ""
        if not tail:
            return "full"
        if any(w in tail for w in ("дети до 7", "прочие льгот", "сортавальск")):
            return "free"
        if "груп" in tail:
            return "grp_conc" if "льгот" in tail else "grp_full"
        return "conc"
    group = "груп" in n            # «групповой» и опечатка «груповой»
    conc = "льгот" in n
    if group:
        return "grp_conc" if conc else "grp_full"
    if conc:
        return "conc"
    if "билет" in n or "полн" in n:
        return "full"
    return None


@dataclass(frozen=True)
class TicketDay:
    groups: Dict[str, int]
    complete: bool = True

    @property
    def total(self) -> int:
        """Посетители = все билеты, кроме экспериментальных доп. маршрутов."""
        return sum(v for k, v in self.groups.items() if k != "extra")


def _count_tickets(path: Path, acc: Dict[dt.date, Dict[str, int]], classify=classify_ticket, groups=TICKET_GROUPS) -> None:
    if not path.exists():
        return
    with path.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            group = classify(row.get("name"))
            day = parse_day(row.get("receiptDate"))
            if not group or not day:
                continue
            sign = -1 if str(row.get("operationType") or "1") in {"2", "3", "PAYBACK", "REFUND"} else 1
            qty = int(round(_num(row.get("quantity")))) or 1
            acc.setdefault(day, {g: 0 for g in groups})[group] += sign * qty


def read_paaso_tickets(day_receipts: Path, night_sell: Path) -> Dict[dt.date, TicketDay]:
    """Дневные кассы (позиции чеков) + ночной терминал (его билет — полный)."""
    acc: Dict[dt.date, Dict[str, int]] = {}
    _count_tickets(day_receipts, acc)
    _count_tickets(night_sell, acc)
    return {d: TicketDay(g, True) for d, g in acc.items()}


# --- Посетители объекта w1: категория билета — в скобках в конце названия услуги -------------------

W1_TICKET_GROUPS = ("full", "conc", "grp_full", "grp_conc", "free")
_W1_FREE = ("дети до 7", "прочие льгот", "сортавальск")


def classify_waterfalls_ticket(name: Optional[str]) -> Optional[str]:
    n = (name or "").strip().lower()
    if not n:
        return None
    tail = n[n.rfind("(") + 1:].rstrip(")").strip() if "(" in n else ""
    if not tail:
        return "full"
    if any(w in tail for w in _W1_FREE):
        return "free"
    if "групп" in tail:
        return "grp_conc" if "льгот" in tail else "grp_full"
    return "conc"          # дети 8–16, пенсионеры, многодетные, студенты, ветераны, жители РК


def read_waterfalls_tickets(receipts: Path, extra_csv: Optional[Path] = None) -> Dict[dt.date, TicketDay]:
    """Чеки касс объекта + (опционально) статичный CSV доп. кассы с готовыми колонками групп (date,grp_full,grp_conc,…)."""
    acc: Dict[dt.date, Dict[str, int]] = {}
    _count_tickets(receipts, acc, classify_waterfalls_ticket, W1_TICKET_GROUPS)
    if extra_csv is not None and extra_csv.exists():
        with extra_csv.open(encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                day = parse_day(row.get("date"))
                if not day:
                    continue
                groups = acc.setdefault(day, {g: 0 for g in W1_TICKET_GROUPS})
                for g in W1_TICKET_GROUPS:
                    if row.get(g):
                        groups[g] += int(round(_num(row.get(g))))
    return {d: TicketDay(g, True) for d, g in acc.items()}
