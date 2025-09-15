"""
Verdict parser classes for different case types in Dubai Land judicial system.
Each case type has different structure and requires specific parsing logic.
"""

from abc import ABC, abstractmethod
from bs4 import BeautifulSoup
import re
from typing import Dict, Any, Optional


class VerdictParser(ABC):
    """Abstract base class for verdict parsers"""

    @abstractmethod
    def parse(self, content: str) -> Dict[str, Any]:
        """Parse verdict content and return structured data"""
        pass

    @abstractmethod
    def get_parser_type(self) -> str:
        """Return the type of parser for identification"""
        pass


class AppealVerdictParser(VerdictParser):
    """Parser for Appeal case verdicts - contains structured HTML"""

    def get_parser_type(self) -> str:
        return "appeal_verdict"

    def parse(self, html_content: str) -> Dict[str, Any]:
        """Parse Appeal verdict HTML into structured data"""
        if not html_content:
            return {}

        soup = BeautifulSoup(html_content, 'html.parser')
        parsed_data = {
            'type': self.get_parser_type(),
            'format': 'html'
        }

        # Extract header information
        header_info = {}
        for row in soup.find_all('td', class_='verdict-heading'):
            header_info['court_header'] = row.get_text(strip=True)

        # Extract key-value pairs from header
        for label in soup.find_all('span', class_='label-header'):
            value_elem = label.find_next_sibling('span', class_='value-header')
            if value_elem:
                key = label.get_text(strip=True).replace(':', '')
                value = value_elem.get_text(strip=True)
                header_info[key] = value

        if header_info:
            parsed_data['header'] = header_info

        # Extract party information
        parties = {}

        # Look for appellant/respondent information
        for label in soup.find_all('td', class_='label-vbi'):
            label_text = label.get_text(strip=True)
            value_elem = label.find_next_sibling('td', class_='value-vbi')
            if value_elem:
                parties[label_text] = value_elem.get_text(strip=True)

        # Also check for role/status
        for label in soup.find_all('td', class_='label2-vbi'):
            if 'الصفة' in label.get_text():
                value_elem = label.find_next_sibling('td', class_='value2-vbi')
                if value_elem:
                    parties['role'] = value_elem.get_text(strip=True)

        if parties:
            parsed_data['parties'] = parties

        # Extract case details from verdict table
        case_details = {}
        for row in soup.find_all('tr', class_='v-table-row'):
            cells = row.find_all('td')
            if len(cells) >= 2:
                key = cells[0].get_text(strip=True)
                value = cells[1].get_text(strip=True)

                # Handle lists (like multiple points in a verdict)
                list_items = cells[1].find_all('li')
                if list_items:
                    value = [item.get_text(strip=True) for item in list_items]

                case_details[key] = value

        if case_details:
            parsed_data['case_details'] = case_details

        # Extract full text as fallback
        parsed_data['full_text'] = soup.get_text(separator='\n', strip=True)

        return parsed_data


