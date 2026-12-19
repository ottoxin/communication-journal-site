from __future__ import annotations

from datetime import date

from communication_journal_site.models import (
    JournalConfig,
    SpecialIssueRecord,
    SpecialIssueSourceConfig,
)
from communication_journal_site.http_client import HttpResponse
from communication_journal_site.special_issues import (
    SpecialIssueCollector,
    _is_communication_relevant,
    is_plausible_special_issue_title,
    parse_special_issues_from_feed,
    parse_special_issues_from_html,
    parse_cogitatio_future_issues,
    parse_sage_communication_hub,
    parse_wiley_cfp_page,
    parse_tandf_api_records,
    special_issue_opportunity_type,
)


def test_parse_cogitatio_future_issues_uses_abstract_entry_window() -> None:
    html = """
    <div class="issue_container" id="i564">
      <a href="#i564"><h3>Ecosystems of AI</h3></a>
      <p><b>Academic Editor(s):</b> A. Editor</p>
      <ul>
        <li><b>Submission of Abstracts:</b> 1-15 December 2026</li>
        <li><b>Submission of Full Papers:</b> 15-30 April 2027</li>
      </ul>
    </div>
    <div class="issue_container" id="old">
      <h3>Old Topic</h3>
      <li><b>Submission of Abstracts:</b> 1-15 June 2026</li>
    </div>
    """
    source = SpecialIssueSourceConfig(
        id="cogitatio", journal_id="media-and-communication", label="Future issues",
        url="https://example.org/future", source_type="cogitatio-future-issues",
    )
    journal = JournalConfig(
        id="media-and-communication", title="Media and Communication", issns=["2183-2439"]
    )

    records = parse_cogitatio_future_issues(html, source, journal, today=date(2026, 7, 30))

    assert len(records) == 1
    assert records[0].title == "Thematic Issue: Ecosystems of AI"
    assert records[0].source_url == "https://example.org/future#i564"
    assert records[0].status == "upcoming"
    assert records[0].deadline == "2026-12-15"


def test_parse_sage_hub_only_emits_exact_configured_journals() -> None:
    html = """
    <h3 id="heading-communication-media-studies-"></h3>
    <a href="/home/MCS">Media, Culture & Society</a>
    <a href="/page/mcs/platform-power">Platform Power</a>
    <strong>Submission deadline: 30 September 2026</strong>
    <a href="/home/OTHER">Unconfigured Journal</a>
    <a href="/page/other/unrelated">Special Issue: Unrelated</a>
    <strong>Submission deadline: 30 December 2026</strong>
    """
    source = SpecialIssueSourceConfig(
        id="sage", journal_id="aggregator-sage", label="SAGE hub",
        url="https://journals.sagepub.com/special-issue-calls-for-papers",
        source_type="sage-cfp-hub",
    )
    journal = JournalConfig(
        id="media-culture-and-society", title="Media, Culture & Society",
        issns=["0163-4437"], publisher="SAGE",
        homepage_url="https://journals.sagepub.com/home/MCS",
    )

    records = parse_sage_communication_hub(
        html, source, {journal.id: journal}, today=date(2026, 7, 30)
    )

    assert len(records) == 1
    assert records[0].journal_id == journal.id
    assert records[0].title == "Special Issue: Platform Power"
    assert records[0].deadline == "2026-09-30"


def test_parse_wiley_page_treats_expired_listing_as_authoritative_empty() -> None:
    html = """
    <div class="DST-CFP-listing-wrap">
    <div class="DST-CFP-listing-item">
      <h3><a href="/page/call">Relationships in Context</a></h3>
      <p><strong>Deadline for Submissions</strong>: 1 December 2024</p>
    </div>
    </div>
    """
    source = SpecialIssueSourceConfig(
        id="wiley", journal_id="personal-relationships", label="Wiley CFP",
        url="https://onlinelibrary.wiley.com/page/calls", source_type="wiley-cfp-page",
    )
    journal = JournalConfig(
        id="personal-relationships", title="Personal Relationships", issns=["1350-4126"]
    )

    assert parse_wiley_cfp_page(html, source, journal, today=date(2026, 7, 30)) == []


