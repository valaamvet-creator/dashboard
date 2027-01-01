import datetime as dt
import unittest
from .series import DayTotal
from .seasonal_forecast import forecast
from .metrics import sum_forecasts

class SeasonalTests(unittest.TestCase):
    def setUp(self):
        start=dt.date(2024,1,1); end=dt.date(2027,12,31)
        self.s={start+dt.timedelta(days=i):DayTotal(100,True) for i in range((end-start).days+1)}
        self.today=dt.date(2027,1,1)
    def test_partial_today_does_not_change_trend(self):
        self.s[self.today]=DayTotal(0,False);a=forecast(self.s,self.today)
        self.s[self.today]=DayTotal(90,True);b=forecast(self.s,self.today)
        self.assertEqual(a['k_recent'],b['k_recent']);self.assertEqual(a['year']['point'],b['year']['point'])
    def test_today_above_estimate_preserved(self):
        self.s[self.today]=DayTotal(90000,False);a=forecast(self.s,self.today)
        self.assertGreaterEqual(a['year']['point'],90000)
    def test_missing_base_not_zero(self):
        del self.s[dt.date(2026,6,1)];self.assertIsNone(forecast(self.s,self.today))
    def test_insufficient_trend_falls_back_to_base(self):
        self.today=dt.date(2027,3,1)
        for i in range(56):self.s[self.today-dt.timedelta(days=i+1)]=DayTotal(0,False)
        a=forecast(self.s,self.today);self.assertIsNone(a['k_recent']);self.assertEqual(a['k'],1)
    def test_closed_only_and_damping(self):
        for i in range(56):self.s[self.today-dt.timedelta(days=i+1)]=DayTotal(50,True)
        a=forecast(self.s,self.today);self.assertEqual(a['k_recent'],.5)
        self.assertEqual(a['months'][6]['weight'],.125)
        self.assertGreater(a['months'][6]['factor'],a['months'][0]['factor'])
    def test_year_month_reconciliation(self):
        for d in [self.today,dt.date(2027,6,1),dt.date(2027,12,31),dt.date(2024,2,29)]:
            a=forecast(self.s,d)
            if a:
                self.assertLessEqual(a['year']['low'],a['year']['point']);self.assertLessEqual(a['year']['point'],a['year']['high'])
                past=sum(v.total for day,v in self.s.items() if dt.date(d.year,1,1)<=day<d.replace(day=1))
                self.assertEqual(a['year']['point'],past+sum(m['point'] for m in a['months']))
    def test_all_requires_every_object(self):
        a=forecast(self.s,self.today);self.assertIsNone(sum_forecasts([a,None]))
        b=sum_forecasts([a,a,a]);self.assertEqual(b['year']['point'],3*a['year']['point'])
if __name__=='__main__':unittest.main()
