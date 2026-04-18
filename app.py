import requests
from requests.auth import HTTPBasicAuth
import pandas as pd
import time
import unicodedata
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


def _get_card_field(card, *keys):
    for k in keys:
        if k in card:
            return card[k]
        alt = "~:" + k if not k.startswith("~:") else k
        if alt in card:
            return card[alt]
    return None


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
    """Set of normalized words already present on cards in the deck."""
    words = set()
    for card in cards:
        w = extract_primary_word_from_card(card)
        if w is None:
            continue
        key = normalize_word_key(w)
        if key:
            words.add(key)
    return words


def duplicate_row_indices(df, existing_word_set):
    """
    Return a list of DataFrame index labels where original_word matches an existing deck word.
    """
    dup = []
    for idx, row in df.iterrows():
        key = normalize_word_key(row.get("original_word"))
        if key and key in existing_word_set:
            dup.append(idx)
    return dup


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