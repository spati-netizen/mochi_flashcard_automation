# Mochi Deck Flashcard Importer

This application helps you import flashcards from Excel files into your Mochi deck automatically.

## Features

- 🔒 **Secure Configuration**: API keys stored in environment variables, never in code
- 📤 Import flashcards from Excel files to Mochi decks
- 🗣️ Support for language learning vocabulary cards (any language pair)
- 💻 Command-line interface for batch processing
- 🌐 Web interface with Streamlit for interactive uploads
- ⚡ Real-time progress tracking and error handling
- 📝 Uses "langlearning" template format

## Excel File Format

Your Excel file must contain these columns:
- `original_word`: The original word or phrase (in your source language)
- `original_ex`: Example sentence in the original language
- `eng_word`: English translation
- `eng_ex`: English example sentence

## Template Format

This app uses the "langlearning" template format:

```
<original_word>

<original_ex>
---
<eng_word>

<eng_ex>
```

## Installation

1. Install dependencies:
```bash
poetry install
```

2. Set up environment variables:
```bash
# Option 1: Interactive setup (recommended)
python setup_env.py

# Option 2: Manual setup
# Copy the example environment file
cp env_example.txt .env

# Edit .env with your actual values
# MOCHI_API_KEY=your_actual_api_key
```

## Usage

### Web Interface (Recommended)

Run the Streamlit web application:

```bash
streamlit run streamlit_app.py
```

Then open your browser to the displayed URL, enter your Mochi Deck ID, and upload your Excel file.

### Command Line

Run the original command-line version:

```bash
python app.py
```

This will process the Excel file located at `data/cards_to_import.xlsx`.

## Configuration

⚠️ **Security Notice**: API keys and sensitive configuration are now managed through environment variables for security.

### Environment Variables

Create a `.env` file in the project root with the following variables:

```bash
# Your Mochi API key (get this from your Mochi account settings)
MOCHI_API_KEY=your_api_key_here

# Optional: Path to your Excel file (defaults to data/cards_to_import.xlsx)
EXCEL_FILE_PATH=data/cards_to_import.xlsx
```

### Getting Your Mochi Credentials

1. **API Key**: Go to your Mochi account settings and generate an API key
2. **Deck ID**: Enter this in the Streamlit interface (found in the deck URL: `.../decks/DECK_ID/...`)
3. **Template**: Uses the built-in "langlearning" template format

### Security Best Practices

- Never commit your `.env` file to version control
- Use different API keys for development and production
- Rotate API keys regularly
- Keep your `.env` file secure and don't share it

## Requirements

- Python 3.14+
- Mochi account with API access
- Excel file with the required column structure
