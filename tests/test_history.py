import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from update_history import fold_history, instant, refresh_due, status_emoji

class HistoryTest(unittest.TestCase):
    def status(self,food='西兰花',emoji=':broccoli:'):
        return {'message':'会说话的'+food,'emoji':emoji,'emojiHTML':'<div>🥦</div>' if emoji==':broccoli:' else '<div>🍓</div>'}
    def test_first_observation_does_not_backdate(self):
        s=self.status(); s['updatedAt']='2020-01-01T00:00:00Z'
        h,changed=fold_history([],s,instant('2026-11-16T08:00:00Z'))
        self.assertTrue(changed); self.assertEqual(h[0]['start'],'2026-11-16T08:00:00+00:00')
        self.assertEqual(h[0]['emoji'],'🥦')
    def test_unchanged_is_idempotent(self):
        h,_=fold_history([],self.status(),instant('2026-11-16T08:00:00Z'))
        self.assertEqual(fold_history(h,self.status(),instant('2026-11-16T09:00:00Z')),(h,False))
    def test_same_day_change_keeps_positive_interval(self):
        h,_=fold_history([],self.status(),instant('2026-11-16T08:00:00Z'))
        result,_=fold_history(h,self.status('草莓',':strawberry:'),instant('2026-11-16T09:00:00Z'))
        self.assertEqual(len(result),2)
        self.assertGreater(instant(result[0]['end']),instant(result[0]['start']))
        self.assertIsNone(h[0]['end'])
    def test_emoji_only_change_is_recorded(self):
        h,_=fold_history([],self.status(),instant('2026-11-16T08:00:00Z'))
        r,changed=fold_history(h,self.status(emoji=':strawberry:'),instant('2026-11-16T09:00:00Z'))
        self.assertTrue(changed); self.assertEqual(len(r),2)
    def test_clear_and_return_preserve_gap(self):
        h,_=fold_history([],self.status(),instant('2026-11-16T08:00:00Z'))
        h,changed=fold_history(h,None,instant('2026-11-17T08:00:00Z'))
        self.assertTrue(changed); self.assertIsNotNone(h[-1]['end'])
        r,_=fold_history(h,self.status(),instant('2026-11-20T08:00:00Z'))
        self.assertEqual(len(r),2); self.assertNotEqual(r[0]['end'],r[1]['start'])
    def test_private_expired_and_unrelated_are_not_recorded(self):
        for extra in [{'organization':{'__typename':'Organization'}},{'expiresAt':'2026-01-01T00:00:00Z'},{'message':'Working'}]:
            status=self.status(); status.update(extra)
            self.assertEqual(fold_history([],status,instant('2026-11-16')) ,([],False))
    def test_late_weekly_refresh(self):
        state={'rendered_at':'2026-11-01T08:00:00Z'}
        self.assertTrue(refresh_due(state,instant('2026-11-09T08:00:00Z')))
        self.assertFalse(refresh_due(state,instant('2026-11-06T08:00:00Z')))
    def test_shortcode_without_html_survives(self):
        self.assertEqual(status_emoji({'emoji':':octocat:'}),':octocat:')
    def test_backfilled_current_status_is_not_restarted_by_sync(self):
        h=[{'status':'会说话的西兰花','food':'西兰花','emoji':'🥦',
            'start':'2026-07-15T16:00:00+00:00','end':None,
            'source':'user_reported','start_precision':'approximate_day'}]
        result,changed=fold_history(h,self.status(),instant('2026-11-16T10:00:00Z'))
        self.assertFalse(changed)
        self.assertEqual(result,h)
    def test_future_change_appends_after_backfilled_history(self):
        h=[{'status':'会说话的西兰花','food':'西兰花','emoji':'🥦',
            'start':'2026-07-15T16:00:00+00:00','end':None,
            'source':'user_reported','start_precision':'approximate_day'}]
        now=instant('2026-11-20T10:00:00Z')
        result,changed=fold_history(h,self.status('草莓',':strawberry:'),now)
        self.assertTrue(changed)
        self.assertEqual(len(result),2)
        self.assertEqual(result[0]['start'],h[0]['start'])
        self.assertEqual(result[0]['source'],'user_reported')
        self.assertEqual(instant(result[0]['end']),now)
        self.assertEqual(instant(result[1]['start']),now)

if __name__=='__main__': unittest.main()
