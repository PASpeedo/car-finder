import unittest
from collector.telegram_notify import chat_fingerprint, protect_chat, recover_chat

class PersistedChatTests(unittest.TestCase):
    def test_round_trip(self):
        token="testing-secret-token"
        chat="1234567890"
        state={"chat_fingerprint":chat_fingerprint(token,chat),
               "chat_cipher_hex":protect_chat(token,chat)}
        self.assertEqual(recover_chat(token,state),chat)
        self.assertNotIn(chat,state["chat_cipher_hex"])
    def test_negative_chat_id(self):
        token="test-token"
        chat="-1001234567890"
        state={"chat_fingerprint":chat_fingerprint(token,chat),
               "chat_cipher_hex":protect_chat(token,chat)}
        self.assertEqual(recover_chat(token,state),chat)
    def test_wrong_token_and_tampering(self):
        token="test-token"
        chat="987654321"
        cipher=protect_chat(token,chat)
        state={"chat_fingerprint":chat_fingerprint(token,chat),
               "chat_cipher_hex":cipher}
        self.assertIsNone(recover_chat("different-token",state))
        state["chat_cipher_hex"]=cipher[:-2]+("00" if cipher[-2:]!="00" else "01")
        self.assertIsNone(recover_chat(token,state))
    def test_each_encryption_uses_fresh_nonce(self):
        token="test-token"
        self.assertNotEqual(protect_chat(token,"123456"),protect_chat(token,"123456"))
if __name__=="__main__":unittest.main()


from datetime import datetime as _dt, timezone as _tz
NOW=_dt.now(_tz.utc).isoformat()


class LooserAlertTests(unittest.TestCase):
    def test_plain_private_911_alerts_without_urgency(self):
        from telegram_notify import qualifies
        self.assertTrue(qualifies({"status":"review","seller_type":"unknown","title":"1979 Porsche 911SC coupe","year":1979,"price":18500,"email_date":NOW}))
    def test_unknown_price_still_alerts(self):
        from telegram_notify import qualifies
        self.assertTrue(qualifies({"status":"review","seller_type":"unknown","title":"Porsche 911 Targa project","year":None,"price":None,"email_date":NOW}))
    def test_over_budget_and_dealer_blocked(self):
        from telegram_notify import qualifies
        self.assertFalse(qualifies({"status":"review","title":"1984 Porsche 911 Carrera","year":1984,"price":45000}))
        self.assertFalse(qualifies({"status":"review","seller_type":"dealer","title":"1984 Porsche 911 Carrera","year":1984,"price":15000}))


class StretchBudgetTests(unittest.TestCase):
    def test_up_to_35k_alerts(self):
        from telegram_notify import qualifies
        self.assertTrue(qualifies({"status":"review","title":"1981 Porsche 911SC","year":1981,"price":34500,"email_date":NOW}))
        self.assertFalse(qualifies({"status":"review","title":"1981 Porsche 911SC","year":1981,"price":36000}))


class FreshnessTests(unittest.TestCase):
    def test_old_email_does_not_alert(self):
        from telegram_notify import qualifies
        self.assertFalse(qualifies({"status":"review","title":"1981 Porsche 911SC","email_date":"2026-11-01T00:00:00+00:00"}))
    def test_new_email_alerts(self):
        from datetime import datetime, timezone
        from telegram_notify import qualifies
        self.assertTrue(qualifies({"status":"review","title":"1981 Porsche 911SC","email_date":datetime.now(timezone.utc).isoformat()}))
