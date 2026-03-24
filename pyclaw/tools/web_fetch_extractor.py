"""Web fetch content extractor."""
from pyclaw.tools.web_fetch_cleaner import clean_html
extract_content = clean_html
__all__ = ["extract_content", "clean_html"]
