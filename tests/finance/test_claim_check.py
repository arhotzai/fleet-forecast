from fleet_erp.financial.claim_check import check_claim

LEASE = {"Currency": "USD", "Delivery_Date": "2025-01-01", "Redelivery_Date": "2030-12-31"}
RATE = {"Reimbursable": "Yes", "Reimbursement_Cap": 2_500_000, "Params": {}}
SV = [{"start": "2027-04-01", "back": "2027-06-15"}]


def test_review_example_lesser_of_binds():
    r = check_claim(lease=LEASE, rate=RATE, date="2027-05-10", amount=3_100_000, invoice=2_900_000,
                    contribution=600_000, balance=2_850_000, visits=SV)
    assert r["max_claimable"] == 2_300_000 and r["binding"] == "invoice less lessor contribution"
    assert {w["id"] for w in r["warnings"]} == {"C1", "C2", "C3"}
    assert r["balance_after"] == -250_000
    r = check_claim(lease=LEASE, rate=RATE, date="2027-05-10", amount=2_300_000, invoice=2_900_000,
                    contribution=600_000, balance=2_850_000, visits=SV)
    assert r["warnings"] == [] and r["balance_after"] == 550_000


def test_other_checks():
    r = check_claim(lease=LEASE, rate={"Reimbursable": "No"}, date="2028-01-10", amount=100, currency="EUR",
                    reference="REF-1", claims=[{"date": "2027-12-01", "amount": -5, "reference": "ref-1"}], visits=SV)
    ids = {w["id"] for w in r["warnings"]}
    assert ids == {"C4", "C5", "C7", "C8"} and r["blocking"]
    r = check_claim(lease={**LEASE, "Delivery_Date": "2027-05-01"}, rate=RATE, date="2027-05-10", amount=1, visits=SV)
    assert {w["id"] for w in r["warnings"]} == {"C6"}
