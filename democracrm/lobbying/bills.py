"""Load every bill and resolution of a Congress, from the official bulk files.

The Government Publishing Office publishes one ZIP per type of bill, holding
one XML file per bill, and refreshes them through the day. No key is needed.
"""

import io
import re
import xml.etree.ElementTree as ElementTree
import zipfile
from datetime import date, datetime
from html import unescape

import requests
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.utils import timezone

from core.models import ExternalIdentifier, Person
from lobbying.congress import congress_session, house, senate
from lobbying.models import Legislation, LegislationAction, LegislativeCommittee, PublicOfficial

ZIP_URL = 'https://www.govinfo.gov/bulkdata/BILLSTATUS/{congress}/{type}/BILLSTATUS-{congress}-{type}.zip'

Type, Status = Legislation.Type, Legislation.Status
# Type code: (chamber, our type, name in Congress.gov addresses)
TYPES = {
    'hr': ('house', Type.BILL, 'house-bill'),
    'hjres': ('house', Type.JOINT_RESOLUTION, 'house-joint-resolution'),
    'hconres': ('house', Type.CONCURRENT_RESOLUTION, 'house-concurrent-resolution'),
    'hres': ('house', Type.SIMPLE_RESOLUTION, 'house-resolution'),
    's': ('senate', Type.BILL, 'senate-bill'),
    'sjres': ('senate', Type.JOINT_RESOLUTION, 'senate-joint-resolution'),
    'sconres': ('senate', Type.CONCURRENT_RESOLUTION, 'senate-concurrent-resolution'),
    'sres': ('senate', Type.SIMPLE_RESOLUTION, 'senate-resolution'),
}

# Library of Congress action codes
PASSED = {'8000': 'house', '17000': 'senate'}
FAILED = {'9000': 'house', '18000': 'senate'}
REPORTED = {'1010', '5000', '14000'}
NEGOTIATED = {'19500', '20500'}  # One chamber acting on the other's changes
TO_PRESIDENT = '28000'
SIGNED = {'36000', '41000'}
VETOED = '31000'
AGREED = re.compile(r'agreed? to the (?:House|Senate) amendments?\b.*\b(?:agreed to )?by\b', re.IGNORECASE)
CHANGED = re.compile(r'\bwith (?:an )?amendments?\b|\bas amended\b', re.IGNORECASE)


class BillImportProblem(Exception):
    """The data doesn't hold what it should, so nothing was saved."""


def fetch_bills(congress):
    """Download the eight files one at a time. Yields (type, open ZIP)."""
    for code in TYPES:
        response = requests.get(ZIP_URL.format(congress=congress, type=code), timeout=120)
        response.raise_for_status()
        yield code, zipfile.ZipFile(io.BytesIO(response.content))


def read_bills(archives):
    """Parse the files. Yields one dict per bill."""
    for code, archive in archives:
        for name in archive.namelist():
            yield read_bill(code, archive.read(name))


def read_bill(code, content):
    # Official files over HTTPS, and this parser never loads external entities.
    bill = ElementTree.fromstring(content).find('bill')  # noqa: S314
    if bill is None or (bill.findtext('type') or '').lower() != code:
        raise BillImportProblem(f'A file for {code} holds something else')
    # Oldest first. Some actions are listed twice, once by the chamber and once
    # by the Library of Congress, in the same words.
    actions, seen = [], set()
    for item in reversed(bill.findall('actions/item')):
        text, acted_on = (item.findtext('text') or '').strip(), item.findtext('actionDate')
        action = {
            'date': acted_on, 'time': item.findtext('actionTime'), 'text': text,
            'type': item.findtext('type') or '', 'code': item.findtext('actionCode') or '',
        }
        action['repeat'] = not text or (acted_on, text) in seen
        seen.add((acted_on, text))
        actions.append(action)
    laws = [f'{law.findtext("type")} {law.findtext("number")}' for law in bill.findall('laws/item')]
    summaries = bill.findall('summaries/summary')
    newest = max(summaries, key=lambda item: item.findtext('updateDate') or '', default=None)
    summary = '' if newest is None else newest.findtext('cdata/text') or newest.findtext('text') or ''
    committees = bill.findall('committees/item') + bill.findall('committees/item/subcommittees/item')
    return {
        'congress': int(bill.findtext('congress')),
        'type': code,
        'number': bill.findtext('number'),
        'title': bill.findtext('title') or '',
        'summary': plain_text(summary),
        'introduced': bill.findtext('introducedDate'),
        'policy_area': bill.findtext('policyArea/name') or '',
        'updated': bill.findtext('updateDateIncludingText'),
        'sponsor': bill.findtext('sponsors/item/bioguideId'),
        'cosponsors': sorted({
            item.findtext('bioguideId') for item in bill.findall('cosponsors/item')
            if not item.findtext('sponsorshipWithdrawnDate')
        }),
        'committees': sorted({item.findtext('systemCode') for item in committees}),
        'law': laws[0] if laws else '',
        'status': status(TYPES[code][1], actions, bool(laws)),
        'actions': [action for action in actions if not action['repeat']],
    }


