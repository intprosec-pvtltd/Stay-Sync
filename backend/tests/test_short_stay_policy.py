import unittest
from short_stay_policy import settlement,refund_allowed,temporary_access
class PolicyTests(unittest.TestCase):
    def test_full_deposit(self):
        self.assertEqual(settlement('completed',150000,150000,0,100000)['refundable_deposit'],100000)
    def test_no_full_refund(self):
        self.assertFalse(refund_allowed('refund','completed',150000,150000,0,100000,150000))
    def test_partial_deposit(self):
        self.assertEqual(settlement('completed',150000,80000,0,100000)['refundable_deposit'],30000)
    def test_partial_prior_refund(self):
        self.assertEqual(settlement('completed',150000,150000,40000,100000)['refundable_deposit'],60000)
    def test_no_paid_no_refund(self):
        self.assertFalse(refund_allowed('refund','completed',150000,0,0,100000,1))
    def test_cancel_separate(self):
        self.assertFalse(refund_allowed('refund','cancelled',150000,150000,0,100000,100000))
        self.assertFalse(refund_allowed('cancellation_refund','cancelled',150000,150000,0,100000,150000,'short'))
        self.assertTrue(refund_allowed('cancellation_refund','cancelled',150000,150000,0,100000,150000,'Approved cancellation refund'))
    def test_no_refund_active(self):
        self.assertFalse(refund_allowed('refund','checked_in',150000,150000,0,100000,1))
    def test_access(self):
        for state in ('checked_in','checkout_requested'):
            self.assertTrue(temporary_access(state,1,0,'2026-12-12','2026-12-13'))
        for state in ('approved','completed','cancelled','requested'):
            self.assertFalse(temporary_access(state,1,0,'2026-12-12','2026-12-13'))
        self.assertFalse(temporary_access('checked_in',1,2,'2026-12-12','2026-12-13'))
        self.assertFalse(temporary_access('checked_in',0,0,'2026-12-12','2026-12-13'))
        self.assertFalse(temporary_access('checked_in',1,0,'2026-12-14','2026-12-13'))
if __name__=='__main__':unittest.main()
