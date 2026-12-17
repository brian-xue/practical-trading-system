"""Item 5.02 rule classifier, revision 2 (C-0 Amendment 2)."""

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("c0", ROOT / "scripts" / "c0_event_feasibility.py")
c0 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c0)

HEAD = (
    "UNITED STATES SECURITIES AND EXCHANGE COMMISSION\nFORM 8-K\n"
    "Item 5.02 Departure of Directors or Certain Officers; Election of Directors; Appointment of "
    "Certain Officers; Compensatory Arrangements of Certain Officers.\n"
)
TAIL = "\nItem 9.01 Financial Statements and Exhibits.\n(d) Exhibits. 99.1 Press release.\nSIGNATURES\n"


def test_heading_alone_is_not_a_departure():
    text = HEAD + (
        "On March 3, 2015, the Compensation Committee approved the 2015 bonus targets for the named "
        "executive officers under the Company's annual incentive plan." + TAIL
    )
    # revision 1 called every 5.02 filing a departure because of the heading
    assert c0.classify_502_v1(text) == "other_departure"
    assert c0.classify_502(text) == "compensation_or_other"


def test_ceo_departure_and_appointment():
    text = HEAD + (
        "On May 1, 2016, John Smith notified the Board that he will retire as Chief Executive Officer "
        "effective June 30, 2016. The Board appointed Jane Doe as Chief Executive Officer." + TAIL
    )
    assert c0.classify_502(text) == "top_departure"


def test_director_election_and_retirement_plan_words():
    text = HEAD + (
        "On July 1, 2017, the Board elected Mary Lee as a director. Ms. Lee will participate in the "
        "Company's retirement plan for directors. The Chief Executive Officer welcomed her." + TAIL
    )
    assert c0.classify_502(text) == "other_appointment"


def test_other_officer_resignation_and_body_bounds():
    text = HEAD + "Robert Roe resigned as General Counsel on April 2, 2018." + TAIL + "resigned CEO"
    assert c0.item_502_body(text).startswith("Robert Roe")
    assert "Exhibits" not in c0.item_502_body(text)
    assert c0.classify_502(text) == "other_departure"


def test_no_item():
    assert c0.classify_502("FORM 8-K\nItem 2.02 Results of Operations") == "no_item_body"