def plain_text(html):
    """Turn a summary's HTML into paragraphs of plain text."""
    text = re.sub(r'\s+', ' ', html)
    text = re.sub(r'<(?:/p|/li|/ul|br ?/?)>', '\n', text, flags=re.IGNORECASE)
    text = re.sub(r'<li[^>]*>', '• ', text, flags=re.IGNORECASE)
    lines = (line.strip() for line in unescape(re.sub(r'<[^>]+>', '', text)).split('\n'))
    return '\n'.join(line for line in lines if line)


def status(bill_type, actions, became_law):
    """Work out how far a bill got, from its official action codes."""
    codes = {action['code'] for action in actions}
    if became_law:
        return Status.BECAME_LAW
    if VETOED in codes:
        return Status.VETOED
    # The law number comes some days after the signature.
    if codes & SIGNED:
        return Status.BECAME_LAW
    if TO_PRESIDENT in codes:
        return Status.TO_PRESIDENT
    # The latest result in each chamber counts, because failed votes can be retaken.
    results = {}
    for action in actions:
        chamber = PASSED.get(action['code']) or FAILED.get(action['code'])
        if chamber:
            results.pop(chamber, None)
            results[chamber] = action
    passed = [action for action in results.values() if action['code'] in PASSED]
    if bill_type == Type.SIMPLE_RESOLUTION and results:
        return Status.ADOPTED if passed else Status.REJECTED
    if len(passed) == 2:
        # Changes by the second chamber have to go back to the first.
        talks = [action['text'] for action in actions if action['code'] in NEGOTIATED]
        if talks:
            settled = AGREED.search(talks[-1]) and not CHANGED.search(talks[-1]) and 'failed' not in talks[-1].lower()
        else:
            settled = not CHANGED.search(passed[1]['text'])
        if not settled:
            return Status.RESOLVING_DIFFERENCES
        return Status.ADOPTED if bill_type == Type.CONCURRENT_RESOLUTION else Status.PASSED_BOTH_CHAMBERS
    if len(passed) < len(results):
        return Status.FAILED_ONE_CHAMBER
    if passed:
        return Status.PASSED_ONE_CHAMBER
    return Status.REPORTED if REPORTED & codes else Status.INTRODUCED


@transaction.atomic
def load_bills(congress, bills, everything=False):
    """Save everything, or nothing if any of it doesn't fit. Returns counts.

    Bills the source hasn't changed since the last import are left alone,
    unless `everything` is set.
    """
    return _Importer(congress).load(bills, everything)


