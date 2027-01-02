import csv
import datetime as dt
import tempfile
import unittest
from pathlib import Path

from server.receipt_accounting import read_receipt_accounting, build_receipt_accounting
from server.series import DayTotal


class ReceiptAccounting(unittest.TestCase):
    def fixture(self, path):
        rows = [
            ['2026.01.02 10:00:00.000', 'Гора', '2', '600', '1200', '1'],
            ['2026.01.02 10:01:00.000', 'Льготный гора', '1', '550', '550', '1'],
            ['2026.01.02 10:02:00.000', 'Вездеход', '2', '700', '1400', '1'],
            ['2026.01.02 10:03:00.000', 'Раутакангус тропа', '1', '200', '200', '1'],
            ['2026.01.02 10:04:00.000', 'булка', '1', '50', '50', '1'],
            ['2027.01.02 10:00:00.000', 'Гора', '2', '800', '1600', '1'],
            ['2027.01.02 10:01:00.000', 'Льготный гора', '1', '700', '700', '1'],
            ['2027.01.02 10:02:00.000', 'Гора', '1', '800', '-800', '2'],
            ['2027.01.02 10:03:00.000', 'Услуги Паасо (дети до 7 лет)', '3', '0', '0', '1'],
            ['2027-01-02T10:04:00+03:00', 'Услуги Паасо (дети до 7 лет)', '1', '0', '0', '2'],
        ]
        with path.open('w') as f:
            w = csv.writer(f)
            w.writerow(['receiptDate', 'name', 'quantity', 'price', 'sum', 'operationType'])
            w.writerows(rows)

    def test_calendar_lines_refunds_free_and_addons(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/'r.csv'; self.fixture(p)
            series, latest, unknown = read_receipt_accounting([p])
            d = dt.date(2027,1,2)
            self.assertEqual(series['admission'][d].total, 1500)
            self.assertEqual(series['paid'][d].total, 2)
            self.assertEqual(series['free'][d].total, 2)
            self.assertEqual(series['visitors'][d].total, 4)
            self.assertEqual(unknown, ['булка'])
            for day in series['receipt_total']:
                self.assertEqual(sum(series[k][day].total for k in ('admission','extras','other')), series['receipt_total'][day].total)
                self.assertEqual(series['paid'][day].total + series['free'][day].total, series['visitors'][day].total)
            self.assertEqual(series['extras'][dt.date(2026,1,2)].total, 1600)
            self.assertEqual(series['other'][dt.date(2026,1,2)].total, 50)
            self.assertEqual(latest[d], '2027-01-02T10:04:00+03:00')

    def test_separate_authoritative_series_and_average(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/'r.csv'; self.fixture(p)
            d = dt.date(2027,1,2)
            b = build_receipt_accounting([p], {d:DayTotal(1700)}, d)
            c = b['components']
            self.assertEqual(c['accounted_revenue']['mtd']['value'],1700)
            self.assertEqual(c['receipt_total']['mtd']['value'],1500)
            self.assertEqual(b['average_paid_entry']['mtd']['value'],750)
            self.assertEqual(c['paid']['mtd']['prev'],3)
            self.assertIsNone(c['paid']['today']['pct'])
            self.assertFalse(c['paid']['today']['complete'])
            self.assertEqual(c['free']['mtd']['prev'],0)
            self.assertIn('не доказывает',b['free_note'])

    def test_signed_and_unsigned_multiline_refunds_are_subtracted_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'r.csv'
            with p.open('w') as f:
                w=csv.writer(f);w.writerow(['receiptDate','name','quantity','price','sum','operationType'])
                w.writerows([
                    ['2027.01.01 10:00:00.000','Гора','1','800','800','1'],
                    ['2027.01.01 10:00:00.000','Льготный гора','1','700','700','1'],
                    ['2027.01.01 11:00:00.000','Гора','1','800','-800','2'],
                    ['2027.01.01 11:00:00.000','Льготный гора','1','700','-700','2'],
                    ['2027.01.01 12:00:00.000','Гора','1','800','800','1'],
                    ['2027.01.01 13:00:00.000','Гора','1','800','800','2']])
            c,_,_=read_receipt_accounting([p]);d=dt.date(2027,1,1)
            self.assertEqual(c['admission'][d].total,0)
            self.assertEqual(c['paid'][d].total,0)

    def test_missing_receipts_are_not_zero_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            b=build_receipt_accounting([Path(tmp)/'missing.csv'],{},dt.date(2027,1,2))
            self.assertIsNone(b['components']['admission']['mtd']['prev'])
            self.assertIsNone(b['average_paid_entry']['mtd']['value'])
            self.assertIsNone(b['latest_receipt_at'])

class ReceiptAccountingBuild(unittest.TestCase):
    def test_components_in_published_payload_are_separate_and_exact(self):
        from tests.test_build import run
        data, _ = run()
        p = data['objects']['p1']
        c = p['receipt_accounting']['components']
        for period in ('today','week7','mtd','prev_month','ytd'):
            with self.subTest(period=period):
                for side in ('value','prev'):
                    total=c['receipt_total'][period][side]
                    if total is not None:
                        self.assertEqual(total, sum((c[k][period][side] or 0) for k in ('admission','extras','other')))
                    guests=c['visitors'][period][side]
                    if guests is not None:
                        self.assertEqual(guests, (c['paid'][period][side] or 0)+(c['free'][period][side] or 0))
                        self.assertEqual(guests, p['people'][period][side])
                    self.assertEqual(c['admission'][period][side], p[period][side])
        self.assertEqual(p['revenue_basis'], 'admission_tickets_only')
        self.assertNotIn('extra', p['people_groups'])
        self.assertNotIn('receipt_accounting',data['objects']['w1'])
        self.assertNotIn('receipt_accounting',data['objects']['v1'])
