# Dubai Land Judicial Judgments Scraper

A sophisticated web scraping tool for extracting judicial verdicts and case information from the Dubai Land Department's judicial judgments portal with case-type specific parsing, duplicate detection, and configuration-driven operation.

## Overview

This project provides an automated tool to search, extract, and parse judicial case verdicts from the Dubai Courts system. It handles complex web interfaces including custom dropdowns, reCAPTCHA challenges, and modal popups containing verdict information in iframes. The scraper now includes intelligent HTML parsing using BeautifulSoup to extract structured data from verdicts.

## Features

- **Automated Search**: Searches for cases by number, type, and year
- **Case-Type Specific Parsing**: Different parsers for Appeal, Conciliation, First Instance, and Payment Writ cases
- **Intelligent HTML/Text Parsing**: Extracts structured data using specialized verdict parsers
- **Duplicate Detection**: Tracks actual case numbers to prevent duplicate saves
- **Configuration-Driven**: All settings controlled via `config.json`
- **Smart Number Filtering**: Automatically skips single-digit case numbers that return no results
- **Organized Storage**: Saves cases in structured folders by search parameters
- **Batch Processing**: Processes multiple case numbers across different case types and years
- **Prime Number Strategy**: Uses optimized case number selection to maximize unique results
- **Real-time Saving**: Saves individual case data immediately after extraction
- **Error Recovery**: Handles stale elements, missing results, and connection issues gracefully
- **Automated CAPTCHA Solving**: Uses audio recognition to automatically solve reCAPTCHA challenges
- **Progress Tracking**: JSON-based progress tracking with resume capability
- **Complete Case Processing**: Processes all case types for each case number before moving to next

## Files Description

### Core Files
- `dubai_cases_scraper.py` - Main scraper with intelligent case extraction and duplicate detection
- `verdict_parsers.py` - Specialized parsers for different case types (Appeal, Conciliation, First Instance, Payment Writ)
- `recaptcha_solver.py` - Automated reCAPTCHA solver using audio recognition
- `progress_tracker.py` - Progress tracking system with resume capability
- `config.json` - Central configuration file controlling all scraper behavior
- `case_numbers_to_search.txt` - Optimized list of prime numbers for case searching (147 numbers)
- `scraping_progress.json` - Tracks completed searches and current position
- `requirements.txt` - Python dependencies including BeautifulSoup4

### Data Files
- `Verdicts.csv` - Original comprehensive verdicts database (2.3GB, 176,354 cases)
- `verdicts_real_estate.csv` - Filtered dataset containing only real estate cases (748MB, 34,907 cases)
- `verdicts_real_estate_2025.csv` - Real estate cases from 2025 only (2.4MB)
- `Cases_Types.csv` - Mapping of case type codes to descriptions in Arabic/English

## Installation

1. Clone the repository:
```bash
git clone <repository-url>
cd dld_scraper
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Install ChromeDriver (if not already installed):
- Download from https://chromedriver.chromium.org/
- Ensure it's in your PATH

4. Install ffmpeg (required for audio processing):
```bash
# On macOS
brew install ffmpeg

# On Ubuntu/Debian
sudo apt-get install ffmpeg

# On Windows
# Download from https://ffmpeg.org/download.html
```

## Configuration

Edit `config.json` to customize all scraper behavior:
```json
{
  "base_url": "https://dubailand.gov.ae/en/rdc/judicial-judgement/judicial-judgments-form/#/",
  "case_types": ["Appeal", "Conciliation", "First Instance", "Payment Writ"],
  "years": [2025],
  "case_numbers": {
    "test_set": [11],                           // Quick test with minimal cases
    "default_set": [11, 50, 100, 123, 200, 500], // Default case numbers
    "prime_numbers_file": "case_numbers_to_search.txt",
    "range_start": 10,                          // For range generation
    "range_end": 200,
    "range_step": 10,
    "min_case_number": 10,                      // Skip single-digit numbers
    "exclude_single_digits": true
  },
  "output_dir": "scraped_data",
  "max_searches_per_session": 100,
  "captcha_method": "auto",  // "auto" for automated solving, "manual" for pause
  "captcha_settings": {
    "retry_attempts": 3     // Number of attempts for CAPTCHA solving
  }
}
```

## Usage

### Command Line Options

```bash
# Test with small set of case numbers
python dubai_cases_scraper.py --numbers test

# Use prime numbers from file (will resume from progress)
python dubai_cases_scraper.py --numbers file

# Use prime numbers with a limit
python dubai_cases_scraper.py --numbers file --limit 10

# Generate a range of case numbers
python dubai_cases_scraper.py --numbers range

# Start from specific index in the list
python dubai_cases_scraper.py --numbers file --start 50

# Resume from where you left off (reads from scraping_progress.json)
python dubai_cases_scraper.py --numbers file --resume

