from core.contact_provider import ContactProvider
from core.models import Contact


class FakeAutomation:
    def fetch_contacts(self):
        return [
            Contact(wx_id="wx1", remark="甲", nickname="a"),
            Contact(wx_id="wx1", remark="甲", nickname="a"),
            Contact(wx_id=None, remark=None, nickname="b"),
        ]


def test_fetch_contacts_dedupes_and_sorts():
    provider = ContactProvider(automation=FakeAutomation())
    contacts = provider.fetch_contacts()
    assert len(contacts) == 2
    assert contacts[0].display_name <= contacts[1].display_name

