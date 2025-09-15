"""
Google reCAPTCHA Solver for Selenium
Automatically solves reCAPTCHA challenges using audio recognition
"""

import os
import random
import asyncio
import aiohttp
import time
import logging
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.keys import Keys
from selenium.common.exceptions import TimeoutException
from pydub import AudioSegment
import speech_recognition as sr

# Set up logging
logger = logging.getLogger(__name__)

class RecaptchaSolver:
    """
    A class to automatically solve Google reCAPTCHA challenges using Selenium.
    Uses audio challenge and speech recognition to bypass the CAPTCHA.
    """

    def __init__(self, driver, max_retries=3):
        """
        Initialize the RecaptchaSolver.

        Args:
            driver: Selenium WebDriver instance
            max_retries: Maximum number of retry attempts (default: 3)
        """
        self.driver = driver
        self.max_retries = max_retries
        self.temp_dir = os.getenv("TEMP") if os.name == "nt" else "/tmp/"

    async def download_audio(self, url, path):
        """
        Download audio file asynchronously.

        Args:
            url: URL of the audio file
            path: Path where the audio file will be saved
        """
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url) as response:
                    with open(path, 'wb') as f:
                        f.write(await response.read())
            logger.info("Downloaded audio successfully")
        except Exception as e:
            logger.error(f"Failed to download audio: {e}")
            raise

    def wait_for_recaptcha(self, timeout=10):
        """
        Wait for reCAPTCHA to appear on the page.

        Args:
            timeout: Maximum time to wait in seconds

        Returns:
            bool: True if reCAPTCHA found, False otherwise
        """
        try:
            WebDriverWait(self.driver, timeout).until(
                EC.presence_of_element_located((By.XPATH, "//iframe[contains(@title, 'reCAPTCHA')]"))
            )
            return True
        except:
            return False

    def remove_overlay(self):
        """
        Remove any overlay elements that might be blocking clicks.
        """
        try:
            # Remove overlays with high z-index
            self.driver.execute_script("""
                var overlays = document.querySelectorAll('div[style*="z-index: 2000000000"]');
                overlays.forEach(function(overlay) {
                    overlay.style.display = 'none';
                });

                // Also try to remove any fixed position overlays
                var fixedOverlays = document.querySelectorAll('div[style*="position: fixed"][style*="opacity: 0"]');
                fixedOverlays.forEach(function(overlay) {
                    overlay.remove();
                });
            """)
            logger.info("Removed overlay elements")
        except:
            pass

    def solveCaptcha(self):
        """
        Main method to solve the reCAPTCHA challenge.

        IMPORTANT: This should only attempt ONCE.
        Browser restart should be handled by the calling code.

        Returns:
            bool: True if solved successfully, False otherwise
        """
        try:
            logger.info("Attempting to solve CAPTCHA")

            # Remove any overlays that might be blocking
            self.remove_overlay()
            time.sleep(1)

            # Wait for reCAPTCHA to appear
            if not self.wait_for_recaptcha():
                logger.warning("No reCAPTCHA found on page")
                return True  # No CAPTCHA to solve

            # Remove overlays again before interacting
            self.remove_overlay()

            # Switch to the CAPTCHA iframe
            iframe_inner = WebDriverWait(self.driver, 10).until(
                EC.frame_to_be_available_and_switch_to_it((By.XPATH, "//iframe[contains(@title, 'reCAPTCHA')]"))
            )

            # Click on the CAPTCHA checkbox
            checkbox = WebDriverWait(self.driver, 10).until(
                EC.element_to_be_clickable((By.ID, 'recaptcha-anchor'))
            )

            # Scroll into view and click using JavaScript as fallback
            try:
                checkbox.click()
            except Exception as e:
                logger.warning(f"Direct click failed: {e}, trying JavaScript click")
                self.driver.execute_script("arguments[0].click();", checkbox)

            logger.info("Clicked reCAPTCHA checkbox")

            # IMPORTANT: Wait longer to see if it passes without challenge
            time.sleep(4)  # Give reCAPTCHA more time to verify

            # Check if solved with just a click
            if self.isSolved():
                logger.info("CAPTCHA solved with just a click!")
                self.driver.switch_to.default_content()
                return True

            # Wait a bit more to ensure challenge iframe is fully loaded
            time.sleep(2)

            # If not solved, try audio challenge
            logger.info("Checkbox didn't solve it, attempting audio challenge...")
            if self.solveAudioCaptcha():
                logger.info("CAPTCHA solved successfully using audio challenge")
                return True

            # If we get here, the attempt failed
            logger.warning("CAPTCHA solve attempt failed")
            return False

        except Exception as e:
            logger.error(f"Error during CAPTCHA solving: {e}")
            self.driver.switch_to.default_content()  # Ensure we switch back
            return False

    def solveAudioCaptcha(self):
        """
        Solve the audio CAPTCHA challenge.

        Returns:
            bool: True if solved successfully, False otherwise
        """
        try:
            # Switch back to default content first
            self.driver.switch_to.default_content()

            # Remove overlays before switching to iframe
            self.remove_overlay()

            # Wait a moment for the challenge to fully appear
            time.sleep(1)

            # Switch to the challenge iframe - wait for it to be available
            try:
                iframe_audio = WebDriverWait(self.driver, 10).until(
                    EC.frame_to_be_available_and_switch_to_it(
                        (By.XPATH, '//iframe[@title="recaptcha challenge expires in two minutes"]')
                    )
                )
            except TimeoutException:
                logger.error("Challenge iframe not found - reCAPTCHA may have changed")
                self.driver.switch_to.default_content()
                return False

            # Click on the audio button
            audio_button = WebDriverWait(self.driver, 10).until(
                EC.element_to_be_clickable((By.ID, 'recaptcha-audio-button'))
            )

            # Try clicking with JavaScript as fallback
            try:
                audio_button.click()
            except Exception as e:
                logger.warning(f"Direct audio button click failed: {e}, trying JavaScript click")
                self.driver.execute_script("arguments[0].click();", audio_button)

            logger.info("Clicked audio challenge button")

            # Check if we got the "Try again later" message (bot detection)
            time.sleep(1)
            if self.isDetected():
                logger.warning("Bot behavior detected by reCAPTCHA")
                self.driver.switch_to.default_content()
                return False

            # Get the audio source URL
            audio_source = WebDriverWait(self.driver, 10).until(
                EC.presence_of_element_located((By.ID, 'audio-source'))
            ).get_attribute('src')
            logger.info(f"Got audio source URL: {audio_source[:50]}...")

            # Download and process the audio
            path_to_mp3 = os.path.join(self.temp_dir, f"captcha_{random.randrange(1, 1000)}.mp3")
            path_to_wav = os.path.join(self.temp_dir, f"captcha_{random.randrange(1, 1000)}.wav")

            try:
                # Download audio asynchronously
                asyncio.run(self.download_audio(audio_source, path_to_mp3))

                # Convert mp3 to wav
                sound = AudioSegment.from_mp3(path_to_mp3)
                sound.export(path_to_wav, format="wav")
                logger.info("Converted MP3 to WAV")

                # Recognize the audio
                recognizer = sr.Recognizer()
                with sr.AudioFile(path_to_wav) as source:
                    audio = recognizer.record(source)

                captcha_text = recognizer.recognize_google(audio).lower()
                logger.info(f"Recognized CAPTCHA text: {captcha_text}")

                # Enter the CAPTCHA text
                audio_response = WebDriverWait(self.driver, 10).until(
                    EC.presence_of_element_located((By.ID, 'audio-response'))
                )
                audio_response.clear()
                audio_response.send_keys(captcha_text)
                audio_response.send_keys(Keys.ENTER)
                logger.info("Submitted CAPTCHA text")

                # Wait for processing
                time.sleep(2)

                # Verify CAPTCHA is solved
                if self.isSolved():
                    logger.info("Audio CAPTCHA solved successfully")
                    return True
                else:
                    logger.warning("Failed to solve audio CAPTCHA")
                    return False

            finally:
                # Clean up temporary files
                for path in [path_to_mp3, path_to_wav]:
                    if os.path.exists(path):
                        try:
                            os.remove(path)
                        except:
                            pass

        except Exception as e:
            logger.error(f"Error solving audio CAPTCHA: {e}")
            return False
        finally:
            # Always switch back to default content
            self.driver.switch_to.default_content()

    def isSolved(self):
        """
        Check if the CAPTCHA has been solved.

        Returns:
            bool: True if solved, False otherwise
        """
        try:
            # Switch to default content
            self.driver.switch_to.default_content()

            # Switch to the reCAPTCHA iframe
            iframe_check = self.driver.find_element(By.XPATH, "//iframe[contains(@title, 'reCAPTCHA')]")
            self.driver.switch_to.frame(iframe_check)

            # Check the checkbox state
            checkbox = WebDriverWait(self.driver, 5).until(
                EC.presence_of_element_located((By.ID, 'recaptcha-anchor'))
            )

            aria_checked = checkbox.get_attribute("aria-checked")
            class_name = checkbox.get_attribute("class")

            # Check if solved
            is_solved = (aria_checked == "true" or 'recaptcha-checkbox-checked' in class_name)

            self.driver.switch_to.default_content()
            return is_solved

        except Exception as e:
            logger.error(f"Error checking if CAPTCHA is solved: {e}")
            self.driver.switch_to.default_content()
            return False

    def isDetected(self):
        """
        Check if bot behavior has been detected by reCAPTCHA.

        Returns:
            bool: True if detected, False otherwise
        """
        try:
            # Look for "Try again later" message
            error_message = self.driver.find_element(By.XPATH, "//*[contains(text(), 'Try again later')]")
            if error_message.is_displayed():
                return True
        except:
            pass
        return False

    def get_token(self):
        """
        Get the reCAPTCHA response token if available.

        Returns:
            str: The reCAPTCHA token or None if not found
        """
        try:
            # Switch to default content
            self.driver.switch_to.default_content()

            # Try to find the reCAPTCHA response textarea
            token_element = self.driver.find_element(By.ID, "g-recaptcha-response")
            token = token_element.get_attribute("value")

            if token:
                logger.info("Successfully retrieved reCAPTCHA token")
                return token
            else:
                logger.warning("reCAPTCHA token is empty")
                return None

        except Exception as e:
            logger.error(f"Failed to get reCAPTCHA token: {e}")
            return None