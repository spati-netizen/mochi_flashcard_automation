import requests
from requests.auth import HTTPBasicAuth
import pandas as pd
import time
import unicodedata
import re
from config import Config

MOCHI_CARDS_URL = "https://app.mochi.cards/api/cards/"


def _resolve_api_key(api_key):
    """Require explicit API key for app/API operations."""
    key = (api_key or "").strip()
    if not key:
        raise ValueError("Mochi API key is required.")
    return key


def validate_mochi_api_key(api_key):
    """
    Validate a Mochi API key with a lightweight authenticated request.
    Returns: (is_valid: bool, error_message: str | None)
    """
    key = (api_key or "").strip()
    if not key:
        return False, "Please enter your Mochi API key."

    auth = HTTPBasicAuth(key, "")
    try:
        response = requests.get(
            MOCHI_CARDS_URL,
            params={"limit": 1},
            auth=auth,
            timeout=30,
        )
    except requests.RequestException as exc:
        return False, f"Could not reach Mochi: {exc}"

    if response.status_code in (401, 403):
        return False, "Invalid API key or access denied."
    if response.status_code // 100 == 2:
        return True, None
    return False, f"Mochi returned HTTP {response.status_code}: {response.text[:300]}"


def normalize_word_key(text):
    """Normalize text for comparing vocabulary across Excel and Mochi."""
    if text is None or (isinstance(text, float) and pd.isna(text)):
        return ""
    normalized = unicodedata.normalize("NFKC", str(text))
    # Strip invisible formatting/control chars and normalize spacing.
    normalized = "".join(
        ch for ch in normalized if unicodedata.category(ch) not in {"Cf", "Cc"}
    )
    return " ".join(normalized.split()).casefold()


def tokenize_word_key(text):
    """
    Tokenize normalized text into word-like tokens.
    Keeps internal apostrophes/hyphens in tokens (e.g., d'r, anti-stress).
    """
    key = normalize_word_key(text)
    if not key:
        return []
    return re.findall(r"[^\W_]+(?:['’-][^\W_]+)*", key, flags=re.UNICODE)


def _get_card_field(card, *keys):
    for k in keys:
        if k in card:
            return card[k]
        alt = "~:" + k if not k.startswith("~:") else k
        if alt in card:
            return card[alt]
    return None


def _extract_field_value(fields, *keys):
    for key in keys:
        value = fields.get(key) or fields.get(f"~:{key}")
        if isinstance(value, dict):
            inner = value.get("value") or value.get("~:value")
            if inner is not None and str(inner).strip():
                return str(inner)
        elif value is not None and str(value).strip():
            return str(value)
    return ""


def extract_primary_word_from_card(card):
    """
    Best-effort extraction of the 'front' word from a Mochi card (template uses name field + content).
    """
    fields = _get_card_field(card, "fields", "~:fields") or {}
    if not isinstance(fields, dict):
        return None

    # Prefer template-specific source field if present.
    original_word_field = fields.get("original_word") or fields.get("~:original_word")
    if isinstance(original_word_field, dict):
        val = original_word_field.get("value") or original_word_field.get("~:value")
        if val is not None and str(val).strip():
            return str(val)
    elif original_word_field is not None and str(original_word_field).strip():
        return str(original_word_field)

    name_field = fields.get("name") or fields.get("~:name")
    if isinstance(name_field, dict):
        val = name_field.get("value") or name_field.get("~:value")
        if val is not None and str(val).strip():
            return str(val)
    name = _get_card_field(card, "name", "~:name")
    if name is not None and str(name).strip():
        return str(name)
    content = _get_card_field(card, "content", "~:content")
    if content is not None and str(content).strip():
        return str(content).strip()
    return None


def extract_card_info_from_card(card):
    """
    Extract template-like display fields from an existing Mochi card.
    """
    fields = _get_card_field(card, "fields", "~:fields") or {}
    if not isinstance(fields, dict):
        fields = {}

    return {
        "original_word": extract_primary_word_from_card(card) or "",
        "original_ex": _extract_field_value(fields, "original_ex", "Ny3fE0mO"),
        "eng_word": _extract_field_value(fields, "eng_word", "E4ReTkL4"),
        "eng_ex": _extract_field_value(fields, "eng_ex", "v47LK0Gw"),
    }


def fetch_all_cards_in_deck(deck_id, api_key=None, limit=100, pause_sec=0.05):
    """
    Paginate through all cards in a deck (Mochi GET /cards/?deck-id=...).
    """
    api_key = _resolve_api_key(api_key)

    auth = HTTPBasicAuth(api_key, "")
    bookmark = None
    all_docs = []

    while True:
        params = {"deck-id": deck_id, "limit": limit}
        if bookmark:
            params["bookmark"] = bookmark

        response = requests.get(MOCHI_CARDS_URL, params=params, auth=auth)

        if response.status_code // 100 != 2:
            raise RuntimeError(
                f"Failed to list deck cards ({response.status_code}): {response.text}"
            )

        data = response.json()
        docs = data.get("docs") or data.get("~:docs") or []
        if not isinstance(docs, list):
            docs = []

        all_docs.extend(docs)
        bookmark = data.get("bookmark") or data.get("~:bookmark")
        if not bookmark or not docs:
            break
        time.sleep(pause_sec)

    return all_docs


