#!/usr/bin/env python3
"""
Working scraper for Dubai Land judicial judgments
Properly handles the chosen dropdowns and form interactions
"""

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException, StaleElementReferenceException
from bs4 import BeautifulSoup
import time
import json
import os
import argparse
import logging
from datetime import datetime
from verdict_parsers import VerdictParserFactory
from recaptcha_solver import RecaptchaSolver
from progress_tracker import ProgressTracker

class DubaiLandScraper:
    def __init__(self):
        # Load config
        with open('config.json', 'r') as f:
            self.config = json.load(f)

        self.results = []
        self.session_id = datetime.now().strftime("%Y%m%d_%H%M%S")

        # Setup logging
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s'
        )
        self.logger = logging.getLogger(__name__)

        # Initialize reCAPTCHA solver (will be set up with driver)
        self.captcha_solver = None

        # Initialize progress tracker
        self.tracker = ProgressTracker()

    def setup_driver(self):
        """Setup Chrome driver"""
        options = webdriver.ChromeOptions()
        options.add_argument('--disable-blink-features=AutomationControlled')
        options.add_experimental_option("excludeSwitches", ["enable-automation", "enable-logging"])

        # Optional: Run in headless mode if configured
        if self.config.get('headless', False):
            options.add_argument('--headless')

        self.driver = webdriver.Chrome(options=options)
        self.wait = WebDriverWait(self.driver, 10)

        # Initialize the CAPTCHA solver with the driver
        self.captcha_solver = RecaptchaSolver(self.driver)

        print("✓ Browser initialized")
        print("✓ CAPTCHA solver initialized")

    def select_dropdown(self, select_id, option_text):
        """Select option from chosen dropdown with better error handling"""
        try:
            # First, ensure we're scrolled to top where the form is
            self.driver.execute_script("window.scrollTo(0, 0);")
            time.sleep(0.3)

            # Find the chosen container associated with this select
            chosen = self.driver.find_element(
                By.XPATH,
                f"//select[@id='{select_id}']/following-sibling::div[contains(@class, 'chosen-container')]"
            )

            # Scroll element into view
            self.driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", chosen)
            time.sleep(0.3)

            # Try clicking normally first
            try:
                chosen.click()
            except Exception:
                # If normal click fails, use JavaScript
                self.driver.execute_script("arguments[0].click();", chosen)

            time.sleep(0.5)

            # Find and click the option
            option = self.driver.find_element(
                By.XPATH,
                f"//div[contains(@class, 'chosen-drop')]//li[contains(text(), '{option_text}')]"
            )

            # Scroll option into view and click
            self.driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'nearest'});", option)
            time.sleep(0.2)

            try:
                option.click()
            except Exception:
                # If normal click fails, use JavaScript
                self.driver.execute_script("arguments[0].click();", option)

            print(f"  ✓ Selected {option_text}")

            # Verify selection was successful by checking the selected text
            time.sleep(0.3)
            selected_text = chosen.find_element(By.CLASS_NAME, "chosen-single").text
            if option_text not in selected_text:
                print(f"  ⚠ Warning: Selected text '{selected_text}' doesn't match expected '{option_text}'")
                return False

            return True
        except Exception as e:
            print(f"  ✗ Failed to select {option_text}: {e}")
            return False

    def search_case(self, case_type, year, case_number):
        """Perform a single search"""
        # Skip case numbers below minimum threshold (configured in config.json)
        min_case_num = self.config.get('case_numbers', {}).get('min_case_number', 10)
        if case_number < min_case_num:
            print(f"\n{'='*50}")
            print(f"Skipping: {case_type} | Year {year} | Case #{case_number}")
            print(f"  ⚠ Case numbers below {min_case_num} return no results")
            print('='*50)
            return []

        try:
            # Navigate to page - this ensures clean state for each search
            self.driver.get(self.config['base_url'])
            time.sleep(3)

            # CRITICAL: Always scroll to top to ensure form is visible
            self.driver.execute_script("window.scrollTo(0, 0);")
            time.sleep(0.5)

            print(f"\n{'='*50}")
            print(f"Searching: {case_type} | Year {year} | Case #{case_number}")
            print('='*50)

            # Enter case number
            case_input = self.driver.find_element(By.ID, "CaseNumber")
            case_input.clear()
            case_input.send_keys(str(case_number))
            print(f"  ✓ Entered case number: {case_number}")

            # Select case type - CRITICAL: Verify it was selected
            if not self.select_dropdown("caseType", case_type):
                print(f"  ✗ CRITICAL: Failed to select case type '{case_type}'")
                print(f"  ⚠ Aborting search to prevent data corruption")
                return None  # Return None to indicate failure

            # Select year - CRITICAL: Verify it was selected
            if not self.select_dropdown("year", str(year)):
                print(f"  ✗ CRITICAL: Failed to select year '{year}'")
                print(f"  ⚠ Aborting search to prevent data corruption")
                return None  # Return None to indicate failure

            # Handle CAPTCHA
            captcha_method = self.config.get('captcha_method', 'manual')

            if captcha_method == 'auto':
                # Try auto-solving up to 3 times with browser restart between each attempt
                max_auto_attempts = 3
                for attempt in range(max_auto_attempts):
                    print(f"\n  🤖 Auto-solve attempt {attempt + 1}/{max_auto_attempts}...")

                    # If this is not the first attempt, restart browser first
                    if attempt > 0:
                        print(f"  🔄 Restarting browser for fresh attempt...")
                        self.driver.quit()
                        time.sleep(2)

                        # Restart and setup everything again
                        self.setup_driver()
                        self.driver.get(self.config['base_url'])
                        time.sleep(3)

                        self.driver.execute_script("window.scrollTo(0, 0);")
                        case_input = self.driver.find_element(By.ID, "CaseNumber")
                        case_input.clear()
                        case_input.send_keys(str(case_number))

                        if not self.select_dropdown("caseType", case_type):
                            print(f"  ✗ Failed to re-select case type after restart")
                            return None

                        if not self.select_dropdown("year", str(year)):
                            print(f"  ✗ Failed to re-select year after restart")
                            return None

                    # Try to solve CAPTCHA
                    try:
                        if self.captcha_solver.solveCaptcha():
                            print("  ✓ CAPTCHA solved automatically!")
                            break  # Success! Exit the retry loop
                        else:
                            print(f"  ❌ Attempt {attempt + 1} failed")
                            if attempt == max_auto_attempts - 1:
                                # Last attempt failed, fall back to manual
                                print("\n  ⚠ All auto-solve attempts failed, falling back to manual...")

                                # Restart browser one more time for manual attempt
                                self.driver.quit()
                                time.sleep(2)

                                self.setup_driver()
                                self.driver.get(self.config['base_url'])
                                time.sleep(3)

                                self.driver.execute_script("window.scrollTo(0, 0);")
                                case_input = self.driver.find_element(By.ID, "CaseNumber")
                                case_input.clear()
                                case_input.send_keys(str(case_number))

                                if not self.select_dropdown("caseType", case_type):
                                    print(f"  ✗ Failed to re-select case type for manual")
                                    return None

                                if not self.select_dropdown("year", str(year)):
                                    print(f"  ✗ Failed to re-select year for manual")
                                    return None

                                print("  Please solve the CAPTCHA manually in the browser")
                                print("  Then press Enter to continue...")
                                input()
                    except Exception as e:
                        self.logger.error(f"CAPTCHA auto-solve error on attempt {attempt + 1}: {e}")
                        print(f"  ❌ Attempt {attempt + 1} error: {e}")

                        if attempt == max_auto_attempts - 1:
                            # Last attempt had error, fall back to manual
                            print("\n  ⚠ All auto-solve attempts failed, falling back to manual...")

                            # Restart browser for manual attempt
                            self.driver.quit()
                            time.sleep(2)

                            self.setup_driver()
                            self.driver.get(self.config['base_url'])
                            time.sleep(3)

                            self.driver.execute_script("window.scrollTo(0, 0);")
                            case_input = self.driver.find_element(By.ID, "CaseNumber")
                            case_input.clear()
                            case_input.send_keys(str(case_number))

                            if not self.select_dropdown("caseType", case_type):
                                print(f"  ✗ Failed to re-select case type for manual")
                                return None

                            if not self.select_dropdown("year", str(year)):
                                print(f"  ✗ Failed to re-select year for manual")
                                return None

                            print("  Please solve the CAPTCHA manually in the browser")
                            print("  Then press Enter to continue...")
                            input()
            else:
                # Manual CAPTCHA solving (default)
                print("\n  ⚠ CAPTCHA Check:")
                print("  Please solve the CAPTCHA in the browser if it appears")
                print("  Then come back here and press Enter to continue...")
                input()

            # Click search
            search_btn = self.driver.find_element(
                By.XPATH,
                "//button[contains(text(), 'Search')]"
            )
            search_btn.click()
            print("  ✓ Search submitted")

            # Wait for results
            time.sleep(5)

            # Extract results
            return self.extract_results(case_type, year, case_number)

        except Exception as e:
            print(f"  ✗ Search failed: {e}")
            return None  # Return None to indicate failure

    def extract_results(self, case_type, year, case_number):
        """Extract search results - handles stale element references"""
        results = []

        try:
            # Check for "no results" message
            body_text = self.driver.find_element(By.TAG_NAME, "body").text
            if "No results" in body_text or "لا توجد نتائج" in body_text:
                print("  → No results found")
                return []

            # First check if there's a results table or "no results" indicator
            # Look specifically for the results table that appears after search
            time.sleep(2)  # Wait for results to load

            # Check for the results table with id="tb"
            try:
                # Look for the specific table with id="tb"
                results_table = self.driver.find_element(By.ID, "tb")

                # Get actual data rows from tbody
                result_elements = results_table.find_elements(
                    By.XPATH,
                    ".//tbody/tr"
                )

                if result_elements:
                    # Check if this is actually a results table with data
                    first_row_text = result_elements[0].text if result_elements else ""
                    if "No data available" in first_row_text or len(first_row_text) < 10:
                        print("  → Table exists but contains no actual results")
                        return []
                    print(f"  → Found {len(result_elements)} results in table")
                else:
                    print("  → Table found but no data rows")
                    return []

            except NoSuchElementException:
                # No results table found - check if it's truly no results
                page_text = self.driver.find_element(By.TAG_NAME, "body").text

                # Check if search was actually performed
                if "No data available" in page_text or "No matching records" in page_text:
                    print("  → No results found for this search")
                else:
                    print("  → Results table not found - search may not have completed")

                return []

            # Process each result - re-find table and rows to avoid stale references
            for idx in range(len(result_elements)):
                if idx >= 9:  # Max 9 results
                    break

                try:
                    # Re-find the table and rows each iteration to avoid stale references
                    results_table = self.driver.find_element(By.ID, "tb")
                    current_rows = results_table.find_elements(
                        By.XPATH,
                        ".//tbody/tr"
                    )

                    if idx >= len(current_rows):
                        break

                    element = current_rows[idx]

                    case_data = {
                        'search_type': case_type,
                        'search_year': year,
                        'search_number': case_number,
                        'result_index': idx + 1,
                        'timestamp': datetime.now().isoformat()
                    }

                    # Extract text from the result row
                    case_data['row_text'] = element.text

                    # Parse the actual case number from the row
                    # Row format: Date | Case Number | Case Type | Date | View Details
                    row_parts = element.text.split()
                    actual_case_number = None

                    # The case number is typically a long numeric string (like 01021502025)
                    for part in row_parts:
                        if part.isdigit() and len(part) >= 10:  # Case numbers are long
                            actual_case_number = part
                            break

                    if actual_case_number:
                        case_data['actual_case_number'] = actual_case_number
                        print(f"    → Found case number: {actual_case_number}")
                    else:
                        # Fallback to search number if we can't parse it
                        case_data['actual_case_number'] = str(case_number)

                    # Try to find and click "View Details" button
                    # The button has onclick="getVerdictContent(...)"
                    view_selectors = [
                        ".//button[contains(text(), 'View Details')]",
                        ".//button[contains(@onclick, 'getVerdictContent')]",
                        ".//button[contains(@class, 'btn-link')]",
                        ".//td[last()]//button",  # Button in last column
                        ".//button[contains(text(), 'View')]"
                    ]

                    view_btn = None
                    for selector in view_selectors:
                        try:
                            view_btn = element.find_element(By.XPATH, selector)
                            break
                        except NoSuchElementException:
                            continue

                    if view_btn:
                        print(f"    → Opening details for result {idx + 1}...")

                        try:
                            # Scroll the button into view first
                            self.driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", view_btn)
                            time.sleep(0.5)

                            # Try to click directly
                            view_btn.click()
                        except Exception as e:
                            # If click fails, try JavaScript click
                            if "click intercepted" in str(e) or "not clickable" in str(e):
                                print(f"      ⚠ Direct click failed, using JavaScript click...")
                                try:
                                    self.driver.execute_script("arguments[0].click();", view_btn)
                                except Exception as js_error:
                                    print(f"      ✗ JavaScript click also failed: {js_error}")
                                    raise e
                            else:
                                raise e

                        time.sleep(3)  # Give modal time to open and load content

                        # Extract modal content - pass case type for proper parsing
                        modal_data = self.extract_modal(case_type)
                        case_data.update(modal_data)

                        # Save immediately after extracting each modal
                        # Pass the actual case number to use in filename
                        actual_case_num = case_data.get('actual_case_number', str(case_number))
                        self.save_case_immediately(case_data, case_type, year, actual_case_num)

                        # Close modal and ensure it's fully closed
                        self.close_modal()
                        time.sleep(1)

                        # Don't scroll here - let the next iteration handle positioning
                    else:
                        print(f"    → No details button found for result {idx + 1}")
                        # Save even without modal data
                        actual_case_num = case_data.get('actual_case_number', str(case_number))
                        self.save_case_immediately(case_data, case_type, year, actual_case_num)

                    results.append(case_data)
                    print(f"  ✓ Extracted result {idx + 1}")

                except StaleElementReferenceException:
                    print(f"  ⚠ Element became stale for result {idx}, skipping...")
                    continue
                except Exception as e:
                    print(f"  ✗ Error with result {idx}: {e}")
                    continue

        except Exception as e:
            print(f"  ✗ Error extracting results: {e}")

        # CRITICAL: Must scroll back to top after extracting results
        # Otherwise dropdown selections will fail for next search
        print("  📍 Scrolling back to top after results extraction...")
        self.driver.execute_script("window.scrollTo(0, 0);")
        time.sleep(1)  # Give more time for scroll to complete

        # Verify we're actually at the top
        scroll_position = self.driver.execute_script("return window.pageYOffset;")
        if scroll_position != 0:
            print(f"  ⚠️ Still not at top (position: {scroll_position}), forcing scroll again...")
            self.driver.execute_script("window.scrollTo({top: 0, behavior: 'instant'});")
            time.sleep(0.5)

        return results

    # Note: parse_verdict_html method has been replaced by verdict_parsers module
    # The VerdictParserFactory now handles case-type specific parsing
    # See verdict_parsers.py for the parsing implementation

    def extract_modal(self, case_type=None):
        """Extract data from modal popup with case-type specific parsing"""
        modal_data = {}

        try:
            # Wait for modal to be visible and content to load
            time.sleep(3)  # Give modal time to fully load content

            # Check if there's an iframe in the modal (verdict content is in iframe!)
            try:
                # Find the iframe in the modal
                iframe = self.driver.find_element(
                    By.XPATH,
                    "//div[@id='verdictModal']//iframe | //div[contains(@class, 'modal')]//iframe"
                )

                # Switch to the iframe
                self.driver.switch_to.frame(iframe)

                # Get the content from inside the iframe
                iframe_body = self.driver.find_element(By.TAG_NAME, "body")

                # Get the HTML content
                html_content = iframe_body.get_attribute('innerHTML')
                text_content = iframe_body.text

                # Parse the content using appropriate parser based on case type
                parsed_verdict = VerdictParserFactory.parse_verdict(html_content, case_type or 'unknown')

                # Store both parsed and raw content
                modal_data['verdict_data'] = parsed_verdict
                modal_data['raw_text'] = text_content
                modal_data['extraction_method'] = 'iframe'

                # Switch back to main content
                self.driver.switch_to.default_content()

                content_length = len(text_content)
                print(f"      ✓ Modal content extracted and parsed from iframe ({content_length} characters)")

                if content_length > 100:
                    return modal_data

            except Exception as e:
                # If iframe extraction fails, switch back and try regular extraction
                try:
                    self.driver.switch_to.default_content()
                except:
                    pass

            # Fallback to regular extraction if iframe method didn't work
            time.sleep(1)

            # Try to find the modal body content specifically
            modal_selectors = [
                "//div[@class='modal-body']",  # Standard modal body
                "//div[contains(@class, 'modal-content')]//div[contains(@class, 'body')]",
                "//div[@id='verdictContent']",  # Specific verdict content div
                "//div[contains(@class, 'modal')]//div[contains(@class, 'content')]",
                "//div[contains(@class, 'modal-dialog')]//div[not(contains(@class, 'header')) and not(contains(@class, 'footer'))]"
            ]

            modal_body = None
            for selector in modal_selectors:
                try:
                    modal_body = self.driver.find_element(By.XPATH, selector)
                    if modal_body and modal_body.text and len(modal_body.text) > 50:
                        break
                except:
                    continue

            if modal_body:
                # Try to parse HTML if available
                html_content = modal_body.get_attribute('innerHTML')
                if html_content:
                    parsed_verdict = VerdictParserFactory.parse_verdict(html_content, case_type or 'unknown')
                    if parsed_verdict:
                        modal_data['verdict_data'] = parsed_verdict
                        modal_data['raw_text'] = modal_body.text
                        modal_data['extraction_method'] = 'modal_body'
                        print(f"      ✓ Modal content extracted and parsed from modal body")
                        return modal_data

                # If parsing failed, store raw content
                modal_data['raw_text'] = modal_body.text
                modal_data['extraction_method'] = 'modal_body_text_only'

            else:
                # Fallback to getting entire modal if body not found
                try:
                    modal = self.driver.find_element(
                        By.XPATH,
                        "//div[contains(@class, 'modal') and contains(@style, 'display: block')] | //div[@role='dialog']"
                    )
                    modal_data['raw_text'] = modal.text
                    modal_data['extraction_method'] = 'full_modal'
                except:
                    pass

            # Check content length
            content_length = len(modal_data.get('raw_text', ''))

            if content_length < 100:
                # Content seems too short, try JavaScript extraction
                print(f"      ⚠ Modal content seems short ({content_length} chars), trying alternative extraction...")

                all_modal_text = self.driver.execute_script("""
                    var modal = document.querySelector('.modal.show, .modal[style*="display: block"]');
                    if (modal) {
                        return modal.innerText;
                    }
                    return '';
                """)

                if all_modal_text and len(all_modal_text) > content_length:
                    modal_data['raw_text'] = all_modal_text
                    modal_data['extraction_method'] = 'javascript'
                    content_length = len(all_modal_text)

            print(f"      ✓ Modal content extracted ({content_length} characters)")

        except TimeoutException:
            print("      ✗ Modal did not appear")
        except Exception as e:
            print(f"      ✗ Error extracting modal: {e}")

        return modal_data

    def save_case_immediately(self, case_data, case_type, year, actual_case_number):
        """Save individual case immediately after extraction"""
        try:
            # Create subfolder based on search parameters: searchnumber_year_type
            # Use the search number for the folder (what we searched for)
            case_type_clean = case_type.replace(' ', '_').lower()
            search_number = case_data.get('search_number', 'unknown')
            subfolder_name = f"{search_number}_{year}_{case_type_clean}"

            # Create the full output path with subfolder
            output_path = os.path.join(self.config['output_dir'], subfolder_name)
            os.makedirs(output_path, exist_ok=True)

            # Use the actual case number for the filename
            # This helps identify duplicates and track specific cases
            filename = f"case_{actual_case_number}.json"
            filepath = os.path.join(output_path, filename)

            # Check if file already exists (duplicate case)
            if os.path.exists(filepath):
                print(f"      ⚠️  Duplicate case {actual_case_number} already exists, skipping save")
                return

            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(case_data, f, ensure_ascii=False, indent=2)

            print(f"      💾 Saved to {subfolder_name}/{filename}")
        except Exception as e:
            print(f"      ✗ Failed to save case: {e}")

    def close_modal(self):
        """Close modal popup without refreshing the page"""
        try:
            # Try various close button selectors
            close_selectors = [
                "//button[contains(@class, 'close')]",
                "//button[contains(text(), 'Close')]",
                "//button[contains(text(), '×')]",
                "//button[@aria-label='Close']",
                "//button[@data-dismiss='modal']",
                "//span[contains(@class, 'close')]/.."
            ]

            for selector in close_selectors:
                try:
                    close_btn = self.driver.find_element(By.XPATH, selector)
                    if close_btn.is_displayed():
                        close_btn.click()
                        time.sleep(1)
                        print("      ✓ Modal closed")
                        return
                except:
                    continue

            # If no close button found, try ESC key
            try:
                from selenium.webdriver.common.keys import Keys
                body = self.driver.find_element(By.TAG_NAME, "body")
                body.send_keys(Keys.ESCAPE)
                time.sleep(1)
                print("      ✓ Modal closed with ESC")
            except:
                print("      ⚠ Could not close modal, may need manual intervention")
        except Exception as e:
            print(f"      ⚠ Error closing modal: {e}")

    def save_results(self):
        """Save results to files"""
        if not self.results:
            print("\n⚠ No results to save")
            return

        # Create output directory
        os.makedirs(self.config['output_dir'], exist_ok=True)

        # Save JSON
        json_file = os.path.join(
            self.config['output_dir'],
            f"results_{self.session_id}.json"
        )
        with open(json_file, 'w', encoding='utf-8') as f:
            json.dump(self.results, f, ensure_ascii=False, indent=2)

        print(f"\n✓ Results saved to {json_file}")
        print(f"  Total cases: {len(self.results)}")

    def run(self, case_numbers=None, resume=True):
        """Run the scraper with progress tracking"""
        if case_numbers is None:
            # Use default case numbers from config
            case_numbers = self.config.get('case_numbers', {}).get('default_set', [11, 50, 100, 123])

        case_types = self.config['case_types']
        years = self.config['years']

        # Print initial statistics
        self.tracker.print_summary()

        # Get incomplete case numbers if resuming
        if resume:
            incomplete = self.tracker.get_incomplete_case_numbers(case_numbers, case_types, years)
            if len(incomplete) < len(case_numbers):
                print(f"\n📊 Resuming from previous session...")
                print(f"   Completed: {len(case_numbers) - len(incomplete)} case numbers")
                print(f"   Remaining: {len(incomplete)} case numbers")
                case_numbers = incomplete
            if not case_numbers:
                print("\n✅ All case numbers have been completed!")
                return

        self.setup_driver()
        searches_this_session = 0
        max_searches = self.config.get('max_searches_per_session', 100)

        try:
            # IMPORTANT: Iterate by case number first, then complete all types for that number
            for case_num_idx, case_number in enumerate(case_numbers):
                print(f"\n{'='*70}")
                print(f"🔍 CASE NUMBER: {case_number} ({case_num_idx + 1}/{len(case_numbers)})")
                print('='*70)

                case_completed = True

                # Complete all years and types for this case number
                for year_idx, year in enumerate(years):
                    for type_idx, case_type in enumerate(case_types):
                        # Check if this combination was already completed
                        if self.tracker.is_search_complete(case_number, case_type, year):
                            print(f"\n  ✓ Already completed: {case_type} - Year {year} - Case #{case_number}")
                            continue

                        # Update position for resume capability
                        self.tracker.update_position(
                            case_number, case_type, year,
                            case_num_idx, type_idx, year_idx
                        )

                        # Perform the search
                        print(f"\n  📋 Processing: {case_type} - Year {year}")
                        results = self.search_case(case_type, year, case_number)

                        # Track the completion
                        if results is not None:
                            self.results.extend(results)
                            self.tracker.mark_search_complete(
                                case_number, case_type, year,
                                results_count=len(results),
                                status="completed"
                            )
                            print(f"  ✅ Completed with {len(results)} results")
                        else:
                            self.tracker.mark_search_complete(
                                case_number, case_type, year,
                                results_count=0,
                                status="failed"
                            )
                            print(f"  ❌ Failed to complete search")
                            case_completed = False

                        searches_this_session += 1

                        # Rate limiting
                        time.sleep(3)

                        # Check session limit
                        if searches_this_session >= max_searches:
                            print(f"\n⚠️ Reached session limit of {max_searches} searches")
                            print("  Resume later by running the script again")
                            return

                # Summary for this case number
                if case_completed:
                    print(f"\n✅ Case #{case_number} fully completed across all types and years")
                else:
                    print(f"\n⚠️ Case #{case_number} had some failures")

                # Longer break between case numbers
                if case_num_idx < len(case_numbers) - 1:
                    print(f"\n⏱️ Taking a break before next case number...")
                    time.sleep(5)

        except KeyboardInterrupt:
            print("\n\n⚠ Scraping interrupted by user")
            print("  Progress has been saved. Run again to resume.")

        finally:
            # Print final statistics
            self.tracker.print_summary()
            self.save_results()
            self.driver.quit()
            print("\n✅ Session complete!")