def test_parse_special_issue_candidates_with_deadline() -> None:
    html = """
    <html><body>
      <h2>Call for Papers: Special Issue on Platform Governance</h2>
      <p>Submissions due: September 15, 2026. This special issue welcomes papers.</p>
    </body></html>
    """
    source = SpecialIssueSourceConfig(
        id="test-source",
        journal_id="test-journal",
        label="Test source",
        url="https://example.org/calls",
    )
    journal = JournalConfig(id="test-journal", title="Test Journal", issns=["0000-0000"])
    records = parse_special_issues_from_html(html, source, journal, "https://example.org/calls")
    assert len(records) == 1
    assert records[0].title == "Special Issue on Platform Governance"
    assert records[0].deadline == "2026-09-15"
    assert records[0].confidence == "high"


def test_parse_special_issue_skips_generic_submission_page() -> None:
    html = """
    <html><body>
      <a href="/call-for-submissions/">Call for Submissions</a>
      <p>Submit your manuscript to the journal.</p>
    </body></html>
    """
    source = SpecialIssueSourceConfig(
        id="test-source",
        journal_id="test-journal",
        label="Test source",
        url="https://example.org/calls",
    )
    journal = JournalConfig(id="test-journal", title="Test Journal", issns=["0000-0000"])
    records = parse_special_issues_from_html(html, source, journal, "https://example.org/calls")
    assert records == []


def test_parse_labeled_tandf_special_issue_page() -> None:
    html = """
    <html><body>
      <h1>Health Communication</h1>
      <p>For a Special Issue on</p>
      <h2>Digital Mental Health and Communication</h2>
      <h3>Manuscript deadline</h3>
      <time datetime="2026-07-31">31 July 2026</time>
      <h3>Special Issue Editor(s)</h3>
      <p>This special issue welcomes research on digital mental health.</p>
    </body></html>
    """
    source = SpecialIssueSourceConfig(
        id="tandf-call",
        journal_id="health-communication",
        label="Taylor & Francis call",
        url="https://think.taylorandfrancis.com/special_issues/digital-mental-health/",
    )
    journal = JournalConfig(
        id="health-communication", title="Health Communication", issns=["1041-0236"]
    )

    records = parse_special_issues_from_html(
        html, source, journal, source.url, today=date(2026, 7, 30)
    )

    assert len(records) == 1
    assert records[0].title == "Special Issue: Digital Mental Health and Communication"
    assert records[0].deadline == "2026-07-31"
    assert records[0].status == "active"
    assert records[0].confidence == "high"


def test_parse_special_issue_rejects_page_prose_and_adjacent_journal_name() -> None:
    html = """
    <html><body>
      <h1>Journal of Communication</h1>
      <p>This Special Issue aims to propel time into the forefront of communication research.</p>
      <h2>Special Issue Call for Papers: Time in Communication Research</h2>
      <p>Deadline: October 15, 2026</p>
    </body></html>
    """
    source = SpecialIssueSourceConfig(
        id="test-source",
        journal_id="test-journal",
        label="Test source",
        url="https://example.org/calls",
    )
    journal = JournalConfig(id="test-journal", title="Test Journal", issns=["0000-0000"])

    records = parse_special_issues_from_html(html, source, journal, source.url)

    assert [record.title for record in records] == [
        "Special Issue Call for Papers: Time in Communication Research"
    ]
    assert records[0].deadline == "2026-10-15"


def test_parse_topic_heading_with_multiblock_call_context_and_link() -> None:
    html = """
    <h2>Platform Power and Climate</h2>
    <p>We invite submissions to a special issue.</p>
    <p>This call for papers welcomes communication research.</p>
    <p>Submit by 31st August 2026.</p>
    <a href="/submit/platform-power">Submission details</a>
    """
    source = SpecialIssueSourceConfig(
        id="test-source", journal_id="test-journal", label="Test source",
        url="https://example.org/calls",
    )
    journal = JournalConfig(id="test-journal", title="Test Journal", issns=["0000-0000"])

    records = parse_special_issues_from_html(
        html, source, journal, source.url, today=date(2026, 7, 13)
    )

    assert len(records) == 1
    assert records[0].title == "Platform Power and Climate"
    assert records[0].deadline == "2026-08-31"
    assert records[0].source_url == "https://example.org/submit/platform-power"
    assert records[0].status == "active"