def build_word_set_from_deck_cards(cards):
    """
    Build lookup sets from deck cards:
      - exact_words: normalized full `original_word`/front values
      - token_words: tokenized words extracted from those values
      - exact_to_card/token_to_card: representative existing card info for display
    """
    exact_words = set()
    token_words = set()
    exact_to_card = {}
    token_to_card = {}
    for card in cards:
        w = extract_primary_word_from_card(card)
        if w is None:
            continue
        card_info = extract_card_info_from_card(card)
        key = normalize_word_key(w)
        if key:
            exact_words.add(key)
            exact_to_card.setdefault(key, card_info)
            for token in tokenize_word_key(key):
                token_words.add(token)
                token_to_card.setdefault(token, card_info)
    return {
        "exact_words": exact_words,
        "token_words": token_words,
        "exact_to_card": exact_to_card,
        "token_to_card": token_to_card,
    }


def find_duplicate_matches(df, existing_word_lookup):
    """
    Return mapping: row index -> match metadata against existing deck cards.
    """
    exact_words = existing_word_lookup.get("exact_words", set())
    token_words = existing_word_lookup.get("token_words", set())
    exact_to_card = existing_word_lookup.get("exact_to_card", {})
    token_to_card = existing_word_lookup.get("token_to_card", {})

    matches = {}
    for idx, row in df.iterrows():
        key = normalize_word_key(row.get("original_word"))
        if not key:
            continue

        if key in exact_words:
            matches[idx] = {
                "matched_by": "exact",
                "matched_token": key,
                "existing_card": exact_to_card.get(key, {}),
            }
            continue

        row_tokens = tokenize_word_key(key)
        for token in row_tokens:
            if token in exact_words or token in token_words:
                matches[idx] = {
                    "matched_by": "token",
                    "matched_token": token,
                    "existing_card": exact_to_card.get(token, token_to_card.get(token, {})),
                }
                break
    return matches


def duplicate_row_indices(df, existing_word_lookup):
    """
    Return DataFrame index labels where `original_word` appears to already exist in deck.
    """
    return list(find_duplicate_matches(df, existing_word_lookup).keys())


def validate_excel_columns(df):
    """Validate that the Excel file has the required columns."""
    required_columns = ['original_word', 'original_ex', 'eng_word', 'eng_ex']
    missing_columns = [col for col in required_columns if col not in df.columns]
    if missing_columns:
        raise ValueError(f"Missing required columns: {', '.join(missing_columns)}")
    return True

def create_card_payload(row, deck_id):
    """Create the payload for a single card from a DataFrame row."""
    return {
        "content": str(row['original_word']),  # Use original word as main content
        "deck-id": deck_id,
        "template-id": "xiZ262b8",
        "fields": {
            "name": {
                "id": "name",
                "value": str(row['original_word'])
            },
            "Ny3fE0mO": {
                "id": "Ny3fE0mO",
                "value": str(row['original_ex'])
            },
            "E4ReTkL4": {
                "id": "E4ReTkL4",
                "value": str(row['eng_word'])
            },
            "v47LK0Gw": {
                "id": "v47LK0Gw",
                "value": str(row['eng_ex'])
            }
        }
    }

def add_single_card(payload, api_key=None):
    """Add a single card to Mochi deck."""
    api_key = _resolve_api_key(api_key)

    auth = HTTPBasicAuth(api_key, "")

    try:
        response = requests.post(MOCHI_CARDS_URL, json=payload, auth=auth)

        if response.status_code // 100 == 2:
            return True, "Card created successfully."
        elif response.status_code == 429:
            return False, "Rate limit hit. Please wait before retrying."
        else:
            return False, f"Error {response.status_code}: {response.text}"

    except Exception as e:
        return False, f"Failed to add card: {str(e)}"

def add_cards_from_dataframe(df, deck_id, progress_callback=None, api_key=None):
    """Add multiple cards from a DataFrame to the Mochi deck."""
    validate_excel_columns(df)

    if df.empty:
        return []

    results = []
    total_cards = len(df)

    for processed_count, (index, row) in enumerate(df.iterrows(), start=1):
        payload = create_card_payload(row, deck_id)
        success, message = add_single_card(payload, api_key=api_key)

        result = {
            'row': index + 1,
            'original_word': str(row['original_word']),
            'success': success,
            'message': message
        }
        results.append(result)

        if progress_callback:
            progress_callback(processed_count, total_cards, result)

        # Small delay to respect rate limits
        if not success and "Rate limit" in message:
            time.sleep(1)

    return results

def add_cards_from_excel_file(deck_id, excel_file_path=None):
    """Add cards from an Excel file (legacy function for backward compatibility)."""
    if excel_file_path is None:
        excel_file_path = Config.get_excel_file_path()

    df = pd.read_excel(excel_file_path)
    return add_cards_from_dataframe(df, deck_id, api_key=Config.get_api_key())

def add_cards_from_uploaded_file(uploaded_file, deck_id, progress_callback=None, api_key=None):
    """Add cards from an uploaded Streamlit file object."""
    df = pd.read_excel(uploaded_file)
    return add_cards_from_dataframe(df, deck_id, progress_callback, api_key=api_key)

if __name__ == "__main__":
    # For backward compatibility, you can hardcode a deck_id here
    # add_cards_from_excel_file("your_deck_id_here")
    print("Please use the Streamlit interface: streamlit run streamlit_app.py")