from datetime import date,timedelta
import unittest
from short_stay_capacity import free_beds, quote, extension_charge
class CapacityTests(unittest.TestCase):
    def setUp(self):self.a=date(2026,12,12);self.d=self.a+timedelta(days=3)
    def test_shared(self):self.assertEqual(free_beds(6,self.a,self.d,[(self.a,self.d,1,True,False)]),5)
    def test_peak_overlap(self):self.assertEqual(free_beds(6,self.a,self.d,[(self.a,self.a+timedelta(days=1),2,True,False),(self.a+timedelta(days=1),self.d,4,True,False)]),2)
    def test_exclusive(self):self.assertEqual(free_beds(6,self.a,self.d,[(self.a,self.d,1,False,False)]),0)
    def test_dirty(self):self.assertEqual(free_beds(6,self.a,self.d,[(self.a,self.d,2,True,False)],1),3)
    def test_overdue(self):self.assertEqual(free_beds(6,self.d,self.d+timedelta(days=2),[(self.a,self.d,2,True,True)]),4)
    def test_boundaries(self):self.assertEqual(free_beds(6,self.d,self.d+timedelta(days=1),[(self.a,self.d,6,True,False)]),6)
    def test_capacity_floor(self):self.assertEqual(free_beds(6,self.a,self.d,[(self.a,self.d,8,True,False)]),0)
    def test_prices(self):self.assertEqual(quote(3,2,True,50000,350000,10000,10000,True),370000)
    def test_private(self):self.assertEqual(quote(3,2,True,50000,350000,10000,10000,False),220000)
    def test_extension(self):self.assertEqual(extension_charge(3,5,2,False,50000,350000,10000,True,True),240000)
    def test_weekly(self):self.assertEqual(quote(7,1,False,50000,350000,0,10000,True),360000)