class ConciliationVerdictParser(VerdictParser):
    """Parser for Conciliation cases - contains plain text agreements"""

    def get_parser_type(self) -> str:
        return "conciliation_agreement"

    def parse(self, content: str) -> Dict[str, Any]:
        """Parse Conciliation agreement text into structured data"""
        if not content:
            return {}

        # If HTML, extract text
        if '<' in content and '>' in content:
            soup = BeautifulSoup(content, 'html.parser')
            text_content = soup.get_text(strip=True)
        else:
            text_content = content

        parsed_data = {
            'type': self.get_parser_type(),
            'format': 'text',
            'full_text': text_content
        }

        # Extract structured information using regex patterns

        # Case number
        case_match = re.search(r'النزاع رقم\s*([0-9/]+[^\s]*)', text_content)
        if case_match:
            parsed_data['case_number'] = case_match.group(1).strip()

        # Agreement date
        date_match = re.search(r'الموافق\s*:\s*(\d{4}/\d{2}/\d{2})', text_content)
        if date_match:
            parsed_data['agreement_date'] = date_match.group(1)

        # Parties
        parties = {}

        # Tenant/Landlord pattern
        tenant_match = re.search(r'المنازع\s*\(\s*مستأجر\s*\)\s*([^\n]+)', text_content)
        if tenant_match:
            parties['tenant'] = tenant_match.group(1).strip()

        landlord_match = re.search(r'المنازع ضده\s*\(\s*المالك[^\)]*\)\s*([^\n]+)', text_content)
        if landlord_match:
            parties['landlord'] = landlord_match.group(1).strip()

        if parties:
            parsed_data['parties'] = parties

        # Property details
        property_info = {}

        # Property type
        prop_type_match = re.search(r'نوع العقار:\s*([^/]+)', text_content)
        if prop_type_match:
            property_info['type'] = prop_type_match.group(1).strip()

        # Property number
        prop_num_match = re.search(r'رقم العقار:\s*([^/]+)', text_content)
        if prop_num_match:
            property_info['number'] = prop_num_match.group(1).strip()

        # Building name
        building_match = re.search(r'اسم المبنى:\s*([^/]+)', text_content)
        if building_match:
            property_info['building'] = building_match.group(1).strip()

        # Area name
        area_match = re.search(r'اسم المنطقة:\s*([^/\n]+)', text_content)
        if area_match:
            property_info['area'] = area_match.group(1).strip()

        if property_info:
            parsed_data['property'] = property_info

        # Rental period
        period_match = re.search(r'للفترة من\s*(\d{4}/\d{2}/\d{2})\s*إلى\s*(\d{4}/\d{2}/\d{2})', text_content)
        if period_match:
            parsed_data['rental_period'] = {
                'from': period_match.group(1),
                'to': period_match.group(2)
            }

        # Rental amount
        amount_match = re.search(r'بدل إيجار وقدره\s*\(\s*(\d+)\s*\)\s*درهم', text_content)
        if amount_match:
            parsed_data['rental_amount'] = amount_match.group(1)

        # Dispute subject
        subject_match = re.search(r'موضوع النزاع:\s*\n([^\n]+(?:\n[^\n]+)*?)(?=\nوقد|$)', text_content, re.MULTILINE)
        if subject_match:
            parsed_data['dispute_subject'] = subject_match.group(1).strip()

        # Resolution/Outcome
        if 'التنازل' in text_content:
            parsed_data['outcome'] = 'withdrawal'
            reason_match = re.search(r'التنازل عن النزاع بسبب\s*\(([^\)]+)\)', text_content)
            if reason_match:
                parsed_data['withdrawal_reason'] = reason_match.group(1)

        return parsed_data


class FirstInstanceVerdictParser(VerdictParser):
    """Parser for First Instance case verdicts"""

    def get_parser_type(self) -> str:
        return "first_instance_verdict"

    def parse(self, content: str) -> Dict[str, Any]:
        """Parse First Instance verdict - similar structure to Appeal"""
        # First Instance cases typically have similar HTML structure to Appeal cases
        appeal_parser = AppealVerdictParser()
        parsed_data = appeal_parser.parse(content)
        parsed_data['type'] = self.get_parser_type()
        return parsed_data