def test_deadline_status_is_deterministic() -> None:
    html = """
    <h2>Special Issue: Trust and News</h2>
    <p>Call for papers. Deadline: June 30 2026.</p>
    """
    source = SpecialIssueSourceConfig(
        id="test-source", journal_id="test-journal", label="Test source",
        url="https://example.org/calls",
    )
    journal = JournalConfig(id="test-journal", title="Test Journal", issns=["0000-0000"])

    records = parse_special_issues_from_html(
        html, source, journal, source.url, today=date(2026, 7, 13)
    )

    assert records[0].deadline == "2026-06-30"
    assert records[0].status == "closed"


def test_parse_special_issues_from_feed_keeps_special_issue_drops_conference() -> None:
    feed = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel>
      <title>Test CFP feed</title>
      <item>
        <title>Special Issue on Misinformation and Trust</title>
        <link>https://example.org/cfp/misinfo</link>
        <description>Call for papers for a special issue. Submission deadline: March 1, 2027.</description>
      </item>
      <item>
        <title>ICA 2027: Annual Conference Call for Papers</title>
        <link>https://example.org/ica</link>
        <description>The annual conference welcomes submissions. Deadline November 1, 2026.</description>
      </item>
    </channel></rss>"""
    source = SpecialIssueSourceConfig(
        id="feed-source",
        journal_id="aggregator-communication",
        label="Aggregator feed",
        url="https://example.org/feed",
        source_type="rss",
    )
    journal = JournalConfig(id="aggregator-communication", title="Aggregator feed", issns=[])
    records = parse_special_issues_from_feed(feed, source, journal, "https://example.org/feed")
    assert len(records) == 1
    assert records[0].title == "Special Issue on Misinformation and Trust"
    assert records[0].source_url == "https://example.org/cfp/misinfo"
    assert records[0].deadline == "2027-03-01"
    assert records[0].confidence == "high"
    assert records[0].status == "active"


def test_tandf_api_uses_earliest_public_stage_and_maps_journal() -> None:
    source = SpecialIssueSourceConfig(
        id="tandf-api",
        journal_id="aggregator-tandf",
        label="Taylor & Francis API",
        url="https://think.taylorandfrancis.com/wp-json/wp/v2/special_issues",
        source_type="tandf-api",
    )
    journal = JournalConfig(
        id="health-communication",
        title="Health Communication",
        issns=["1041-0236"],
        homepage_url="https://www.tandfonline.com/journals/hhth20",
    )
    entries = [
        {
            "link": "https://think.taylorandfrancis.com/special_issues/open-call/",
            "title": {"rendered": "Open call"},
            "special_issues": {
                "_special_issues_journal_title": ["Health Communication"],
                "_special_issues_journal_select": ["HHTH"],
                "_special_issues_title": ["Digital Mental Health"],
                "_special_issues_deadline": ["31 July 2026"],
                "_special_issues_deadline2": [],
            },
        },
        {
            "link": "https://think.taylorandfrancis.com/special_issues/future-window/",
            "title": {"rendered": "Future window"},
            "special_issues": {
                "_special_issues_journal_title": ["Health Communication"],
                "_special_issues_journal_select": ["HHTH"],
                "_special_issues_title": ["Future submission window"],
                "_special_issues_deadline": ["15 October 2027"],
                "_special_issues_deadline2": [],
                "_special_issues_submissions_instructions": [
                    "Special issue submission window opens: September 1, 2027."
                ],
            },
        },
        {
            "link": "https://think.taylorandfrancis.com/special_issues/invitation-stage/",
            "title": {"rendered": "Invitation stage"},
            "special_issues": {
                "_special_issues_journal_title": ["Health Communication"],
                "_special_issues_journal_select": ["HHTH"],
                "_special_issues_title": ["Invitation-only manuscript stage"],
                "_special_issues_deadline": ["15 August 2026"],
                "_special_issues_deadline2": ["01 March 2026"],
            },
        },
    ]

    records = parse_tandf_api_records(
        entries, source, {journal.id: journal}, today=date(2026, 7, 30)
    )

    assert len(records) == 2
    active = next(record for record in records if record.status == "active")
    upcoming = next(record for record in records if record.status == "upcoming")
    assert active.journal_id == "health-communication"
    assert active.title == "Special Issue: Digital Mental Health"
    assert active.deadline == "2026-07-31"
    assert upcoming.title == "Special Issue: Future submission window"
    assert upcoming.deadline == "2027-10-15"


def test_communication_relevance_filter_keeps_comm_drops_offtopic() -> None:
    registry_titles = {"communication research", "journalism studies"}
    comm = SpecialIssueRecord(
        source_id="sage-hub", journal_id="aggregator-sage", journal_title="SAGE",
        title="Special Issue: Platforms and Democracy",
        source_url="https://example.org/a",
        raw_snippet="New Media & Society special issue on media and democracy",
    )
    offtopic = SpecialIssueRecord(
        source_id="sage-hub", journal_id="aggregator-sage", journal_title="SAGE",
        title="Special Issue: Hotel Revenue Management",
        source_url="https://example.org/b",
        raw_snippet="Tourism Economics special issue on hotel pricing",
    )
    assert _is_communication_relevant(comm, registry_titles) is True
    assert _is_communication_relevant(offtopic, registry_titles) is False


def test_stored_title_validation_rejects_legacy_page_fragments() -> None:
    assert is_plausible_special_issue_title("Special Issue Call for Papers: Time and Communication")
    assert not is_plausible_special_issue_title("Journal of Communication")
    assert not is_plausible_special_issue_title(
        "This Special Issue aims to propel time into the forefront of communication research."
    )
    assert not is_plausible_special_issue_title("https://mc.manuscriptcentral.com/jcom")


def test_collector_tracks_successes_without_dropping_other_source_errors() -> None:
    class FakeHttpClient:
        def get_text(self, url: str) -> HttpResponse:
            if url.endswith("/broken"):
                raise RuntimeError("publisher unavailable")
            return HttpResponse(
                url=url,
                body="<h2>Special Issue on Platform Governance</h2>",
            )

    journal = JournalConfig(id="test-journal", title="Test Journal", issns=["0000-0000"])
    sources = [
        SpecialIssueSourceConfig(
            id="working",
            journal_id=journal.id,
            label="Working",
            url="https://example.org/working",
        ),
        SpecialIssueSourceConfig(
            id="broken",
            journal_id=journal.id,
            label="Broken",
            url="https://example.org/broken",
        ),
    ]
    collector = SpecialIssueCollector(http_client=FakeHttpClient())

    records, errors = collector.collect(sources, {journal.id: journal})

    assert [record.title for record in records] == ["Special Issue on Platform Governance"]
    assert collector.successful_source_ids == {"working"}
    assert collector.authoritative_source_ids == {"working"}
    assert errors == [{"source_id": "broken", "error": "publisher unavailable"}]


def test_collector_does_not_treat_empty_or_blocked_pages_as_authoritative() -> None:
    class FakeHttpClient:
        def get_text(self, url: str) -> HttpResponse:
            if url.endswith("/blocked"):
                return HttpResponse(url=url, body="<title>Attention Required! | Cloudflare</title>")
            return HttpResponse(url=url, body="<h1>Journal homepage</h1>")

    journal = JournalConfig(id="test-journal", title="Test Journal", issns=["0000-0000"])
    sources = [
        SpecialIssueSourceConfig(
            id="empty", journal_id=journal.id, label="Empty", url="https://example.org/empty"
        ),
        SpecialIssueSourceConfig(
            id="blocked", journal_id=journal.id, label="Blocked", url="https://example.org/blocked"
        ),
    ]
    collector = SpecialIssueCollector(http_client=FakeHttpClient())

    records, errors = collector.collect(sources, {journal.id: journal})

    assert records == []
    assert collector.successful_source_ids == {"empty"}
    assert collector.authoritative_source_ids == set()
    assert errors == [{
        "source_id": "blocked",
        "error": "publisher returned an access or bot-challenge page",
    }]


def test_manual_verified_source_is_collected_without_http() -> None:
    class NoHttpClient:
        def get_text(self, url: str) -> HttpResponse:
            raise AssertionError("manual sources must not make an HTTP request")

    journal = JournalConfig(id="hcr", title="Human Communication Research", issns=["0000-0000"])
    source = SpecialIssueSourceConfig(
        id="hcr-2026", journal_id=journal.id, label="HCR 2026",
        url="https://example.org/hcr-2026", source_type="manual",
        title="Special Issue: Group and Network Processes in Communication",
        deadline="2026-08-31",
        verified_on="2026-07-13", review_after="2026-08-31",
    )
    collector = SpecialIssueCollector(http_client=NoHttpClient())

    records, errors = collector.collect([source], {journal.id: journal}, today=date(2026, 7, 13))

    assert errors == []
    assert len(records) == 1
    assert records[0].status == "active"
    assert records[0].deadline == "2026-08-31"
    assert collector.authoritative_source_ids == {"hcr-2026"}


def test_manual_source_expires_when_its_review_date_passes() -> None:
    journal = JournalConfig(id="hcr", title="Human Communication Research", issns=["0000-0000"])
    source = SpecialIssueSourceConfig(
        id="manual", journal_id=journal.id, label="Manual", url="https://example.org/call",
        source_type="manual", title="Special Issue: Audiences", verified_on="2026-07-01",
        review_after="2026-07-10",
    )

    records, errors = SpecialIssueCollector().collect(
        [source], {journal.id: journal}, today=date(2026, 7, 13)
    )

    assert errors == []
    assert records[0].status == "unverified"


def test_special_issue_proposal_is_classified_separately() -> None:
    assert special_issue_opportunity_type("Call for Special Issue Proposals") == "special-issue-proposal"
    assert special_issue_opportunity_type("Special Issue: Audiences") == "call-for-papers"


def test_active_tandf_source_requests_json_and_reports_publisher_failures(monkeypatch):
    from urllib.error import HTTPError

    from communication_journal_site.config import load_config
    from communication_journal_site.http_client import HttpClient

    config = load_config()
    active = {s.id: s for s in config.special_issue_sources if s.active}
    assert "jprr-emotional-turn-2026" not in active
    source = active["tandf-special-issues-api"]
    requests = []

    def unavailable(request, timeout):
        requests.append(request)
        raise HTTPError(request.full_url, 503, "Unavailable", {}, None)

    monkeypatch.setattr("communication_journal_site.http_client.urlopen", unavailable)
    collector = SpecialIssueCollector(http_client=HttpClient(max_attempts=1))
    records, errors = collector.collect([source], config.journal_by_id)
    assert len(requests) == 1
    assert requests[0].host == "callforpapers.taylorandfrancis.com"
    assert requests[0].get_header("Accept") == "application/json"
    assert not records
    assert errors[0]["source_id"] == source.id
    assert "503" in errors[0]["error"]
    assert source.id not in collector.authoritative_source_ids


def test_tandf_missing_code_cannot_match_numeric_wiley_toc():
    source = SpecialIssueSourceConfig(
        id="tandf", journal_id="aggregator", label="Publisher", url="https://example.org",
        source_type="tandf-api",
    )
    other = JournalConfig(
        id="personal-relationships", title="Personal Relationships", issns=[],
        latest_articles_url="https://onlinelibrary.wiley.com/toc/14756811/current",
    )
    entries = [{"link": "https://example.org/cartography", "special_issues": {
        "_special_issues_title": ["Participatory Mapping"],
        "_special_issues_deadline": ["1 September 2027"],
        "_special_issues_journal_title": ["Cartography"],
    }}]
    assert not parse_tandf_api_records(entries, source, {other.id: other}, today=date(2026, 12, 19))