def load_prime_numbers(config):
    """Load prime numbers from file based on config settings"""
    filename = config.get('case_numbers', {}).get('prime_numbers_file', 'case_numbers_to_search.txt')
    min_case_num = config.get('case_numbers', {}).get('min_case_number', 10)

    numbers = []
    try:
        with open(filename, 'r') as f:
            for line in f:
                line = line.strip()
                # Skip comments and empty lines
                if line and not line.startswith('#'):
                    try:
                        num = int(line)
                        # Skip numbers below minimum threshold
                        if num >= min_case_num:
                            numbers.append(num)
                    except ValueError:
                        continue
    except FileNotFoundError:
        print(f"Warning: {filename} not found, using default numbers from config")
        return config.get('case_numbers', {}).get('default_set', [101, 103, 107, 109, 113])

    # Filter out any numbers below minimum
    numbers = [n for n in numbers if n >= min_case_num]

    if not numbers:
        print(f"Warning: No valid case numbers (must be >= {min_case_num}), using defaults")
        return config.get('case_numbers', {}).get('default_set', [101, 103, 107, 109, 113])

    return numbers

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Dubai Land Judicial Judgments Scraper')
    parser.add_argument('--numbers', type=str, default='test',
                       choices=['test', 'file', 'range'],
                       help='Number selection strategy: test (small set), file (prime numbers from file), range (custom range)')
    parser.add_argument('--limit', type=int, default=None,
                       help='Limit the number of case numbers to search')
    parser.add_argument('--start', type=int, default=0,
                       help='Start index when using file numbers (for resuming)')
    parser.add_argument('--no-resume', action='store_true',
                       help='Start fresh without resuming from previous progress')
    parser.add_argument('--reset', action='store_true',
                       help='Reset all progress and start fresh')
    parser.add_argument('--status', action='store_true',
                       help='Show progress status and exit')

    args = parser.parse_args()

    print("Dubai Land Judicial Judgments Scraper")
    print("="*60)

    scraper = DubaiLandScraper()
    config = scraper.config

    # Handle status check
    if args.status:
        scraper.tracker.print_summary()
        exit(0)

    # Handle reset
    if args.reset:
        response = input("\n⚠️ This will reset ALL progress. Are you sure? (yes/no): ")
        if response.lower() == 'yes':
            scraper.tracker.reset_progress()
            print("Progress reset. Starting fresh...")
        else:
            print("Reset cancelled.")
            exit(0)

    # Determine case numbers based on strategy
    if args.numbers == 'test':
        # Use test set from config
        case_numbers = config.get('case_numbers', {}).get('test_set', [11, 50, 100, 123])
    elif args.numbers == 'file':
        # Load prime numbers from file
        all_numbers = load_prime_numbers(config)

        # Apply start index
        if args.start > 0:
            all_numbers = all_numbers[args.start:]
            print(f"Starting from index {args.start}")

        # Apply limit if specified
        if args.limit:
            case_numbers = all_numbers[:args.limit]
        else:
            case_numbers = all_numbers

        min_case_num = config.get('case_numbers', {}).get('min_case_number', 10)
        print(f"Loaded {len(case_numbers)} prime numbers from file (min: {min_case_num})")
    elif args.numbers == 'range':
        # Generate a range of numbers using config values
        case_config = config.get('case_numbers', {})
        start = case_config.get('range_start', 10)
        end = case_config.get('range_end', 200)
        step = case_config.get('range_step', 10)
        case_numbers = list(range(start, end, step))

        if args.limit:
            case_numbers = case_numbers[:args.limit]

    print(f"Case numbers to process: {case_numbers[:10]}{'...' if len(case_numbers) > 10 else ''}")
    print(f"Total: {len(case_numbers)} case numbers")
    print(f"Case types: {', '.join(config['case_types'])}")
    print(f"Years: {', '.join(map(str, config['years']))}")
    print(f"Total searches per case number: {len(config['case_types']) * len(config['years'])}")
    print("\nStarting scraper...")

    scraper.run(case_numbers, resume=(not args.no_resume))