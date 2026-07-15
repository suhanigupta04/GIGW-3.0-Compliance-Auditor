from app.crawler.evidence_extractor import extract_html_signals
from tests.fixture_loader import load_fixture


def test_extracts_positive_homepage_signals_from_fixture() -> None:
    signals = extract_html_signals(load_fixture("sample_compliant_home.html"))

    assert signals["title"] == "Sample Department Portal | Government of India"
    assert signals["language"] == "en"
    assert signals["has_skip_navigation"] is True
    assert signals["has_contact_link"] is True
    assert signals["has_about_link"] is True
    assert signals["has_feedback_link"] is True
    assert signals["has_help_link"] is True
    assert signals["has_sitemap_link"] is True
    assert signals["has_search"] is True
    assert signals["has_last_updated"] is True
    assert signals["has_last_updated_date"] is True
    assert signals["last_updated_dates"][0]["normalized_date"] == "2026-06-01"
    assert signals["hindi_content_present"] is True
    assert signals["images_missing_alt"] == 0


def test_extracts_missing_homepage_signals_from_fixture() -> None:
    signals = extract_html_signals(load_fixture("sample_non_compliant_home.html"))

    assert signals["language"] is None
    assert signals["meta_description"] is None
    assert signals["has_skip_navigation"] is False
    assert signals["has_contact_link"] is False
    assert signals["has_search"] is False
    assert signals["images_missing_alt"] == 1


def test_link_signals_use_visible_text_and_labels_not_only_href() -> None:
    html = """
    <html>
      <body>
        <a href="/node/1">Contact Us</a>
        <a href="/node/2" title="About the department">Read more</a>
        <a href="/node/3" aria-label="Help section">Support</a>
        <a href="/node/4">Site Map</a>
        <a href="/node/5">Search</a>
      </body>
    </html>
    """

    signals = extract_html_signals(html)

    assert signals["has_contact_link"] is True
    assert signals["has_about_link"] is True
    assert signals["has_help_link"] is True
    assert signals["has_sitemap_link"] is True
    assert signals["has_search"] is True


def test_extracts_clause_relevant_richer_signals() -> None:
    html = """
    <html lang="en">
      <head>
        <link rel="alternate" hreflang="bn" href="/bn">
      </head>
      <body>
        <header>Ministry of Example</header>
        <nav><a href="/hi" hreflang="hi">हिन्दी</a></nav>
        <main>
          <p>Contact: info@example.gov.in, Phone: 011-23456789</p>
          <p><a href="/docs/report.pdf">Annual Report PDF 2 MB Download and view with PDF reader</a></p>
          <a href="https://www.youtube.com/exampledept">YouTube</a>
          <a href="/privacy-policy">Privacy Policy</a>
        </main>
        <footer>Last updated 1 June 2026</footer>
      </body>
    </html>
    """

    signals = extract_html_signals(html)

    assert signals["has_header"] is True
    assert signals["has_footer"] is True
    assert signals["has_nav"] is True
    assert signals["has_main_landmark"] is True
    assert signals["contact_emails"] == ["info@example.gov.in"]
    assert signals["contact_phone_numbers"] == ["011-23456789"]
    assert signals["email_count"] == 1
    assert signals["phone_number_count"] == 1
    assert signals["document_link_count"] == 1
    assert signals["file_links"][0]["extension"] == "pdf"
    assert signals["file_links"][0]["size_text"] == "2 MB"
    assert signals["file_links"][0]["usage_instruction_present"] is True
    assert signals["social_link_count"] == 1
    assert signals["language_link_count"] == 2
    assert any(
        link.get("hreflang") == "bn" and link.get("source") == "link_alternate"
        for link in signals["language_links"]
    )
    assert signals["policy_link_count"] == 1


def test_last_updated_phrase_without_valid_date_is_not_verified() -> None:
    signals = extract_html_signals(
        "<html><body><footer>Last updated: pending publication</footer></body></html>"
    )

    assert signals["has_last_updated"] is True
    assert signals["has_last_updated_date"] is False
    assert signals["last_updated_dates"] == []


def test_last_updated_numeric_date_is_validated() -> None:
    signals = extract_html_signals(
        "<html><body><footer>Last reviewed: 31/05/2026</footer></body></html>"
    )

    assert signals["has_last_updated_date"] is True
    assert signals["last_updated_dates"][0]["normalized_date"] == "2026-05-31"


def test_extracts_media_caption_and_transcript_evidence() -> None:
    html = """
    <html>
      <body>
        <main>
          <video controls poster="/poster.jpg">
            <source src="/media/intro.mp4" type="video/mp4">
            <track kind="captions" src="/media/intro.vtt" srclang="en" label="English">
          </video>
          <p><a href="/media/intro-transcript.txt">Transcript</a></p>
          <audio controls src="/media/message.mp3"></audio>
          <a href="/media/event.webm">Event recording</a>
        </main>
      </body>
    </html>
    """

    signals = extract_html_signals(html)

    assert signals["media_element_count"] == 2
    assert signals["media_link_count"] == 1
    assert signals["media_elements"][0]["tag"] == "video"
    assert signals["media_elements"][0]["has_captions"] is True
    assert signals["media_elements"][0]["has_transcript_link_nearby"] is True
    assert signals["media_without_captions_count"] == 0
    assert signals["media_without_transcript_count"] == 1


def test_extracts_structural_discoverability_and_soft_404_evidence() -> None:
    html = """
    <html lang="en">
      <head>
        <link rel="canonical" href="https://example.gov.in/services">
        <meta property="og:title" content="Services">
        <meta property="og:description" content="Citizen services">
        <script type="application/ld+json">{"@context":"https://schema.org","@type":"WebPage"}</script>
      </head>
      <body>
        <a href="#main">Skip to main content</a>
        <nav role="navigation"><a href="/details">Click here</a></nav>
        <main id="main" role="main">
          <h1>Services</h1><h3>Apply</h3>
          <form>
            <fieldset><input required aria-invalid="true"></fieldset>
          </form>
          <table><tr><th>Name</th><td>Example</td></tr></table>
          <iframe src="/widget"></iframe>
          <svg><title>Department mark</title></svg>
          <section id="duplicate"></section>
          <section id="duplicate"></section>
          <a href="/report.pdf" target="_blank">Annual report</a>
          <a href="/empty-link"><span aria-hidden="true"></span></a>
          <p>Page not found</p>
        </main>
      </body>
    </html>
    """

    signals = extract_html_signals(html)

    assert signals["heading_structure"]["level_skip_count"] == 1
    assert signals["skip_navigation_target_valid"] is True
    assert signals["generic_link_count"] == 1
    assert signals["unnamed_link_count"] == 1
    assert signals["unnamed_links"][0]["href"] == "/empty-link"
    assert signals["new_tab_without_warning_count"] == 1
    assert signals["forms"][0]["fieldset_without_legend_count"] == 1
    assert signals["forms"][0]["invalid_control_count"] == 1
    assert signals["table_count"] == 1
    assert signals["data_tables_missing_caption_count"] == 1
    assert signals["iframes_missing_accessible_name_count"] == 1
    assert signals["svg_missing_accessible_text_count"] == 0
    assert signals["duplicate_id_count"] == 1
    assert signals["duplicate_ids"] == ["duplicate"]
    assert signals["canonical_url"] == "https://example.gov.in/services"
    assert signals["open_graph_tag_count"] == 2
    assert signals["schema_org_json_ld_count"] == 1
    assert signals["soft_404_suspected"] is True