class _Importer:
    def __init__(self, congress):
        self.congress = congress
        self.now = timezone.now()
        self.session = congress_session(congress)
        self.chambers = {'house': house(), 'senate': senate()}
        self.known = {
            (bill.public_office_id, bill.type, bill.number): bill
            for bill in Legislation.objects.filter(legislative_session=self.session).defer('description')
        }
        scheme = ExternalIdentifier.CONGRESS_COMMITTEE
        self.committees = self.ids(LegislativeCommittee, scheme)
        bioguide = {pk: value for value, pk in self.ids(Person, ExternalIdentifier.BIOGUIDE).items()}
        self.terms = {}
        for official in PublicOfficial.objects.filter(
            position__public_office__in=self.chambers.values(),
            service_start__lt=self.session.end_date,
            service_end__gt=self.session.start_date,
        ).select_related('position').order_by('service_start'):
            self.terms.setdefault(bioguide[official.person_id], []).append(official)

    @staticmethod
    def ids(model, scheme):
        return dict(ExternalIdentifier.objects.filter(
            content_type=ContentType.objects.get_for_model(model), scheme=scheme
        ).values_list('value', 'object_id'))

    def load(self, bills, everything):
        new, changed, records, total = [], [], [], 0
        for record in bills:
            total += 1
            if record['congress'] != self.congress:
                raise BillImportProblem(f'Found a bill from Congress {record["congress"]}')
            chamber, bill_type, _ = TYPES[record['type']]
            office = self.chambers[chamber]
            bill = self.known.get((office.pk, bill_type, record['number']))
            updated = datetime.fromisoformat(record['updated'])
            if bill and bill.source_updated_at == updated and not everything:
                continue
            kept = self.fill(bill or Legislation(), record, office, bill_type, updated)
            (changed if bill else new).append(kept)
            records.append((kept, record))
        if total < len(self.known):
            raise BillImportProblem(f'The files hold {total} bills, fewer than the {len(self.known)} already loaded')
        Legislation.objects.bulk_create(new, batch_size=1000)
        Legislation.objects.bulk_update(changed, FIELDS, batch_size=500)
        added = {bill.pk for bill in new}
        ExternalIdentifier.objects.bulk_create([
            ExternalIdentifier(
                content_type=ContentType.objects.get_for_model(Legislation), object_id=bill.pk,
                scheme=ExternalIdentifier.CONGRESS_BILL, value=f'{self.congress}/{record["type"]}/{record["number"]}',
            )
            for bill, record in records if bill.pk in added
        ], batch_size=5000)
        actions = self.save_details(records, [bill.pk for bill in changed])
        return {'bills in the files': total, 'new': len(new), 'updated': len(changed), 'actions saved': actions}

    def fill(self, bill, record, office, bill_type, updated):
        url = TYPES[record['type']][2]
        introduced = date.fromisoformat(record['introduced'])
        values = {
            'legislative_session': self.session,
            'governing_body': self.session.governing_body,
            'public_office': office,
            'type': bill_type,
            'number': record['number'],
            'title': record['title'],
            'description': record['summary'],
            'introduced_on': introduced,
            'policy_area': record['policy_area'],
            'law_number': record['law'],
            'status': record['status'],
            'sponsor': self.term(record['sponsor'], introduced, office) if record['sponsor'] else None,
            'url': f'https://www.congress.gov/bill/{self.congress}th-congress/{url}/{record["number"]}',
            'source_url': ZIP_URL.format(congress=self.congress, type=record['type']),
            'source_fetched_at': self.now,
            'source_updated_at': updated,
            'updated_on': self.now,
        }
        for field, value in values.items():
            setattr(bill, field, value)
        return bill

    def term(self, bioguide, day, office):
        """The term a member was serving in this chamber when they backed a bill."""
        terms = [term for term in self.terms.get(bioguide, []) if term.position.public_office_id == office.pk]
        if not terms:
            raise BillImportProblem(f'No member {bioguide} in the {office}. Run importmembers first.')
        return next((term for term in reversed(terms) if term.service_start <= day), terms[0])

    def save_details(self, records, changed):
        """Replace the actions, cosponsors and committees of these bills."""
        cosponsors, committees = Legislation.co_sponsors.through, Legislation.committees.through
        for model in (cosponsors, committees, LegislationAction):
            model.objects.filter(legislation__in=changed).delete()
        backing, referred, actions = [], [], []
        for bill, record in records:
            backing += [
                cosponsors(legislation=bill, publicofficial=self.term(who, bill.introduced_on, bill.public_office))
                for who in record['cosponsors']
            ]
            for code in record['committees']:
                if code not in self.committees:
                    raise BillImportProblem(f'No committee {code}. Run importmembers first.')
                referred.append(committees(legislation=bill, legislativecommittee_id=self.committees[code]))
            actions += [self.action(bill, order, action) for order, action in enumerate(record['actions'], 1)]
        for model, rows in ((cosponsors, backing), (committees, referred), (LegislationAction, actions)):
            model.objects.bulk_create(rows, batch_size=5000)
        return len(actions)

    def action(self, bill, order, action):
        when = None
        if action['time']:
            when = datetime.fromisoformat(f'{action["date"]}T{action["time"]}')
            when = timezone.make_aware(when)  # Washington time, as is the site's
        return LegislationAction(
            legislation=bill,
            description=action['text'],
            acted_on=action['date'],
            timestamp=when,
            classification=action['type'],
            order=f'{order:05}',
            source_url=bill.url,
            source_fetched_at=self.now,
        )


FIELDS = [
    'title', 'description', 'introduced_on', 'policy_area', 'law_number', 'status', 'sponsor', 'url',
    'source_url', 'source_fetched_at', 'source_updated_at', 'updated_on',
]


def find_bills(q='', topic='', status='', sponsor='', congress=''):
    """Search the bills of Congress, newest first. `q` is a number, such as 'HR 1', or words from the title."""
    bills = (
        Legislation.objects.filter(identifiers__scheme=ExternalIdentifier.CONGRESS_BILL)
        .select_related('public_office', 'legislative_session', 'sponsor__person', 'sponsor__political_party')
        .defer('description')
        .order_by('-introduced_on', '-pk')
    )
    if congress:
        bills = bills.filter(legislative_session__session_id=str(congress))
    if topic:
        bills = bills.filter(policy_area=topic)
    if status:
        bills = bills.filter(status=status)
    if sponsor:
        bills = bills.filter(sponsor__person=sponsor)
    number = re.fullmatch(r'([a-z]+)(\d+)', re.sub(r'[\s.]', '', q).lower())
    if number and number[1] in TYPES:
        chamber, bill_type, _ = TYPES[number[1]]
        name = {'house': 'US House of Representatives', 'senate': 'US Senate'}[chamber]
        return bills.filter(public_office__name=name, type=bill_type, number=number[2].lstrip('0'))
    for word in q.split():
        bills = bills.filter(title__icontains=word)
    return bills


def get_bill(congress, code, number):
    return Legislation.objects.filter(
        identifiers__scheme=ExternalIdentifier.CONGRESS_BILL, identifiers__value=f'{congress}/{code.lower()}/{number}'
    ).select_related(
        'public_office', 'legislative_session', 'sponsor__person', 'sponsor__political_party', 'sponsor__position'
    ).first()
