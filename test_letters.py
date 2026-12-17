import unittest
from datetime import date

import letters

BASE = {"id": 1, "requester": "Anna Example", "received": "2026-12-09", "due": "2027-01-08",
        "law": "both"}


class LetterTests(unittest.TestCase):
    def test_full_answer_with_encrypted_email(self):
        text = letters.answer_letter(dict(BASE, decision="full", delivery="encrypted_email",
                                          delivery_detail="SMS to the registered phone number"))
        self.assertIn("en annexe", text)
        self.assertIn("chiffré", text)
        self.assertIn("SMS", text)
        self.assertIn("art. 25 LPD et l'art. 15 RGPD", text)
        self.assertNotIn("Motif", text)

    def test_acknowledgement_gives_date_deadline_and_free_of_charge(self):
        text = letters.acknowledgement(dict(BASE, request_type="access", channel="phone"))
        self.assertIn("2026-12-09", text)
        self.assertIn("par téléphone", text)
        self.assertIn("2027-01-08", text)
        self.assertIn("gratuite", text)
        self.assertNotIn("copie de pièce", text.replace("sans vous demander de copie", ""))
        other = letters.acknowledgement(dict(BASE, request_type="erasure"))
        self.assertNotIn("gratuite", other)

    def test_full_answer_says_it_is_free(self):
        self.assertIn("gratuite", letters.answer_letter(dict(BASE, decision="full")))

    def test_partial_names_ground_and_reason(self):
        text = letters.answer_letter(dict(BASE, decision="partial", decision_ground="third_party",
                                          decision_note="Names a colleague"))
        self.assertIn("n'ont pas été communiquées", text)
        self.assertIn("art. 26, al. 1, let. b, LPD", text)
        self.assertIn("Names a colleague", text)

    def test_refusal_and_deferral(self):
        refusal = letters.answer_letter(dict(BASE, decision="refused", decision_ground="unfounded",
                                             decision_note="Abusive"))
        self.assertIn("ne pouvons pas y donner suite", refusal)
        self.assertIn("PFPDT", refusal)
        deferral = letters.answer_letter(dict(BASE, decision="deferred", decision_ground="formal_law",
                                              decision_note="Secret"))
        self.assertIn("reportons", deferral)

    def test_registered_post_and_usb(self):
        post = letters.answer_letter(dict(BASE, decision="full", delivery="registered_post",
                                          delivery_detail="RR 123"))
        self.assertIn("recommandé", post)
        self.assertIn("RR 123", post)
        usb = letters.answer_letter(dict(BASE, decision="full", delivery="usb_in_person"))
        self.assertIn("clé USB chiffrée", usb)

    def test_extension_and_identity_letters(self):
        text = letters.extension_notice(BASE, date(2027, 2, 8), "Several systems")
        self.assertIn("2027-02-08", text)
        self.assertIn("2027-01-08", text)
        self.assertIn("Several systems", text)
        self.assertIn("Nous ne vous demandons pas de copie", letters.identity_request(BASE))


if __name__ == "__main__":
    unittest.main()