class PaymentWritVerdictParser(VerdictParser):
    """Parser for Payment Writ case verdicts"""

    def get_parser_type(self) -> str:
        return "payment_writ_verdict"

    def parse(self, content: str) -> Dict[str, Any]:
        """Parse Payment Writ verdict"""
        if not content:
            return {}

        soup = BeautifulSoup(content, 'html.parser')
        parsed_data = {
            'type': self.get_parser_type(),
            'format': 'html'
        }

        text_content = soup.get_text(strip=True)

        # Extract header information
        header_info = {}

        # Extract date
        date_match = re.search(r'تاريخ القرار\s*:\s*(\d{4}/\d{2}/\d{2})', text_content)
        if date_match:
            header_info['order_date'] = date_match.group(1)

        # Extract judge
        judge_match = re.search(r'القاضي/\s*([^\n]+?)(?:رئيس|$)', text_content)
        if judge_match:
            header_info['judge'] = judge_match.group(1).strip()

        if header_info:
            parsed_data['header'] = header_info

        # Extract case number
        case_match = re.search(r'الدعوى رقم\s*([0-9/]+)', text_content)
        if not case_match:
            case_match = re.search(r'رقم\s*([0-9/]+)', text_content)
        if case_match:
            parsed_data['case_number'] = case_match.group(1)

        # Extract parties - Payment Writ specific patterns
        parties = {}

        # Look for طالب أمر الأداء (Applicant for Payment Order)
        applicant_match = re.search(r'طالب أمر الأداء\s*([^\n]+?)(?:الصفة|$)', text_content)
        if applicant_match:
            parties['applicant'] = applicant_match.group(1).strip()

        # Look for المطلوب ضده أمر الأداء (Respondent to Payment Order)
        respondent_match = re.search(r'المطلوب ضده أمر الأداء\s*([^\n]+?)(?:الصفة|$)', text_content)
        if respondent_match:
            parties['respondent'] = respondent_match.group(1).strip()

        # Extract roles
        role_match = re.search(r'الصفة\s*(\w+)\s*المطلوب ضده.*?الصفة\s*(\w+)', text_content, re.DOTALL)
        if role_match:
            parties['applicant_role'] = role_match.group(1)
            parties['respondent_role'] = role_match.group(2)

        if parties:
            parsed_data['parties'] = parties

        # Extract property details
        property_info = {}
        property_match = re.search(r'بيانات المأجــور\s*([^\n]+)', text_content)
        if property_match:
            property_info['description'] = property_match.group(1).strip()

        if property_info:
            parsed_data['property'] = property_info

        # Extract rental period
        period_match = re.search(r'مدة عقد الإيجـار\s*(\d{4}/\d{2}/\d{2})\s*إلى\s*(\d{4}/\d{2}/\d{2})', text_content)
        if period_match:
            parsed_data['rental_period'] = {
                'from': period_match.group(1),
                'to': period_match.group(2)
            }

        # Extract rental value
        value_match = re.search(r'القيمة الإيجـاريـة\s*\(\s*(\d+)\s*\)\s*درهم', text_content)
        if value_match:
            parsed_data['rental_value'] = value_match.group(1)

        # Extract payment amounts from verdict
        payment_amounts = []

        # Look for الزام patterns
        obligation_matches = re.findall(r'الزام[^٠-٩\d]*?(\d+(?:,\d+)?)\s*درهم', text_content)
        for amount in obligation_matches:
            payment_amounts.append(amount.replace(',', ''))

        if payment_amounts:
            parsed_data['ordered_payments'] = payment_amounts

        # Extract verdict/judgment
        verdict_match = re.search(r'الحكم\s*([^\n]+(?:\n[^\n]+)*?)(?:رئيس|$)', text_content)
        if verdict_match:
            parsed_data['verdict'] = verdict_match.group(1).strip()

        # Store full text as fallback
        parsed_data['full_text'] = text_content

        return parsed_data


class VerdictParserFactory:
    """Factory class to create appropriate parser based on case type"""

    _parsers = {
        'appeal': AppealVerdictParser,
        'conciliation': ConciliationVerdictParser,
        'first instance': FirstInstanceVerdictParser,
        'payment writ': PaymentWritVerdictParser
    }

    @classmethod
    def get_parser(cls, case_type: str) -> VerdictParser:
        """Get appropriate parser for the case type"""
        case_type_lower = case_type.lower().strip()

        parser_class = cls._parsers.get(case_type_lower)
        if parser_class:
            return parser_class()

        # Default to Appeal parser for unknown types
        return AppealVerdictParser()

    @classmethod
    def parse_verdict(cls, content: str, case_type: str) -> Dict[str, Any]:
        """Convenience method to parse verdict content directly"""
        parser = cls.get_parser(case_type)
        try:
            return parser.parse(content)
        except Exception as e:
            # Return basic structure on parse error
            return {
                'type': 'unknown',
                'format': 'error',
                'error': str(e),
                'raw_content': content[:1000] if content else None
            }