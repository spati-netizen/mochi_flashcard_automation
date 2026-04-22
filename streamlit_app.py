import hashlib
import html
from io import BytesIO

import streamlit as st
import pandas as pd

from app import (
    add_cards_from_dataframe,
    build_word_set_from_deck_cards,
    find_duplicate_matches,
    fetch_all_cards_in_deck,
    validate_excel_columns,
    validate_mochi_api_key,
)

st.set_page_config(
    page_title="Mochi Deck Updater",
    page_icon="📚",
    layout="wide"
)

st.title("📚 Mochi Deck Flashcard Importer")
st.markdown("Upload an Excel file to add flashcards to your Mochi deck automatically.")


def render_wrapped_table(df_table):
    """Render a table with guaranteed wrapped multiline cell content."""
    if df_table.empty:
        st.dataframe(df_table, use_container_width=True, hide_index=True)
        return

    columns_html = "".join(
        f"<th>{html.escape(str(col))}</th>" for col in df_table.columns
    )
    rows_html = ""
    for _, row in df_table.iterrows():
        cells = []
        for col in df_table.columns:
            value = "" if pd.isna(row[col]) else str(row[col])
            escaped = html.escape(value).replace("\n", "<br>")
            cells.append(f"<td>{escaped}</td>")
        rows_html += f"<tr>{''.join(cells)}</tr>"

    table_html = f"""
    <style>
      .preview-wrap-table {{
        width: 100%;
        border-collapse: collapse;
        table-layout: fixed;
      }}
      .preview-wrap-table th, .preview-wrap-table td {{
        border: 1px solid rgba(49, 51, 63, 0.2);
        padding: 8px;
        vertical-align: top;
        text-align: left;
        white-space: pre-wrap;
        word-break: break-word;
      }}
      .preview-wrap-table th {{
        background: rgba(49, 51, 63, 0.08);
      }}
    </style>
    <table class="preview-wrap-table">
      <thead><tr>{columns_html}</tr></thead>
      <tbody>{rows_html}</tbody>
    </table>
    """
    st.markdown(table_html, unsafe_allow_html=True)

# Sidebar with information
st.sidebar.header("ℹ️ Information")
st.sidebar.markdown("""
**Required Excel Columns:**
- `original_word`: The original word/phrase
- `original_ex`: Original example sentence
- `eng_word`: English translation
- `eng_ex`: English example sentence

**Template Format:**
This app follows the "langlearning" template format:

```
<original_word>

<original_ex>
---
<eng_word>

<eng_ex>
```

**Instructions:**
1. Enter and verify your **Mochi API key** (from Mochi account settings)
2. Enter your Mochi Deck ID
3. Upload your Excel file
4. Click **Check deck for existing words**
5. For duplicates, choose Skip or Add, then import
6. Monitor the progress and results
""")

st.header("🔑 Mochi API key")
st.caption(
    "Your key is stored only in this browser session (not written to disk). "
    "Create one under Mochi → Settings → API Keys."
)
api_session_key = st.session_state.get("mochi_api_key")

if api_session_key:
    st.success("API key verified — you can use the importer below.")
    if st.button("Change API key", type="secondary"):
        st.session_state.pop("mochi_api_key", None)
        st.session_state.pop("dup_indices", None)
        st.session_state.pop("dup_matches", None)
        st.session_state.pop("dup_check_error", None)
        st.session_state.pop("dup_deck_card_count", None)
        for k in list(st.session_state.keys()):
            if k.startswith("dup_choice_"):
                del st.session_state[k]
        st.rerun()
else:
    api_key_input = st.text_input(
        "API key",
        type="password",
        autocomplete="off",
        help="Paste your Mochi API key. It is sent to Mochi only over HTTPS.",
    )
    if st.button("Verify API key", type="primary"):
        with st.spinner("Checking key with Mochi…"):
            ok, err_msg = validate_mochi_api_key(api_key_input)
        if ok:
            st.session_state.mochi_api_key = api_key_input.strip()
            st.rerun()
        else:
            st.error(err_msg or "Verification failed.")

if not st.session_state.get("mochi_api_key"):
    st.info("Verify your Mochi API key above to unlock deck import and duplicate checks.")
    st.stop()

mochi_api_key = st.session_state.mochi_api_key