# Reset progress and start fresh
python dubai_cases_scraper.py --numbers file --reset
```

### What It Does

1. **Browser Launch**: Chrome browser opens automatically
2. **Smart Search**: Enters case numbers using selected strategy
3. **Result Extraction**: Parses actual case numbers from results table
4. **HTML Parsing**: Extracts structured data from verdict HTML
5. **Duplicate Detection**: Checks for existing cases before saving
6. **Organized Storage**: Saves to folders named by search parameters

### Workflow

1. **Browser Opens**: Chrome browser launches automatically
2. **Progress Check**: Script checks scraping_progress.json for resume position
3. **Form Filling**: Script enters case number, selects case type and year
4. **CAPTCHA Solving**:
   - **Auto mode**: Automatically solves using audio recognition
   - **Manual mode**: Pauses for user to solve, then press Enter
5. **Extraction**: Script extracts results and modal content
6. **Save**: Each case is saved immediately as a JSON file
7. **Progress Update**: Updates progress tracker after each search
8. **Case Type Iteration**: Completes all 4 case types per number before moving to next

### Output Structure

Results are saved in organized folders within `scraped_data/`:

```
scraped_data/
├── 101_2025_appeal/           # Folder: searchnumber_year_type
│   ├── case_01021502025.json  # File: case_[actualcasenumber].json
│   └── case_01021512025.json
├── 103_2025_payment_writ/
│   └── case_02034562025.json
```

Each JSON file contains:
- **Search metadata**: Parameters used for search
- **Actual case number**: Parsed from results table
- **Verdict data**: Structured data parsed based on case type
  - **Appeal/First Instance**: HTML-structured verdicts with header, parties, case details
  - **Conciliation**: Plain text agreements with parties, property, dispute details
  - **Payment Writ**: Payment orders with applicant/respondent, amounts, property info
- **Raw text**: Original text for reference
- **Extraction method**: How the data was extracted (iframe, modal_body, etc.)

## Case Types

The system handles these case types (from `cases_types.csv`):

### Real Estate Cases
- **18**: عقاري جزئي (Real estates, Partial)
- **26**: عقاري كلي (Real estate, full jurisdiction)
- **322**: استئناف عقاري (Real estate appeal)
- **458**: طعن عقاري (Objection, real estate)

### Other Common Types
- **60**: أمر أداء (Performance order/Payment Writ)
- **11**: مدني جزئي (Civil, Partial)
- **13**: عمالي جزئي (Labor, Partial)
- **49**: Various labor cases

## Technical Details

### Smart Extraction Pipeline
1. **Case Number Validation**: Skips single-digit numbers that return no results
2. **Case Number Parsing**: Extracts actual case numbers from result rows
3. **Iframe Handling**: Switches context to extract verdict from iframe
4. **Case-Type Specific Parsing**: Uses appropriate parser based on case type
5. **Duplicate Detection**: Checks for existing files before saving
6. **Smart Scrolling**: Manages page position for form access and result clicking

### Verdict Parser Architecture
The system uses specialized parsers (`verdict_parsers.py`) for each case type:
- **AppealVerdictParser**: Parses structured HTML for Appeal cases
- **ConciliationVerdictParser**: Extracts data from plain text agreements
- **FirstInstanceVerdictParser**: Uses Appeal parser structure
- **PaymentWritVerdictParser**: Parses payment orders with specific fields
- **VerdictParserFactory**: Automatically selects the right parser

### Key Improvements
- **Configuration-Driven**: All behavior controlled via `config.json`
- **Case-Type Specific Parsing**: Different parsing logic for each case type
- **Smart Number Filtering**: Automatically excludes single-digit case numbers
- **Actual Case Tracking**: Uses real case numbers for filenames
- **Organized Storage**: Folders show search parameters, files show actual cases
- **Prime Number Strategy**: Uses optimized case selection from 147 prime numbers
- **Automated CAPTCHA**: Audio-based solving with browser restart on failure
- **Progress Tracking**: JSON-based tracking with full resume capability
- **Scroll Management**: Automatic scroll-to-top after results extraction

## Troubleshooting

### No Results Found
- Single-digit case numbers (1-9) always return no results and are automatically skipped
- Some low case numbers may return no results
- Try using prime numbers from the optimized list

### Duplicate Detection
- If you see "Duplicate case already exists", the case was found in a previous search
- Check the folder to see which search found it first

### Element Click Intercepted
- Script automatically scrolls to handle obstructions
- Scrolls back to top between searches for form access

### CAPTCHA Issues
- **Auto mode**: If automated solving fails after 3 attempts, browser restarts
- **Manual mode**: Solve the CAPTCHA and press Enter in terminal
- **Bot Detection**: If reCAPTCHA shows "Try again later", the browser will restart

## Data Analysis

The verdicts dataset contains:
- **176,354** total cases
- **34,907** real estate cases (identified by "عقاري")
- **144** different case subtype codes
- Cases from 1992 to 2025

## License

This tool is for research and educational purposes. Ensure compliance with the website's terms of service and local regulations when using this scraper.

## Contributing

Contributions are welcome! Please ensure any pull requests:
- Handle edge cases gracefully
- Include error handling
- Update documentation as needed
- Follow existing code structure