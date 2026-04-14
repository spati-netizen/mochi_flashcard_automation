#!/usr/bin/env python3
"""
Setup script to help configure environment variables for Mochi Deck Updater.
Run this script to interactively set up your .env file.
"""

import os
from pathlib import Path

def setup_env_file():
    """Interactive setup for .env file."""
    env_path = Path('.env')
    example_path = Path('env_example.txt')

    print("🔧 Mochi Deck Updater - Environment Setup")
    print("=" * 50)

    # Check if .env already exists
    if env_path.exists():
        response = input(".env file already exists. Overwrite? (y/N): ").lower().strip()
        if response not in ['y', 'yes']:
            print("Setup cancelled.")
            return

    # Read example file if it exists
    example_content = ""
    if example_path.exists():
        with open(example_path, 'r') as f:
            example_content = f.read()

    print("\n📝 Please enter your Mochi configuration:")
    print("(You can find these values in your Mochi account settings)\n")

    # Get user input
    api_key = input("Mochi API Key: ").strip()
    excel_path = input("Excel file path (default: data/cards_to_import.xlsx): ").strip()

    if not excel_path:
        excel_path = "data/cards_to_import.xlsx"

    # Validate input
    if not api_key:
        print("❌ Error: API key is required!")
        return

    # Create .env content
    env_content = f"""# Mochi Deck Configuration
# This file contains your sensitive configuration
# DO NOT commit this file to version control!

MOCHI_API_KEY={api_key}
EXCEL_FILE_PATH={excel_path}
"""

    # Write .env file
    try:
        with open(env_path, 'w') as f:
            f.write(env_content)

        # Set restrictive permissions on .env file
        try:
            os.chmod(env_path, 0o600)  # Owner read/write only
        except OSError:
            pass  # Skip on systems that don't support chmod

        print("\n✅ Success! .env file created.")
        print("🔒 File permissions set to owner-only access.")
        print("\n🚀 You can now run:")
        print("   streamlit run streamlit_app.py")
        print("   # or")
        print("   python app.py")

    except Exception as e:
        print(f"❌ Error creating .env file: {e}")

if __name__ == "__main__":
    setup_env_file()
