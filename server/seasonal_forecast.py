"""Trial v2: prior-year seasonal base; paired closed-day trend decays with horizon."""
import calendar
import datetime as dt

def forecast(series, today):
    year_start = dt.date(today.year, 1, 1)
    last_closed = today - dt.timedelta(days=1)
    pairs = []
    for i in range(56):
        d = last_closed - dt.timedelta(days=i)
        a, b = series.get(d), series.get(d-dt.timedelta(days=364))
        if a is not None and b is not None and a.complete and b.complete:
            pairs.append((d, a.total, b.total))
    denom = sum(p[2] for p in pairs)
    trend = sum(p[1] for p in pairs)/denom if len(pairs)>=28 and denom>0 else None
    notes = []
    if trend is None:
        notes.append('Недостаточно полных пар дней: база без коррекции')
    def previous(d):
        try: return d.replace(year=d.year-1)
        except ValueError: return d.replace(year=d.year-1,day=28)
    d = today
    while d.year == today.year:
        b = series.get(previous(d))
        if b is None or not b.complete:
            return None
        d += dt.timedelta(days=1)
    closed = [d for d,v in series.items() if year_start<=d<today and v.complete]
    if (today-year_start).days != len(closed):
        notes.append('Есть пропуски факта: итог предварительный')
    current = series.get(today)
    observed = current.total if current is not None else 0.0
    if current is None or not current.complete:
        notes.append('Сегодняшний факт отсутствует или неполон; день оценён по базе')
    months=[]
    for m in range(today.month,13):
        start=dt.date(today.year,m,1)
        end=dt.date(today.year,m,calendar.monthrange(today.year,m)[1])
        weight=2**(-(m-today.month)/2)
        k=1+((trend if trend is not None else 1)-1)*weight
        base=sum(series[previous(max(start,today)+dt.timedelta(days=n))].total for n in range((end-max(start,today)).days+1))
        fact=sum(v.total for d,v in series.items() if start<=d<today)
        live=observed if m==today.month else 0.0
        point=fact+live+max(base*k-live,0.0)
        lo=fact+live+max(base*min(k,1.0)-live,0.0)
        hi=fact+live+max(base*max(k,1.0)-live,0.0)
        months.append(dict(m=m,fact=round(fact+live) if m==today.month else None,point=round(point),low=round(lo),high=round(hi),weight=round(weight,4),factor=round(k,4)))
    past=sum(v.total for d,v in series.items() if year_start<=d<today.replace(day=1))
    return dict(method='seasonal_v2_trial',k_ytd=None,k_recent=None if trend is None else round(trend,4),k=months[0]['factor'],recent_days=56,paired_days=len(pairs),
        last_complete_day=max(closed).isoformat() if closed else None,
        trend_last_day=max((p[0] for p in pairs),default=last_closed).isoformat() if pairs else None,
        notes=notes,range_kind='scenarios_not_confidence_interval',months=months,
        year=dict(fact=round(sum(v.total for d,v in series.items() if year_start<=d<=today)),point=round(past+sum(m['point'] for m in months)),low=round(past+sum(m['low'] for m in months)),high=round(past+sum(m['high'] for m in months)),prev_year=round(sum(v.total for d,v in series.items() if d.year==today.year-1))))
