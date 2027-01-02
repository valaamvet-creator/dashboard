import unittest
from server.series import classify_ticket, TICKET_GROUPS
class NewCashboxTickets(unittest.TestCase):
 def test_new_service_names(self):
  prefix='Услуги связанные с посещением территории рекреационного объекта "Городище Паасо"'
  for suffix,expected in [('', 'full'),(' (дети до 7 лет)','free'),(' (Сортавальский р-н)','free'),(' (прочие льготники)','free'),(' (пенсионеры)','conc'),(' (студенты очной формы обучения)','conc'),(' (группа полный)','grp_full'),(' (группа льготный)','grp_conc')]:
   with self.subTest(suffix=suffix):self.assertEqual(classify_ticket(prefix+suffix),expected)
  self.assertIn('free',TICKET_GROUPS)
