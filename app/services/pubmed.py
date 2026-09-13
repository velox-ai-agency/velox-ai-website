"""PubMed evidence-based search for the surgical assistant."""

import httpx
from dataclasses import dataclass


@dataclass
class PubMedArticle:
    pmid: str
    title: str
    journal: str
    pub_date: str
    abstract: str
    doi: str
    url: str


BASE_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"


async def search_pubmed(
    query: str,
    max_results: int = 3,
    year_filter: str | None = None,
) -> list[PubMedArticle]:
    """
    Search PubMed for evidence-based articles.
    
    Args:
        query: Search query (e.g., "acute appendicitis diagnosis")
        max_results: Maximum articles to return
        year_filter: Optional year filter (e.g., "2024")
    
    Returns:
        List of PubMedArticle with citations and abstracts
    """
    # Build search term
    search_term = query
    if year_filter:
        search_term += f" AND {year_filter}[dp]"

    # Step 1: Search for PMIDs
    search_url = f"{BASE_URL}/esearch.fcgi"
    params = {
        "db": "pubmed",
        "term": search_term,
        "retmax": max_results,
        "sort": "relevance",
    }

    async with httpx.AsyncClient(timeout=15) as client:
        search_resp = await client.get(search_url, params=params)
        search_text = search_resp.text

    # Parse PMIDs from XML
    import xml.etree.ElementTree as ET

    pmids = []
    try:
        root = ET.fromstring(search_text)
        for id_elem in root.findall(".//Id"):
            if id_elem.text:
                pmids.append(id_elem.text)
    except ET.ParseError:
        return []

    if not pmids:
        return []

    # Step 2: Fetch article details
    fetch_url = f"{BASE_URL}/efetch.fcgi"
    fetch_params = {
        "db": "pubmed",
        "id": ",".join(pmids),
        "rettype": "abstract",
    }

    async with httpx.AsyncClient(timeout=15) as client:
        fetch_resp = await client.get(fetch_url, params=fetch_params)
        fetch_text = fetch_resp.text

    # Parse articles from XML
    articles = []
    try:
        root = ET.fromstring(fetch_text)
        for article in root.findall(".//PubmedArticle"):
            pmid = article.findtext(".//PMID", "")
            title = article.findtext(".//ArticleTitle", "")
            journal = article.findtext(".//Journal/Title", "")
            pub_date = article.findtext(".//PubDate/Year", "")
            doi = article.findtext(".//ArticleId[@IdType='doi']", "")

            # Get abstract
            abstract_parts = []
            for abstract_text in article.findall(".//Abstract/AbstractText"):
                label = abstract_text.get("Label", "")
                text = abstract_text.text or ""
                if label:
                    abstract_parts.append(f"{label}: {text}")
                else:
                    abstract_parts.append(text)
            abstract = " ".join(abstract_parts)

            articles.append(
                PubMedArticle(
                    pmid=pmid,
                    title=title,
                    journal=journal,
                    pub_date=pub_date,
                    abstract=abstract[:500] if abstract else "",
                    doi=doi,
                    url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                )
            )
    except ET.ParseError:
        pass

    return articles


async def format_evidence_summary(articles: list[PubMedArticle]) -> str:
    """Format PubMed articles into a concise evidence summary."""
    if not articles:
        return "لا توجد أدلة حديثة متاحة."

    lines = []
    for i, article in enumerate(articles, 1):
        lines.append(f"{i}. **{article.title}**")
        lines.append(f"   📄 {article.journal} ({article.pub_date})")
        if article.abstract:
            # Truncate abstract to first 200 chars
            summary = article.abstract[:200]
            if len(article.abstract) > 200:
                summary += "..."
            lines.append(f"   💡 {summary}")
        lines.append(f"   🔗 {article.url}")
        lines.append("")

    return "\n".join(lines)