# Deck ID input
st.header("🎯 Mochi Deck Configuration")
deck_id = st.text_input(
    "Mochi Deck ID",
    placeholder="e.g., UkxTBuCa",
    help="Enter your Mochi deck ID (found in the deck URL)"
)

# File upload section
st.header("📤 Upload Excel File")
uploaded_file = st.file_uploader(
    "Choose an Excel file (.xlsx)",
    type=['xlsx'],
    help="Upload an Excel file with flashcards data"
)

# Preview section
if uploaded_file is not None and not deck_id:
    st.warning("⚠️ Please enter your Mochi Deck ID above before uploading a file.")

elif uploaded_file is not None and deck_id:
    try:
        uploaded_file.seek(0)
        raw = uploaded_file.read()
        file_uid = hashlib.md5(
            f"{uploaded_file.name}_{len(raw)}".encode()
        ).hexdigest()[:12]

        df = pd.read_excel(BytesIO(raw))
        validate_excel_columns(df)

        file_sig = (uploaded_file.name, len(raw))
        if st.session_state.get("mochi_file_sig") != file_sig:
            st.session_state.mochi_file_sig = file_sig
            st.session_state.pop("dup_indices", None)
            st.session_state.pop("dup_matches", None)
            st.session_state.pop("dup_check_error", None)
            for k in list(st.session_state.keys()):
                if k.startswith("dup_choice_"):
                    del st.session_state[k]

        if st.session_state.get("mochi_deck_id") != deck_id.strip():
            st.session_state.mochi_deck_id = deck_id.strip()
            st.session_state.pop("dup_indices", None)
            st.session_state.pop("dup_matches", None)
            st.session_state.pop("dup_check_error", None)

        st.success(f"✅ File uploaded successfully! Found {len(df)} cards to import.")

        st.subheader("🔍 Checking for words already in this deck")
        st.caption(
            "Loads all cards from the deck you entered and compares `original_word` "
            "(Unicode-normalized, case-insensitive, normalized spaces). "
            "It also tokenizes existing sentence cards, so a single uploaded word can "
            "match a word inside an existing sentence."
        )

        if st.session_state.get("dup_indices") is None and not st.session_state.get("dup_check_error"):
            st.session_state.pop("dup_check_error", None)
            try:
                with st.spinner("Fetching cards from Mochi…"):
                    cards = fetch_all_cards_in_deck(
                        deck_id.strip(), api_key=mochi_api_key
                    )
                    word_set = build_word_set_from_deck_cards(cards)
                    dup_matches = find_duplicate_matches(df, word_set)
                    st.session_state.dup_matches = dup_matches
                    st.session_state.dup_indices = list(dup_matches.keys())
                    st.session_state.dup_deck_card_count = len(cards)
            except Exception as exc:
                st.session_state.dup_check_error = str(exc)
                st.session_state.pop("dup_indices", None)
                st.session_state.pop("dup_matches", None)

        if st.session_state.get("dup_check_error"):
            st.error(f"Could not read deck from Mochi: {st.session_state.dup_check_error}")

        dup_indices = st.session_state.get("dup_indices")
        if dup_indices is not None:
            dup_set = set(dup_indices)
            n_dup = len(dup_set)
            n_new = len(df) - n_dup
            st.info(
                f"Deck has **{st.session_state.get('dup_deck_card_count', '?')}** cards loaded. "
                f"**{n_new}** row(s) look new; **{n_dup}** row(s) match a word already in this deck."
            )

        st.subheader("📋 Preview")
        preview = df.copy()
        if dup_indices is not None:
            dup_set = set(dup_indices)
            dup_matches = st.session_state.get("dup_matches", {})

            st.markdown("### Duplicates")
            dup_rows = df.loc[dup_indices].copy() if dup_indices else df.iloc[0:0].copy()
            if dup_rows.empty:
                st.info("No duplicate words found.")
            else:
                duplicate_table = pd.DataFrame(index=dup_rows.index)
                duplicate_table["Deck status"] = "Already in deck"
                duplicate_table["New card info"] = dup_rows.apply(
                    lambda row: "\n".join(
                        [
                            str(row.get("original_word", "")),
                            str(row.get("original_ex", "")),
                            str(row.get("eng_word", "")),
                            str(row.get("eng_ex", "")),
                        ]
                    ),
                    axis=1,
                )
                duplicate_table["Existing card info"] = dup_rows.index.map(
                    lambda idx: "\n".join(
                        [
                            str(dup_matches.get(idx, {}).get("existing_card", {}).get("original_word", "")),
                            str(dup_matches.get(idx, {}).get("existing_card", {}).get("original_ex", "")),
                            str(dup_matches.get(idx, {}).get("existing_card", {}).get("eng_word", "")),
                            str(dup_matches.get(idx, {}).get("existing_card", {}).get("eng_ex", "")),
                        ]
                    )
                )
                duplicate_table = duplicate_table.reset_index(drop=True)
                render_wrapped_table(duplicate_table)

            st.markdown("### New words")
            new_rows = df.loc[[idx for idx in df.index if idx not in dup_set]].copy()
            new_rows.insert(0, "Deck status", "New")
            new_rows = new_rows.reset_index(drop=True)
            render_wrapped_table(new_rows)
        else:
            st.dataframe(preview.head(10), use_container_width=True)
            if len(df) > 10:
                st.info(
                    f"Showing first 10 rows while deck check loads. Total cards: {len(df)}."
                )

        if dup_indices is not None and dup_indices:
            st.subheader("Duplicates — choose Skip or Add for each")
            st.markdown(
                "For each word below, **Skip** leaves the deck unchanged for that row; "
                "**Add anyway** creates another card (you may get duplicates in Mochi)."
            )
            for idx in dup_indices:
                word = df.loc[idx, "original_word"]
                with st.expander(f"“{word}” (row index {idx})"):
                    st.radio(
                        "Action",
                        ["Skip", "Add anyway"],
                        key=f"dup_choice_{file_uid}_{idx}",
                        horizontal=True,
                    )

        can_import = dup_indices is not None

        if not can_import:
            st.warning(
                "Please wait for the automatic deck check to finish before importing."
            )

        if st.button("🚀 Import cards to Mochi deck", type="primary", disabled=not can_import):
            dup_set = set(dup_indices) if dup_indices is not None else set()
            rows_to_add = []
            for idx in df.index:
                if idx not in dup_set:
                    rows_to_add.append(idx)
                else:
                    choice = st.session_state.get(
                        f"dup_choice_{file_uid}_{idx}", "Skip"
                    )
                    if choice == "Add anyway":
                        rows_to_add.append(idx)

            df_import = df.loc[rows_to_add]
            if df_import.empty:
                st.warning("Nothing to import — all duplicate rows were skipped.")
            else:
                progress_bar = st.progress(0)
                status_text = st.empty()
                results = []

                def progress_callback(current, total, result):
                    progress = current / total if total else 0
                    progress_bar.progress(progress)
                    status_text.text(
                        f"Processing card {current}/{total}: {result['original_word']}"
                    )
                    if result["success"]:
                        st.success(
                            f"✅ Card {current}: {result['original_word']} — {result['message']}"
                        )
                    else:
                        st.error(
                            f"❌ Card {current}: {result['original_word']} — {result['message']}"
                        )
                    results.append(result)

                add_cards_from_dataframe(
                    df_import,
                    deck_id.strip(),
                    progress_callback,
                    api_key=mochi_api_key,
                )

                progress_bar.empty()
                status_text.empty()

                successful_cards = sum(1 for r in results if r["success"])
                failed_cards = len(results) - successful_cards

                st.header("📊 Import summary")
                col1, col2, col3 = st.columns(3)
                with col1:
                    st.metric("Total sent", len(results))
                with col2:
                    st.metric("Successful", successful_cards)
                with col3:
                    st.metric("Failed", failed_cards)

                if failed_cards > 0:
                    st.warning("Some cards failed to import. See messages above.")
                else:
                    st.success("Import finished.")

    except ValueError as e:
        st.error(f"❌ Invalid Excel file: {str(e)}")
        st.info("Please ensure your Excel file has the required columns: original_word, original_ex, eng_word, eng_ex")

    except Exception as e:
        st.error(f"❌ Error processing file: {str(e)}")

else:
    st.info("👆 Please upload an Excel file to get started.")

# Footer
st.markdown("---")
st.markdown("Built with ❤️ for efficient flashcard management")
